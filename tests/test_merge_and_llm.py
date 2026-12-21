"""Unit tests for merge_statements reachability GC and multi-provider LLM/Monid wrappers."""

import pytest

from openui_streamlit import create_monid_tool, merge_statements, stream_gemini, stream_nebius
from openui_streamlit import llm as llm_mod


def test_merge_statements_fenced_patch_null_delete_and_gc() -> None:
    base = "\n".join([
        '$filter = "all"',
        "root = Stack([a, b])",
        'a = CardHeader("Old A")',
        'b = CardHeader("B")',
        'orphan = CardHeader("Dead")',
    ])
    patch = '```openui\nroot = Stack([a])\na = CardHeader("New A")\nb = null\n```'
    merged = merge_statements(base, patch)
    assert '$filter = "all"' in merged  # $state vars always preserved
    assert 'a = CardHeader("New A")' in merged
    assert "Old A" not in merged
    assert "CardHeader(\"B\")" not in merged
    assert "orphan" not in merged


def test_merge_statements_empty_inputs_and_no_root_no_gc() -> None:
    prog = 'a = CardHeader("Only A")\nb = CardHeader("Keep B")'
    assert merge_statements("", prog) == prog
    assert merge_statements(prog, "") == prog
    assert merge_statements("", "dead = null") == ""
    merged = merge_statements(prog, 'a = CardHeader("Updated A")')
    assert "Updated A" in merged
    assert "Keep B" in merged


def test_stream_nebius_and_gemini_pass_cookbook_defaults_and_history(monkeypatch) -> None:
    calls = []

    def _fake_compat(prompt, system_prompt, api_key, model="gpt-4.1-mini", base_url=None, history=None):
        calls.append({"prompt": prompt, "model": model, "base_url": base_url, "history": history})
        yield "root = Card([])"

    monkeypatch.setattr(llm_mod, "stream_openai_compatible", _fake_compat)
    hist = [{"role": "user", "content": "hi"}]
    assert "".join(stream_nebius("go", "sys", "k1", history=hist)) == "root = Card([])"
    assert "".join(stream_gemini("go2", "sys", "k2", history=hist)) == "root = Card([])"
    assert calls[0]["model"] == "deepseek-ai/DeepSeek-V4.1-Flash-1017"
    assert calls[0]["base_url"] == "https://api.tokenfactory.nebius.com/v1"
    assert calls[0]["history"] == hist
    assert calls[1]["model"] == "gemini-2.5-flash"
    assert calls[1]["base_url"] == "https://generativelanguage.googleapis.com/v1beta/openai/"


def test_create_monid_tool_handles_non_json_502_and_completed(monkeypatch) -> None:
    class _FakeResp:
        def __init__(self, status_code: int, body=None, bad_json: bool = False):
            self.status_code = status_code
            self._body = body
            self._bad_json = bad_json

        def json(self):
            if self._bad_json:
                raise ValueError("not json")
            return self._body

    tool = create_monid_tool("scrapecreators", "/reddit/search", api_key="test-key", max_cost=0.005)
    monkeypatch.setattr(llm_mod.httpx, "post", lambda *a, **kw: _FakeResp(502, bad_json=True))
    with pytest.raises(RuntimeError, match="502"):
        tool({"queryParams": {"query": "test"}})

    monkeypatch.setattr(llm_mod.httpx, "post", lambda *a, **kw: _FakeResp(200, {"status": "COMPLETED", "output": {"ok": True}}))
    assert tool({"queryParams": {"query": "test"}}) == {"ok": True}


def test_stream_openai_compatible_and_monid_guard_malformed_inputs(monkeypatch) -> None:
    import types
    import openai

    class _FakeCompletions:
        @staticmethod
        def create(**_kw):
            return [
                types.SimpleNamespace(choices=[]),
                types.SimpleNamespace(choices=[types.SimpleNamespace(delta=None)]),
                types.SimpleNamespace(choices=[types.SimpleNamespace(delta=types.SimpleNamespace(content="OK"))]),
            ]

    client_kwargs = {}

    class _FakeClient:
        def __init__(self, **kw):
            client_kwargs.update(kw)
            self.chat = types.SimpleNamespace(completions=_FakeCompletions())

    monkeypatch.setattr(openai, "OpenAI", _FakeClient)
    out = "".join(llm_mod.stream_openai_compatible("hi", "sys", "k"))
    assert out == "OK"
    assert client_kwargs.get("timeout") == 30.0
    assert client_kwargs.get("max_retries") == 1

    captured = {}

    def _capture_post(_url, **kw):
        captured.update(kw)

        class _R:
            status_code = 200

            def json(self):
                return {"status": "COMPLETED", "output": {"ok": 1}}

        return _R()

    monkeypatch.setattr(llm_mod.httpx, "post", _capture_post)
    safe_tool = create_monid_tool("scrapecreators", "/reddit/search", api_key="k", max_cost=float("nan"))
    assert safe_tool({"q": "x"}) == {"ok": 1}
    assert captured["json"]["maxCost"] == 0.01


def test_create_monid_tool_handles_provider_404(monkeypatch) -> None:
    import pytest
    import openui_streamlit.llm as llm_mod

    def _fake_404(_url, **_kw):
        class _R:
            status_code = 200

            def json(self):
                return {"status": "FAILED", "providerResponse": {"httpStatus": 404}}

        return _R()

    monkeypatch.setattr(llm_mod.httpx, "post", _fake_404)
    tool = create_monid_tool("scrapecreators", "/reddit/post-comments", api_key="k", max_cost=0.005)
    with pytest.raises(RuntimeError, match="HTTP 404"):
        tool({"url": "https://www.reddit.com/comments/missing/"})
