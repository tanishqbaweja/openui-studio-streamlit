"""Core OpenUI Lang 1.0 parser, streaming parser, and JSON Schema compiler."""

import copy
import re
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from .ast_nodes import ASTNode, is_ast_node, is_element_node, walk_ast
from .builtins import BUILTIN_CALLS, CallDef, ParamDef, is_builtin, is_reserved_call
from .evaluator import evaluate
from .expressions import parse_expression
from .lexer import tokenize
from .materialize import (
    materialize_expr,
    materialize_value,
    with_statement,
    with_statement_id,
)
from .statements import RawStmt, auto_close, split_statements
from .tokens import T
from .validation import get_schema_default_value, push_validation_issue

DEFAULT_ROOT_STATEMENT_ID = "root"
_BUILTIN_ACTION_DEF_NAMES = frozenset({"ActionExpression", "OpenUrl", "ToAssistant"})
_STATEMENT_START_RE = re.compile(r"^\s*\$?[A-Za-z_]\w*\s*=(?!=)")
_FENCE_LINE_RE = re.compile(r"^[ \t]*```[ \t]*([\w.+-]*)[ \t]*(.*?)[ \t]*\r?$")
_LEADING_COMMENTS_RE = re.compile(r"^(?:\s*(?://|#)[^\n]*\n)+")
_ZOD_ANON_SCHEMA_RE = re.compile(r"^__schema\d+$")


def _empty_result(incomplete: bool = True) -> Dict[str, Any]:
    return {
        "root": None,
        "meta": {
            "incomplete": incomplete,
            "unresolved": [],
            "orphaned": [],
            "statementCount": 0,
            "errors": [],
        },
        "stateDeclarations": {},
        "queryStatements": [],
        "mutationStatements": [],
    }


def collect_query_deps(node: Any) -> List[str]:
    if not is_ast_node(node):
        return []
    refs: List[str] = []
    seen: Set[str] = set()

    def visit(cur: ASTNode) -> None:
        if cur["k"] == "StateRef" and cur["n"] not in seen:
            seen.add(cur["n"])
            refs.append(cur["n"])

    walk_ast(node, visit)
    return refs


def _collect_query_reads(nodes: List[Optional[ASTNode]]) -> List[str]:
    reads: List[str] = []
    seen: Set[str] = set()
    for node in nodes:
        if not node:
            continue

        def visit(cur: ASTNode) -> None:
            if cur["k"] == "RuntimeRef" and cur.get("refType") == "query" and cur["n"] not in seen:
                seen.add(cur["n"])
                reads.append(cur["n"])

        walk_ast(node, visit)
    return reads


def _find_query_cycles(queries: List[Dict[str, Any]]) -> List[List[str]]:
    order = {q["statementId"]: i for i, q in enumerate(queries)}
    reads = {q["statementId"]: q.get("waitFor") or [] for q in queries}
    done: Set[str] = set()
    path: List[str] = []
    cycles: List[List[str]] = []

    def visit(qid: str) -> None:
        path.append(qid)
        for dep in reads.get(qid, []):
            if dep in path:
                at = path.index(dep)
                cyc = sorted(path[at:], key=lambda x: order[x])
                cycles.append(cyc)
            elif dep in reads and dep not in done:
                visit(dep)
        path.pop()
        done.add(qid)

    for q in queries:
        if q["statementId"] not in done:
            visit(q["statementId"])
    return cycles


def _only_builtin_functions(node: ASTNode) -> bool:
    ok = True

    def visit(cur: ASTNode) -> None:
        nonlocal ok
        if cur["k"] == "Comp":
            cd = BUILTIN_CALLS.get(cur["name"])
            if not cd or cd.kind != "function":
                ok = False

    walk_ast(node, visit)
    return ok


def _state_default(value: Any, declared: Dict[str, Any]) -> Any:
    if is_ast_node(value):
        if _only_builtin_functions(value):
            return evaluate(
                value,
                {
                    "getState": lambda name: declared.get(name, None),
                    "resolveRef": lambda _name: None,
                },
            )
        return None
    if isinstance(value, list):
        return [_state_default(item, declared) for item in value]
    if isinstance(value, dict) and not is_element_node(value):
        return {k: _state_default(v, declared) for k, v in value.items()}
    return value


def _classify_statement(raw: RawStmt, expr: ASTNode) -> Dict[str, Any]:
    if expr.get("k") == "Comp" and expr.get("name") == "Query":
        return {"kind": "query", "id": raw.id, "call": {"callee": "Query", "args": expr["args"]}, "expr": expr}
    if expr.get("k") == "Comp" and expr.get("name") == "Mutation":
        return {"kind": "mutation", "id": raw.id, "call": {"callee": "Mutation", "args": expr["args"]}, "expr": expr}
    if raw.id_token_type == T.StateVar:
        return {"kind": "state", "id": raw.id, "init": expr}
    return {"kind": "value", "id": raw.id, "expr": expr}


def _extract_statements(
    stmts: List[Dict[str, Any]],
    ctx: Dict[str, Any],
    partial_ref: Optional[Tuple[str, Set[int]]] = None,
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    state_declarations: Dict[str, Any] = {}
    query_statements: List[Dict[str, Any]] = []
    mutation_statements: List[Dict[str, Any]] = []

    for stmt in stmts:
        kind = stmt["kind"]
        if kind == "state":
            state_declarations[stmt["id"]] = _state_default(
                materialize_value(stmt["init"], ctx), state_declarations
            )
        elif kind == "query":
            with with_statement(ctx, stmt["id"]):
                args = [materialize_expr(a, ctx) for a in stmt["call"]["args"]]
            deps = collect_query_deps(args[1]) if len(args) > 1 else []
            wait_for = _collect_query_reads([args[0] if len(args) > 0 else None, args[1] if len(args) > 1 else None])
            q: Dict[str, Any] = {
                "statementId": stmt["id"],
                "toolAST": args[0] if len(args) > 0 else None,
                "argsAST": args[1] if len(args) > 1 else None,
                "defaultsAST": args[2] if len(args) > 2 else None,
                "refreshAST": args[3] if len(args) > 3 else None,
                "complete": True,
            }
            if deps:
                q["deps"] = deps
            if wait_for:
                q["waitFor"] = wait_for
            query_statements.append(q)
        elif kind == "mutation":
            with with_statement(ctx, stmt["id"]):
                args = [materialize_expr(a, ctx) for a in stmt["call"]["args"]]
            mutation_statements.append(
                {
                    "statementId": stmt["id"],
                    "toolAST": args[0] if len(args) > 0 else None,
                    "argsAST": args[1] if len(args) > 1 else None,
                }
            )

    for cycle in _find_query_cycles(query_statements):
        with with_statement(ctx, cycle[0]):
            push_validation_issue(ctx, "Query", "", {"code": "query-cycle", "cycle": cycle})

    for stmt in stmts:
        kind = stmt["kind"]
        if kind == "state":
            nodes = [stmt["init"]]
        elif kind == "value":
            nodes = [stmt["expr"]]
        elif kind in ("query", "mutation"):
            nodes = stmt["call"]["args"]
        else:
            nodes = []
        for node in nodes:
            for dep in collect_query_deps(node):
                if partial_ref and dep == partial_ref[0] and id(stmt) in partial_ref[1]:
                    continue
                if dep not in state_declarations:
                    state_declarations[dep] = None

    return state_declarations, query_statements, mutation_statements


def _is_component_call(node: Optional[ASTNode]) -> bool:
    return (
        isinstance(node, dict)
        and node.get("k") == "Comp"
        and not node.get("fn")
        and not is_builtin(node["name"])
        and not is_reserved_call(node["name"])
    )


def _pick_entry(stmt_map: Dict[str, Dict[str, Any]], root_name: Optional[str]) -> Optional[Tuple[str, bool]]:
    if DEFAULT_ROOT_STATEMENT_ID in stmt_map:
        return (DEFAULT_ROOT_STATEMENT_ID, False)
    for stmt in stmt_map.values():
        if stmt["kind"] == "value" and _is_component_call(stmt["expr"]) and stmt["expr"]["name"] == root_name:
            return (stmt["id"], True)
    return None


def _resolves_to_component_call(node: Optional[ASTNode], syms: Dict[str, ASTNode]) -> bool:
    seen: Set[str] = set()
    while isinstance(node, dict) and node.get("k") == "Ref" and node["n"] not in seen:
        seen.add(node["n"])
        node = syms.get(node["n"])
    return _is_component_call(node)


def _contains_component(node: ASTNode) -> bool:
    found = False

    def visit(cur: ASTNode) -> None:
        nonlocal found
        if _is_component_call(cur):
            found = True

    walk_ast(node, visit)
    return found


def _build_result(
    stmt_map: Dict[str, Dict[str, Any]],
    typed_stmts: List[Dict[str, Any]],
    was_incomplete: bool,
    stmt_count: int,
    cat: Optional[Dict[str, Any]],
    root_name: Optional[str] = None,
    partial_ref: Optional[Tuple[str, Set[int]]] = None,
) -> Dict[str, Any]:
    entry = _pick_entry(stmt_map, root_name)
    syms: Dict[str, ASTNode] = {}
    for sid, stmt in stmt_map.items():
        expr = stmt["init"] if stmt["kind"] == "state" else stmt["expr"]
        syms[sid] = expr
        if not expr.get("_stamped"):
            expr["_stamped"] = True
            n = 0

            def stamp(cur: ASTNode) -> None:
                nonlocal n
                if _is_component_call(cur):
                    if cur is expr:
                        cur["componentId"] = sid
                    else:
                        cur["componentId"] = f"{sid}.{n}"
                        n += 1

            walk_ast(expr, stamp)

    unres: List[str] = []
    errors: List[Dict[str, Any]] = []
    unreached: Set[str] = set()
    entry_id = entry[0] if entry else None
    for sid, stmt in stmt_map.items():
        if sid == entry_id:
            continue
        if stmt["kind"] in ("state", "query", "mutation"):
            continue
        unreached.add(sid)

    ctx: Dict[str, Any] = {
        "syms": syms,
        "cat": cat,
        "errors": errors,
        "unres": unres,
        "visited": set(),
        "partial": was_incomplete,
        "currentStatementId": entry_id,
        "unreached": unreached,
    }

    root: Optional[Dict[str, Any]] = None
    root_expression: Optional[ASTNode] = None
    if entry_id is not None:
        materialized = materialize_value(syms[entry_id], ctx)
        if is_element_node(materialized):
            root = with_statement_id(materialized, entry_id)
        elif is_ast_node(materialized) and _contains_component(materialized):
            root_expression = materialized

    state_decls, query_stmts, mutation_stmts = _extract_statements(typed_stmts, ctx, partial_ref)

    ctx["currentStatementId"] = entry_id
    comp_name = root_name or ""
    if entry is None:
        push_validation_issue(ctx, comp_name, "", {"code": "no-root", "reason": "missing"})
    elif root is None and root_expression is None and not _resolves_to_component_call(syms.get(entry_id), syms):
        push_validation_issue(ctx, comp_name, "", {"code": "no-root", "reason": "not-component"})
    elif entry[1]:
        push_validation_issue(
            ctx,
            comp_name,
            "",
            {"code": "no-root", "reason": "fallback" if root is not None else "missing"},
        )

    orphaned = [sid for sid in stmt_map if sid in unreached] if entry is not None else []

    out: Dict[str, Any] = {
        "root": root,
        "meta": {
            "incomplete": was_incomplete,
            "unresolved": unres,
            "orphaned": orphaned,
            "statementCount": stmt_count,
            "errors": errors,
        },
        "stateDeclarations": state_decls,
        "queryStatements": query_stmts,
        "mutationStatements": mutation_stmts,
    }
    if root_expression is not None:
        out["rootExpression"] = root_expression
    return out


# ─── Fence & Comment Stripping ───────────────────────────────────────────────


def _opener_code(tag: str, rest: str) -> Optional[str]:
    if _STATEMENT_START_RE.match(rest):
        return rest
    if tag and re.match(r"^=(?!=)", rest):
        return f"{tag} {rest}"
    return None


def _scan_code(line: str, state: Dict[str, Any]) -> None:
    i = 0
    n = len(line)
    while i < n:
        c = line[i]
        if state["open"]:
            if c == "\\":
                i += 2
                continue
            if c == '"':
                state["open"] = False
        elif c == '"':
            state["open"] = True
        elif c in ("(", "[", "{"):
            state["depth"] += 1
        elif c in (")", "]", "}") and state["depth"] > 0:
            state["depth"] -= 1
        i += 1


def _starts_program(block: str) -> bool:
    stripped = _LEADING_COMMENTS_RE.sub("", block)
    return bool(_STATEMENT_START_RE.match(stripped))


def strip_fences(src: str) -> str:
    if "```" not in src:
        return src
    blocks: List[str] = []
    outside: List[str] = []
    body: Optional[List[str]] = None
    script = False
    scan = {"open": False, "depth": 0}

    for line in src.split("\n"):
        fence = None if scan["open"] else _FENCE_LINE_RE.match(line)
        if not fence:
            if script:
                continue
            (body if body is not None else outside).append(line)
            if scan["open"] or scan["depth"] > 0 or body is not None or _STATEMENT_START_RE.match(line):
                _scan_code(line, scan)
            continue
        scan["depth"] = 0
        tag = fence.group(1) or ""
        rest = fence.group(2) or ""
        if body is not None:
            if not script:
                blocks.append("\n".join(body))
            body = None
            script = False
            continue
        if "```" in rest:
            continue
        code = _opener_code(tag, rest)
        script = tag.lower() == "openui-js"
        body = [] if code is None else [code]

    if body is not None and not script:
        blocks.append("\n".join(body))
    if any(_starts_program(b) for b in blocks):
        return "\n".join(blocks)
    unfenced = any(_STATEMENT_START_RE.match(l) for l in outside)
    if unfenced or all(b.strip() == "" for b in blocks):
        return "\n".join(outside)
    return "\n".join(blocks)


def strip_comments(src: str) -> str:
    in_str: Optional[str] = None
    out_lines: List[str] = []
    for line in src.split("\n"):
        i = 0
        n = len(line)
        cut: Optional[int] = None
        while i < n:
            c = line[i]
            if in_str:
                if c == "\\" and i + 1 < n:
                    i += 2
                    continue
                if c == in_str:
                    in_str = None
                i += 1
                continue
            if c in ('"', "'"):
                in_str = c
                i += 1
                continue
            if (c == "/" and i + 1 < n and line[i + 1] == "/") or c == "#":
                cut = i
                break
            i += 1
        out_lines.append(line[:cut].rstrip() if cut is not None else line)
    return "\n".join(out_lines)


def preprocess(src: str) -> str:
    return strip_comments(strip_fences(src.strip())).strip()


# ─── Batch & Streaming Parsers ───────────────────────────────────────────────


def parse(src: str, cat: Optional[Dict[str, Any]], root_name: Optional[str] = None) -> Dict[str, Any]:
    trimmed = preprocess(src)
    if not trimmed:
        return _empty_result()

    text, was_incomplete = auto_close(trimmed)
    stmts = split_statements(tokenize(text))
    if not stmts:
        return _empty_result(was_incomplete)

    stmt_map: Dict[str, Dict[str, Any]] = {}
    for s in stmts:
        expr = parse_expression(s.tokens)
        stmt_map[s.id] = _classify_statement(s, expr)
    typed_stmts = list(stmt_map.values())
    return _build_result(stmt_map, typed_stmts, was_incomplete, len(stmt_map), cat, root_name)


class StreamParser:
    def __init__(self, cat: Optional[Dict[str, Any]], root_name: Optional[str] = None) -> None:
        self._cat = cat
        self._root_name = root_name
        self._buf = ""
        self._cleaned = ""
        self._completed_end = 0
        self._completed_map: Dict[str, Dict[str, Any]] = {}
        self._completed_count = 0

    def _reset(self) -> None:
        self._buf = ""
        self._cleaned = ""
        self._completed_end = 0
        self._completed_map.clear()
        self._completed_count = 0

    def _add_stmt(self, text: str) -> None:
        t = text.strip()
        if not t:
            return
        for s in split_statements(tokenize(t)):
            expr = parse_expression(s.tokens)
            self._completed_map[s.id] = _classify_statement(s, expr)
            self._completed_count += 1

    def _refresh_cleaned(self) -> None:
        nxt = preprocess(self._buf)
        if not nxt.startswith(self._cleaned[: self._completed_end]):
            self._completed_end = 0
            self._completed_map.clear()
            self._completed_count = 0
        self._cleaned = nxt

    def _scan_new_completed(self) -> int:
        depth = 0
        ternary_depth = 0
        in_str: Optional[str] = None
        esc = False
        stmt_start = self._completed_end
        cleaned = self._cleaned
        n = len(cleaned)

        for i in range(self._completed_end, n):
            c = cleaned[i]
            if esc:
                esc = False
                continue
            if c == "\\" and in_str:
                esc = True
                continue
            if in_str:
                if c == in_str:
                    in_str = None
                continue
            if c in ('"', "'"):
                in_str = c
                continue
            if c in ("(", "[", "{"):
                depth += 1
            elif c in (")", "]", "}"):
                depth = max(0, depth - 1)
            elif c == "?" and depth == 0:
                ternary_depth += 1
            elif c == ":" and depth == 0 and ternary_depth > 0:
                ternary_depth -= 1
            elif c == "\n" and depth <= 0 and ternary_depth <= 0:
                peek = i + 1
                while peek < n and cleaned[peek] in (" ", "\t", "\r", "\n"):
                    peek += 1
                if peek < n and (cleaned[peek] == "?" or (cleaned[peek] == ":" and ternary_depth > 0)):
                    continue
                chunk = cleaned[stmt_start:i].strip()
                if chunk:
                    self._add_stmt(chunk)
                stmt_start = i + 1
                self._completed_end = i + 1

        return stmt_start

    def get_result(self, complete: bool = False) -> Dict[str, Any]:
        self._refresh_cleaned()
        pending_start = self._scan_new_completed()
        pending_text = self._cleaned[pending_start:].strip()

        if not pending_text:
            if self._completed_count == 0:
                return _empty_result()
            return _build_result(
                self._completed_map,
                list(self._completed_map.values()),
                False,
                self._completed_count,
                self._cat,
                self._root_name,
            )

        closed, was_incomplete = auto_close(pending_text)
        stmts = split_statements(tokenize(closed))
        if not stmts:
            if self._completed_count == 0:
                return _empty_result(was_incomplete)
            return _build_result(
                self._completed_map,
                list(self._completed_map.values()),
                was_incomplete,
                self._completed_count,
                self._cat,
                self._root_name,
            )

        all_map = dict(self._completed_map)
        pending_stmt_ids: Set[int] = set()
        for s in stmts:
            if s.id in self._completed_map and was_incomplete:
                continue
            expr = parse_expression(s.tokens)
            stmt = _classify_statement(s, expr)
            all_map[s.id] = stmt
            pending_stmt_ids.add(id(stmt))

        partial_ref: Optional[Tuple[str, Set[int]]] = None
        if not complete:
            m = re.search(r"\$\w+$", self._buf)
            if m:
                tail = m.group(0)
                prefix = pending_text[: -len(tail)] if len(pending_text) >= len(tail) else ""
                if pending_text.endswith(tail) and not re.search(rf"{re.escape(tail)}(?!\w)", prefix):
                    partial_ref = (tail, pending_stmt_ids)

        return _build_result(
            all_map,
            list(all_map.values()),
            was_incomplete,
            self._completed_count + len(stmts),
            self._cat,
            self._root_name,
            partial_ref,
        )

    def push(self, chunk: str, complete: bool = False) -> Dict[str, Any]:
        self._buf += chunk
        return self.get_result(complete)

    def set(self, full_text: str, complete: bool = False) -> Dict[str, Any]:
        if len(full_text) < len(self._buf) or not full_text.startswith(self._buf):
            self._reset()
        delta = full_text[len(self._buf) :]
        if delta:
            self._buf += delta
        return self.get_result(complete)


# ─── Schema Compilation ──────────────────────────────────────────────────────


def _inline_data_refs(node: Any, defs: Dict[str, Any], inlining: Optional[Set[str]] = None) -> Any:
    if not isinstance(node, (dict, list)):
        return node
    if isinstance(node, list):
        return [_inline_data_refs(v, defs, inlining) for v in node]
    ref = node.get("$ref")
    if isinstance(ref, str):
        if ref not in defs or (inlining and ref in inlining):
            return node
        next_inlining = set(inlining) if inlining else set()
        next_inlining.add(ref)
        body = _inline_data_refs(defs[ref], defs, next_inlining)
        beside = {k: v for k, v in node.items() if k != "$ref"}
        if isinstance(body, dict):
            return {**body, **beside}
        return node
    return {k: _inline_data_refs(v, defs, inlining) for k, v in node.items()}


def _compile_params(defn: Dict[str, Any], defs: Dict[str, Any]) -> List[ParamDef]:
    properties = defn.get("properties") or {}
    required = set(defn.get("required") or [])
    out: List[ParamDef] = []
    for key, prop_schema in properties.items():
        inlined = _inline_data_refs(prop_schema, defs) if defs else prop_schema
        has_def, def_val = get_schema_default_value(inlined)
        out.append(
            ParamDef(
                name=key,
                required=key in required,
                default_value=def_val,
                has_default=has_def,
                schema=inlined,
            )
        )
    return out


def compile_schema(schema: Dict[str, Any]) -> Dict[str, Any]:
    raw_defs = schema.get("$defs") or {}
    comp_props = schema.get("properties")
    components_set = set(comp_props.keys()) if isinstance(comp_props, dict) else None
    action_names = set(_BUILTIN_ACTION_DEF_NAMES) | set((schema.get("actions") or {}).keys())

    defs: Dict[str, Any] = {}
    for name, body in raw_defs.items():
        if _ZOD_ANON_SCHEMA_RE.match(name):
            continue
        is_data = (name not in components_set) if components_set is not None else (name in action_names)
        if is_data:
            defs[f"#/$defs/{name}"] = body

    comp_map: Dict[str, Dict[str, Any]] = {}
    for name, defn in raw_defs.items():
        skip = (name not in components_set) if components_set is not None else (f"#/$defs/{name}" in defs)
        if skip:
            continue
        comp_map[name] = {"params": _compile_params(defn, defs)}

    call_defs: Dict[str, CallDef] = dict(BUILTIN_CALLS)
    for name, fn_def in (schema.get("functions") or {}).items():
        call_defs[name] = CallDef("function", _compile_params(fn_def.get("params") or {}, defs))
    for name, act_def in (schema.get("actions") or {}).items():
        call_defs[name] = CallDef("action", _compile_params(act_def.get("params") or {}, defs))

    return {"components": comp_map, "callDefs": call_defs}


def create_parser(schema: Dict[str, Any], root_name: Optional[str] = None):
    param_map = compile_schema(schema)

    class _Parser:
        def parse(self, text: str) -> Dict[str, Any]:
            return parse(text, param_map, root_name)

    return _Parser()


def create_streaming_parser(schema: Dict[str, Any], root_name: Optional[str] = None) -> StreamParser:
    return StreamParser(compile_schema(schema), root_name)
