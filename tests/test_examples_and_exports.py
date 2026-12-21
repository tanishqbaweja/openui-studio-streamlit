"""Smoke-test every runnable Python example in examples/ via Streamlit AppTest."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


@pytest.mark.parametrize(
    "script_name",
    [
        "01_quickstart.py",
        "02_streaming_chat.py",
        "03_custom_monid_tool.py",
        "04_message_protocol_edit_mode.py",
        "05_exec_close_dashboard.py",
        "06_self_healing_repair.py",
        "edit_during_stream.py",
    ],
)
def test_example_boots_cleanly_in_apptest(script_name: str) -> None:
    path = EXAMPLES_DIR / script_name
    assert path.is_file(), f"Missing example {path}"
    at = AppTest.from_file(str(path), default_timeout=15).run()
    assert not at.exception, f"{script_name} raised exception: {at.exception}"


def test_midstream_input_persists_through_every_prefix_and_rewind():
    at = AppTest.from_file(str(EXAMPLES_DIR / "edit_during_stream.py"), default_timeout=20).run()
    field = at.text_input[0].key
    at.text_input[0].input("Mira").run()
    for _ in range(11):
        next(btn for btn in at.button if btn.label == "Next chunk").click().run()
        assert not at.exception
        assert at.text_input[0].key == field
        assert at.text_input[0].value == "Mira"
    assert any(h.value == "Mira hosts dinner" for h in at.subheader)
    assert any(t.value == "Total $112" for t in at.markdown)
    next(btn for btn in at.button if btn.label == "Rewind").click().run()
    assert at.text_input[0].value == "Mira"


def test_replay_rejects_invalid_timing_and_payloads():
    from openui_streamlit import render_replay

    for interval in (0, -1, 0.01, float("inf"), float("nan")):
        with pytest.raises(ValueError):
            render_replay(["foo"], key="demo", interval_sec=interval)
    for chunks in ([], "single string", [None]):
        with pytest.raises(ValueError):
            render_replay(chunks, key="demo")
