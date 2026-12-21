"""ElementNode tree -> OpenUI Lang source text serializer (roundtrip support)."""

import json
import math
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from .ast_nodes import ASTNode, is_ast_node, is_element_node
from .builtins import CallDef, ParamDef, get_call_defs
from .ecmascript import to_js_string
from .parser import compile_schema

_PRECEDENCE = {
    "||": 2,
    "&&": 3,
    "==": 4,
    "!=": 4,
    ">": 5,
    "<": 5,
    ">=": 5,
    "<=": 5,
    "+": 6,
    "-": 6,
    "*": 7,
    "/": 7,
    "%": 7,
}
_VALID_KEY_RE = re.compile(r"^[A-Za-z_$][\w$]*$")


class _StatementCollector:
    def __init__(self) -> None:
        self._statements: List[Tuple[str, str]] = []
        self._registered: Set[str] = set()

    def register(self, sid: str, text: str) -> None:
        if sid in self._registered:
            return
        self._registered.add(sid)
        self._statements.append((sid, text))

    def has(self, sid: str) -> bool:
        return sid in self._registered

    def statements(self) -> List[Tuple[str, str]]:
        return self._statements


def _operand(node: ASTNode, min_prec: int, calls: Dict[str, CallDef]) -> str:
    inner = serialize_ast_node(node, calls)
    k = node["k"]
    if k == "Ternary":
        prec = 1
    elif k == "BinOp":
        prec = _PRECEDENCE.get(node["op"], 0)
    elif k == "UnaryOp":
        prec = 8
    else:
        prec = 10
    return f"({inner})" if prec < min_prec else inner


def serialize_ast_node(node: ASTNode, calls: Dict[str, CallDef]) -> str:
    k = node["k"]
    if k == "Str":
        return json.dumps(node["v"])
    if k == "Num":
        v = node["v"]
        if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
            return "null"
        return to_js_string(v)
    if k == "Bool":
        return "true" if node["v"] else "false"
    if k == "Null":
        return "null"
    if k in ("Ph", "StateRef", "RuntimeRef", "Ref"):
        return node["n"]
    if k == "Arr":
        return "[" + ", ".join(serialize_ast_node(e, calls) for e in node["els"]) + "]"
    if k == "Obj":
        parts = []
        for ek, ev in node["entries"]:
            key_s = ek if _VALID_KEY_RE.match(ek) else json.dumps(ek)
            parts.append(f"{key_s}: {serialize_ast_node(ev, calls)}")
        return "{" + ", ".join(parts) + "}"
    if k == "BinOp":
        prec = _PRECEDENCE.get(node["op"], 0)
        return f"{_operand(node['left'], prec, calls)} {node['op']} {_operand(node['right'], prec + 1, calls)}"
    if k == "UnaryOp":
        return f"{node['op']}{_operand(node['operand'], 8, calls)}"
    if k == "Ternary":
        return f"{_operand(node['cond'], 2, calls)} ? {_operand(node['then'], 2, calls)} : {_operand(node['else'], 2, calls)}"
    if k == "Member":
        field = str(node["field"])
        if _VALID_KEY_RE.match(field):
            return f"{_operand(node['obj'], 9, calls)}.{field}"
        return f"{_operand(node['obj'], 9, calls)}[{json.dumps(field)}]"
    if k == "Index":
        return f"{_operand(node['obj'], 9, calls)}[{serialize_ast_node(node['index'], calls)}]"
    if k == "Assign":
        return f"{node['target']} = {serialize_ast_node(node['value'], calls)}"
    if k == "Comp":
        args = ", ".join(serialize_ast_node(a, calls) for a in node["args"])
        name = node["name"]
        if name in calls and name != "Action":
            return f"@{name}({args})"
        return f"{name}({args})"
    return "null"


def _serialize_value(value: Any, param_map: Dict[str, Any], collector: _StatementCollector) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, (int, float)):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return "null"
        return to_js_string(value)
    if is_element_node(value):
        return _serialize_element_value(value, param_map, collector)
    if is_ast_node(value):
        return serialize_ast_node(value, get_call_defs(param_map))
    if isinstance(value, list):
        return "[" + ", ".join(_serialize_value(el, param_map, collector) for el in value) + "]"
    if isinstance(value, dict):
        entries = []
        for ek, ev in value.items():
            key_s = ek if _VALID_KEY_RE.match(ek) else json.dumps(ek)
            entries.append(f"{key_s}: {_serialize_value(ev, param_map, collector)}")
        return "{" + ", ".join(entries) + "}"
    return "null"


def _serialize_element_expr(node: Dict[str, Any], param_map: Dict[str, Any], collector: _StatementCollector) -> str:
    type_name = node["typeName"]
    comp_def = param_map["components"].get(type_name)
    if comp_def is not None:
        params: List[ParamDef] = comp_def["params"]
        args = [_serialize_value(node["props"].get(p.name), param_map, collector) for p in params]
        while args:
            if args[-1] != "null":
                break
            p = params[len(args) - 1]
            if p.required:
                break
            args.pop()
        return f"{type_name}({', '.join(args)})"
    fallback_args = [_serialize_value(v, param_map, collector) for v in node["props"].values()]
    return f"{type_name}({', '.join(fallback_args)})"


def _serialize_element_value(node: Dict[str, Any], param_map: Dict[str, Any], collector: _StatementCollector) -> str:
    sid = node.get("statementId")
    if sid:
        if not collector.has(sid):
            expr = _serialize_element_expr(node, param_map, collector)
            collector.register(sid, f"{sid} = {expr}")
        return sid
    return _serialize_element_expr(node, param_map, collector)


def json_to_openui(
    root: Dict[str, Any],
    library: Any,
    state_declarations: Optional[Dict[str, Any]] = None,
) -> str:
    schema = library.to_json_schema() if hasattr(library, "to_json_schema") else library
    param_map = compile_schema(schema)
    collector = _StatementCollector()
    root_expr = _serialize_value(root, param_map, collector)

    stmts = collector.statements()
    root_id = root.get("statementId")
    if root_id:
        root_stmts = [t for sid, t in stmts if sid == root_id]
        other_stmts = [t for sid, t in stmts if sid != root_id]
        lines = root_stmts + other_stmts
    else:
        lines = [f"root = {root_expr}"] + [t for _, t in stmts]

    if state_declarations:
        for name, val in state_declarations.items():
            if val is None:
                continue
            lines.append(f"{name} = {_serialize_value(val, param_map, collector)}")

    return "\n".join(lines)
