"""Provenance / lineage tracer for OpenUI Lang 1.0 parse results (mirrors lang-core `dataSources()`)."""

from typing import Any, Dict, List, Optional, Set

from .ast_nodes import is_ast_node, is_element_node, walk_ast


def _collect_refs_in_value(value: Any, queries_out: Set[str], state_out: Set[str], known_queries: Set[str]) -> None:
    if is_ast_node(value):
        def _visit(cur: Dict[str, Any]) -> None:
            k = cur.get("k")
            if k == "StateRef" and isinstance(cur.get("n"), str):
                state_out.add(cur["n"])
            elif k == "RuntimeRef" and cur.get("refType") == "query" and isinstance(cur.get("n"), str):
                queries_out.add(cur["n"])
            elif k == "Ref" and isinstance(cur.get("n"), str) and cur["n"] in known_queries:
                queries_out.add(cur["n"])

        walk_ast(value, _visit)
        return
    if isinstance(value, dict):
        for v in value.values():
            _collect_refs_in_value(v, queries_out, state_out, known_queries)
    elif isinstance(value, list):
        for item in value:
            _collect_refs_in_value(item, queries_out, state_out, known_queries)


def data_sources(parse_result: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Trace which Query() calls and `$state` variables feed every rendered component & prop."""
    if not isinstance(parse_result, dict) or parse_result.get("root") is None:
        return None

    query_stmts = parse_result.get("queryStatements") or []
    known_queries: Set[str] = {
        str(q.get("statementId")) for q in query_stmts if isinstance(q, dict) and q.get("statementId")
    }
    query_meta = []
    for q in query_stmts:
        if not isinstance(q, dict):
            continue
        t_ast = q.get("toolAST")
        tool_name = (
            str(t_ast.get("v"))
            if isinstance(t_ast, dict) and t_ast.get("k") == "Str" and t_ast.get("v") is not None
            else str(q.get("tool") or "")
        )
        query_meta.append(
            {
                "id": str(q.get("statementId") or ""),
                "tool": tool_name,
                "dependsOnState": sorted(q.get("deps") or []),
                "waitFor": sorted(q.get("waitFor") or []),
            }
        )

    state_decls = sorted((parse_result.get("stateDeclarations") or {}).keys())
    components: Dict[str, Dict[str, Any]] = {}

    def _walk_el(el: Dict[str, Any], path_id: str) -> Dict[str, Set[str]]:
        local_q: Set[str] = set()
        local_s: Set[str] = set()
        prop_map: Dict[str, Dict[str, Any]] = {}
        raw_props = el.get("props")
        props = raw_props if isinstance(raw_props, dict) else {}

        for prop_name, prop_val in props.items():
            pq: Set[str] = set()
            ps: Set[str] = set()
            child_ids: List[str] = []

            if is_element_node(prop_val):
                cid = prop_val.get("statementId") or f"{path_id}.{prop_name}"
                child_ids.append(cid)
                sub = _walk_el(prop_val, cid)
                pq.update(sub["queries"])
                ps.update(sub["state"])
            elif isinstance(prop_val, list) and any(is_element_node(x) for x in prop_val):
                for idx, item in enumerate(prop_val):
                    if is_element_node(item):
                        cid = item.get("statementId") or f"{path_id}.{prop_name}.{idx}"
                        child_ids.append(cid)
                        sub = _walk_el(item, cid)
                        pq.update(sub["queries"])
                        ps.update(sub["state"])
                    else:
                        _collect_refs_in_value(item, pq, ps, known_queries)
            else:
                _collect_refs_in_value(prop_val, pq, ps, known_queries)

            if pq or ps or child_ids:
                prop_map[prop_name] = {
                    "queries": sorted(pq),
                    "state": sorted(ps),
                    "components": child_ids,
                }
            local_q.update(pq)
            local_s.update(ps)

        components[path_id] = {
            "typeName": str(el.get("typeName") or "Component"),
            "queries": sorted(local_q),
            "state": sorted(local_s),
            "props": prop_map,
        }
        return {"queries": local_q, "state": local_s}

    root_el = parse_result["root"]
    if is_element_node(root_el):
        _walk_el(root_el, root_el.get("statementId") or "root")

    return {
        "queries": query_meta,
        "stateVariables": state_decls,
        "components": components,
    }
