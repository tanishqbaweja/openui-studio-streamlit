"""Tests for standalone Streamlit .py exporter & CLI `export` subcommand."""

import json
import tempfile
from pathlib import Path

from streamlit.testing.v1 import AppTest

from openui_streamlit import export_to_streamlit_py
from openui_streamlit.cli import main as cli_main


def test_cli_export_produces_runnable_streamlit_app(capsys) -> None:
    sample_oui = Path(__file__).resolve().parent.parent / "examples" / "revenue_ops.oui"
    with tempfile.TemporaryDirectory() as tmp:
        out_py = Path(tmp) / "exported_app.py"
        rc = cli_main(["export", str(sample_oui), "-o", str(out_py), "--title", "Exported Revenue Pulse"])
        assert rc == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["status"] == "exported"
        code = out_py.read_text(encoding="utf-8")
        assert "get_accounts" in code
        assert "render_openui" in code

        at = AppTest.from_file(str(out_py), default_timeout=15).run()
        assert not at.exception, f"Exported app failed to boot: {at.exception}"


def test_export_escapes_triple_quotes_safely() -> None:
    code = export_to_streamlit_py('root = Card([CardHeader("Safe \\"\\"\\" Title")])', title='Demo "1"')
    compile(code, "<exported>", "exec")


def test_cli_export_streaming_and_trace_revenue_ops(capsys) -> None:
    sample_oui = Path(__file__).resolve().parent.parent / "examples" / "revenue_ops.oui"
    with tempfile.TemporaryDirectory() as tmp:
        out_py = Path(tmp) / "stream_app.py"
        rc = cli_main(["export", str(sample_oui), "-o", str(out_py), "--streaming"])
        assert rc == 0
        exp_payload = json.loads(capsys.readouterr().out)
        assert exp_payload["streaming"] is True
        code = out_py.read_text(encoding="utf-8")
        assert "render_stream" in code
        assert "Replay Stream" in code
        at = AppTest.from_file(str(out_py), default_timeout=15).run()
        assert not at.exception, f"Streaming exported app failed to boot: {at.exception}"

    rc_trace = cli_main(["trace", str(sample_oui)])
    assert rc_trace == 0
    tr = json.loads(capsys.readouterr().out)
    assert tr["openuiBytes"] > 0
    assert tr["jsonAstBytes"] > tr["openuiBytes"]
    assert tr["byteSavingsPct"] > 40
    assert len(tr["queries"]) >= 1


def test_export_includes_mutation_tool_stubs() -> None:
    from demo.scenarios import SCENARIO_TOOL_WORKFLOW

    code = export_to_streamlit_py(SCENARIO_TOOL_WORKFLOW, title="Tool Workflow")
    compile(code, "<exported_tools>", "exec")
    assert '"list_incidents":' in code
    assert '"acknowledge_incident":' in code
