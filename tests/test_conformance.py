"""Official OpenUI 1.0 conformance fixture test runner (all 59 cases)."""

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pytest

from openui_streamlit.lang_core import (
    StateStore,
    create_parser,
    create_streaming_parser,
    evaluate,
    evaluate_root,
    is_element_node,
    is_reactive_assign,
    json_to_openui,
    merge_statements,
    parse_structured_rules,
    validate_field,
)
from openui_streamlit.library import create_library, define_action, define_component

FIXTURES_DIR = Path(
    os.environ.get(
        "OPENUI_FIXTURES",
        str(Path(__file__).parent / "fixtures" / "1.0"),
    )
)

SPEC = json.loads((FIXTURES_DIR / "library.json").read_text(encoding="utf-8"))
SCHEMA = SPEC["schema"]


def _build_test_library():
    comps = []
    for name, meta in SPEC["components"].items():
        sig = meta["signature"]
        bindable = set(re.findall(r"(\w+)\??: \$binding<", sig))
        schema_def = SCHEMA["$defs"][name]
        comps.append(
            define_component(
                name=name,
                description=meta.get("description", ""),
                props_schema=schema_def,
                bindable_props=bindable,
            )
        )
    actions = [
        define_action(name=name, description="", params_schema=a["params"])
        for name, a in (SCHEMA.get("actions") or {}).items()
    ]
    lib = create_library(components=comps, root=SPEC["root"], actions=actions)
    lib.to_json_schema = lambda: SCHEMA  # type: ignore[method-assign]
    return lib


LIBRARY = _build_test_library()
FUNCTIONS = {
    name: {**f, "fn": (lambda args: str(args.get("text") if args.get("text") is not None else "").upper())}
    for name, f in (SCHEMA.get("functions") or {}).items()
}
ACTION_PARAMS = {
    name: list((a["params"].get("properties") or {}).keys())
    for name, a in (SCHEMA.get("actions") or {}).items()
}


def _js_same(a: Any, b: Any) -> bool:
    if type(a) is bool or type(b) is bool:
        return type(a) is type(b) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if type(a) is not type(b):
        return False
    if isinstance(a, list):
        return len(a) == len(b) and all(_js_same(x, y) for x, y in zip(a, b))
    if isinstance(a, dict):
        return set(a.keys()) == set(b.keys()) and all(_js_same(a[k], b[k]) for k in a)
    return a == b


def _summarize_action(step: Dict[str, Any], ev) -> Dict[str, Any]:
    stype = step.get("type")
    if stype == "continue_conversation":
        args = [step.get("message")] if step.get("context") is None else [step.get("message"), step.get("context")]
        return {"action": "ToAssistant", "args": args}
    if stype == "open_url":
        return {"action": "OpenUrl", "args": [step.get("url")]}
    if stype == "set":
        v = ev(step.get("valueAST"))
        return {"action": "Set", "args": [step.get("target"), v]}
    if stype == "reset":
        return {"action": "Reset", "args": step.get("targets")}
    if stype == "run":
        return {"action": "Run", "args": [step.get("statementId")]}
    params = step.get("params") or {}
    keys = ACTION_PARAMS.get(step.get("name", ""), list(params.keys()))
    return {"action": step.get("name"), "args": [_summarize(params.get(k), ev) for k in keys]}


def _summarize(v: Any, ev) -> Any:
    if v is None or not isinstance(v, (dict, list)):
        return v
    if isinstance(v, list):
        return [_summarize(x, ev) for x in v]
    if is_element_node(v):
        props = {}
        for k, pv in v["props"].items():
            s = _summarize(pv, ev)
            if s is not None:
                props[k] = s
        return {"type": v["typeName"], "props": props}
    if isinstance(v.get("steps"), list):
        return {"actions": [_summarize_action(s, ev) for s in v["steps"]]}
    if is_reactive_assign(v):
        return {"$binding": v["target"]}
    return {k: _summarize(pv, ev) for k, pv in v.items()}


def _evaluate_result(result: Dict[str, Any]) -> Dict[str, Any]:
    store = StateStore()
    store.initialize(result.get("stateDeclarations") or {}, {})

    def resolve_ref(name: str) -> Any:
        q = next((s for s in result["queryStatements"] if s["statementId"] == name), None)
        if q:
            return evaluate(q["defaultsAST"], ctx) if q.get("defaultsAST") else None
        m = any(s["statementId"] == name for s in result["mutationStatements"])
        return {"status": "idle", "data": None, "error": None} if m else None

    ctx: Dict[str, Any] = {
        "getState": lambda name: store.get(name),
        "resolveRef": resolve_ref,
        "functions": FUNCTIONS,
        "actions": SCHEMA.get("actions"),
    }
    runtime_errors: List[Dict[str, Any]] = []
    tree = evaluate_root(result, {"ctx": ctx, "library": LIBRARY, "store": store, "errors": runtime_errors})
    err_objs = [
        {"source": "parser", **{k: v for k, v in e.items() if not (k == "path" and not v)}}
        for e in result["meta"]["errors"]
    ] + runtime_errors
    return {
        "tree": tree,
        "root": _summarize(tree, lambda ast: evaluate(ast, ctx)),
        "errors": [{"code": e["code"], "statementId": e.get("statementId")} for e in err_objs],
        "errorObjects": err_objs,
        "unresolved": result["meta"]["unresolved"],
        "orphans": result["meta"]["orphaned"],
        "incomplete": result["meta"]["incomplete"],
        "state": result.get("stateDeclarations") or {},
    }


def _claims(expected: List[Dict[str, Any]], actual: List[Dict[str, Any]]) -> bool:
    pool = list(actual)
    for exp in sorted(expected, key=lambda d: len(d), reverse=True):
        idx = next(
            (i for i, a in enumerate(pool) if all(_js_same(v, a.get(k)) for k, v in exp.items())),
            -1,
        )
        if idx == -1:
            return False
        pool.pop(idx)
    return True


def _check(case_id: str, expected: Dict[str, Any], result: Dict[str, Any], statements: Optional[List[str]] = None) -> List[str]:
    actual = {**_evaluate_result(result), "statements": statements}
    optional = {"state", "statements", "errorObjects"}
    diffs: List[str] = []

    def check_key(k: str) -> bool:
        want = expected.get(k)
        got = actual.get(k)
        if k in ("root", "incomplete", "state", "statements"):
            return _js_same(want, got)
        if k == "errors":
            return len(want) == len(got) and _claims(want, got)
        if k == "errorObjects":
            return _claims(want, got)
        if k in ("unresolved", "orphans"):
            return sorted(set(want)) == sorted(set(got))
        return True

    for k in ("root", "errors", "unresolved", "orphans", "incomplete", "state", "statements", "errorObjects"):
        if (k in expected or k not in optional) and not check_key(k):
            diffs.append(f"{k}: expected {json.dumps(expected.get(k))}, got {json.dumps(actual.get(k))}")

    if "-roundtrip-" in case_id and actual["tree"] is not None:
        text = json_to_openui(actual["tree"], LIBRARY)
        again = _evaluate_result(create_parser(SCHEMA, SPEC["root"]).parse(text))["root"]
        if not _js_same(again, expected["root"]):
            diffs.append(f"roundtrip: {json.dumps(text)} parses to {json.dumps(again)}")

    return diffs


def _collect_cases() -> List[Tuple[str, Path]]:
    cases = []
    for area in sorted(p for p in FIXTURES_DIR.iterdir() if p.is_dir()):
        for case_dir in sorted(p for p in area.iterdir() if p.is_dir()):
            cases.append((f"{area.name}/{case_dir.name}", case_dir))
    return cases


CASES = _collect_cases()


@pytest.mark.parametrize("case_id,case_dir", CASES, ids=[c[0] for c in CASES])
def test_conformance_fixture(case_id: str, case_dir: Path) -> None:
    files = {f.name: f.read_text(encoding="utf-8") for f in case_dir.iterdir() if f.is_file()}
    if "validation.json" in files:
        cases = json.loads(files["validation.json"])["cases"]
        diffs = []
        for idx, c in enumerate(cases):
            err = validate_field(c["value"], parse_structured_rules(c["rules"]))
            if (err is None) != c["valid"]:
                diffs.append(f"case {idx} {c['rules']} {c['value']!r}: got {err!r}")
        assert not diffs, f"{case_id}\n  " + "\n  ".join(diffs)
        return

    expected = json.loads(files["expected.json"])
    parse_fn = create_parser(SCHEMA, SPEC["root"]).parse

    if "chunks.json" in files:
        chunks = json.loads(files["chunks.json"])
        sp = create_streaming_parser(SCHEMA, SPEC["root"])
        for i, chunk in enumerate(chunks):
            sp.push(chunk, i == len(chunks) - 1)
        diffs = [f"streamed {d}" for d in _check(case_id, expected, sp.get_result(True))] + [
            f"batch {d}" for d in _check(case_id, expected, parse_fn("".join(chunks)))
        ]
        assert not diffs, f"{case_id}\n  " + "\n  ".join(diffs)
        return

    if "patch.oui" in files:
        merged = merge_statements(files["input.oui"], files["patch.oui"])
        stmts = [m.group(1) for l in merged.split("\n") if (m := re.match(r"^(\$?\w+)\s*=(?!=)", l))]
        diffs = _check(case_id, expected, parse_fn(merged), stmts)
        assert not diffs, f"{case_id}\n  " + "\n  ".join(diffs)
        return

    diffs = _check(case_id, expected, parse_fn(files["input.oui"]))
    assert not diffs, f"{case_id}\n  " + "\n  ".join(diffs)
