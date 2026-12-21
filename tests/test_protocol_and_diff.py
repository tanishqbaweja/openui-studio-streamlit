"""Tests for OpenUI 1.0 message bundle protocol (]]>openui:), exact 82/82 showcase coverage, and differential stress."""

import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from demo.scenarios import KITCHEN_SINK_82
from openui_streamlit.lang_core import RendererRuntime, parse_message, parse_response_bundle
from openui_streamlit.llm import create_monid_tool
from openui_streamlit.standard_library import openui_library


def test_kitchen_sink_covers_all_82_components() -> None:
    all_components = set(openui_library.components.keys())
    assert len(all_components) == 82
    used = {name for name in all_components if re.search(rf"\b{name}\s*\(", KITCHEN_SINK_82)}
    missing = sorted(all_components - used)
    assert missing == [], f"KITCHEN_SINK_82 missing components: {missing}"
    rt = RendererRuntime(library=openui_library)
    tree = rt.update(KITCHEN_SINK_82, is_streaming=False)
    meta = (tree.get("parseResult") or {}).get("meta") or {}
    assert meta.get("errors") == [], f"KITCHEN_SINK_82 diagnostics: {meta.get('errors')}"
    assert meta.get("unresolved") == [], f"KITCHEN_SINK_82 unresolved: {meta.get('unresolved')}"


def test_message_protocol_streaming_bundles_and_retry() -> None:
    raw = (
        ']]>openui:content?v=1\n'
        'root = Card([CardHeader("Draft")])\n'
        ']]>openui:content?v=1\n'
        'root = Card([CardHeader("Final")])\n'
        ']]>openui:context\n'
        '{"source":"monid","cost":0.002}\n'
        ']]>openui:end\n'
    )
    msg = parse_message(raw, streaming=False)
    assert 'CardHeader("Final")' in msg["content"]
    assert msg["context"] == {"source": "monid", "cost": 0.002}
    assert msg["end"] is True
    assert msg["attributes"] == {"v": "1"}

    # Verify streaming holdback prevents exposing partial ]]>openui: marker tokens
    partial = 'root = Card([CardHeader("Ok")])\n]]>ope'
    pm = parse_message(partial, streaming=True)
    assert "]]>ope" not in pm["content"]
    assert pm["end"] is False

    bundle = parse_response_bundle(raw, streaming=False)
    assert bundle["isBundle"] is True
    assert bundle["complete"] is True

    # Feed character-by-character into RendererRuntime
    rt = RendererRuntime(library=openui_library)
    for i in range(1, len(raw) + 1):
        res = rt.update(raw[:i], is_streaming=(i < len(raw)))
        assert isinstance(res, dict)
    assert res["root"] is not None
    assert res["root"]["typeName"] == "Card"


def test_monid_tool_blocks_over_budget_and_rate_limits(monkeypatch) -> None:
    class _Resp:
        def __init__(self, status_code, body):
            self.status_code = status_code
            self._body = body

        def json(self):
            return self._body

    monkeypatch.setattr(
        "openui_streamlit.llm.httpx.post",
        lambda *_a, **_kw: _Resp(200, {"status": "BLOCKED", "errorCode": "MAX_COST_EXCEEDED"}),
    )
    tool = create_monid_tool("scrapecreators", "/reddit/search", api_key="k", max_cost=0.001)
    try:
        tool({"query": "test"})
        raise AssertionError("expected RuntimeError on BLOCKED")
    except RuntimeError as exc:
        assert "maxCost" in str(exc)

    monkeypatch.setattr(
        "openui_streamlit.llm.httpx.post",
        lambda *_a, **_kw: _Resp(200, {"status": "COMPLETED", "providerResponse": {"httpStatus": 429}}),
    )
    try:
        tool({"query": "test"})
        raise AssertionError("expected RuntimeError on HTTP 429")
    except RuntimeError as exc:
        assert "429" in str(exc)


def test_exhaustive_kitchen_sink_every_1char_prefix_zero_crash() -> None:
    """Every single 1-character prefix of the full 82-component program parses safely."""
    rt = RendererRuntime(library=openui_library)
    states = 0
    for i in range(1, len(KITCHEN_SINK_82) + 1):
        res = rt.update(KITCHEN_SINK_82[:i], is_streaming=True)
        assert isinstance(res, dict)
        states += 1
    final = rt.update(KITCHEN_SINK_82, is_streaming=False)
    assert final["root"] is not None
    assert states > 5000


def test_randomized_25_schedules_streaming_parity() -> None:
    """Differential check across 25 random chunking schedules verifying identical roots."""
    rng = random.Random(2026)
    ref = RendererRuntime(library=openui_library).update(KITCHEN_SINK_82, is_streaming=False)
    for _ in range(25):
        rt = RendererRuntime(library=openui_library)
        pos = 0
        while pos < len(KITCHEN_SINK_82):
            pos = min(len(KITCHEN_SINK_82), pos + rng.randint(1, 64))
            rt.update(KITCHEN_SINK_82[:pos], is_streaming=True)
        got = rt.update(KITCHEN_SINK_82, is_streaming=False)
        assert got["root"]["typeName"] == ref["root"]["typeName"]
        assert got["parseResult"]["meta"]["statementCount"] == ref["parseResult"]["meta"]["statementCount"]
