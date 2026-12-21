"""Official OpenUI 1.0 interaction conformance tests (all 12 interactions.json cases)."""

import asyncio
import json
import os
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

import pytest

from openui_streamlit.lang_core import RendererRuntime, is_element_node, resolve_state_field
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
    comps = [
        define_component(
            name=name,
            description=meta.get("description", ""),
            props_schema=SCHEMA["$defs"][name],
            bindable_props=set(re.findall(r"(\w+)\??: \$binding<", meta["signature"])),
        )
        for name, meta in SPEC["components"].items()
    ]
    actions = [
        define_action(name=name, description="", params_schema=a["params"])
        for name, a in (SCHEMA.get("actions") or {}).items()
    ]
    lib = create_library(components=comps, root=SPEC["root"], actions=actions)
    lib.to_json_schema = lambda: SCHEMA  # type: ignore[method-assign]
    return lib


LIBRARY = _build_test_library()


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


def _handlers_of(rt: RendererRuntime, root: Any):
    clicks: Dict[str, Callable[[], Any]] = {}
    inputs: Dict[str, Callable[[str], None]] = {}

    def visit(value: Any, form_name: Any) -> None:
        if isinstance(value, list):
            for item in value:
                visit(item, form_name)
            return
        if not is_element_node(value):
            return
        p = value["props"]
        sid = value.get("statementId")
        tname = value["typeName"]
        if tname == "Form":
            visit(p.get("children"), p.get("name"))
            return
        if tname == "Input":
            field = resolve_state_field(
                p.get("name", ""),
                p.get("value"),
                rt.store,
                rt.evaluation_context,
                lambda fn: rt.get_field_value(form_name, fn),
                lambda fn, nxt: rt.set_field_value(form_name, None, fn, nxt),
            )
            if sid:
                inputs[sid] = (
                    (lambda text, f=field: f["setValue"](text))
                    if field["isReactive"]
                    else (lambda text, fn=form_name, pn=p.get("name", ""): rt.set_field_value(fn, "input", pn, text))
                )
            return
        if tname == "Button":
            if sid:
                clicks[sid] = lambda fn=form_name, lbl=p.get("label", ""), act=p.get("action"): rt.trigger_action(
                    lbl, fn, act
                )
            return
        for v in p.values():
            visit(v, form_name)

    visit(root, None)
    return clicks, inputs


def _collect_interaction_cases() -> List[Tuple[str, Path]]:
    out = []
    for area in sorted(p for p in FIXTURES_DIR.iterdir() if p.is_dir()):
        for case_dir in sorted(p for p in area.iterdir() if p.is_dir()):
            if (case_dir / "interactions.json").is_file():
                out.append((f"{area.name}/{case_dir.name}", case_dir))
    return out


INTERACTION_CASES = _collect_interaction_cases()


async def _run_interaction(program: str, spec_data: Dict[str, Any]) -> List[str]:
    steps = spec_data["interactions"]
    expected = spec_data["expected"]
    events: List[Dict[str, Any]] = []
    tool_calls: List[Dict[str, Any]] = []
    tools: Dict[str, Callable[[Dict[str, Any]], Any]] = {}

    def set_tool(name: str, result: Any) -> None:
        async def _fn(args: Dict[str, Any], _n=name, _r=result) -> Any:
            tool_calls.append({"tool": _n, "args": args})
            return _r

        tools[name] = _fn

    i = 0
    while i < len(steps) and "tool" in steps[i]:
        set_tool(steps[i]["tool"], steps[i]["result"])
        i += 1

    rt = RendererRuntime(
        library=LIBRARY,
        tool_provider=tools,
        on_action=lambda e: events.append(e),
    )

    async def settle() -> None:
        for _ in range(5):
            await asyncio.sleep(0)
            await rt.settled()

    rt.update(program, is_streaming=False, tool_provider=tools)
    await settle()

    diffs: List[str] = []
    while i < len(steps):
        s = steps[i]
        if "tool" in s:
            set_tool(s["tool"], s["result"])
            i += 1
            continue
        clicks, inputs = _handlers_of(rt, rt.tree()["root"])
        if "type" in s:
            sid, text = s["type"]
            handler = inputs.get(sid)
            if not handler:
                diffs.append(f"step {i}: nothing rendered for {sid}")
                break
            handler(text)
        else:
            sid = s["click"]
            handler = clicks.get(sid)
            if not handler:
                diffs.append(f"step {i}: nothing rendered for {sid}")
                break
            res = handler()
            if asyncio.iscoroutine(res):
                await res
        await settle()
        i += 1

    want_events = expected.get("events") or []
    events_ok = len(want_events) == len(events) and all(
        all(_js_same(v, events[idx].get(k)) for k, v in w.items())
        for idx, w in enumerate(want_events)
    )
    if not events_ok:
        diffs.append(f"events: expected {json.dumps(want_events)}, got {json.dumps(events)}")

    for k, v in (expected.get("state") or {}).items():
        got = rt.store.get(k)
        if not _js_same(v, got):
            diffs.append(f"state {k}: expected {json.dumps(v)}, got {json.dumps(got)}")

    dedup_calls = [c for k, c in enumerate(tool_calls) if k == 0 or not _js_same(c, tool_calls[k - 1])]
    if "toolCalls" in expected and not _js_same(expected["toolCalls"], dedup_calls):
        diffs.append(f"toolCalls: expected {json.dumps(expected['toolCalls'])}, got {json.dumps(dedup_calls)}")

    return diffs


@pytest.mark.parametrize("case_id,case_dir", INTERACTION_CASES, ids=[c[0] for c in INTERACTION_CASES])
def test_interaction_fixture(case_id: str, case_dir: Path) -> None:
    program = (case_dir / "input.oui").read_text(encoding="utf-8")
    data = json.loads((case_dir / "interactions.json").read_text(encoding="utf-8"))
    diffs = asyncio.run(_run_interaction(program, data))
    assert not diffs, f"{case_id}\n  " + "\n  ".join(diffs)
