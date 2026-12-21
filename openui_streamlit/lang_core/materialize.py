"""Schema-aware single-pass AST materialization for OpenUI Lang 1.0."""

from contextlib import contextmanager
from typing import Any, Dict, Iterator, List, Optional, Set

from .ast_nodes import ASTNode, is_ast_node, is_element_node, is_runtime_expr, literal_value, to_literal_ast
from .builtins import CallDef, ParamDef, get_call_defs, is_reserved_call
from .validation import (
    INVALID,
    _UNDEFINED,
    build_params_signature,
    push_validation_issue,
    resolve_invalid_value,
    validate_schema_value,
)


def contains_dynamic_value(v: Any) -> bool:
    if v is None or not isinstance(v, (dict, list)):
        return False
    if is_ast_node(v):
        return True
    if isinstance(v, list):
        return any(contains_dynamic_value(x) for x in v)
    if is_element_node(v):
        hd = v.get("hasDynamicProps")
        if hd is not None:
            return hd
        return any(contains_dynamic_value(x) for x in v["props"].values())
    if isinstance(v.get("steps"), list):
        return True
    return any(contains_dynamic_value(x) for x in v.values())


def with_statement_id(el: Dict[str, Any], stmt_id: str) -> Dict[str, Any]:
    if el.get("statementId") is None or el.get("statementId") == stmt_id:
        el["statementId"] = stmt_id
        return el
    return {**el, "statementId": stmt_id}


@contextmanager
def with_statement(ctx: Dict[str, Any], stmt_id: Optional[str]) -> Iterator[None]:
    prev = ctx.get("currentStatementId")
    ctx["currentStatementId"] = stmt_id
    try:
        yield
    finally:
        ctx["currentStatementId"] = prev


def name_args(args: List[ASTNode], params: List[ParamDef]) -> Dict[str, ASTNode]:
    named: Dict[str, ASTNode] = {}
    for i in range(min(len(params), len(args))):
        named[params[i].name] = args[i]
    return named


def _is_runtime_call(name: str, ctx: Dict[str, Any]) -> bool:
    return name in get_call_defs(ctx.get("cat")) or is_reserved_call(name)


def _resolve_ref(name: str, ctx: Dict[str, Any], mode: str) -> Any:
    visited: Set[str] = ctx["visited"]
    syms: Dict[str, ASTNode] = ctx["syms"]
    if name in visited or name not in syms:
        ctx["unres"].append(name)
        return {"k": "Ph", "n": name} if mode == "expr" else None

    target = syms[name]
    unreached: Optional[Set[str]] = ctx.get("unreached")
    if unreached is not None:
        unreached.discard(name)

    if target.get("k") == "Comp" and is_reserved_call(target["name"]):
        ref_type = "mutation" if target["name"] == "Mutation" else "query"
        return {"k": "RuntimeRef", "n": name, "refType": ref_type}

    key = f"{mode}:{name}"
    memo: Dict[str, Any] = ctx.setdefault("memo", {})
    if key in memo:
        return memo[key]

    visited.add(name)
    try:
        with with_statement(ctx, name):
            unres_before = len(ctx["unres"])
            val = materialize_value(target, ctx) if mode == "value" else materialize_expr(target, ctx)
            if mode == "value" and is_element_node(val):
                val = with_statement_id(val, name)
            if len(ctx["unres"]) == unres_before:
                memo[key] = val
            return val
    finally:
        visited.discard(name)


def map_call_args(name: str, args: List[ASTNode], call_def: CallDef, ctx: Dict[str, Any]) -> Optional[Dict[str, ASTNode]]:
    params = call_def.params
    if len(args) > len(params):
        push_validation_issue(ctx, name, "", {"code": "excess-args", "declared": len(params), "got": len(args)})
    mapped = name_args(args, params)
    invalid = False
    errors_before = len(ctx["errors"])
    for p in params:
        arg = mapped.get(p.name)
        lit = literal_value(arg) if arg is not None else {"v": _UNDEFINED}
        if lit is None:
            continue
        val = lit["v"]
        if val is _UNDEFINED or val is None:
            if not p.required or p.has_default:
                continue
            push_validation_issue(
                ctx,
                name,
                f"/{p.name}",
                {
                    "code": "null-required" if arg is not None else "missing-required",
                    "signature": build_params_signature(name, params),
                },
            )
            invalid = True
            continue
        next_val = validate_schema_value(val, p.schema, name, f"/{p.name}", ctx)
        if next_val is INVALID:
            next_val = resolve_invalid_value(p.required, p.has_default, p.default_value)
        if next_val is INVALID:
            invalid = True
        elif next_val is _UNDEFINED:
            mapped.pop(p.name, None)
        elif next_val is not val:
            mapped[p.name] = to_literal_ast(next_val)

    if call_def.kind == "action" and len(ctx["errors"]) > errors_before:
        invalid = True
    return None if invalid else mapped


def _materialize_call(node: ASTNode, ctx: Dict[str, Any], mat_arg: Any) -> ASTNode:
    args = [mat_arg(a) for a in node["args"]]
    call_def = get_call_defs(ctx.get("cat")).get(node["name"])
    if not call_def or call_def.lazy:
        return {**node, "args": args}
    mapped_props = (
        name_args(args, call_def.params)
        if call_def.builtin
        else map_call_args(node["name"], args, call_def, ctx)
    )
    if mapped_props is not None:
        return {**node, "args": args, "mappedProps": mapped_props}
    if call_def.kind == "action":
        return {"k": "Comp", "name": "Action", "args": [{"k": "Arr", "els": []}]}
    return {"k": "Null"}


def _materialize_lazy_builtin(node: ASTNode, ctx: Dict[str, Any], scoped_refs: Set[str]) -> Optional[ASTNode]:
    call_def = get_call_defs(ctx.get("cat")).get(node["name"])
    args = node.get("args", [])
    if not call_def or call_def.kind != "function" or not call_def.lazy or len(args) < 3:
        return None
    var_arg = args[1]
    var_name = var_arg.get("n") if var_arg.get("k") == "Ref" else (var_arg.get("v") if var_arg.get("k") == "Str" else None)
    if not var_name:
        return None
    next_scoped = set(scoped_refs)
    next_scoped.add(var_name)
    recursed = [a if i == 1 else _materialize_expr_internal(a, ctx, next_scoped) for i, a in enumerate(args)]
    return {**node, "args": recursed}


def _materialize_expr_internal(node: ASTNode, ctx: Dict[str, Any], scoped_refs: Set[str]) -> ASTNode:
    k = node["k"]
    if k == "Ref":
        return node if node["n"] in scoped_refs else _resolve_ref(node["n"], ctx, "expr")
    if k == "Ph":
        return node
    if k == "Comp":
        name = node["name"]
        if node.get("fn") and not _is_runtime_call(name, ctx):
            push_validation_issue(ctx, name, "", {"code": "unknown-function"})
            return {"k": "Null"}
        lazy = _materialize_lazy_builtin(node, ctx, scoped_refs)
        if lazy is not None:
            return lazy
        if _is_runtime_call(name, ctx):
            return _materialize_call(node, ctx, lambda a: _materialize_expr_internal(a, ctx, scoped_refs))
        recursed_args = [_materialize_expr_internal(a, ctx, scoped_refs) for a in node.get("args", [])]
        cat = ctx.get("cat")
        comp_def = cat["components"].get(name) if cat else None
        if comp_def is not None:
            params: List[ParamDef] = comp_def["params"]
            mapped = {params[i].name: recursed_args[i] for i in range(min(len(params), len(recursed_args)))}
            return {**node, "args": recursed_args, "mappedProps": mapped}
        avail = list(cat["components"].keys()) if cat else None
        push_validation_issue(ctx, name, "", {"code": "unknown-component", "available": avail})
        return {**node, "args": recursed_args}
    if k == "Arr":
        return {**node, "els": [_materialize_expr_internal(e, ctx, scoped_refs) for e in node["els"]]}
    if k == "Obj":
        return {**node, "entries": [(ek, _materialize_expr_internal(ev, ctx, scoped_refs)) for ek, ev in node["entries"]]}
    if k == "BinOp":
        return {
            **node,
            "left": _materialize_expr_internal(node["left"], ctx, scoped_refs),
            "right": _materialize_expr_internal(node["right"], ctx, scoped_refs),
        }
    if k == "UnaryOp":
        return {**node, "operand": _materialize_expr_internal(node["operand"], ctx, scoped_refs)}
    if k == "Ternary":
        return {
            **node,
            "cond": _materialize_expr_internal(node["cond"], ctx, scoped_refs),
            "then": _materialize_expr_internal(node["then"], ctx, scoped_refs),
            "else": _materialize_expr_internal(node["else"], ctx, scoped_refs),
        }
    if k == "Member":
        return {**node, "obj": _materialize_expr_internal(node["obj"], ctx, scoped_refs)}
    if k == "Index":
        return {
            **node,
            "obj": _materialize_expr_internal(node["obj"], ctx, scoped_refs),
            "index": _materialize_expr_internal(node["index"], ctx, scoped_refs),
        }
    if k == "Assign":
        return {**node, "value": _materialize_expr_internal(node["value"], ctx, scoped_refs)}
    return node


def materialize_expr(node: ASTNode, ctx: Dict[str, Any]) -> ASTNode:
    return _materialize_expr_internal(node, ctx, set())


def materialize_value(node: ASTNode, ctx: Dict[str, Any]) -> Any:
    k = node["k"]
    if k == "Ref":
        return _resolve_ref(node["n"], ctx, "value")
    if k in ("Str", "Num", "Bool"):
        return node["v"]
    if k in ("Null", "Ph"):
        return None
    if k == "Arr":
        items: List[Any] = []
        for e in node["els"]:
            if e.get("k") == "Ph":
                continue
            val = materialize_value(e, ctx)
            if val is None and e.get("k") in ("Comp", "Ref"):
                continue
            items.append(val)
        return items
    if k == "Obj":
        return {ek: materialize_value(ev, ctx) for ek, ev in node["entries"]}
    if k == "Comp":
        name = node["name"]
        args = node.get("args", [])
        if node.get("fn") and not _is_runtime_call(name, ctx):
            push_validation_issue(ctx, name, "", {"code": "unknown-function"})
            return None
        if is_reserved_call(name):
            push_validation_issue(ctx, name, "", {"code": "inline-reserved"})
            return None
        if _is_runtime_call(name, ctx):
            lazy = _materialize_lazy_builtin(node, ctx, set())
            if lazy is not None:
                return lazy
            return _materialize_call(node, ctx, lambda a: materialize_expr(a, ctx))

        cat = ctx.get("cat")
        comp_def = cat["components"].get(name) if cat else None
        if comp_def is None:
            avail = list(cat["components"].keys()) if cat else None
            push_validation_issue(ctx, name, "", {"code": "unknown-component", "available": avail})
            return None

        params: List[ParamDef] = comp_def["params"]
        props: Dict[str, Any] = {}
        drop_component = False

        for i in range(min(len(params), len(args))):
            param = params[i]
            val = materialize_value(args[i], ctx)
            props[param.name] = val
            if param.schema is None:
                continue
            next_val = validate_schema_value(val, param.schema, name, f"/{param.name}", ctx)
            if next_val is INVALID:
                next_val = resolve_invalid_value(param.required, param.has_default, param.default_value)
                if next_val is INVALID:
                    drop_component = True
                elif next_val is _UNDEFINED:
                    props.pop(param.name, None)
            if next_val is not INVALID and next_val is not _UNDEFINED:
                props[param.name] = next_val

        if len(args) > len(params):
            push_validation_issue(ctx, name, "", {"code": "excess-args", "declared": len(params), "got": len(args)})

        missing_req = [p for p in params if p.required and (p.name not in props or props[p.name] is None)]
        if missing_req:
            still_invalid: List[ParamDef] = []
            for p in missing_req:
                if p.has_default:
                    props[p.name] = p.default_value
                else:
                    still_invalid.append(p)
            if still_invalid:
                sig = build_params_signature(name, params)
                for p in still_invalid:
                    push_validation_issue(
                        ctx,
                        name,
                        f"/{p.name}",
                        {"code": "null-required" if p.name in props else "missing-required", "signature": sig},
                    )
                return None

        if drop_component:
            return None

        el: Dict[str, Any] = {
            "type": "element",
            "typeName": name,
            "props": props,
            "partial": bool(ctx.get("partial", False)),
            "hasDynamicProps": any(contains_dynamic_value(v) for v in props.values()),
        }
        if "componentId" in node:
            el["componentId"] = node["componentId"]
        return el

    if is_runtime_expr(node):
        return materialize_expr(node, ctx)
    return None
