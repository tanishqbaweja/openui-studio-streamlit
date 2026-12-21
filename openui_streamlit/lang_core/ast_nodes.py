"""AST node representation and helpers for OpenUI Lang 1.0."""

from typing import Any, Callable, Dict, List, Optional, Tuple, TypedDict

ASTNode = Dict[str, Any]

AST_KINDS = frozenset(
    {
        "Comp",
        "Ref",
        "StateRef",
        "RuntimeRef",
        "BinOp",
        "UnaryOp",
        "Ternary",
        "Member",
        "Index",
        "Assign",
        "Str",
        "Num",
        "Bool",
        "Null",
        "Arr",
        "Obj",
        "Ph",
    }
)

RUNTIME_EXPR_KINDS = frozenset(
    {
        "StateRef",
        "RuntimeRef",
        "BinOp",
        "UnaryOp",
        "Ternary",
        "Member",
        "Index",
        "Assign",
    }
)


def is_ast_node(value: Any) -> bool:
    return isinstance(value, dict) and value.get("k") in AST_KINDS


def is_runtime_expr(node: Any) -> bool:
    return isinstance(node, dict) and node.get("k") in RUNTIME_EXPR_KINDS


def is_element_node(value: Any) -> bool:
    return (
        isinstance(value, dict)
        and value.get("type") == "element"
        and isinstance(value.get("typeName"), str)
        and isinstance(value.get("props"), dict)
        and isinstance(value.get("partial"), bool)
    )


def walk_ast(node: ASTNode, visit: Callable[[ASTNode], None]) -> None:
    def walk(current: ASTNode) -> None:
        if not is_ast_node(current):
            return
        visit(current)
        k = current["k"]
        if k == "Comp":
            for arg in current.get("args", []):
                walk(arg)
            mapped = current.get("mappedProps")
            if isinstance(mapped, dict):
                for val in mapped.values():
                    walk(val)
        elif k == "Arr":
            for el in current.get("els", []):
                walk(el)
        elif k == "Obj":
            for _, val in current.get("entries", []):
                walk(val)
        elif k == "BinOp":
            walk(current["left"])
            walk(current["right"])
        elif k == "UnaryOp":
            walk(current["operand"])
        elif k == "Ternary":
            walk(current["cond"])
            walk(current["then"])
            walk(current["else"])
        elif k == "Member":
            walk(current["obj"])
        elif k == "Index":
            walk(current["obj"])
            walk(current["index"])
        elif k == "Assign":
            walk(current["value"])

    walk(node)


def to_literal_ast(value: Any) -> ASTNode:
    if value is None:
        return {"k": "Null"}
    if isinstance(value, bool):
        return {"k": "Bool", "v": value}
    if isinstance(value, str):
        return {"k": "Str", "v": value}
    if isinstance(value, (int, float)):
        return {"k": "Num", "v": value}
    if isinstance(value, list):
        return {"k": "Arr", "els": [to_literal_ast(x) for x in value]}
    if isinstance(value, dict):
        return {
            "k": "Obj",
            "entries": [(str(k), to_literal_ast(v)) for k, v in value.items()],
        }
    return {"k": "Null"}


_SENTINEL = object()


def literal_value(node: ASTNode) -> Optional[Dict[str, Any]]:
    k = node.get("k")
    if k in ("Str", "Num", "Bool"):
        return {"v": node["v"]}
    if k == "Null":
        return {"v": None}
    if k == "Arr":
        items: List[Any] = []
        for e in node.get("els", []):
            lit = literal_value(e)
            if lit is None:
                return None
            items.append(lit["v"])
        return {"v": items}
    if k == "Obj":
        obj: Dict[str, Any] = {}
        for key, e in node.get("entries", []):
            lit = literal_value(e)
            if lit is None:
                return None
            obj[key] = lit["v"]
        return {"v": obj}
    return None
