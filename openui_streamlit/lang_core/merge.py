"""Incremental statement edit/merge with reachability GC for OpenUI Lang 1.0."""

from typing import Dict, List, Set

from .ast_nodes import ASTNode, walk_ast
from .expressions import parse_expression
from .lexer import tokenize
from .parser import strip_fences
from .statements import split_statements


def _parse_statements(src: str) -> List[Dict[str, object]]:
    out: List[Dict[str, object]] = []
    for stmt in split_statements(tokenize(src)):
        raw = src[stmt.start : stmt.end].rstrip() if stmt.start is not None else ""
        out.append({"id": stmt.id, "ast": parse_expression(stmt.tokens), "raw": raw})
    return out


def _collect_refs(node: ASTNode, out: Set[str]) -> None:
    def visit(cur: ASTNode) -> None:
        if cur["k"] in ("Ref", "RuntimeRef"):
            out.add(cur["n"])

    walk_ast(node, visit)


def _gc_unreachable(
    order: List[str],
    merged: Dict[str, str],
    asts: Dict[str, ASTNode],
    root_id: str = "root",
) -> None:
    if root_id not in asts:
        return
    reachable: Set[str] = {root_id}
    queue: List[str] = [root_id]
    while queue:
        sid = queue.pop()
        ast = asts.get(sid)
        if not ast:
            continue
        refs: Set[str] = set()
        _collect_refs(ast, refs)
        for ref in refs:
            if ref not in reachable and ref in asts:
                reachable.add(ref)
                queue.append(ref)

    for sid in order:
        if sid.startswith("$"):
            reachable.add(sid)

    for i in range(len(order) - 1, -1, -1):
        sid = order[i]
        if sid not in reachable:
            merged.pop(sid, None)
            order.pop(i)


def merge_statements(existing: str, patch: str, root_id: str = "root") -> str:
    existing_stmts = _parse_statements(strip_fences(existing))
    patch_stmts = _parse_statements(strip_fences(patch))

    if not existing_stmts:
        return "\n".join(
            str(s["raw"])
            for s in patch_stmts
            if not (isinstance(s["ast"], dict) and s["ast"].get("k") == "Null")
        )
    if not patch_stmts:
        return existing

    merged: Dict[str, str] = {}
    asts: Dict[str, ASTNode] = {}
    order: List[str] = []

    for s in existing_stmts:
        sid = str(s["id"])
        if sid not in merged:
            order.append(sid)
        merged[sid] = str(s["raw"])
        asts[sid] = s["ast"]  # type: ignore[assignment]

    for s in patch_stmts:
        sid = str(s["id"])
        ast: ASTNode = s["ast"]  # type: ignore[assignment]
        if ast.get("k") == "Null":
            merged.pop(sid, None)
            asts.pop(sid, None)
            if sid in order:
                order.remove(sid)
            continue
        if sid not in merged:
            order.append(sid)
        merged[sid] = str(s["raw"])
        asts[sid] = ast

    _gc_unreachable(order, merged, asts, root_id)
    return "\n".join(merged[sid] for sid in order if sid in merged)
