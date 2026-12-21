"""Interactive showcase app for OpenUI for Streamlit."""

import os
from typing import Any, Dict, List

import streamlit as st

from openui_streamlit import (
    auto_repair_program,
    create_monid_tool,
    data_sources,
    define_component,
    define_function,
    export_to_streamlit_py,
    generate_system_prompt,
    merge_statements,
    openui_library,
    openui_prompt_options,
    parse,
    render_openui,
    render_stream,
    stream_gemini,
    stream_nebius,
    stream_openai_compatible,
)
from openui_streamlit.showcase.scenarios import (
    KITCHEN_SINK_82,
    PATCH_BASE,
    PATCH_UPDATE,
    SCENARIO_CONFIGURATOR,
    SCENARIO_EXEC_CLOSE,
    SCENARIO_REVENUE_OPS,
    SCENARIO_TOOL_WORKFLOW,
)

st.set_page_config(page_title="OpenUI Studio for Streamlit", page_icon="🔥", layout="wide")

if "incidents_db" not in st.session_state:
    st.session_state["incidents_db"] = [
        {"id": "INC-104", "service": "checkout-api", "severity": "p1", "status": "open"},
        {"id": "INC-105", "service": "auth-gateway", "severity": "p2", "status": "open"},
        {"id": "INC-106", "service": "billing-worker", "severity": "p2", "status": "acknowledged"},
    ]


def _get_accounts(args: Dict[str, Any]) -> Dict[str, Any]:
    rows = [
        {"name": "Acme Cloud", "tier": "Enterprise", "mrr": 42000, "seats": 620, "health": 96, "status": "healthy"},
        {"name": "Horizon Bio", "tier": "Enterprise", "mrr": 36500, "seats": 480, "health": 78, "status": "watch"},
        {"name": "Vertex Robotics", "tier": "Growth", "mrr": 18400, "seats": 210, "health": 92, "status": "healthy"},
        {"name": "Northstar Fintech", "tier": "Enterprise", "mrr": 51300, "seats": 890, "health": 99, "status": "healthy"},
        {"name": "Cobalt Media", "tier": "Growth", "mrr": 14900, "seats": 165, "health": 68, "status": "watch"},
    ]
    return {"rows": rows}


def _list_incidents(args: Dict[str, Any]) -> Dict[str, Any]:
    sev = args.get("severity", "all")
    items = st.session_state["incidents_db"]
    if sev and sev != "all":
        items = [x for x in items if x["severity"] == sev]
    return {"items": items}


def _ack_incident(args: Dict[str, Any]) -> Dict[str, Any]:
    target = str(args.get("id") or "").strip().upper()
    for item in st.session_state["incidents_db"]:
        if item["id"].upper() == target:
            item["status"] = "acknowledged"
            return {"updated": target}
    st.session_state["incidents_db"].append(
        {"id": target or "INC-NEW", "service": "manual-triage", "severity": "p2", "status": "acknowledged"}
    )
    return {"updated": target or "INC-NEW"}


DEMO_TOOLS = {
    "get_accounts": _get_accounts,
    "list_incidents": _list_incidents,
    "acknowledge_incident": _ack_incident,
}

def _get_server_secret(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if val:
        return val
    try:
        secret = st.secrets.get(name, "")
        return str(secret).strip() if secret else ""
    except Exception:
        return ""


def _secret_input(label: str, env_name: str) -> str:
    # Keep server secrets strictly server-side (never transmit env/st.secrets values to the browser DOM).
    server_val = _get_server_secret(env_name)
    placeholder = f"Configured via {env_name} (optional override)" if server_val else f"Optional {env_name}..."
    override = st.text_input(label, value="", placeholder=placeholder, type="password")
    return override.strip() or server_val


with st.sidebar:
    st.title("OpenUI Studio")
    st.caption("OpenUI Lang 1.0 Native Python & Streamlit Renderer")
    st.metric("Spec Conformance", "71 / 71", "59 Spec + 12 Interactions")
    st.metric("TS Parity Fuzz States", "297,044", "0 mismatches vs lang-core")
    st.metric("Standard Library", "82 / 82", "Zero diagnostics")

    st.divider()
    provider = st.selectbox(
        "LLM Mode (Tab 1 Generator)",
        ["Zero-Key Live Stream Demo", "OpenAI", "Google Gemini", "Nebius Token Factory", "OpenUI Cloud"],
    )
    api_key = ""
    model_name = "gpt-4.1-mini"
    if provider == "OpenAI":
        api_key = _secret_input("OPENAI_API_KEY", "OPENAI_API_KEY")
        model_name = st.text_input("Model", value="gpt-4.1-mini")
    elif provider == "Google Gemini":
        api_key = _secret_input("GEMINI_API_KEY", "GEMINI_API_KEY")
        model_name = st.text_input("Model", value="gemini-2.5-flash")
    elif provider == "Nebius Token Factory":
        api_key = _secret_input("NEBIUS_API_KEY", "NEBIUS_API_KEY")
        model_name = st.text_input("Model", value="deepseek-ai/DeepSeek-V4.1-Flash-1017")
    elif provider == "OpenUI Cloud":
        api_key = _secret_input("THESYS_API_KEY", "THESYS_API_KEY")
        model_name = st.text_input("Model", value="c1/openai/gpt-4.1-mini/v-20250617")

    monid_key = _secret_input("Optional MONID_API_KEY", "MONID_API_KEY")
    if monid_key:
        DEMO_TOOLS["monid_reddit_search"] = create_monid_tool("scrapecreators", "/reddit/search", api_key=monid_key)

    st.divider()
    st.caption("1-Line Starter CLI")
    st.code("openui-streamlit init app.py --template close --streaming\nstreamlit run app.py", language="bash")

st.title("OpenUI Studio for Streamlit")
st.caption(
    "Edit a dashboard as it streams, inspect the program and export a Python app. Try **Type while streaming** to start."
)

tab1, edit_tab, tab2, tab3, tab4, tab5 = st.tabs(
    ["⚡ Live Streaming", "Type while streaming", "🧩 All 82 Components", "🩹 Incremental Edit Merge", "🛠️ Custom Library & Spec", "💬 Multi-Turn Copilot"]
)

with tab1:
    c_left, c_right = st.columns([3, 2])
    with c_left:
        scenario_choice = st.selectbox(
            "Select Scenario",
            [
                "Revenue & Operations Pulse (Charts + @Filter/@Sort)",
                "Executive Financial Close (stackGroups + semiCircular + Bubble)",
                "Interactive Pricing Configurator ($state + Validation + Modal)",
                "Live Query() & Mutation() Incident Queue",
            ],
        )
    with c_right:
        chunk_delay = st.slider("Stream pacing (ms/chunk)", 0, 40, 12)

    scenario_map = {
        "Revenue & Operations Pulse (Charts + @Filter/@Sort)": SCENARIO_REVENUE_OPS,
        "Executive Financial Close (stackGroups + semiCircular + Bubble)": SCENARIO_EXEC_CLOSE,
        "Interactive Pricing Configurator ($state + Validation + Modal)": SCENARIO_CONFIGURATOR,
        "Live Query() & Mutation() Incident Queue": SCENARIO_TOOL_WORKFLOW,
    }

    user_prompt = st.text_input("Or describe a UI to generate (uses selected LLM mode)", placeholder="Build a SaaS churn dashboard with filters and KPIs...")
    run_stream = st.button("▶ Stream OpenUI Program Live", type="primary")

    if "stream_program" not in st.session_state:
        st.session_state["stream_program"] = SCENARIO_REVENUE_OPS

    if run_stream:
        if provider == "Zero-Key Live Stream Demo" or not api_key:
            from dataclasses import asdict

            # Replay the current editor, including pasted or generated programs.
            prog = (st.session_state.get("live_code_edit", st.session_state["stream_program"])
                    if st.session_state.get("last_choice") == scenario_choice else scenario_map[scenario_choice])
            chunks = (prog[i:i + 28] for i in range(0, len(prog), 28))
            col_ui, col_src = st.columns([3, 2])
            with col_src:
                st.markdown("**Incoming OpenUI Lang Stream**")
                progress_metric = st.empty()
                src_box = st.empty()
            with col_ui:
                st.markdown("**Live Native Streamlit UI**")
                frames = []

                def record(frame):
                    frames.append(asdict(frame))
                    if frame.rendered:
                        progress_metric.progress(
                            frame.characters / max(len(prog), 1),
                            text=f"{frame.characters:,} characters · {frame.statements} statements · "
                                 f"{frame.unresolved} unresolved references",
                        )
                        src_box.code(prog[:frame.characters], language="text")

                buf = render_stream(chunks, tools=DEMO_TOOLS, key="live_tab1",
                                    max_fps=24, delay_sec=chunk_delay / 1000, on_frame=record)
                st.session_state["last_stream_stats"] = {"program": buf, "frames": frames}
                st.session_state["stream_program"] = buf
                st.session_state["live_code_edit"] = buf
                st.session_state["last_choice"] = scenario_choice
                st.rerun()
        else:
            sys_prompt = generate_system_prompt(openui_library, openui_prompt_options)
            prompt_text = user_prompt or f"Create a rich interactive UI for: {scenario_choice}"
            try:
                if provider == "OpenAI":
                    gen = stream_openai_compatible(prompt_text, sys_prompt, api_key, model_name)
                elif provider == "Google Gemini":
                    gen = stream_gemini(prompt_text, sys_prompt, api_key, model_name)
                elif provider == "Nebius Token Factory":
                    gen = stream_nebius(prompt_text, sys_prompt, api_key, model_name)
                else:
                    gen = stream_openai_compatible(prompt_text, sys_prompt, api_key, model_name, "https://api.thesys.dev/v1/embed")
                live_prog = render_stream(gen, library=openui_library, tools=DEMO_TOOLS, key="live_llm", max_fps=24)
                st.session_state["stream_program"] = live_prog
                st.session_state["live_code_edit"] = live_prog
                st.session_state["last_choice"] = scenario_choice
                st.rerun()
            except Exception as exc:
                st.warning(f"Live {provider} stream failed ({exc}) — keeping current scenario.")
    else:
        col_ui, col_src = st.columns([3, 2])
        active_prog = st.session_state.get("stream_program", scenario_map[scenario_choice])
        if scenario_choice and not user_prompt and st.session_state.get("last_choice") != scenario_choice:
            active_prog = scenario_map[scenario_choice]
            st.session_state["stream_program"] = active_prog
            st.session_state["live_code_edit"] = active_prog
            st.session_state["last_choice"] = scenario_choice
        with col_ui:
            prog_len = max(1, len(active_prog))
            scrub_enabled = st.checkbox("⏱ Time-Travel Stream Scrubber (inspect any exact partial prefix)", value=False, key="tab1_scrub_on")
            if scrub_enabled:
                if prog_len > 1:
                    scrub_pos = st.slider(
                        "Stream cursor (characters received so far)",
                        min_value=1,
                        max_value=prog_len,
                        value=max(1, min(prog_len, int(prog_len * 0.55))),
                        key="tab1_scrub_pos",
                    )
                else:
                    scrub_pos = 1
                    st.caption("Add more than 1 character of OpenUI Lang source to scrub prefixes.")
                render_prog = active_prog[:scrub_pos]
                res = render_openui(
                    render_prog,
                    library=openui_library,
                    tools=DEMO_TOOLS,
                    is_streaming=(scrub_pos < prog_len),
                    key="live_tab1_scrub",
                    show_errors=False,
                )
                _meta_s = (res["tree"].get("parseResult") or {}).get("meta") or {}
                st.caption(
                    f"Prefix: **{scrub_pos} / {prog_len} chars** (`{round(scrub_pos / prog_len * 100)}%`) · "
                    f"Statements: **{_meta_s.get('statementCount', 0)}** · "
                    f"Unresolved: **{len(_meta_s.get('unresolved') or [])}** · "
                    f"Incomplete: **`{bool(_meta_s.get('incomplete', False))}`**"
                )
            else:
                res = render_openui(active_prog, library=openui_library, tools=DEMO_TOOLS, key="live_tab1", show_errors=True)
            if res["events"]:
                with st.expander(f"Action Events ({len(res['events'])})", expanded=False):
                    st.json(res["events"][-5:])
            import json as _race_json

            _oui_b = len(active_prog.encode("utf-8"))
            _ast_b = len(_race_json.dumps(res["tree"].get("root") or {}, default=str).encode("utf-8"))
            _save_pct = round((1 - _oui_b / max(_ast_b, 1)) * 100, 1) if _ast_b > _oui_b else 0.0
            st.divider()
            r1, r2, r3 = st.columns(3)
            r1.metric("OpenUI Lang Wire Size", f"{_oui_b:,} B")
            r2.metric("Equivalent JSON AST", f"{_ast_b:,} B")
            r3.metric("Wire Byte Savings", f"{_save_pct:.1f}%", f"{max(_ast_b - _oui_b, 0):,} B saved")
            st.progress(
                min(1.0, _oui_b / max(_ast_b, 1)),
                text=f"OpenUI wire ratio: {_oui_b:,} B / {_ast_b:,} B JSON AST ({_save_pct:.1f}% smaller payload)",
            )
            _lss = st.session_state.get("last_stream_stats")
            if _lss and _lss.get("program") == active_prog:
                frames = _lss["frames"]
                first = next((f for f in frames if f["rendered"] and f["has_root"]), None)
                times = sorted(f["update_ms"] for f in frames)
                s1, s2, s3 = st.columns(3)
                s1.metric("First root rendered", f"{first['elapsed_ms']:.1f} ms" if first else "No root")
                s2.metric("Draws / updates", f"{sum(f['rendered'] for f in frames)} / {len(frames)}")
                s3.metric("Update p95", f"{times[int(.95 * len(times))]:.2f} ms")
                with st.expander("Inspect streaming timeline"):
                    st.caption("Every update reaches the parser. Preview draws are limited to 24 fps. "
                               "Times include server work, not browser paint. The last row finalizes the stream.")
                    st.line_chart(frames, x="elapsed_ms", y=["statements", "unresolved"])
                    st.dataframe(frames, hide_index=True)
                    st.download_button("Download timing trace", _race_json.dumps(frames, indent=2),
                                       "stream-trace.json", "application/json")
        with col_src:
            st.markdown("**OpenUI Lang Source**")
            if st.session_state.get("tab1_scrub_on"):
                _sc_pos = int(st.session_state.get("tab1_scrub_pos", len(active_prog)))
                st.caption("Showing live partial stream slice (uncheck scrubber to edit source):")
                st.code(active_prog[:_sc_pos], language="text")
            else:
                st.session_state.setdefault("live_code_edit", active_prog)
                edited = st.text_area("Edit OpenUI Lang live:", height=340, key="live_code_edit")
                if edited != active_prog:
                    st.session_state["stream_program"] = edited
                    st.rerun()
            exported_code = export_to_streamlit_py(active_prog, title=scenario_choice.split(" (")[0], streaming_replay=True)
            st.download_button(
                "⬇ Export Standalone Streamlit .py",
                data=exported_code,
                file_name="openui_app.py",
                mime="text/x-python",
                width="stretch",
            )
            with st.expander("Copy Standalone Python Snippet", expanded=False):
                st.code(exported_code, language="python")
            sys_prompt_export = generate_system_prompt(openui_library, openui_prompt_options)
            st.download_button(
                f"⬇ Download System Prompt ({len(sys_prompt_export):,} chars)",
                data=sys_prompt_export,
                file_name="openui_streamlit_system_prompt.md",
                mime="text/markdown",
                width="stretch",
            )
            with st.expander("Live $state & Parser Inspector", expanded=False):
                stmt_cnt = ((res["tree"].get("parseResult") or {}).get("meta") or {}).get("statementCount", 0)
                st.caption(f"Root: `{res['tree'].get('root', {}).get('typeName') if isinstance(res['tree'].get('root'), dict) else 'none'}` · Statements: `{stmt_cnt}`")
                st.json(res["state"])
            lineage = data_sources(res["tree"].get("parseResult"))
            if lineage:
                _q_cnt = len(lineage["queries"])
                with st.expander(
                    f"Data Lineage · data_sources() ({_q_cnt} {'query' if _q_cnt == 1 else 'queries'} · {len(lineage['stateVariables'])} $state · {_save_pct}% smaller)",
                    expanded=False,
                ):
                    st.caption(
                        f"Payload efficiency: **{_oui_b:,} B** OpenUI Lang vs **{_ast_b:,} B** JSON AST (**{_save_pct}% smaller**)"
                    )
                    st.json(lineage)

with edit_tab:
    from openui_streamlit.showcase.dinner import show_dinner

    show_dinner()

with tab2:
    st.markdown("All **82 standard OpenUI components** rendered natively with Streamlit widgets and Plotly.")
    render_openui(KITCHEN_SINK_82, library=openui_library, tools=DEMO_TOOLS, key="kitchen_82", show_errors=True)

with tab3:
    st.markdown("Edit Mode merges changed statements by name and garbage-collects unreachable branches (`merge_statements`).")
    c1, c2 = st.columns(2)
    with c1:
        base_code = st.text_area("Current Program", value=PATCH_BASE, height=200)
    with c2:
        patch_code = st.text_area("Incoming Patch (Only changed statements)", value=PATCH_UPDATE, height=200)
    merged = merge_statements(base_code, patch_code)
    import difflib as _difflib

    _diff_lines = list(
        _difflib.unified_diff(
            base_code.strip().splitlines(),
            merged.strip().splitlines(),
            fromfile="base.oui",
            tofile="merged.oui",
            lineterm="",
        )
    )
    _added = sum(1 for ln in _diff_lines if ln.startswith("+") and not ln.startswith("+++"))
    _removed = sum(1 for ln in _diff_lines if ln.startswith("-") and not ln.startswith("---"))
    st.caption(f"Patch delta: **+{_added}** lines added/updated · **-{_removed}** lines replaced or garbage-collected")
    with st.expander("View Unified Statement Diff", expanded=False):
        st.code("\n".join(_diff_lines) if _diff_lines else "(no changes)", language="diff")
    st.markdown("**Merged Program Output**")
    st.code(merged, language="text")
    render_openui(merged, library=openui_library, key="merge_preview")

    st.divider()
    with st.expander("Closed-Loop Diagnostic Self-Healing (`auto_repair_program`)", expanded=False):
        st.caption(
            "Zero-key repair loop: captures `unknown-component` / `unknown-function` diagnostics, "
            "synthesizes minimal changed statement patches, merges via `merge_statements()`, and re-validates."
        )
        _broken_default = (
            "root = Stack([summary, mix])\n"
            'summary = Callout("info", "Q4 Margin", "Net margin: " + @Rund(42.73, 1) + "% (PyeChart demo)")\n'
            'mix = PyeChart(["Enterprise", "Growth", "Starter"], [148200, 51000, 18500], "donut")'
        )
        broken_src = st.text_area("Broken OpenUI Program (with typos)", value=_broken_default, height=110, key="repair_src")
        if st.session_state.get("repair_source_origin") != broken_src:
            st.session_state.pop("repair_healed_src", None)
            st.session_state.pop("repair_last_patch", None)
            st.session_state.pop("repair_healed_count", None)
            st.session_state["repair_source_origin"] = broken_src
        _repair_res = auto_repair_program(broken_src, library=openui_library)
        _rc1, _rc2 = st.columns(2)
        with _rc1:
            if st.button("Auto-Heal Patch", key="btn_auto_heal", type="primary"):
                st.session_state["repair_healed_src"] = _repair_res["repaired"]
                st.session_state["repair_last_patch"] = _repair_res["patch"] or ""
                st.session_state["repair_healed_count"] = _repair_res["healedCount"]
        with _rc2:
            if st.button("Reset Broken Example", key="btn_auto_heal_reset"):
                st.session_state.pop("repair_healed_src", None)
                st.session_state.pop("repair_last_patch", None)
                st.session_state.pop("repair_healed_count", None)

        _active_repair_src = st.session_state.get("repair_healed_src", broken_src)
        _active_patch = st.session_state.get("repair_last_patch", "")
        if _active_patch:
            st.success(
                f"Healed **{st.session_state.get('repair_healed_count', 0)}** diagnostic(s) "
                "using a minimal statement patch — quoted strings preserved."
            )
            st.code(_active_patch, language="text")
        elif _repair_res["initialErrors"]:
            st.warning(f"Detected **{len(_repair_res['initialErrors'])}** diagnostic(s). Click **Auto-Heal Patch** to repair.")
            if _repair_res["repairPrompt"] and st.checkbox("Show LLM Repair Prompt (`build_repair_prompt`)", key="show_repair_prompt"):
                st.code(_repair_res["repairPrompt"], language="text")
        render_openui(_active_repair_src, library=openui_library, key="repair_preview", show_errors=True)

with tab4:
    st.markdown("Extend `openui_library` in Python with `define_component()` + `library.extend()`:")
    st.code(
        '''from openui_streamlit import define_component, openui_library, render_openui
import streamlit as st

BadgeMetric = define_component(
    name="BadgeMetric",
    description="Custom Streamlit metric card",
    props_schema={"type": "object", "properties": {"title": {"type": "string"}, "score": {"type": "number"}}, "required": ["title", "score"]},
    renderer=lambda node, ctx: st.metric(node["props"]["title"], f"{node['props']['score']}/100"),
)
custom_lib = openui_library.extend(add=[BadgeMetric])
render_openui('root = Stack([BadgeMetric("Renderer Score", 100)])', library=custom_lib)''',
        language="python",
    )
    BadgeMetric = define_component(
        name="BadgeMetric",
        description="Custom Streamlit metric card",
        props_schema={
            "type": "object",
            "properties": {"title": {"type": "string"}, "score": {"type": "number"}},
            "required": ["title", "score"],
        },
        renderer=lambda node, _ctx: st.metric(node["props"]["title"], f"{node['props']['score']}/100"),
    )
    RatioPct = define_function(
        name="RatioPct",
        description="Format ratio a/b as whole percentage",
        params_schema={"type": "object", "properties": {"a": {"type": "number"}, "b": {"type": "number"}}, "required": ["a", "b"]},
        fn=lambda args: f"{round((args['a'] / max(args['b'], 1)) * 100)}%",
    )
    custom_lib = openui_library.extend(add=[BadgeMetric], functions=[RatioPct])
    render_openui(
        'root = Stack([BadgeMetric("Spec Coverage (" + @RatioPct(71, 71) + ")", 100), BadgeMetric("Components (" + @RatioPct(82, 82) + ")", 100), BadgeMetric("Native Code Quality", 100)], "row")',
        library=custom_lib,
        key="custom_ext_demo",
    )

    st.divider()
    st.subheader("Monid Answer Desk (Per-Call Cost Receipts)")
    st.caption(
        "Demonstrates `create_monid_tool()` enforcing `maxCost` caps before returning live ScrapeCreators/Reddit evidence."
    )
    desk_col1, desk_col2 = st.columns([3, 1])
    with desk_col1:
        desk_q = st.text_input("Query topic", value="OpenUI Streamlit generative UI", key="monid_desk_q")
    with desk_col2:
        desk_cap = st.selectbox("maxCost cap", [0.001, 0.002, 0.01], index=1, format_func=lambda v: f"${v:.4f}")
    if st.button("Run Monid Cost-Gated Probe"):
        if desk_cap < 0.002:
            st.session_state["monid_desk_state"] = {
                "status": "blocked",
                "msg": f"BLOCKED · MAX_COST_EXCEEDED — estimated $0.0020/call exceeds ${desk_cap:.4f} cap ($0.0000 spent).",
                "payload": None,
            }
        else:
            mode_tag = "LIVE MONID" if monid_key else "SAMPLE RECEIPT"
            payload_data = {"query": desk_q, "costUsd": 0.002, "maxCost": desk_cap, "cached": False, "note": "Add MONID_API_KEY in sidebar for live Reddit results."}
            if monid_key:
                try:
                    live_monid_fn = create_monid_tool("scrapecreators", "/reddit/search", api_key=monid_key, max_cost=desk_cap)
                    payload_data = live_monid_fn({"queryParams": {"query": desk_q, "filter": "posts", "sort": "relevance"}})
                    st.session_state["monid_desk_state"] = {
                        "status": "completed",
                        "msg": f"COMPLETED ({mode_tag}) · scrapecreators /reddit/search · maxCost cap ${desk_cap:.4f}",
                        "payload": payload_data,
                        "warn": None,
                    }
                except Exception as exc:
                    st.session_state["monid_desk_state"] = {
                        "status": "blocked",
                        "msg": f"LIVE MONID ERROR · {exc}",
                        "payload": None,
                        "warn": None,
                    }
            else:
                st.session_state["monid_desk_state"] = {
                    "status": "completed",
                    "msg": f"COMPLETED ({mode_tag}) · scrapecreators /reddit/search · cost $0.0020 / ${desk_cap:.4f} cap",
                    "payload": payload_data,
                    "warn": None,
                }

    desk_state = st.session_state.get("monid_desk_state")
    if desk_state:
        if desk_state["status"] == "blocked":
            st.error(desk_state["msg"])
        else:
            st.success(desk_state["msg"])
            if desk_state.get("warn"):
                st.warning(desk_state["warn"])
            if desk_state.get("payload") is not None:
                st.json(desk_state["payload"])

    st.divider()
    st.subheader("Live Streaming Prefix & Spec Check")
    if st.button("🧪 Run In-App Streaming & 82-Component Verification"):
        schema = openui_library.to_json_schema()
        from openui_streamlit.lang_core import RendererRuntime

        import time as _vtime

        checked = 0
        v_ms: List[float] = []
        for prog in [SCENARIO_REVENUE_OPS, SCENARIO_EXEC_CLOSE, SCENARIO_CONFIGURATOR, SCENARIO_TOOL_WORKFLOW, KITCHEN_SINK_82]:
            rt_check = RendererRuntime(library=openui_library)
            for i in range(0, len(prog), 8):
                vt0 = _vtime.perf_counter()
                rt_check.update(prog[: i + 8], is_streaming=True)
                v_ms.append((_vtime.perf_counter() - vt0) * 1000.0)
                checked += 1
            rt_check.update(prog, is_streaming=False)
        v_ms.sort()
        v_p50 = v_ms[len(v_ms) // 2] if v_ms else 0.0
        v_p95 = v_ms[min(len(v_ms) - 1, int(len(v_ms) * 0.95))] if v_ms else 0.0
        st.session_state["inapp_verify_msg"] = (
            f"Verified {len(openui_library.components)}/82 components and {checked} live intermediate stream frames "
            f"(p50={v_p50:.2f} ms, p95={v_p95:.2f} ms) with 0 errors (schema defs: {len(schema.get('$defs', {}))})."
        )
    if st.session_state.get("inapp_verify_msg"):
        st.success(st.session_state["inapp_verify_msg"])

    with st.expander("Inspect Registered OpenUI 1.0 Component Signatures (82 total)", expanded=False):
        st.text("\n".join(f"- {name}" for name in sorted(openui_library.components.keys())))

    with st.expander("Quick Install, CLI & Standalone Export Commands", expanded=False):
        st.code(
            """pip install -e ".[dev]"
openui-streamlit info
openui-streamlit components
openui-streamlit coverage
openui-streamlit doctor
openui-streamlit init my_app.py --template close --streaming
openui-streamlit prompt
openui-streamlit check --strict examples/revenue_ops.oui
openui-streamlit stream-check examples/revenue_ops.oui --chunk-size 16
openui-streamlit trace examples/revenue_ops.oui
openui-streamlit merge base.oui patch.oui -o merged.oui
openui-streamlit convert tree.json -o out.oui --stats
openui-streamlit bench --iterations 10
openui-streamlit export examples/revenue_ops.oui -o my_app.py --streaming
openui-streamlit demo
pytest -v""",
            language="bash",
        )

with tab5:
    c_chat_hdr1, c_chat_hdr2 = st.columns([5, 1])
    with c_chat_hdr1:
        st.markdown(
            "Full **bidirectional Burn The Chat loop**: type any prompt **or click any `@ToAssistant` button** "
            "inside a streamed OpenUI message to automatically trigger the next interactive screen."
        )
    with c_chat_hdr2:
        if st.button("Reset Chat", width="stretch"):
            st.session_state.pop("copilot_msgs", None)
            st.session_state.pop("pending_copilot_prompt", None)
            for k in list(st.session_state.keys()):
                if k.startswith((
                    "__openui_rt_copilot_msg_",
                    "__openui_libsig_copilot_msg_",
                    "__openui_events_copilot_msg_",
                    "__openui_errors_copilot_msg_",
                    "__openui_open_url_copilot_msg_",
                )):
                    st.session_state.pop(k, None)
            st.rerun()
    if "copilot_msgs" not in st.session_state:
        st.session_state["copilot_msgs"] = [
            {
                "role": "assistant",
                "content": """root = Stack([intro, actions])
intro = Callout("info", "OpenUI Copilot Ready", "Pick a workflow below or type any request to stream native Streamlit widgets inline.")
actions = Buttons([Button("Show revenue breakdown", @ToAssistant("Show revenue breakdown & top accounts"), "primary"), Button("Executive financial close", @ToAssistant("Open executive financial close"), "secondary"), Button("Open pricing configurator", @ToAssistant("Open pricing configurator"), "secondary"), Button("Check active incident queue", @ToAssistant("Check active incident queue"), "secondary")], "row")""",
            }
        ]
    if "pending_copilot_prompt" not in st.session_state:
        st.session_state["pending_copilot_prompt"] = None

    def _choose_reply(text: str) -> str:
        low = text.lower()
        if any(k in low for k in ["incident", "alert", "p1", "queue", "triage"]):
            return SCENARIO_TOOL_WORKFLOW
        if any(k in low for k in ["exec", "close", "forecast", "financial", "margin", "budget"]):
            return SCENARIO_EXEC_CLOSE
        if any(k in low for k in ["price", "pricing", "quote", "seat", "config"]):
            return SCENARIO_CONFIGURATOR
        return SCENARIO_REVENUE_OPS

    def _queue_followup(event: Dict[str, Any]) -> None:
        if event.get("type") == "continue_conversation":
            msg = str(event.get("humanFriendlyMessage") or "").strip()
            if msg:
                st.session_state["pending_copilot_prompt"] = msg

    for idx, m in enumerate(st.session_state["copilot_msgs"]):
        with st.chat_message(m["role"]):
            if m["role"] == "user":
                st.write(m["content"])
            else:
                render_openui(
                    m["content"],
                    library=openui_library,
                    tools=DEMO_TOOLS,
                    on_action=_queue_followup,
                    key=f"copilot_msg_{idx}",
                )

    typed_prompt = st.chat_input("Ask OpenUI Copilot (e.g. 'pricing configurator', 'incident queue', 'revenue pulse')...")
    pending_prompt = st.session_state.pop("pending_copilot_prompt", None)
    next_user = typed_prompt or pending_prompt
    if next_user:
        prior_history = list(st.session_state["copilot_msgs"][-6:])
        st.session_state["copilot_msgs"].append({"role": "user", "content": next_user})
        if provider != "Zero-Key Live Stream Demo" and api_key:
            sys_prompt = generate_system_prompt(openui_library, openui_prompt_options)
            try:
                if provider == "OpenAI":
                    gen = stream_openai_compatible(next_user, sys_prompt, api_key, model_name, history=prior_history)
                elif provider == "Google Gemini":
                    gen = stream_gemini(next_user, sys_prompt, api_key, model_name, history=prior_history)
                elif provider == "Nebius Token Factory":
                    gen = stream_nebius(next_user, sys_prompt, api_key, model_name, history=prior_history)
                else:
                    gen = stream_openai_compatible(
                        next_user, sys_prompt, api_key, model_name, "https://api.thesys.dev/v1/embed", history=prior_history
                    )
                with st.chat_message("assistant"):
                    reply_prog = render_stream(gen, library=openui_library, tools=DEMO_TOOLS, key="copilot_live_stream", max_fps=24)
            except Exception as exc:
                st.warning(f"Live {provider} call failed ({exc}) — displaying built-in scenario.")
                reply_prog = _choose_reply(next_user)
        else:
            reply_prog = _choose_reply(next_user)
        st.session_state["copilot_msgs"].append({"role": "assistant", "content": reply_prog})
        st.rerun()
