"""Tests for the openui-streamlit CLI entry point and XSS escaping."""

import html
import json
import tempfile
from pathlib import Path

from openui_streamlit.cli import main as cli_main


def test_cli_info_reports_82_components(capsys) -> None:
    rc = cli_main(["info"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["components"] == 82
    assert payload["system_prompt_chars"] > 10000


def test_cli_check_valid_and_invalid_programs(capsys) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        good = Path(tmp) / "good.oui"
        good.write_text('root = Card([CardHeader("Hello", "World")])\n', encoding="utf-8")
        assert cli_main(["check", str(good)]) == 0
        out = json.loads(capsys.readouterr().out)
        assert out["root"] == "Card"
        assert out["errors"] == []

        bad = Path(tmp) / "bad.oui"
        bad.write_text("root = Card([missingChild])\n", encoding="utf-8")
        assert cli_main(["check", str(bad)]) == 1
        out_bad = json.loads(capsys.readouterr().out)
        assert "missingChild" in out_bad["unresolved"]


def test_small_heavy_escapes_html_tags() -> None:
    from openui_streamlit.renderers import content as content_mod

    captured = []
    orig = content_mod.st.markdown
    content_mod.st.markdown = lambda body, **_kw: captured.append(body)
    try:
        content_mod.render_text_content(
            {"props": {"text": "<script>alert(1)</script>", "size": "small-heavy"}},
            None,  # type: ignore[arg-type]
        )
    finally:
        content_mod.st.markdown = orig

    assert captured
    assert "<script>" not in captured[0]
    assert html.escape("<script>alert(1)</script>") in captured[0]


def test_cli_prompt_and_package_exports(capsys) -> None:
    import openui_streamlit as oui

    assert hasattr(oui, "stream_nebius")
    assert hasattr(oui, "parse_message")
    assert hasattr(oui, "parse_response_bundle")
    assert cli_main(["prompt"]) == 0
    prompt_out = capsys.readouterr().out
    assert "CardHeader" in prompt_out
    assert "AreaChart" in prompt_out
    assert len(prompt_out) > 10000
    sample_oui = Path(__file__).resolve().parent.parent / "examples" / "revenue_ops.oui"
    assert cli_main(["check", "--strict", str(sample_oui)]) == 0
    strict_out = json.loads(capsys.readouterr().out)
    assert strict_out["strict"] is True
    assert strict_out["errors"] == []


def test_metric_indicator_escapes_html_and_formats_trend_strikethrough() -> None:
    from openui_streamlit.renderers import content as content_mod

    captured = []
    orig = content_mod.st.markdown
    content_mod.st.markdown = lambda body, **_kw: captured.append(body)
    try:
        content_mod.render_metric_indicator(
            {
                "props": {
                    "value": "$148,200",
                    "subtext": "vs last <b>month</b>",
                    "trend": {"direction": "up", "value": 14.2},
                }
            },
            None,  # type: ignore[arg-type]
        )
        content_mod.render_metric_indicator(
            {
                "props": {
                    "value": "$19",
                    "subtext": "Annual plan",
                    "previousValue": "$29",
                }
            },
            None,  # type: ignore[arg-type]
        )
    finally:
        content_mod.st.markdown = orig

    assert "$148,200" in captured[0]
    assert "<b>month</b>" not in captured[0]
    assert "&lt;b&gt;month&lt;/b&gt;" in captured[0]
    assert "↑ +14.2%" in captured[0]
    assert "line-through" in captured[1]
    assert "was $29" in captured[1]

    # None / bool trend values must not render "↑ +None%" or "↑ +True%"
    captured.clear()
    orig2 = content_mod.st.markdown
    content_mod.st.markdown = lambda body, **_kw: captured.append(body)
    try:
        content_mod.render_metric_indicator({"props": {"value": "$10", "trend": {"direction": "up", "value": None}}}, None)  # type: ignore[arg-type]
        content_mod.render_metric_indicator({"props": {"value": "$10", "trend": {"direction": "up", "value": True}}}, None)  # type: ignore[arg-type]
    finally:
        content_mod.st.markdown = orig2
    assert all("None%" not in c and "True%" not in c for c in captured)


def test_export_escapes_backslashes_quotes_and_tool_names() -> None:
    import ast
    from openui_streamlit.export import export_to_streamlit_py

    prog = 'rows = Query("my\\"tool", {}, {rows: []})\nroot = TextContent("Path C:\\\\tmp\\nLine 2 \\"\"\"\\")'
    code = export_to_streamlit_py(prog, title='Demo "Title"\nApp')
    ast.parse(code)
    assert 'r"""' not in code
    assert '"my\\\\\\"tool"' in code or '"my\\"tool"' in code


def test_cli_bench_reports_savings_and_latency(capsys) -> None:
    assert cli_main(["bench", "--iterations", "2", "--chunk-size", "48"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["source"] == "builtin:executive-snapshot"
    assert out["openuiBytes"] < out["jsonAstBytes"]
    assert out["byteSavingsPct"] > 40.0
    assert out["fullParseMs"]["p50"] >= 0.0
    assert out["streamFrameMs"]["p95"] >= out["streamFrameMs"]["p50"]
    assert out["throughputCharsPerSec"] > 0

    sample_oui = Path(__file__).resolve().parent.parent / "examples" / "revenue_ops.oui"
    assert cli_main(["bench", "--file", str(sample_oui), "--iterations", "2"]) == 0
    out_file = json.loads(capsys.readouterr().out)
    assert out_file["openuiBytes"] > 0
    assert out_file["byteSavingsPct"] > 40.0


def test_cli_components_lists_all_82_grouped(capsys) -> None:
    assert cli_main(["components", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["total"] == 82
    all_names = [n for grp in payload["categories"].values() for n in grp]
    assert len(all_names) == 82
    assert len(set(all_names)) == 82
    assert "BarChart" in payload["categories"]["Charts"]
    assert "Form" in payload["categories"]["Forms & Actions"]


def test_cli_merge_patches_and_gcs_orphans(capsys) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "base.oui"
        patch = Path(tmp) / "patch.oui"
        out = Path(tmp) / "merged.oui"
        base.write_text('root = Stack([a, b])\na = CardHeader("Old")\nb = CardHeader("Drop")\n', encoding="utf-8")
        patch.write_text('root = Stack([a])\na = CardHeader("New")\nb = null\n', encoding="utf-8")
        assert cli_main(["merge", str(base), str(patch), "-o", str(out)]) == 0
        meta = json.loads(capsys.readouterr().out)
        assert meta["bytes"] > 0
        merged_txt = out.read_text(encoding="utf-8")
        assert 'CardHeader("New")' in merged_txt
        assert "Old" not in merged_txt
        assert 'CardHeader("Drop")' not in merged_txt


def test_cli_convert_roundtrips_json_tree_to_openui(capsys) -> None:
    from openui_streamlit.lang_core import RendererRuntime
    from openui_streamlit.standard_library import openui_library

    rt = RendererRuntime(library=openui_library)
    tree = rt.update('root = Card([CardHeader("Revenue", "Q4"), TextContent("OK", "default")])', is_streaming=False)
    with tempfile.TemporaryDirectory() as tmp:
        src_json = Path(tmp) / "tree.json"
        out_oui = Path(tmp) / "out.oui"
        src_json.write_text(json.dumps(tree["root"]), encoding="utf-8")
        assert cli_main(["convert", str(src_json), "-o", str(out_oui), "--stats"]) == 0
        stats = json.loads(capsys.readouterr().out)
        assert stats["openuiBytes"] < stats["jsonBytes"]
        assert stats["byteSavingsPct"] > 50.0
        assert cli_main(["check", "--strict", str(out_oui)]) == 0
        chk = json.loads(capsys.readouterr().out)
        assert chk["root"] == "Card"
        assert chk["errors"] == []


def test_cli_coverage_reports_100_percent_82_of_82(capsys) -> None:
    assert cli_main(["coverage", "--json"]) == 0
    cov = json.loads(capsys.readouterr().out)
    assert cov["total"] == 82
    assert cov["covered"] == 82
    assert cov["coveragePct"] == 100.0
    assert cov["missing"] == []
    by_name = {r["component"]: r for r in cov["components"]}
    assert by_name["BarChart"]["renderer"] == "render_bar_chart"
    assert by_name["Form"]["covered"] is True


def test_cli_doctor_reports_runtime_health(capsys) -> None:
    assert cli_main(["doctor", "--json"]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["ok"] is True
    assert doc["pythonOk"] is True
    assert doc["zeroKeyReady"] is True
    assert doc["rendererCoverage"] == {"covered": 82, "total": 82}
    assert set(doc["envKeysConfigured"].keys()) >= {"OPENAI_API_KEY", "MONID_API_KEY"}
    assert all(isinstance(v, bool) for v in doc["envKeysConfigured"].values())


def test_cli_init_scaffolds_all_templates_and_guards_overwrite(capsys) -> None:
    import ast
    from openui_streamlit.cli import INIT_TEMPLATES
    from openui_streamlit.lang_core import RendererRuntime
    from openui_streamlit.standard_library import openui_library

    with tempfile.TemporaryDirectory() as tmp:
        for tpl in sorted(INIT_TEMPLATES.keys()):
            _, prog = INIT_TEMPLATES[tpl]
            rt = RendererRuntime(library=openui_library)
            tree = rt.update(prog, is_streaming=False)
            meta = (tree.get("parseResult") or {}).get("meta") or {}
            assert tree.get("root") is not None, tpl
            assert not (meta.get("unresolved") or []), tpl
            assert not (meta.get("errors") or []), (tpl, meta.get("errors"))

            out_py = Path(tmp) / f"app_{tpl}.py"
            assert cli_main(["init", str(out_py), "--template", tpl, "--streaming"]) == 0
            info = json.loads(capsys.readouterr().out)
            assert info["template"] == tpl
            assert info["streaming"] is True
            assert info["bytes"] > 500
            ast.parse(out_py.read_text(encoding="utf-8"))

        # Overwrite guard blocks without --force and succeeds with --force
        existing = Path(tmp) / "app_revenue.py"
        assert cli_main(["init", str(existing), "--template", "close"]) == 2
        capsys.readouterr()
        assert cli_main(["init", str(existing), "--template", "close", "--force"]) == 0
        forced = json.loads(capsys.readouterr().out)
        assert forced["template"] == "close"


def test_cli_stream_check_passes_examples_and_catches_errors(capsys) -> None:
    root_dir = Path(__file__).resolve().parent.parent
    rev_oui = root_dir / "examples" / "revenue_ops.oui"
    assert cli_main(["stream-check", str(rev_oui), "--chunk-size", "24", "--strict", "--json"]) == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["ok"] is True
    assert rep["strict"] is True
    assert rep["exceptions"] == []
    assert rep["unresolved"] == []
    assert rep["frames"] >= 5
    assert rep["ttfwChar"] is not None and rep["ttfwChar"] > 0
    assert rep["finalRoot"] == "Stack"

    with tempfile.TemporaryDirectory() as tmp:
        bad = Path(tmp) / "broken.oui"
        bad.write_text("root = UnknownWidget(123)\n", encoding="utf-8")
        assert cli_main(["stream-check", str(bad), "--chunk-size", "8", "--json"]) == 1
        bad_rep = json.loads(capsys.readouterr().out)
        assert bad_rep["ok"] is False
        assert bad_rep["blockingErrors"]

        unres = Path(tmp) / "unres.oui"
        unres.write_text("root = Card([missingChild])\n", encoding="utf-8")
        assert cli_main(["stream-check", str(unres), "--chunk-size", "16", "--json"]) == 1
        unres_rep = json.loads(capsys.readouterr().out)
        assert unres_rep["ok"] is False
        assert "missingChild" in unres_rep["unresolved"]


def test_json_to_openui_handles_anonymous_root_and_non_finite_floats() -> None:
    from openui_streamlit.lang_core import RendererRuntime, json_to_openui
    from openui_streamlit.lang_core.serialize import serialize_ast_node
    from openui_streamlit.standard_library import openui_library

    anon_tree = {
        "type": "element",
        "typeName": "Card",
        "partial": False,
        "props": {
            "children": [
                {"type": "element", "typeName": "CardHeader", "partial": False, "props": {"title": "Anon", "subtitle": "OK"}},
                {"type": "element", "typeName": "MetricIndicatorInline", "partial": False, "props": {"value": float("nan")}},
            ]
        },
    }
    oui = json_to_openui(anon_tree, openui_library)
    assert oui.startswith("root = Card(")
    assert "NaN" not in oui
    rt = RendererRuntime(library=openui_library)
    reparsed = rt.update(oui, is_streaming=False)
    assert (reparsed.get("root") or {}).get("typeName") == "Card"
    assert serialize_ast_node({"k": "Num", "v": float("inf")}, {}) == "null"
    assert serialize_ast_node({"k": "Member", "obj": {"k": "Ref", "n": "row"}, "field": "unit-cost"}, {}) == 'row["unit-cost"]'


def test_cli_merge_and_convert_create_parent_directories(capsys) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "base.oui"
        patch = Path(tmp) / "patch.oui"
        merged_out = Path(tmp) / "nested" / "sub" / "merged.oui"
        json_in = Path(tmp) / "tree.json"
        conv_out = Path(tmp) / "deep" / "dir" / "converted.oui"
        base.write_text('root = Card([a])\na = CardHeader("Old")\n', encoding="utf-8")
        patch.write_text('a = CardHeader("New")\n', encoding="utf-8")
        assert cli_main(["merge", str(base), str(patch), "-o", str(merged_out)]) == 0
        capsys.readouterr()
        assert merged_out.is_file() and "New" in merged_out.read_text(encoding="utf-8")

        json_in.write_text(
            json.dumps({"type": "element", "typeName": "Card", "partial": False, "props": {"children": []}}),
            encoding="utf-8",
        )
        assert cli_main(["convert", str(json_in), "-o", str(conv_out), "--stats"]) == 0
        capsys.readouterr()
        assert conv_out.is_file() and conv_out.read_text(encoding="utf-8").startswith("root = Card(")


def test_python_module_entrypoint_and_version_flag() -> None:
    import subprocess
    import sys

    res = subprocess.run(
        [sys.executable, "-m", "openui_streamlit", "--version"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert res.stdout.strip().startswith("openui-streamlit ")
    assert "1.0.0" in res.stdout
