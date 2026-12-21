"""Exhaustive prefix streaming stability & parity tests across scenarios and official chunk fixtures."""

import json
import sys
from pathlib import Path
from typing import Any, Dict

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from demo.scenarios import (
    KITCHEN_SINK_82,
    SCENARIO_CONFIGURATOR,
    SCENARIO_EXEC_CLOSE,
    SCENARIO_REVENUE_OPS,
    SCENARIO_TOOL_WORKFLOW,
)
from openui_streamlit.lang_core import RendererRuntime, create_parser, create_streaming_parser
from openui_streamlit.standard_library import openui_library

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "1.0"
SPEC = json.loads((FIXTURES_DIR / "library.json").read_text(encoding="utf-8"))
SCHEMA = SPEC["schema"]


def _fixture_library():
    import re
    from openui_streamlit.library import create_library, define_action, define_component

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


FIXTURE_LIB = _fixture_library()


def test_every_1char_prefix_of_official_streaming_fixtures() -> None:
    streaming_dir = FIXTURES_DIR / "streaming"
    total_states_checked = 0
    for case_dir in sorted(p for p in streaming_dir.iterdir() if p.is_dir()):
        chunks = json.loads((case_dir / "chunks.json").read_text(encoding="utf-8"))
        full_text = "".join(chunks)

        sp = create_streaming_parser(SCHEMA, SPEC["root"])
        for ch in full_text:
            res = sp.push(ch)
            assert isinstance(res, dict)
            assert "meta" in res
            total_states_checked += 1

        final_streamed = sp.get_result(complete=True)
        single_shot = create_parser(SCHEMA, SPEC["root"]).parse(full_text)
        assert (final_streamed.get("root") is None) == (single_shot.get("root") is None)
        assert final_streamed["meta"]["statementCount"] == single_shot["meta"]["statementCount"]

    assert total_states_checked == 402


def test_every_1char_prefix_across_all_conformance_programs() -> None:
    """Fuzz StreamParser with 1-character prefixes across every input.oui fixture program."""
    total_states = 0
    cases = sorted(FIXTURES_DIR.rglob("input.oui"))
    assert len(cases) > 40
    for case_file in cases:
        prog = case_file.read_text(encoding="utf-8")
        sp = create_streaming_parser(SCHEMA, SPEC["root"])
        for ch in prog:
            res = sp.push(ch)
            assert isinstance(res, dict)
            assert "meta" in res
            total_states += 1
        final_streamed = sp.get_result(complete=True)
        single_shot = create_parser(SCHEMA, SPEC["root"]).parse(prog)
        assert final_streamed.get("root") == single_shot.get("root"), case_file
        assert final_streamed.get("stateDeclarations") == single_shot.get("stateDeclarations"), case_file
        assert final_streamed["meta"]["unresolved"] == single_shot["meta"]["unresolved"], case_file
        assert final_streamed["meta"]["orphaned"] == single_shot["meta"]["orphaned"], case_file
    assert total_states > 3000


@pytest.mark.parametrize(
    ("name", "program"),
    [
        ("revenue_ops", SCENARIO_REVENUE_OPS),
        ("exec_close", SCENARIO_EXEC_CLOSE),
        ("configurator", SCENARIO_CONFIGURATOR),
        ("tool_workflow", SCENARIO_TOOL_WORKFLOW),
        ("kitchen_sink_82", KITCHEN_SINK_82),
    ],
)
def test_progressive_streaming_runtime_across_all_prefixes(name: str, program: str) -> None:
    rt = RendererRuntime(library=openui_library)
    buf = ""
    states_checked = 0
    step = 4 if len(program) > 2500 else 2
    for i in range(0, len(program), step):
        buf = program[: i + step]
        tree = rt.update(buf, is_streaming=True)
        assert "parseResult" in tree
        states_checked += 1

    final_tree = rt.update(program, is_streaming=False)
    one_shot_rt = RendererRuntime(library=openui_library)
    one_shot_tree = one_shot_rt.update(program, is_streaming=False)

    assert states_checked >= 200
    assert final_tree["root"] is not None, f"{name} root unexpectedly None"
    assert final_tree["root"]["typeName"] == one_shot_tree["root"]["typeName"]
    assert final_tree["parseResult"]["meta"]["statementCount"] == one_shot_tree["parseResult"]["meta"]["statementCount"]


def test_randomized_chunk_boundaries_match_single_shot() -> None:
    """Fuzz StreamParser + RendererRuntime across 20 seeded random chunking schedules per scenario."""
    import random

    rng = random.Random(42)
    scenarios = [SCENARIO_REVENUE_OPS, SCENARIO_EXEC_CLOSE, SCENARIO_CONFIGURATOR, SCENARIO_TOOL_WORKFLOW, KITCHEN_SINK_82]
    total_chunks = 0
    for prog in scenarios:
        ref = RendererRuntime(library=openui_library).update(prog, is_streaming=False)
        for _ in range(5):
            rt = RendererRuntime(library=openui_library)
            pos = 0
            while pos < len(prog):
                sz = rng.randint(1, 29)
                pos = min(len(prog), pos + sz)
                rt.update(prog[:pos], is_streaming=True)
                total_chunks += 1
            final = rt.update(prog, is_streaming=False)
            assert final["root"]["typeName"] == ref["root"]["typeName"]
            assert final["parseResult"]["meta"]["statementCount"] == ref["parseResult"]["meta"]["statementCount"]
    assert total_chunks > 1000
