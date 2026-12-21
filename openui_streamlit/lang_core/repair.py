"""Closed-loop diagnostic self-healing helpers for OpenUI Lang 1.0."""

import difflib
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from .builtins import BUILTIN_CALLS
from .lexer import tokenize
from .merge import merge_statements
from .parser import strip_fences
from .runtime import RendererRuntime
from .statements import split_statements

_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _component_names(library: Any) -> List[str]:
    comps = getattr(library, "components", None)
    if isinstance(comps, dict):
        return sorted(str(k) for k in comps.keys())
    return []


def _callable_names(library: Any) -> List[str]:
    names: Set[str] = set(BUILTIN_CALLS.keys())
    if library is not None:
        fns = getattr(library, "functions", None)
        if isinstance(fns, dict):
            names.update(str(k) for k in fns.keys())
        acts = getattr(library, "actions", None)
        if isinstance(acts, dict):
            names.update(str(k) for k in acts.keys())
    return sorted(names)


def _component_signature(library: Any, name: str) -> Optional[str]:
    comps = getattr(library, "components", None)
    if not isinstance(comps, dict) or name not in comps:
        return None
    defn = comps[name]
    sig_fn = getattr(defn, "signature", None)
    if callable(sig_fn):
        try:
            sig = sig_fn()
            return str(sig) if sig else None
        except Exception:
            return None
    return None


def _collect_diagnostics(program: str, library: Any) -> List[Dict[str, Any]]:
    if library is None:
        return []
    latest: List[Dict[str, Any]] = []
    rt = RendererRuntime(library=library, on_error=lambda errs: (latest.clear(), latest.extend(errs)))
    rt.update(program, is_streaming=False)
    return latest


def _dedupe_errors(errors: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen: Set[Tuple[str, str, str, str]] = set()
    out: List[Dict[str, Any]] = []
    for err in errors:
        if not isinstance(err, dict):
            continue
        code = str(err.get("code") or "")
        comp = str(err.get("component") or "")
        sid = str(err.get("statementId") or "")
        msg = str(err.get("message") or "")
        key = (code, comp, sid, msg)
        if key in seen:
            continue
        seen.add(key)
        out.append(err)
    return out


def build_repair_prompt(
    program: str,
    errors: Sequence[Dict[str, Any]],
    library: Any = None,
    *,
    cutoff: float = 0.55,
) -> str:
    """Format OpenUI Lang diagnostics into a minimal-patch LLM repair prompt."""
    unique_errors = _dedupe_errors(errors)
    comp_names = _component_names(library) if library is not None else []
    call_names = _callable_names(library)

    lines: List[str] = [
        "Repair the OpenUI Lang 1.0 program below using the diagnostics.",
        "Return ONLY the changed top-level statement(s) in valid OpenUI Lang syntax (no markdown fences, no prose).",
        "Keep statement IDs identical so the patch can be applied via merge_statements().",
        "",
        "Diagnostics:",
    ]
    if not unique_errors:
        lines.append("- (no errors reported)")
    for err in unique_errors:
        code = str(err.get("code") or "error")
        sid = str(err.get("statementId") or "unknown")
        comp = str(err.get("component") or "")
        path = str(err.get("path") or "")
        msg = str(err.get("message") or code)
        loc = f"statement `{sid}`" + (f" ({path})" if path else "")
        lines.append(f"- [{code}] {loc}: {msg}")
        if code == "unknown-component" and comp and comp_names:
            matches = difflib.get_close_matches(comp, comp_names, n=3, cutoff=cutoff)
            if matches:
                lines.append(f"  hint: closest components -> {', '.join(matches)}")
        elif code == "unknown-function" and comp and call_names:
            matches = difflib.get_close_matches(comp, call_names, n=3, cutoff=cutoff)
            if matches:
                lines.append(f"  hint: closest @functions/@actions -> {', '.join(f'@{m}' for m in matches)}")
        elif library is not None and comp:
            sig = _component_signature(library, comp)
            if sig:
                lines.append(f"  hint: signature -> {sig}")

    lines.extend([
        "",
        "Current Program:",
        strip_fences(program).strip(),
    ])
    return "\n".join(lines)


def _replace_statement_tokens(
    raw: str,
    component_map: Dict[str, str],
    function_map: Dict[str, str],
) -> Tuple[str, int]:
    """Replace mistyped component calls and @function calls outside strings and comments."""
    if not component_map and not function_map:
        return raw, 0

    out: List[str] = []
    i = 0
    n = len(raw)
    replacements = 0
    in_str: Optional[str] = None
    esc = False

    while i < n:
        ch = raw[i]

        if in_str is not None:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == in_str:
                in_str = None
            i += 1
            continue

        if ch in ('"', "'"):
            in_str = ch
            out.append(ch)
            i += 1
            continue

        if ch == "/" and i + 1 < n and raw[i + 1] == "/":
            end = raw.find("\n", i)
            if end == -1:
                out.append(raw[i:])
                break
            out.append(raw[i:end])
            i = end
            continue

        if ch == "/" and i + 1 < n and raw[i + 1] == "*":
            end = raw.find("*/", i + 2)
            if end == -1:
                out.append(raw[i:])
                break
            out.append(raw[i : end + 2])
            i = end + 2
            continue

        if ch == "@":
            m = _IDENT_RE.match(raw, i + 1)
            if m:
                fname = m.group(0)
                if fname in function_map:
                    out.append("@" + function_map[fname])
                    replacements += 1
                    i = m.end()
                    continue
            out.append(ch)
            i += 1
            continue

        prev = raw[i - 1] if i > 0 else ""
        if (ch.isalpha() or ch == "_") and prev not in ("@", "$", ".") and not (prev.isalnum() or prev == "_"):
            m = _IDENT_RE.match(raw, i)
            if m:
                ident = m.group(0)
                j = m.end()
                while j < n and raw[j] in (" ", "\t"):
                    j += 1
                if ident in component_map and j < n and raw[j] == "(":
                    out.append(component_map[ident])
                    replacements += 1
                    i = m.end()
                    continue
                out.append(ident)
                i = m.end()
                continue

        out.append(ch)
        i += 1

    return "".join(out), replacements


def _best_match(name: str, candidates: Sequence[str], cutoff: float) -> Optional[str]:
    if not name or not candidates:
        return None
    matches = difflib.get_close_matches(name, candidates, n=1, cutoff=cutoff)
    if matches:
        return matches[0]
    lower_map: Dict[str, str] = {}
    for c in candidates:
        lower_map.setdefault(c.lower(), c)
    if name.lower() in lower_map:
        return lower_map[name.lower()]
    return None


def suggest_local_patch(
    program: str,
    errors: Optional[Sequence[Dict[str, Any]]] = None,
    library: Any = None,
    *,
    cutoff: float = 0.6,
) -> Optional[str]:
    """Build a deterministic zero-key OpenUI patch fixing fuzzy component/@function typos."""
    src = strip_fences(program)
    if not src.strip():
        return None
    diag_errors = list(errors) if errors is not None else _collect_diagnostics(src, library)
    if not diag_errors:
        return None

    comp_names = _component_names(library) if library is not None else []
    call_names = _callable_names(library)

    comp_map: Dict[str, str] = {}
    fn_map: Dict[str, str] = {}
    target_sids: Set[str] = set()
    needs_root = False

    for err in diag_errors:
        if not isinstance(err, dict):
            continue
        code = str(err.get("code") or "")
        comp = str(err.get("component") or "")
        sid = err.get("statementId")
        if code == "no-root":
            needs_root = True
        elif code == "unknown-component" and comp and comp_names:
            best = _best_match(comp, comp_names, cutoff)
            if best and best != comp:
                comp_map[comp] = best
                if isinstance(sid, str) and sid:
                    target_sids.add(sid)
        elif code == "unknown-function" and comp and call_names:
            best = _best_match(comp, call_names, cutoff)
            if best and best != comp:
                fn_map[comp] = best
                if isinstance(sid, str) and sid:
                    target_sids.add(sid)

    if not comp_map and not fn_map and not needs_root:
        return None

    all_stmts = [s for s in split_statements(tokenize(src)) if s.start is not None and s.end is not None]
    patch_lines: List[str] = []
    for stmt in all_stmts:
        if target_sids and stmt.id not in target_sids:
            continue
        raw_stmt = src[stmt.start : stmt.end].rstrip()
        patched_stmt, count = _replace_statement_tokens(raw_stmt, comp_map, fn_map)
        if count > 0 and patched_stmt != raw_stmt:
            patch_lines.append(patched_stmt)

    if not patch_lines and target_sids:
        # Fallback if statementId wasn't matched verbatim (e.g. inline error in another statement).
        for stmt in all_stmts:
            raw_stmt = src[stmt.start : stmt.end].rstrip()
            patched_stmt, count = _replace_statement_tokens(raw_stmt, comp_map, fn_map)
            if count > 0 and patched_stmt != raw_stmt:
                patch_lines.append(patched_stmt)

    if needs_root and not any(s.id == "root" for s in all_stmts):
        root_type = getattr(library, "root", None) if library is not None else None
        cand_sid: Optional[str] = None
        fallback_sid: Optional[str] = None
        cand_matches_root = False
        for stmt in all_stmts:
            if stmt.id.startswith("$"):
                continue
            raw_stmt = src[stmt.start : stmt.end].rstrip()
            rhs = raw_stmt.split("=", 1)[1].lstrip() if "=" in raw_stmt else ""
            if rhs.startswith(("Query(", "Mutation(")):
                continue
            m = _IDENT_RE.match(rhs)
            if not m:
                continue
            head = comp_map.get(m.group(0), m.group(0))
            if root_type and head == root_type:
                cand_sid = stmt.id
                cand_matches_root = True
                break
            if cand_sid is None and head in comp_names:
                cand_sid = stmt.id
            elif fallback_sid is None and head[:1].isupper() and "(" in rhs:
                fallback_sid = stmt.id
        target_root_sid = cand_sid or fallback_sid
        if target_root_sid:
            if cand_matches_root or not root_type:
                patch_lines.append(f"root = {target_root_sid}")
            elif root_type == "Stack":
                patch_lines.append(f"root = Stack([{target_root_sid}])")
            else:
                patch_lines.append(f"root = {target_root_sid}")

    return "\n".join(patch_lines) if patch_lines else None


def auto_repair_program(
    program: str,
    errors: Optional[Sequence[Dict[str, Any]]] = None,
    library: Any = None,
    *,
    cutoff: float = 0.6,
    root_id: str = "root",
    max_passes: int = 3,
) -> Dict[str, Any]:
    """Run local fuzzy/root self-healing via merge_statements() and re-validate diagnostics."""
    src = strip_fences(program)
    initial_errors = list(errors) if errors is not None else _collect_diagnostics(src, library)
    cur_src = src
    cur_errors = initial_errors
    applied_patches: List[str] = []

    for _ in range(max(1, max_passes)):
        patch = suggest_local_patch(cur_src, cur_errors, library, cutoff=cutoff)
        if not patch:
            break
        nxt_src = merge_statements(cur_src, patch, root_id=root_id)
        if nxt_src == cur_src:
            break
        applied_patches.append(patch)
        cur_src = nxt_src
        if library is None:
            cur_errors = []
            break
        cur_errors = _collect_diagnostics(cur_src, library)
        if not cur_errors:
            break

    if not applied_patches:
        return {
            "patch": None,
            "repaired": src,
            "initialErrors": initial_errors,
            "remainingErrors": initial_errors,
            "healedCount": 0,
            "repairPrompt": build_repair_prompt(src, initial_errors, library),
        }

    healed_count = max(0, len(_dedupe_errors(initial_errors)) - len(_dedupe_errors(cur_errors)))
    return {
        "patch": "\n".join(applied_patches),
        "repaired": cur_src,
        "initialErrors": initial_errors,
        "remainingErrors": cur_errors,
        "healedCount": healed_count,
        "repairPrompt": build_repair_prompt(cur_src, cur_errors, library) if cur_errors else "",
    }
