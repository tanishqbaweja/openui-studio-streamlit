"""End-to-end Streamlit AppTest verification for all 82 components, streaming, forms, and interactions."""

from pathlib import Path
from streamlit.testing.v1 import AppTest

from openui_streamlit import (
    define_component,
    define_function,
    generate_system_prompt,
    openui_library,
    openui_prompt_options,
)


def test_demo_app_boots_cleanly() -> None:
    app_path = str(Path(__file__).resolve().parent.parent / "demo" / "app.py")
    at = AppTest.from_file(app_path, default_timeout=15)
    at.run()
    assert not at.exception
    assert len(at.tabs) >= 4


def test_all_82_components_and_interactions_via_apptest() -> None:
    def script() -> None:
        import streamlit as st
        from openui_streamlit import openui_library, render_openui
        from demo.scenarios import KITCHEN_SINK_82

        if "actions_log" not in st.session_state:
            st.session_state["actions_log"] = []

        render_openui(
            KITCHEN_SINK_82,
            library=openui_library,
            on_action=lambda e: st.session_state["actions_log"].append(e),
            key="ks",
            show_errors=True,
        )

    at = AppTest.from_function(script, default_timeout=15)
    at.run()
    assert not at.exception
    assert len(at.dataframe) >= 1


def test_reactive_binding_and_form_validation_via_apptest() -> None:
    def script() -> None:
        import streamlit as st
        from openui_streamlit import openui_library, render_openui

        if "events" not in st.session_state:
            st.session_state["events"] = []

        prog = "\n".join([
            '$query = "initial"',
            "root = Stack([out, frm])",
            'out = TextContent("Echo: " + $query, "default")',
            'frm = Form("signup", Buttons([submitBtn]), [emailCtrl])',
            'emailCtrl = FormControl("Email", Input("email", "you@co.com", "email", {required: true, email: true}, $query))',
            'submitBtn = Button("Send", @ToAssistant("Submitted"), "primary")',
        ])
        res = render_openui(
            prog,
            library=openui_library,
            on_action=lambda e: st.session_state["events"].append(e),
            key="frm_test",
        )
        st.session_state["last_state"] = res["state"]

    at = AppTest.from_function(script, default_timeout=15)
    at.run()
    assert not at.exception
    assert any("Echo: initial" in m.value for m in at.markdown)

    # Invalid email blocks form submission and shows validation error
    at.button[0].click().run()
    assert not at.exception
    assert len(at.error) >= 1
    assert len(at.session_state["events"]) == 0

    # Valid email updates $query reactively and lets form submit
    at.text_input[0].input("alice@example.com").run()
    assert any("Echo: alice@example.com" in m.value for m in at.markdown)
    at.button[0].click().run()
    assert not at.exception
    assert len(at.session_state["events"]) == 1
    assert at.session_state["events"][0]["type"] == "continue_conversation"
    assert at.session_state["events"][0]["formName"] == "signup"


def test_streaming_and_library_extend_via_apptest() -> None:
    def script() -> None:
        import streamlit as st
        from openui_streamlit import define_component, define_function, openui_library, render_stream

        Badge = define_component(
            name="Badge",
            description="Metric badge",
            props_schema={"type": "object", "properties": {"title": {"type": "string"}, "val": {"type": "string"}}, "required": ["title", "val"]},
            renderer=lambda node, _ctx: st.metric(node["props"]["title"], node["props"]["val"]),
        )
        Pct = define_function(
            name="Pct",
            description="Percentage",
            params_schema={"type": "object", "properties": {"a": {"type": "number"}, "b": {"type": "number"}}, "required": ["a", "b"]},
            fn=lambda args: f"{round(args['a'] / args['b'] * 100)}%",
        )
        lib = openui_library.extend(add=[Badge], functions=[Pct])
        prog = 'root = Stack([Badge("Pass Rate", @Pct(71, 71))])'
        chunks = [prog[i : i + 10] for i in range(0, len(prog), 10)]
        render_stream(chunks, library=lib, key="stream_test")

    at = AppTest.from_function(script, default_timeout=15)
    at.run()
    assert not at.exception
    assert at.metric[0].label == "Pass Rate"
    assert at.metric[0].value == "100%"


def test_streaming_edge_cases_forms_and_data_display_via_apptest() -> None:
    def script() -> None:
        from openui_streamlit.renderers.context import RenderContext
        from openui_streamlit.renderers.data_display import (
            render_composite_card_item,
            render_context_card_block,
            render_editable_table,
            render_section_block,
            render_table,
        )
        from openui_streamlit.renderers.forms import (
            render_checkbox_group,
            render_chips,
            render_date_picker,
            render_form,
            render_radio_group,
            render_select,
            render_slider,
            render_switch_group,
            render_text_area,
        )
        from openui_streamlit.lang_core import RendererRuntime
        from openui_streamlit.standard_library import openui_library

        rt = RendererRuntime(library=openui_library)
        ctx = RenderContext(runtime=rt, key_prefix="edge")

        # Forms: min == max, min > max, negative step, invalid default, non-list children, invalid date range
        render_form({"typeName": "Form", "props": {"name": "f", "fields": "not-a-list"}}, ctx)
        render_text_area({"typeName": "TextArea", "props": {"name": "ta", "rows": "bad"}}, ctx)
        render_select({"typeName": "Select", "props": {"name": "sel", "items": [None, {"props": "bad"}]}}, ctx)
        render_date_picker({"typeName": "DatePicker", "props": {"name": "dp", "mode": "range", "value": ["2026-12-01", "2026-12-10"]}}, ctx)
        render_date_picker({"typeName": "DatePicker", "props": {"name": "dp2", "mode": "range", "value": ["not-a-date"]}}, ctx)
        render_slider({"typeName": "Slider", "props": {"name": "eq", "min": 10, "max": 10, "defaultValue": ["bad"]}}, ctx)
        render_slider({"typeName": "Slider", "props": {"name": "inv", "min": 50, "max": 10, "step": -2, "defaultValue": [None]}}, ctx)
        render_checkbox_group({"typeName": "CheckBoxGroup", "props": {"name": "cb", "items": [{"props": None}]}}, ctx)
        render_radio_group({"typeName": "RadioGroup", "props": {"name": "rg", "items": [{"props": "bad"}]}}, ctx)
        render_switch_group({"typeName": "SwitchGroup", "props": {"name": "sw", "items": [{"props": {"name": "a", "label": "A", "description": 123}}]}}, ctx)
        render_chips({"typeName": "Chips", "props": {"name": "ch1", "type": "single", "defaultValue": "missing", "items": [{"typeName": "ChipItem", "props": {"value": "x", "label": "X"}}]}}, ctx)
        render_chips({"typeName": "Chips", "props": {"name": "ch2", "type": "multiple", "defaultValue": ["missing", "y"], "items": [{"typeName": "ChipItem", "props": {"value": "y", "label": "Y"}}]}}, ctx)

        # Data display: non-list props during partial streaming
        render_table({"typeName": "Table", "props": {"columns": "not-a-list"}}, ctx)
        render_table({"typeName": "Table", "props": {"columns": [{"props": "bad"}]}}, ctx)
        render_editable_table({"typeName": "EditableTable", "props": {"name": "et", "columns": [{"header": "A", "type": "select", "options": ["bad", {"value": "ok"}]}], "data": "bad"}}, ctx)
        render_section_block({"typeName": "SectionBlock", "props": {"items": {"a": 1}}}, ctx)
        render_context_card_block({"typeName": "ContextCardBlock", "props": {"items": "bad"}}, ctx)
        render_composite_card_item({"typeName": "CompositeCardItem", "props": {"body": {"x": 1}}}, ctx)

        # Content & layout: non-list items, non-numeric imageSize, signed trend value
        from openui_streamlit.renderers.content import render_image_gallery, render_image_text, render_metric_indicator
        from openui_streamlit.renderers.layout import render_accordion, render_steps, render_tabs

        render_image_gallery({"typeName": "ImageGallery", "props": {"images": "bad"}}, ctx)
        render_image_text({"typeName": "ImageText", "props": {"title": "Logo", "imageSize": "sm"}}, ctx)
        render_metric_indicator({"typeName": "MetricIndicatorInline", "props": {"value": "$10", "trend": {"direction": "down", "value": -4}}}, ctx)
        render_tabs({"typeName": "Tabs", "props": {"items": "bad"}}, ctx)
        render_accordion({"typeName": "Accordion", "props": {"items": [{"props": "bad"}]}}, ctx)
        render_steps({"typeName": "Steps", "props": {"items": {"a": 1}}}, ctx)

    at = AppTest.from_function(script, default_timeout=15)
    at.run()
    assert not at.exception
    assert not any("--4%" in m.value for m in at.markdown)


def test_prompt_generation_completeness() -> None:
    prompt = generate_system_prompt(openui_library, openui_prompt_options)
    for comp in ("Stack", "Card", "BarChart", "EditableTable", "Form", "Modal", "CompositeCardBlock"):
        assert comp in prompt


def test_on_error_callback_and_exec_close_scenario_via_apptest() -> None:
    def script() -> None:
        import streamlit as st
        from demo.scenarios import SCENARIO_EXEC_CLOSE
        from openui_streamlit import openui_library, render_openui

        seen = []
        res_ok = render_openui(SCENARIO_EXEC_CLOSE, library=openui_library, key="exec_close", show_errors=True)
        meta = (res_ok["tree"].get("parseResult") or {}).get("meta") or {}
        st.session_state["exec_errors"] = meta.get("errors") or []
        st.session_state["exec_root"] = (res_ok["tree"].get("root") or {}).get("typeName")

        # Trigger a parse validation error and verify on_error fires cleanly
        render_openui(
            "root = UnknownWidget(123)",
            library=openui_library,
            key="err_hook",
            on_error=lambda errs: seen.extend(errs),
        )
        st.session_state["hook_count"] = len(seen)

    at = AppTest.from_function(script, default_timeout=15)
    at.run()
    assert not at.exception
    assert at.session_state["exec_root"] == "Stack"
    assert at.session_state["exec_errors"] == []
    assert at.session_state["hook_count"] >= 1


def test_safe_image_src_and_malformed_validation_rules() -> None:
    from openui_streamlit.lang_core.validation import validate_field
    from openui_streamlit.renderers.context import is_safe_image_src

    assert is_safe_image_src("https://example.com/chart.png") == "https://example.com/chart.png"
    assert is_safe_image_src("http://example.com/a.jpg") == "http://example.com/a.jpg"
    assert is_safe_image_src("data:image/png;base64,iVBORw0KGgo=") == "data:image/png;base64,iVBORw0KGgo="

    for bad in (
        "/etc/passwd",
        r"C:\Windows\win.ini",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "data:image/svg+xml;base64,PHN2Zz4=",
        "https://example.com/a b.png",
        "",
        None,
        123,
    ):
        assert is_safe_image_src(bad) is None, f"should reject {bad!r}"

    # Malformed rule args must never raise ValueError/TypeError
    assert validate_field("5", [{"type": "min", "arg": "oops"}]) is None
    assert validate_field("5", [{"type": "max", "arg": True}]) is None
    assert validate_field("5", [{"type": "min", "arg": float("nan")}]) is None
    assert validate_field("abc", [{"type": "minLength", "arg": None}]) is None
    assert validate_field("abc", [{"type": "maxLength", "arg": False}]) is None
    assert validate_field("3", [{"type": "min", "arg": 5}]) is not None
    assert validate_field("a", [{"type": "minLength", "arg": 3}]) is not None

    def script() -> None:
        from openui_streamlit.lang_core import RendererRuntime
        from openui_streamlit.renderers.content import render_icon_text, render_image, render_image_block
        from openui_streamlit.renderers.context import RenderContext
        from openui_streamlit.renderers.data_display import render_context_card_item, render_list_block, render_tag, render_visual_card_item
        from openui_streamlit.renderers.forms import _safe_float, render_icon_button, render_option_cards
        from openui_streamlit.standard_library import openui_library

        assert _safe_float(True, 9.0) == 9.0
        assert _safe_float(False, 9.0) == 9.0
        ctx = RenderContext(runtime=RendererRuntime(library=openui_library), key_prefix="sec")
        render_image({"typeName": "Image", "props": {"src": "file:///etc/passwd", "alt": "blocked"}}, ctx)
        render_image_block({"typeName": "ImageBlock", "props": {"src": r"C:\Windows\win.ini", "alt": "blocked2"}}, ctx)
        render_icon_text({"typeName": "IconText", "props": {"icon": {"props": None}, "title": "Safe"}}, ctx)
        render_tag({"typeName": "Tag", "props": {"text": "OK", "icon": {"props": "bad"}}}, ctx)
        render_list_block({"typeName": "ListBlock", "props": {"items": [{"props": None}, {"props": {"title": "Item", "image": {"src": "/etc/passwd"}}}]}}, ctx)
        render_context_card_item({"typeName": "ContextCardItem", "props": {"bgImageSrc": "javascript:alert(1)", "title": "Card"}}, ctx)
        render_visual_card_item({"typeName": "VisualCardItem", "props": {"bgImageSrc": "data:image/svg+xml;base64,PHN2Zz4="}}, ctx)
        render_option_cards({"typeName": "OptionCards", "props": {"name": "oc", "items": [{"props": None}], "defaultValue": [{"unhashable": 1}]}}, ctx)
        render_icon_button({"typeName": "IconButton", "props": {"name": "ib", "icon": {"props": None}}}, ctx)

    at = AppTest.from_function(script, default_timeout=15)
    at.run()
    assert not at.exception
    assert any("blocked" in c.value for c in at.caption)
    assert any("blocked2" in c.value for c in at.caption)


def test_demo_app_switching_scenario_updates_editor_and_program() -> None:
    from demo.scenarios import SCENARIO_EXEC_CLOSE

    app_path = str(Path(__file__).resolve().parent.parent / "demo" / "app.py")
    at = AppTest.from_file(app_path, default_timeout=20)
    at.run()
    assert not at.exception

    scenario_box = next(sb for sb in at.selectbox if sb.label == "Select Scenario")
    scenario_box.select("Executive Financial Close (stackGroups + semiCircular + Bubble)").run()
    assert not at.exception
    assert at.session_state["stream_program"] == SCENARIO_EXEC_CLOSE
    assert at.session_state["live_code_edit"] == SCENARIO_EXEC_CLOSE


def test_demo_app_keeps_server_env_secrets_out_of_browser_widget_value(monkeypatch) -> None:
    monkeypatch.setenv("MONID_API_KEY", "monid-secret-never-send-to-client")
    monkeypatch.setenv("OPENAI_API_KEY", "openai-secret-never-send-to-client")
    app_path = str(Path(__file__).resolve().parent.parent / "demo" / "app.py")
    at = AppTest.from_file(app_path, default_timeout=20)
    at.run()
    assert not at.exception
    monid_input = next(ti for ti in at.text_input if ti.label == "Optional MONID_API_KEY")
    assert monid_input.value == ""
    assert "Configured via MONID_API_KEY" in (monid_input.placeholder or "")

    provider_box = next(sb for sb in at.selectbox if "LLM Mode" in sb.label)
    provider_box.select("OpenAI").run()
    assert not at.exception
    openai_input = next(ti for ti in at.text_input if ti.label == "OPENAI_API_KEY")
    assert openai_input.value == ""
    assert "Configured via OPENAI_API_KEY" in (openai_input.placeholder or "")


def test_throwing_custom_renderer_is_isolated_and_reported_to_on_error() -> None:
    def script() -> None:
        import streamlit as st
        from openui_streamlit import define_component, openui_library, render_openui

        def _boom(_node, _ctx):
            raise RuntimeError("widget boom")

        Boom = define_component(
            name="Boom",
            description="Always raises",
            props_schema={"type": "object", "properties": {}, "required": []},
            renderer=_boom,
        )
        lib = openui_library.extend(add=[Boom])
        seen = []
        res = render_openui(
            'root = Stack([Boom(), TextContent("Sibling survived", "small")])',
            library=lib,
            on_error=lambda errs: seen.extend(errs),
            key="boom_test",
            show_errors=True,
        )
        assert any(e.get("code") == "render-error" and "widget boom" in e.get("message", "") for e in res["errors"])
        assert any(e.get("code") == "render-error" for e in seen)
        st.caption("HOST_OK")

    at = AppTest.from_function(script, default_timeout=15)
    at.run()
    assert not at.exception
    assert any("Render error in Boom: widget boom" in w.value for w in at.warning)
    assert any("HOST_OK" in c.value for c in at.caption)


def test_burst_stream_preserves_callbacks_first_root_and_final_draw():
    def script():
        import streamlit as st
        from openui_streamlit import render_stream

        trace, seen = [], []
        source = 'root = Card([TextContent("Hello")])'
        result = render_stream(iter(source), max_fps=0.001, on_frame=trace.append,
                               on_chunk=lambda text, tree: seen.append(text))
        assert result == source
        assert len(seen) == len(trace) == len(source) + 1
        assert seen[-2:] == [source, source]
        assert next(frame for frame in trace if frame.has_root).rendered
        assert any(not frame.rendered for frame in trace)
        assert trace[-1].final and trace[-1].rendered and trace[-1].unresolved == 0
        assert trace[-1].characters == len(source)
        st.success("Trace verified")

    at = AppTest.from_function(script, default_timeout=15).run()
    assert not at.exception
    assert at.success[0].value == "Trace verified"


def test_stream_limit_and_empty_input():
    import pytest
    from openui_streamlit import render_stream

    for invalid in (0, -1, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="max_fps"):
            render_stream([], max_fps=invalid)

    def script():
        from openui_streamlit import render_stream

        trace = []
        assert render_stream([], max_fps=24, on_frame=trace.append) == ""
        assert len(trace) == 1 and trace[0].final and trace[0].rendered

    assert not AppTest.from_function(script).run().exception


def test_demo_replays_edited_source_and_exposes_trace():
    app_path = str(Path(__file__).resolve().parent.parent / "demo" / "app.py")
    at = AppTest.from_file(app_path, default_timeout=30).run()
    source = 'root = Card([TextContent("Edited program")])'
    at.text_area(key="live_code_edit").input(source).run()
    next(btn for btn in at.button if "Stream OpenUI Program Live" in btn.label).click().run()
    assert not at.exception
    assert at.session_state["stream_program"] == source
    assert at.session_state["last_stream_stats"]["frames"][-1]["characters"] == len(source)
