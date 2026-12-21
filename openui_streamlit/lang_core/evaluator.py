"""AST and ElementNode tree evaluator for OpenUI Lang 1.0."""

from typing import Any, Callable, Dict, List, Optional

from .ast_nodes import ASTNode, is_ast_node, is_element_node, to_literal_ast
from .builtins import ACTION_STEPS, BUILTIN_CALLS, BUILTIN_STEPS, BUILTINS, ParamDef, is_step
from .ecmascript import js_loose_eq, js_truthy, normalize_num, to_js_string, to_number
from .materialize import name_args
from .validation import INVALID, get_schema_default_value, validate_schema_value


class CustomActionStep(dict):
    """Distinct runtime-created custom action step; plain JSON data cannot pose as one."""


def is_action_plan(value: Any) -> bool:
    return isinstance(value, dict) and isinstance(value.get("steps"), list)


def is_reactive_assign(value: Any) -> bool:
    return isinstance(value, dict) and value.get("__reactive") == "assign"


def own_steps(plan: Dict[str, Any]) -> Dict[str, Any]:
    steps = plan.get("steps", [])
    def _own(s: Any) -> bool:
        return not (isinstance(s, dict) and s.get("type") == "custom_action" and not isinstance(s, CustomActionStep))
    if all(_own(s) for s in steps):
        return plan
    return {**plan, "steps": [s for s in steps if _own(s)]}


def strip_reactive_assign(value: Any, context: Dict[str, Any]) -> Any:
    if not is_reactive_assign(value):
        return value
    return context["getState"](value["target"])


def _substitute_ref(node: ASTNode, var_name: str, value: Any) -> ASTNode:
    k = node["k"]
    if k == "Ref":
        return to_literal_ast(value) if node["n"] == var_name else node
    if k == "Member":
        obj = node["obj"]
        if is_ast_node(obj):
            sub_obj = _substitute_ref(obj, var_name, value)
            if sub_obj.get("k") == "Obj":
                for ek, ev in sub_obj["entries"]:
                    if ek == node["field"]:
                        return ev
            return {**node, "obj": sub_obj}
        return node
    if k == "Index":
        return {
            **node,
            "obj": _substitute_ref(node["obj"], var_name, value) if is_ast_node(node["obj"]) else node["obj"],
            "index": _substitute_ref(node["index"], var_name, value) if is_ast_node(node["index"]) else node["index"],
        }
    if k == "BinOp":
        return {**node, "left": _substitute_ref(node["left"], var_name, value), "right": _substitute_ref(node["right"], var_name, value)}
    if k == "UnaryOp":
        return {**node, "operand": _substitute_ref(node["operand"], var_name, value)}
    if k == "Ternary":
        return {
            **node,
            "cond": _substitute_ref(node["cond"], var_name, value),
            "then": _substitute_ref(node["then"], var_name, value),
            "else": _substitute_ref(node["else"], var_name, value),
        }
    if k == "Arr":
        return {**node, "els": [_substitute_ref(e, var_name, value) for e in node["els"]]}
    if k == "Obj":
        return {**node, "entries": [(ek, _substitute_ref(ev, var_name, value)) for ek, ev in node["entries"]]}
    if k == "Comp":
        res = {**node, "args": [_substitute_ref(a, var_name, value) for a in node["args"]]}
        if "mappedProps" in node:
            res["mappedProps"] = {mk: _substitute_ref(mv, var_name, value) for mk, mv in node["mappedProps"].items()}
        return res
    if k == "Assign":
        return {**node, "value": _substitute_ref(node["value"], var_name, value)}
    return node


def _is_reactive_prop(library: Any, type_name: str, prop_key: str) -> bool:
    if library is None:
        return False
    if hasattr(library, "is_reactive_prop"):
        return bool(library.is_reactive_prop(type_name, prop_key))
    comps = getattr(library, "components", None) or (library.get("components") if isinstance(library, dict) else {})
    cdef = comps.get(type_name)
    if cdef is None:
        return False
    if hasattr(cdef, "bindable_props"):
        return prop_key in cdef.bindable_props
    return False


def _evaluate_args(node: ASTNode, context: Dict[str, Any], params: Optional[List[ParamDef]] = None) -> Dict[str, Any]:
    if params is None:
        cd = BUILTIN_CALLS.get(node["name"])
        params = cd.params if cd else []
    named = node.get("mappedProps")
    if named is None:
        named = name_args(node.get("args", []), params)
    return {k: evaluate(v, context) for k, v in named.items()}


def _call_args(node: ASTNode, context: Dict[str, Any], params_schema: Dict[str, Any]) -> Dict[str, Any]:
    props = params_schema.get("properties") or {}
    req = set(params_schema.get("required") or [])
    pdefs = [ParamDef(name=k) for k in props.keys()]
    args = _evaluate_args(node, context, pdefs)
    for k in list(args.keys()):
        if args[k] is None and k not in req:
            args.pop(k, None)
    return args


def _check_value(value: Any, schema: Any, name: str, path: str, context: Dict[str, Any], strict: bool = False) -> Any:
    ctx = {"errors": [], "partial": False}
    checked = validate_schema_value(value, schema, name, path, ctx)
    report = context.get("reportError")
    if report:
        for e in ctx["errors"]:
            report(f"@{name}: {e['message']}")
    return INVALID if (strict and ctx["errors"]) else checked


def _misses_required(args: Dict[str, Any], params_schema: Dict[str, Any]) -> bool:
    req = params_schema.get("required") or []
    props = params_schema.get("properties") or {}
    for k in req:
        has_def, _ = get_schema_default_value(props.get(k))
        if args.get(k) is None and not has_def:
            return True
    return False


def _call_function(name: str, fn_def: Dict[str, Any], node: ASTNode, context: Dict[str, Any]) -> Any:
    params_schema = fn_def.get("params") or {}
    raw = _call_args(node, context, params_schema)
    if _misses_required(raw, params_schema):
        return None
    args = _check_value(raw, params_schema, name, "", context)
    if args is INVALID:
        return None
    try:
        result = fn_def["fn"](args)
    except Exception as exc:
        report = context.get("reportError")
        if report:
            report(f"@{name} threw: {exc}")
        return None
    returns = fn_def.get("returns")
    if not returns:
        return result
    checked = _check_value(result, returns, name, "/returns", context)
    return None if checked is INVALID else checked


def _evaluate_lazy_step(name: str, args: List[ASTNode]) -> Optional[Dict[str, Any]]:
    if name == "Run":
        ref_node = args[0] if args else None
        if not ref_node or ref_node.get("k") != "RuntimeRef":
            return None
        return {"type": ACTION_STEPS["Run"], "statementId": ref_node["n"], "refType": ref_node["refType"]}
    if name == "Set":
        if len(args) < 2 or args[0].get("k") != "StateRef":
            return None
        return {"type": ACTION_STEPS["Set"], "target": args[0]["n"], "valueAST": args[1]}
    if name == "Reset":
        targets = [a["n"] for a in args if a.get("k") == "StateRef"]
        if not targets:
            return None
        return {"type": ACTION_STEPS["Reset"], "targets": targets}
    return None


def _evaluate_action_call(node: ASTNode, context: Dict[str, Any]) -> Dict[str, Any]:
    name = node["name"]
    args = node.get("args", [])
    if name == "Action":
        lst = evaluate(args[0], context) if args else []
        if not isinstance(lst, list):
            lst = []
        steps: List[Dict[str, Any]] = []
        for v in lst:
            if is_action_plan(v):
                steps.extend(v["steps"])
            elif isinstance(v, dict) and "type" in v:
                steps.append(v)
        return own_steps({"steps": steps})
    step_def = BUILTIN_STEPS[name]
    step = step_def.step(_evaluate_args(node, context)) if step_def.step else _evaluate_lazy_step(name, args)
    return {"steps": [step] if step is not None else []}


def _evaluate_lazy_builtin(
    name: str,
    args: List[ASTNode],
    context: Dict[str, Any],
    library: Any = None,
) -> Any:
    if name == "Each":
        if len(args) < 3:
            return []
        arr = evaluate(args[0], context)
        if not isinstance(arr, list):
            return []
        var_arg = args[1]
        var_name = var_arg.get("n") if var_arg.get("k") == "Ref" else (var_arg.get("v") if var_arg.get("k") == "Str" else None)
        if not var_name:
            return []
        template = args[2]
        out: List[Any] = []
        orig_resolve = context["resolveRef"]
        for item in arr:
            substituted = _substitute_ref(template, var_name, item)
            child_ctx = {
                **context,
                "resolveRef": (lambda rname, _item=item: _item if rname == var_name else orig_resolve(rname)),
            }
            res = evaluate(substituted, child_ctx, library)
            if library is not None and is_element_node(res):
                res = _evaluate_element_inline(res, child_ctx, library)
            out.append(res)
        return out
    return None


def evaluate(node: ASTNode, context: Dict[str, Any], library: Any = None) -> Any:
    k = node["k"]
    if k in ("Str", "Num", "Bool"):
        return node["v"]
    if k in ("Null", "Ph"):
        return None
    if k == "StateRef":
        extra = context.get("extraScope")
        if extra and node["n"] in extra:
            return extra[node["n"]]
        return context["getState"](node["n"])
    if k in ("Ref", "RuntimeRef"):
        return context["resolveRef"](node["n"])
    if k == "Arr":
        return [evaluate(el, context, library) for el in node["els"]]
    if k == "Obj":
        return {ek: evaluate(ev, context, library) for ek, ev in node["entries"]}

    if k == "Comp":
        name = node["name"]
        builtin = BUILTINS.get(name)
        if builtin is not None:
            if builtin.lazy:
                return _evaluate_lazy_builtin(name, node.get("args", []), context, library)
            return builtin.fn(_evaluate_args(node, context))  # type: ignore[misc]
        if is_step(name):
            return _evaluate_action_call(node, context)
        fns = context.get("functions")
        if fns and name in fns:
            return _call_function(name, fns[name], node, context)
        acts = context.get("actions")
        if acts and name in acts:
            act_def = acts[name]
            params_schema = act_def.get("params") or {}
            args = _call_args(node, context, params_schema)
            if _misses_required(args, params_schema):
                return {"steps": []}
            params = _check_value(args, params_schema, name, "", context, strict=True)
            if params is INVALID:
                return {"steps": []}
            return {"steps": [CustomActionStep({"type": "custom_action", "name": name, "params": params})]}
        if "mappedProps" in node:
            props: Dict[str, Any] = {}
            for pk, pv in node["mappedProps"].items():
                is_reactive = _is_reactive_prop(library, name, pk)
                if isinstance(pv, dict) and pv.get("k") == "StateRef" and is_reactive:
                    props[pk] = {"__reactive": "assign", "target": pv["n"], "expr": {"k": "StateRef", "n": "$value"}}
                elif isinstance(pv, dict) and pv.get("k") == "StateRef":
                    props[pk] = context["getState"](pv["n"]) if library is not None else pv
                else:
                    props[pk] = evaluate(pv, context, library)
            res: Dict[str, Any] = {
                "type": "element",
                "typeName": name,
                "props": props,
                "partial": False,
                "hasDynamicProps": True,
            }
            if "componentId" in node:
                res["componentId"] = node["componentId"]
            if library is not None:
                for pk, pv in list(props.items()):
                    if is_element_node(pv):
                        props[pk] = _evaluate_element_inline(pv, context, library)
                    elif isinstance(pv, list):
                        props[pk] = [_evaluate_element_inline(x, context, library) if is_element_node(x) else x for x in pv]
            return res
        return None

    if k == "BinOp":
        op = node["op"]
        if op == "&&":
            left = evaluate(node["left"], context, library)
            return evaluate(node["right"], context, library) if js_truthy(left) else left
        if op == "||":
            left = evaluate(node["left"], context, library)
            return left if js_truthy(left) else evaluate(node["right"], context, library)
        left = evaluate(node["left"], context)
        right = evaluate(node["right"], context)
        if op == "+":
            if isinstance(left, str) or isinstance(right, str):
                return to_js_string(left) + to_js_string(right)
            return normalize_num(to_number(left) + to_number(right))
        if op == "-":
            return normalize_num(to_number(left) - to_number(right))
        if op == "*":
            return normalize_num(to_number(left) * to_number(right))
        if op == "/":
            r = to_number(right)
            return 0 if r == 0 else normalize_num(to_number(left) / r)
        if op == "%":
            r = to_number(right)
            return 0 if r == 0 else normalize_num(to_number(left) % r)
        if op == "==":
            return js_loose_eq(left, right)
        if op == "!=":
            return not js_loose_eq(left, right)
        if op == ">":
            return to_number(left) > to_number(right)
        if op == "<":
            return to_number(left) < to_number(right)
        if op == ">=":
            return to_number(left) >= to_number(right)
        if op == "<=":
            return to_number(left) <= to_number(right)
        return None

    if k == "UnaryOp":
        if node["op"] == "!":
            return not js_truthy(evaluate(node["operand"], context))
        if node["op"] == "-":
            return normalize_num(-to_number(evaluate(node["operand"], context)))
        return None

    if k == "Ternary":
        cond = evaluate(node["cond"], context, library)
        return evaluate(node["then"], context, library) if js_truthy(cond) else evaluate(node["else"], context, library)

    if k == "Member":
        obj = evaluate(node["obj"], context)
        if obj is None:
            return None
        field = node["field"]
        def _pluck_item(item: Any) -> Any:
            if isinstance(item, dict):
                return item.get(field)
            if isinstance(item, list):
                if field == "length":
                    return len(item)
                if field.isascii() and field.isdigit():
                    idx_i = int(field)
                    return item[idx_i] if 0 <= idx_i < len(item) else None
            return None
        if isinstance(obj, list):
            if field == "length":
                return len(obj)
            return [_pluck_item(item) for item in obj]
        if isinstance(obj, dict):
            return obj.get(field)
        return None

    if k == "Index":
        obj = evaluate(node["obj"], context)
        idx = evaluate(node["index"], context)
        if obj is None or idx is None:
            return None
        if isinstance(obj, list):
            num_idx = to_number(idx)
            if isinstance(num_idx, int) and 0 <= num_idx < len(obj):
                return obj[num_idx]
            if isinstance(num_idx, float) and num_idx.is_integer() and 0 <= int(num_idx) < len(obj):
                return obj[int(num_idx)]
            return None
        if isinstance(obj, dict):
            return obj.get(to_js_string(idx))
        return None

    if k == "Assign":
        return {"__reactive": "assign", "target": node["target"], "expr": node["value"]}

    return None


def _evaluate_prop_core(
    value: Any,
    context: Dict[str, Any],
    library: Any,
    is_reactive: bool,
    recurse_element: Callable[[Dict[str, Any]], Dict[str, Any]],
    recurse: Callable[[Any, bool], Any],
) -> Any:
    res = _evaluate_prop_inner(value, context, library, is_reactive, recurse_element, recurse)
    return own_steps(res) if is_action_plan(res) else res


def _evaluate_prop_inner(
    value: Any,
    context: Dict[str, Any],
    library: Any,
    is_reactive: bool,
    recurse_element: Callable[[Dict[str, Any]], Dict[str, Any]],
    recurse: Callable[[Any, bool], Any],
) -> Any:
    if value is None or not isinstance(value, (dict, list)):
        return value
    if is_reactive_assign(value):
        return value if is_reactive else context["getState"](value["target"])
    if is_ast_node(value):
        if value["k"] == "StateRef" and is_reactive:
            return {"__reactive": "assign", "target": value["n"], "expr": {"k": "StateRef", "n": "$value"}}
        res = evaluate(value, context, library)
        if is_element_node(res):
            return recurse_element(res)
        if isinstance(res, list):
            return [recurse_element(x) if is_element_node(x) else x for x in res]
        if is_reactive_assign(res) and not is_reactive:
            return context["getState"](res["target"])
        return res
    if isinstance(value, list):
        return [recurse(v, is_reactive) for v in value]
    if is_element_node(value):
        return recurse_element(value)
    if is_action_plan(value):
        return value
    if any(isinstance(v, (dict, list)) for v in value.values()):
        return {k: recurse(v, is_reactive) for k, v in value.items()}
    return value


def _evaluate_element_inline(el: Dict[str, Any], context: Dict[str, Any], library: Any) -> Dict[str, Any]:
    if el.get("hasDynamicProps") is False:
        return el

    def _recurse_inline(sub_v: Any, sub_r: bool) -> Any:
        return _evaluate_prop_core(
            sub_v,
            context,
            library,
            sub_r,
            lambda sub: _evaluate_element_inline(sub, context, library),
            _recurse_inline,
        )

    evaluated: Dict[str, Any] = {}
    for pk, pv in el["props"].items():
        reactive = _is_reactive_prop(library, el["typeName"], pk)
        evaluated[pk] = _recurse_inline(pv, reactive)
    return {**el, "props": evaluated}


def evaluate_element_props(el: Dict[str, Any], eval_ctx: Dict[str, Any]) -> Dict[str, Any]:
    if el.get("hasDynamicProps") is False:
        return el
    library = eval_ctx["library"]
    ctx = eval_ctx["ctx"]
    errors: Optional[List[Dict[str, Any]]] = eval_ctx.get("errors")
    evaluated: Dict[str, Any] = {}
    current_key = ""

    def report(msg: str) -> None:
        if errors is not None:
            errors.append(
                {
                    "source": "runtime",
                    "code": "runtime-error",
                    "component": el["typeName"],
                    "statementId": el.get("statementId"),
                    "message": f'Evaluating prop "{current_key}" on {el["typeName"]} failed: {msg}',
                    "hint": f'Check the expression used for prop "{current_key}"',
                }
            )

    prop_ctx = {**ctx, "reportError": report} if (ctx.get("functions") or ctx.get("actions")) else ctx
    prop_eval_ctx = {**eval_ctx, "ctx": prop_ctx}

    def recurse_val(v: Any, is_r: bool) -> Any:
        return _evaluate_prop_core(
            v,
            prop_ctx,
            library,
            is_r,
            lambda sub: evaluate_element_props(sub, prop_eval_ctx),
            recurse_val,
        )

    for pk, pv in el["props"].items():
        current_key = pk
        reactive = _is_reactive_prop(library, el["typeName"], pk)
        try:
            evaluated[pk] = recurse_val(pv, reactive)
        except Exception as exc:
            evaluated[pk] = pv
            report(str(exc))

    return {**el, "props": evaluated}


def evaluate_root(result: Dict[str, Any], eval_ctx: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if result.get("root") is not None:
        return evaluate_element_props(result["root"], eval_ctx)
    root_expr = result.get("rootExpression")
    if root_expr is None:
        return None
    val = evaluate(root_expr, eval_ctx["ctx"], eval_ctx["library"])
    if is_element_node(val):
        return evaluate_element_props(val, eval_ctx)
    errors = eval_ctx.get("errors")
    if errors is not None:
        errors.append(
            {
                "source": "runtime",
                "code": "no-root",
                "statementId": "root",
                "message": "root does not evaluate to a component",
            }
        )
    return None
