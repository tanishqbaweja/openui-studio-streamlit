"""Unit tests for closed-loop diagnostic self-healing (`openui_streamlit.lang_core.repair`)."""

from openui_streamlit import (
    auto_repair_program,
    build_repair_prompt,
    define_function,
    openui_library,
    suggest_local_patch,
)


def test_suggest_local_patch_repairs_component_and_function_without_touching_strings() -> None:
    broken = "\n".join([
        "root = Stack([note, mix])",
        'note = Callout("info", "Margin", "Label keeps PyeChart and @Rund intact: " + @Rund(42.73, 1))',
        'mix = PyeChart(["Enterprise", "Growth"], [148200, 51000], "donut")',
    ])
    patch = suggest_local_patch(broken, library=openui_library)
    assert patch is not None
    assert "root =" not in patch
    assert "@Round(42.73, 1)" in patch
    assert 'PieChart(["Enterprise", "Growth"]' in patch
    assert "Label keeps PyeChart and @Rund intact:" in patch


def test_auto_repair_program_heals_all_diagnostics_and_preserves_reachability() -> None:
    broken = "\n".join([
        "root = Stack([summary, mix])",
        'summary = Callout("info", "Q4 Margin", "Net: " + @Rund(42.73, 1) + "%")',
        'mix = PyeChart(["Enterprise", "Growth", "Starter"], [148200, 51000, 18500], "donut")',
    ])
    res = auto_repair_program(broken, library=openui_library)
    assert res["healedCount"] == 2
    assert len(res["initialErrors"]) == 2
    assert res["remainingErrors"] == []
    assert res["patch"] is not None
    assert "PieChart(" in res["repaired"]
    assert "@Round(" in res["repaired"]
    assert res["repairPrompt"] == ""


def test_build_repair_prompt_includes_suggestions_and_signatures() -> None:
    broken = "\n".join([
        "root = Stack([mix, bad])",
        'mix = PyeChart(["A", "B"], [1, 2])',
        'bad = Callout("info")',
    ])
    res = auto_repair_program(broken, library=openui_library)
    prompt = build_repair_prompt(broken, res["initialErrors"], library=openui_library)
    assert "closest components -> PieChart" in prompt
    assert "signature -> Callout(" in prompt
    assert "merge_statements()" in prompt


def test_repair_matches_custom_library_functions() -> None:
    fmt = define_function(
        name="FormatBps",
        description="Format basis points",
        params_schema={"type": "object", "properties": {"n": {"type": "number"}}, "required": ["n"]},
        fn=lambda args: f"{args['n']} bps",
    )
    lib = openui_library.extend(functions=[fmt])
    broken = 'root = Stack([TextContent(@FrmatBps(42))])'
    res = auto_repair_program(broken, library=lib)
    # Fixing @FrmatBps resolves both unknown-function and the cascading null-required TextContent error.
    assert res["healedCount"] == len(res["initialErrors"])
    assert res["healedCount"] >= 1
    assert "@FormatBps(42)" in res["repaired"]
    assert res["remainingErrors"] == []


def test_demo_auto_heal_button_via_apptest() -> None:
    from pathlib import Path
    from streamlit.testing.v1 import AppTest

    app_path = str(Path(__file__).resolve().parent.parent / "demo" / "app.py")
    at = AppTest.from_file(app_path, default_timeout=15)
    at.run()
    assert not at.exception
    heal_btn = next(b for b in at.button if b.label == "Auto-Heal Patch")
    heal_btn.click().run()
    assert not at.exception
    assert any("Healed **" in s.value for s in at.success)
    assert at.session_state["repair_healed_count"] >= 2
    assert "PieChart(" in at.session_state["repair_healed_src"]
    assert "@Round(" in at.session_state["repair_healed_src"]


def test_cli_repair_command_heals_file_and_supports_prompt_and_missing(tmp_path, capsys) -> None:
    import json
    from openui_streamlit.cli import main as cli_main

    broken_file = tmp_path / "broken.oui"
    out_file = tmp_path / "nested" / "healed.oui"
    broken_file.write_text(
        'root = Stack([mix])\nmix = PyeChart(["A", "B"], [10, 20], "donut")\n',
        encoding="utf-8",
    )
    rc = cli_main(["repair", str(broken_file), "-o", str(out_file), "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["healedCount"] == 1
    assert payload["remainingErrorCount"] == 0
    assert "PieChart(" in out_file.read_text(encoding="utf-8")

    # Missing file returns exit code 2
    assert cli_main(["repair", str(tmp_path / "missing.oui")]) == 2

    # Unrepairable program returns exit code 1 and prints LLM repair prompt when --prompt is set
    bad_file = tmp_path / "unrepairable.oui"
    bad_file.write_text('root = Stack([Callout("info")])\n', encoding="utf-8")
    rc_bad = cli_main(["repair", str(bad_file), "--prompt"])
    assert rc_bad == 1
    prompt_out = capsys.readouterr().out
    assert "signature -> Callout(" in prompt_out


def test_auto_repair_synthesizes_missing_root_statement() -> None:
    broken = 'card = Card([CardHeader("Sales", "Q4")])\n'
    res = auto_repair_program(broken, library=openui_library)
    assert res["patch"] == "root = Stack([card])"
    assert res["remainingErrors"] == []
    assert "root = Stack([card])" in res["repaired"]
    assert res["healedCount"] >= 1

    stack_missing_root = 'main = Stack([Card([CardHeader("OK")])])\n'
    res2 = auto_repair_program(stack_missing_root, library=openui_library)
    assert res2["patch"] == "root = main"
    assert res2["remainingErrors"] == []

    # Combined typo + missing root heals cleanly in a single pass
    both = 'mix = PyeChart(["A", "B"], [10, 20], "donut")\n'
    res3 = auto_repair_program(both, library=openui_library)
    assert res3["remainingErrors"] == []
    assert "PieChart(" in res3["repaired"]
    assert "root = Stack([mix])" in res3["repaired"]
