"""Command-line interface for OpenUI for Streamlit (`openui-streamlit`)."""

import argparse
import importlib.metadata
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

from .export import write_exported_app
from .lang_core import (
    RendererRuntime,
    auto_repair_program,
    data_sources,
    generate_system_prompt,
    json_to_openui,
    merge_statements,
)
from .renderers import STANDARD_RENDERERS
from .standard_library import openui_library, openui_prompt_options


def _cmd_info() -> int:
    prompt = generate_system_prompt(openui_library, openui_prompt_options)
    info = {
        "package": "openui-streamlit",
        "version": _package_version(),
        "root": openui_library.root,
        "components": len(openui_library.components),
        "system_prompt_chars": len(prompt),
    }
    print(json.dumps(info, indent=2))
    return 0


def _cmd_check(file_path: str, strict: bool = False) -> int:
    p = Path(file_path)
    if not p.is_file():
        print(f"Error: file not found: {p}", file=sys.stderr)
        return 2
    src = p.read_text(encoding="utf-8")
    runtime_errors: List[Dict[str, object]] = []
    rt = RendererRuntime(library=openui_library, on_error=lambda errs: runtime_errors.extend(errs))
    tree = rt.update(src, is_streaming=False)
    meta = (tree.get("parseResult") or {}).get("meta") or {}
    all_errors = list(meta.get("errors") or [])
    for err in runtime_errors:
        if err.get("code") in ("parse-failed", "parse-exception") and err not in all_errors:
            all_errors.append(err)
    errors = all_errors if strict else [e for e in all_errors if e.get("severity") != "warning"]
    root_el = tree.get("root")
    report = {
        "file": str(p),
        "root": root_el.get("typeName") if isinstance(root_el, dict) else None,
        "statementCount": meta.get("statementCount", 0),
        "unresolved": meta.get("unresolved") or [],
        "orphaned": meta.get("orphaned") or [],
        "errors": errors,
        "strict": strict,
    }
    print(json.dumps(report, indent=2))
    return 0 if (root_el is not None and not errors and not report["unresolved"]) else 1


def _cmd_prompt() -> int:
    print(generate_system_prompt(openui_library, openui_prompt_options))
    return 0


def _cmd_trace(file_path: str) -> int:
    p = Path(file_path)
    if not p.is_file():
        print(f"Error: file not found: {p}", file=sys.stderr)
        return 2
    src = p.read_text(encoding="utf-8")
    rt = RendererRuntime(library=openui_library)
    tree = rt.update(src, is_streaming=False)
    lineage = data_sources(tree.get("parseResult")) or {"queries": [], "stateVariables": [], "components": {}}
    json_bytes = len(json.dumps(tree.get("root") or {}, default=str).encode("utf-8"))
    oui_bytes = len(src.encode("utf-8"))
    savings = round((1 - oui_bytes / max(json_bytes, 1)) * 100, 1) if json_bytes > oui_bytes else 0.0
    print(
        json.dumps(
            {
                "file": str(p),
                "openuiBytes": oui_bytes,
                "jsonAstBytes": json_bytes,
                "byteSavingsPct": savings,
                "queries": lineage["queries"],
                "stateVariables": lineage["stateVariables"],
                "componentCount": len(lineage["components"]),
            },
            indent=2,
        )
    )
    return 0


def _cmd_export(input_path: str, output_path: str, title: Optional[str], streaming: bool = False) -> int:
    src_p = Path(input_path)
    if not src_p.is_file():
        print(f"Error: file not found: {src_p}", file=sys.stderr)
        return 2
    saved = write_exported_app(
        src_p.read_text(encoding="utf-8"),
        output_path,
        title=title,
        streaming_replay=streaming,
    )
    print(json.dumps({"input": str(src_p), "output": saved, "streaming": streaming, "status": "exported"}, indent=2))
    return 0


DEFAULT_BENCH_PROGRAM = """$region = "all"
root = Stack([hdr, kpis, chart, tbl])
hdr = Card([CardHeader("Executive Benchmark Snapshot", "Standalone OpenUI Lang 1.0 streaming benchmark")], "sunk")
kpis = OverviewCardBlock([k1, k2, k3])
k1 = OverviewCardItem("mrr", IconText(Icon("dollar-sign"), "inverted", "md", "ARR", "Q4 Run Rate"), MetricIndicatorInline("$4.8M", "vs plan", {direction: "up", value: 18.4}))
k2 = OverviewCardItem("nrr", IconText(Icon("users"), "info", "md", "NRR", "Enterprise"), MetricIndicatorInline("124%", "trailing 12m", {direction: "up", value: 6.2}))
k3 = OverviewCardItem("gm", IconText(Icon("zap"), "success", "md", "Gross Margin", "Blended"), MetricIndicatorInline("79.4%", "adjusted", {direction: "up", value: 2.1}))
chart = BarChart(["Q1", "Q2", "Q3", "Q4"], [Series("Core", [820, 910, 1020, 1140]), Series("Expansion", [140, 190, 260, 340]), Series("Cost", [240, 255, 270, 290])], "grouped", "Quarter", "USD ($k)", 300, {Core: "rev", Expansion: "rev", Cost: "cost"})
tbl = Card([Table([Col("Segment", ["Enterprise", "Mid-Market", "Growth"]), Col("Accounts", [42, 118, 390], "number"), Col("Margin %", [84, 78, 71], "number")])])
"""


def _percentile(sorted_vals: List[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(round((pct / 100.0) * (len(sorted_vals) - 1)))))
    return sorted_vals[idx]


def _cmd_bench(file_path: Optional[str], iterations: int = 10, chunk_size: int = 32) -> int:
    if file_path:
        p = Path(file_path)
        if not p.is_file():
            print(f"Error: file not found: {p}", file=sys.stderr)
            return 2
        src = p.read_text(encoding="utf-8")
        label = str(p)
    else:
        src = DEFAULT_BENCH_PROGRAM
        label = "builtin:executive-snapshot"

    iters = max(1, min(100, iterations))
    step = max(1, min(512, chunk_size))
    rt_once = RendererRuntime(library=openui_library)
    tree_once = rt_once.update(src, is_streaming=False)
    oui_bytes = len(src.encode("utf-8"))
    json_bytes = len(json.dumps(tree_once.get("root") or {}, default=str).encode("utf-8"))
    savings = round((1 - oui_bytes / max(json_bytes, 1)) * 100, 1) if json_bytes > oui_bytes else 0.0

    full_ms: List[float] = []
    stream_frame_ms: List[float] = []
    for _ in range(iters):
        t0 = time.perf_counter()
        rt_full = RendererRuntime(library=openui_library)
        rt_full.update(src, is_streaming=False)
        full_ms.append((time.perf_counter() - t0) * 1000.0)

        rt_stream = RendererRuntime(library=openui_library)
        for pos in range(step, len(src) + step, step):
            buf = src[:pos]
            tf0 = time.perf_counter()
            rt_stream.update(buf, is_streaming=(pos < len(src)))
            stream_frame_ms.append((time.perf_counter() - tf0) * 1000.0)

    full_ms.sort()
    stream_frame_ms.sort()
    avg_full_ms = sum(full_ms) / len(full_ms)
    chars_per_sec = round(len(src) / max(avg_full_ms / 1000.0, 1e-6))
    print(
        json.dumps(
            {
                "source": label,
                "chars": len(src),
                "openuiBytes": oui_bytes,
                "jsonAstBytes": json_bytes,
                "byteSavingsPct": savings,
                "iterations": iters,
                "chunkSize": step,
                "fullParseMs": {
                    "p50": round(_percentile(full_ms, 50), 2),
                    "p95": round(_percentile(full_ms, 95), 2),
                },
                "streamFrameMs": {
                    "p50": round(_percentile(stream_frame_ms, 50), 2),
                    "p95": round(_percentile(stream_frame_ms, 95), 2),
                },
                "throughputCharsPerSec": chars_per_sec,
            },
            indent=2,
        )
    )
    return 0


def _categorize_component(name: str) -> str:
    if name.endswith("Chart") or name in {"Series", "ScatterSeries", "Point", "Slice"}:
        return "Charts"
    if name in {"Form", "FormControl", "Label", "Input", "TextArea", "Select", "SelectItem", "DatePicker", "Slider", "OptionCards", "OptionCard", "CheckBoxGroup", "CheckBoxItem", "SwitchGroup", "SwitchItem", "RadioGroup", "RadioItem", "Chips", "ChipItem", "Button", "Buttons", "IconButton"}:
        return "Forms & Actions"
    if "Card" in name:
        return "Cards"
    if name in {"Stack", "Tabs", "TabItem", "Accordion", "AccordionItem", "Carousel", "Modal", "Separator", "Steps", "StepsItem"}:
        return "Layout & Navigation"
    if name in {"Table", "Col", "EditableTable", "EntityList", "ListBlock", "ListItem", "ImageGallery"}:
        return "Data Display"
    return "Content & Primitives"


def _cmd_components(as_json: bool = False) -> int:
    grouped: Dict[str, List[str]] = {}
    for name in sorted(openui_library.components.keys()):
        cat = _categorize_component(name)
        grouped.setdefault(cat, []).append(name)
    if as_json:
        print(json.dumps({"total": len(openui_library.components), "categories": grouped}, indent=2))
    else:
        print(f"OpenUI for Streamlit — {len(openui_library.components)} Standard Components")
        for cat in sorted(grouped.keys()):
            items = grouped[cat]
            print(f"\n[{cat}] ({len(items)})")
            print("  " + ", ".join(items))
    return 0


def _cmd_merge(base_path: str, patch_path: str, output_path: Optional[str] = None) -> int:
    bp = Path(base_path)
    pp = Path(patch_path)
    if not bp.is_file():
        print(f"Error: base file not found: {bp}", file=sys.stderr)
        return 2
    if not pp.is_file():
        print(f"Error: patch file not found: {pp}", file=sys.stderr)
        return 2
    merged = merge_statements(bp.read_text(encoding="utf-8"), pp.read_text(encoding="utf-8"))
    if output_path:
        op = Path(output_path)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(merged, encoding="utf-8")
        print(json.dumps({"base": str(bp), "patch": str(pp), "output": str(op), "bytes": len(merged.encode("utf-8"))}, indent=2))
    else:
        print(merged)
    return 0


def _cmd_convert(input_path: str, output_path: Optional[str] = None, stats: bool = False) -> int:
    src_p = Path(input_path)
    if not src_p.is_file():
        print(f"Error: file not found: {src_p}", file=sys.stderr)
        return 2
    raw_text = src_p.read_text(encoding="utf-8")
    try:
        data = json.loads(raw_text)
    except ValueError as exc:
        print(f"Error: invalid JSON in {src_p}: {exc}", file=sys.stderr)
        return 2
    if not isinstance(data, dict):
        print("Error: JSON input must be an element object or {root, stateDeclarations}", file=sys.stderr)
        return 2
    root_node = data.get("root") if isinstance(data.get("root"), dict) else data
    state_decls = data.get("stateDeclarations") if isinstance(data.get("stateDeclarations"), dict) else None
    oui = json_to_openui(root_node, openui_library, state_declarations=state_decls)
    if output_path:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(oui + "\n", encoding="utf-8")
    if stats:
        j_bytes = len(raw_text.encode("utf-8"))
        o_bytes = len(oui.encode("utf-8"))
        savings = round((1 - o_bytes / max(j_bytes, 1)) * 100, 1) if j_bytes > o_bytes else 0.0
        print(
            json.dumps(
                {
                    "input": str(src_p),
                    "output": output_path,
                    "jsonBytes": j_bytes,
                    "openuiBytes": o_bytes,
                    "byteSavingsPct": savings,
                },
                indent=2,
            )
        )
    elif not output_path:
        print(oui)
    return 0


def _cmd_coverage(as_json: bool = False) -> int:
    rows = []
    missing = []
    for name in sorted(openui_library.components.keys()):
        cdef = openui_library.components[name]
        handler = STANDARD_RENDERERS.get(name) or cdef.renderer
        if handler is None:
            missing.append(name)
        rows.append(
            {
                "component": name,
                "category": _categorize_component(name),
                "renderer": getattr(handler, "__name__", None),
                "module": getattr(handler, "__module__", None),
                "bindableProps": sorted(getattr(cdef, "bindable_props", None) or []),
                "covered": handler is not None,
            }
        )
    total = len(rows)
    covered = total - len(missing)
    pct = round((covered / max(total, 1)) * 100.0, 1)
    if as_json:
        print(json.dumps({"total": total, "covered": covered, "coveragePct": pct, "missing": missing, "components": rows}, indent=2))
    else:
        print(f"OpenUI 1.0 Standard Renderer Coverage: {covered}/{total} ({pct:.1f}%)")
        for row in rows:
            mark = "OK" if row["covered"] else "MISS"
            print(f"  [{mark}] {row['component']:<32} -> {row['renderer'] or 'unmapped'} ({row['category']})")
    return 0 if not missing else 1


def _cmd_doctor(as_json: bool = False) -> int:
    deps = {}
    missing_req = []
    for pkg in ("streamlit", "pandas", "plotly", "pydantic", "httpx"):
        try:
            deps[pkg] = importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            deps[pkg] = None
            missing_req.append(pkg)
    opt_deps = {}
    for pkg in ("openai",):
        try:
            opt_deps[pkg] = importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            opt_deps[pkg] = None

    total = len(openui_library.components)
    covered = sum(
        1
        for name, cdef in openui_library.components.items()
        if (STANDARD_RENDERERS.get(name) or cdef.renderer) is not None
    )
    env_keys = {
        k: bool(os.environ.get(k, "").strip())
        for k in ("OPENAI_API_KEY", "GEMINI_API_KEY", "NEBIUS_API_KEY", "THESYS_API_KEY", "MONID_API_KEY")
    }
    py_ok = sys.version_info >= (3, 10)
    ok = py_ok and not missing_req and covered == total
    report = {
        "ok": ok,
        "python": sys.version.split()[0],
        "pythonOk": py_ok,
        "dependencies": deps,
        "optionalDependencies": opt_deps,
        "rendererCoverage": {"covered": covered, "total": total},
        "envKeysConfigured": env_keys,
        "zeroKeyReady": True,
    }
    if as_json:
        print(json.dumps(report, indent=2))
    else:
        print(f"openui-streamlit doctor: {'HEALTHY' if ok else 'ISSUES FOUND'}")
        print(f"  Python: {report['python']} ({'OK' if py_ok else 'requires >=3.10'})")
        print(f"  Renderer coverage: {covered}/{total}")
        for pkg, ver in deps.items():
            print(f"  dep {pkg}: {ver or 'MISSING'}")
        for pkg, ver in opt_deps.items():
            print(f"  opt {pkg}: {ver or 'not installed (pip install openui-streamlit[llm])'}")
        present = [k for k, v in env_keys.items() if v]
        print(f"  env keys present: {', '.join(present) if present else 'none (zero-key mode ready)'}")
    return 0 if ok else 1


INIT_TEMPLATES: Dict[str, tuple] = {
    "revenue": (
        "Revenue & Ops Pulse",
        """$filter = ""
$sortBy = "mrr"
root = Stack([header, kpis, controls, chartCard, tableCard])
header = Card([CardHeader("Revenue & Operations Pulse", "Zero-key OpenUI Lang 1.0 starter app scaffolded by openui-streamlit init")], "sunk")
kpis = OverviewCardBlock([k1, k2, k3])
k1 = OverviewCardItem("mrr", IconText(Icon("dollar-sign"), "inverted", "md", "MRR", "Monthly Recurring"), MetricIndicatorInline("$148,200", "vs last month", {direction: "up", value: 14.2}))
k2 = OverviewCardItem("seats", IconText(Icon("users"), "info", "md", "Active Seats", "Enterprise tier"), MetricIndicatorInline("2,840", "net additions", {direction: "up", value: 8.6}))
k3 = OverviewCardItem("sla", IconText(Icon("shield-check"), "success", "md", "SLA Uptime", "Trailing 30d"), MetricIndicatorInline("99.94%", "target 99.9%", {direction: "up", value: 0.4}))
controls = Card([Stack([searchCtrl, sortCtrl], "row")], "card")
searchCtrl = FormControl("Filter accounts", Input("filter", "Type Acme, Horizon, Vertex...", "text", null, $filter))
sortCtrl = FormControl("Sort metric", Select("sortBy", [SelectItem("mrr", "MRR ($)"), SelectItem("seats", "Seats")], null, null, $sortBy))
chartCard = Card([CardHeader("Quarterly Revenue", "Native Plotly AreaChart"), AreaChart(["Q1", "Q2", "Q3", "Q4"], [Series("Enterprise", [92000, 110000, 129000, 148200]), Series("Growth", [34000, 39000, 45000, 51000])], "natural", "Quarter", "USD")])
accounts = Query("get_accounts", {search: $filter, sortBy: $sortBy}, {rows: [{name: "Acme Cloud", tier: "Enterprise", mrr: 42000, seats: 620}, {name: "Horizon Bio", tier: "Enterprise", mrr: 36500, seats: 480}, {name: "Vertex Robotics", tier: "Growth", mrr: 18400, seats: 210}]})
sortedAccounts = @Sort(accounts.rows, $sortBy, "desc")
filteredAccounts = $filter == "" ? sortedAccounts : @Filter(sortedAccounts, "name", "contains", $filter)
tableCard = Card([CardHeader("Accounts", "Filtered & sorted client-side with @Filter and @Sort"), Table([Col("Account", filteredAccounts.name), Col("Tier", filteredAccounts.tier), Col("MRR ($)", filteredAccounts.mrr, "number"), Col("Seats", filteredAccounts.seats, "number")])])
""",
    ),
    "close": (
        "Executive Financial Close",
        """$case = "base"
root = Stack([hero, controls, kpis, chartCard])
hero = Card([CardHeader("Executive Financial Close", "Reactive scenario math, stackGroups bars & 180-deg semiCircular donut")], "sunk")
controls = Card([FormControl("Forecast Case", RadioGroup("case", [RadioItem("Downside (0.85x)", "Conservative", "down"), RadioItem("Base Plan (1.0x)", "Board plan", "base"), RadioItem("Upside (1.18x)", "Beat & raise", "up")], "base", null, $case))], "card")
mult = $case == "up" ? 1.18 : ($case == "down" ? 0.85 : 1.0)
arrVal = @Round(1480 * mult, 0)
costVal = @Round(410 * ($case == "up" ? 1.05 : 1.0), 0)
marginPct = @Round(((arrVal - costVal) / arrVal) * 100, 1)
kpis = OverviewCardBlock([kArr, kCost, kMargin])
kArr = OverviewCardItem("arr", IconText(Icon("dollar-sign"), "inverted", "md", "Bookings", "USD ($k)"), MetricIndicatorInline("$" + arrVal + "k", $case + " case", {direction: $case == "down" ? "down" : "up", value: $case == "up" ? 18 : ($case == "down" ? 15 : 9)}))
kCost = OverviewCardItem("cost", IconText(Icon("layers"), "warning", "md", "Operating Spend", "Infra + R&D"), MetricIndicatorInline("$" + costVal + "k", "vs $420k budget", {direction: "down", value: 2.4}))
kMargin = OverviewCardItem("margin", IconText(Icon("shield-check"), "success", "md", "Contribution Margin", "Live @Round"), MetricIndicatorInline("" + marginPct + "%", "target 70%+", {direction: marginPct >= 70 ? "up" : "down", value: marginPct}))
chartCard = Card([CardHeader("Revenue vs Cost"), Tabs([TabItem("bar", "Stacked Groups", [stackChart]), TabItem("pie", "180° Allocation", [semiPie])])])
stackChart = BarChart(["Q1", "Q2", "Q3", "Q4"], [Series("Core", [820, 910, 1020, @Round(1140 * mult, 0)]), Series("Expansion", [140, 190, 260, @Round(340 * mult, 0)]), Series("Cost", [240, 255, 270, 290])], "grouped", "Quarter", "USD ($k)", 300, {Core: "Rev", Expansion: "Rev", Cost: "Cost"})
semiPie = PieChart(["R&D", "GTM", "Cloud", "G&A"], [276, 195, 134, 88], "donut", "semiCircular")
""",
    ),
    "configurator": (
        "Interactive Pricing Configurator",
        """$plan = "pro"
$seats = [25]
$showModal = false
root = Stack([hero, selectorCard, summaryCard, ctaCard, confirmModal])
hero = Callout("info", "Workspace Pricing Configurator", "Two-way $state bindings and @Round formulas with zero LLM round trips.")
selectorCard = Card([Stack([planCtrl, seatCtrl], "row")])
planCtrl = FormControl("Plan", OptionCards("plan", "single", [OptionCard("starter", "Starter", "$19 / seat"), OptionCard("pro", "Pro", "$45 / seat"), OptionCard("enterprise", "Enterprise", "$89 / seat")], null, "pro"))
seatCtrl = FormControl("Seats", Slider("seats", "discrete", 5, 250, 5, [25], "Seats", null, $seats))
rate = $plan == "enterprise" ? 89 : ($plan == "pro" ? 45 : 19)
discount = $seats[0] >= 50 ? 0.15 : 0
netTotal = @Round($seats[0] * rate * 12 * (1 - discount), 0)
summaryCard = Card([CardHeader("Annual Estimate"), EntityList([{left: "Tier", right: $plan}, {left: "Seats", right: "" + $seats[0]}, {left: "Annual Total", right: "$" + netTotal, rightVariant: "number"}], "default", null, {left: "Volume Discount", right: discount > 0 ? "15% applied" : "50+ seats for 15% off"})])
ctaCard = Card([Button("Preview Quote Modal", @Set($showModal, true), "primary")])
confirmModal = Modal("Quote Summary", $showModal, [TextContent("Prepared annual estimate: $" + netTotal + " for " + $seats[0] + " seats on " + $plan + ".", "default"), Button("Close", @Set($showModal, false), "primary")])
""",
    ),
    "tool": (
        "Incident Tool Queue",
        """$sev = "all"
$targetId = ""
$note = ""
root = Stack([topBar, metrics, queueCard, ackForm])
topBar = Card([Stack([InlineHeader("Incident Queue", "Query() + Mutation() + @Run workflow"), sevCtrl], "row")])
sevCtrl = Select("sev", [SelectItem("all", "All"), SelectItem("p1", "P1"), SelectItem("p2", "P2")], null, null, $sev)
incidents = Query("list_incidents", {severity: $sev}, {items: []})
metrics = OverviewCardBlock([mOpen, mAck])
mOpen = OverviewCardItem("open", IconText(Icon("alert-circle"), "danger", "md", "Open", "Live query"), MetricIndicatorInline("" + @Count(@Filter(incidents.items, "status", "==", "open")), "active"))
mAck = OverviewCardItem("ack", IconText(Icon("check-circle"), "success", "md", "Handled", "Acknowledged"), MetricIndicatorInline("" + @Count(@Filter(incidents.items, "status", "==", "acknowledged")), "triaged"))
queueCard = Card([Table([Col("ID", incidents.items.id), Col("Service", incidents.items.service), Col("Status", incidents.items.status)])])
ackMut = Mutation("acknowledge_incident", {id: $targetId, note: $note})
ackForm = Form("ack", Buttons([ackBtn]), [idCtrl, noteCtrl])
idCtrl = FormControl("Incident ID", Input("targetId", "INC-104", "text", {required: true}, $targetId))
noteCtrl = FormControl("Note", TextArea("note", "Root cause confirmed...", 2, {required: true}, $note))
ackBtn = Button("Acknowledge", Action([@Run(ackMut), @Run(incidents), @Reset($note)]), "primary")
""",
    ),
}


def _cmd_init(output_path: str, template: str = "revenue", streaming: bool = False, force: bool = False) -> int:
    if template not in INIT_TEMPLATES:
        print(f"Error: unknown template {template!r}. Choose from: {', '.join(sorted(INIT_TEMPLATES))}", file=sys.stderr)
        return 2
    out_p = Path(output_path)
    if out_p.exists() and not force:
        print(f"Error: file already exists: {out_p} (pass --force to overwrite)", file=sys.stderr)
        return 2
    out_p.parent.mkdir(parents=True, exist_ok=True)
    title, program = INIT_TEMPLATES[template]
    saved = write_exported_app(program, str(out_p), title=title, streaming_replay=streaming)
    print(
        json.dumps(
            {
                "output": saved,
                "template": template,
                "title": title,
                "streaming": streaming,
                "bytes": len(out_p.read_bytes()),
                "runCommand": f"streamlit run {saved}",
            },
            indent=2,
        )
    )
    return 0


def _cmd_stream_check(file_path: str, chunk_size: int = 16, as_json: bool = False, strict: bool = False) -> int:
    p = Path(file_path)
    if not p.is_file():
        print(f"Error: file not found: {p}", file=sys.stderr)
        return 2
    src = p.read_text(encoding="utf-8")
    step = max(1, min(512, chunk_size))
    rt = RendererRuntime(library=openui_library)
    frame_ms: List[float] = []
    ttfw_char: Optional[int] = None
    exceptions: List[Dict[str, str]] = []
    frames = 0
    final_tree: Dict[str, object] = {}

    for pos in range(step, len(src) + step, step):
        end = min(pos, len(src))
        is_last = end >= len(src)
        buf = src[:end]
        t0 = time.perf_counter()
        try:
            tree = rt.update(buf, is_streaming=(not is_last))
            frame_ms.append((time.perf_counter() - t0) * 1000.0)
            frames += 1
            if ttfw_char is None and tree.get("root") is not None:
                ttfw_char = end
            if is_last:
                final_tree = tree
        except Exception as exc:
            exceptions.append({"offset": str(end), "error": str(exc)})
            break

    frame_ms.sort()
    meta = ((final_tree.get("parseResult") or {}) if isinstance(final_tree, dict) else {}).get("meta") or {}
    root_el = final_tree.get("root") if isinstance(final_tree, dict) else None
    all_errors = meta.get("errors") or []
    unresolved = meta.get("unresolved") or []
    blocking_errors = all_errors if strict else [e for e in all_errors if e.get("severity") != "warning"]
    ok = (not exceptions) and (root_el is not None) and (not unresolved) and (not blocking_errors)
    report = {
        "file": str(p),
        "ok": ok,
        "strict": strict,
        "chunkSize": step,
        "chars": len(src),
        "frames": frames,
        "ttfwChar": ttfw_char,
        "exceptions": exceptions,
        "unresolved": unresolved,
        "frameMs": {
            "p50": round(_percentile(frame_ms, 50), 2),
            "p95": round(_percentile(frame_ms, 95), 2),
            "max": round(frame_ms[-1], 2) if frame_ms else 0.0,
        },
        "finalRoot": root_el.get("typeName") if isinstance(root_el, dict) else None,
        "blockingErrors": blocking_errors,
    }
    if as_json:
        print(json.dumps(report, indent=2))
    else:
        status = "PASS" if ok else "FAIL"
        print(
            f"[{status}] {p} — {frames} streamed frames (step={step} ch) | "
            f"TTFW={ttfw_char} ch | p50={report['frameMs']['p50']} ms | "
            f"p95={report['frameMs']['p95']} ms | max={report['frameMs']['max']} ms | "
            f"exceptions={len(exceptions)} | root={report['finalRoot']}"
        )
    return 0 if ok else 1


def _cmd_repair(
    file_path: str,
    output_path: Optional[str] = None,
    as_json: bool = False,
    show_prompt: bool = False,
    cutoff: float = 0.6,
) -> int:
    p = Path(file_path)
    if not p.is_file():
        print(f"Error: file not found: {p}", file=sys.stderr)
        return 2
    src = p.read_text(encoding="utf-8")
    res = auto_repair_program(src, library=openui_library, cutoff=max(0.1, min(1.0, cutoff)))
    if output_path:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(res["repaired"] + ("\n" if not res["repaired"].endswith("\n") else ""), encoding="utf-8")
    if as_json:
        print(
            json.dumps(
                {
                    "file": str(p),
                    "output": output_path,
                    "healedCount": res["healedCount"],
                    "initialErrorCount": len(res["initialErrors"]),
                    "remainingErrorCount": len(res["remainingErrors"]),
                    "patch": res["patch"],
                    "repaired": res["repaired"],
                    "remainingErrors": res["remainingErrors"],
                    "repairPrompt": res["repairPrompt"] if show_prompt else "",
                },
                indent=2,
            )
        )
    elif show_prompt and res["repairPrompt"]:
        print(res["repairPrompt"])
    elif not output_path:
        print(res["repaired"])
    else:
        print(
            f"Repaired {p} -> {output_path} | healed={res['healedCount']} | "
            f"remaining={len(res['remainingErrors'])}"
        )
    return 0 if not res["remainingErrors"] else 1


def _cmd_demo() -> int:
    demo_app = Path(__file__).resolve().parent / "showcase" / "app.py"
    if not demo_app.is_file():
        print(
            "Error: showcase missing. Reinstall the renderer package.",
            file=sys.stderr,
        )
        return 2
    return subprocess.call([sys.executable, "-m", "streamlit", "run", str(demo_app)])


def _package_version() -> str:
    try:
        return importlib.metadata.version("openui-streamlit")
    except importlib.metadata.PackageNotFoundError:
        return "1.0.0"


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="openui-streamlit",
        description="Native Python + Streamlit OpenUI Lang 1.0 runtime CLI",
    )
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {_package_version()}")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("info", help="Print library metadata and component counts")
    cmp_p = sub.add_parser("components", help="List all 82 registered OpenUI 1.0 components grouped by category")
    cmp_p.add_argument("--json", action="store_true", help="Output component list as JSON")
    cov_p = sub.add_parser("coverage", help="Audit 82/82 OpenUI standard component renderer mappings")
    cov_p.add_argument("--json", action="store_true", help="Output full coverage matrix as JSON")
    doc_p = sub.add_parser("doctor", help="Check Python environment, dependencies, coverage, and optional API key flags")
    doc_p.add_argument("--json", action="store_true", help="Output doctor report as JSON")
    ini_p = sub.add_parser("init", help="Scaffold a zero-key runnable Streamlit + OpenUI Lang 1.0 starter app")
    ini_p.add_argument("output", help="Output Python script path (e.g. app.py)")
    ini_p.add_argument("--template", choices=sorted(INIT_TEMPLATES.keys()), default="revenue", help="Starter template")
    ini_p.add_argument("--streaming", action="store_true", help="Include a Replay Stream button in the generated app")
    ini_p.add_argument("--force", action="store_true", help="Overwrite output file if it already exists")
    sub.add_parser("prompt", help="Print the generated OpenUI Lang 1.0 LLM system prompt")
    chk = sub.add_parser("check", help="Parse and validate an OpenUI Lang 1.0 file")
    chk.add_argument("file", help="Path to .oui or text file containing OpenUI Lang")
    chk.add_argument("--strict", action="store_true", help="Treat warnings as failures (useful in CI)")
    trc = sub.add_parser("trace", help="Print Query/$state data lineage and OpenUI vs JSON AST byte savings")
    trc.add_argument("file", help="Path to .oui file")
    mrg = sub.add_parser("merge", help="Merge an Edit Mode patch into a base .oui file with reachability GC")
    mrg.add_argument("base", help="Path to base .oui file")
    mrg.add_argument("patch", help="Path to patch .oui file")
    mrg.add_argument("-o", "--output", default=None, help="Optional output .oui path (prints to stdout if omitted)")
    cvt = sub.add_parser("convert", help="Convert a JSON element tree back into compact OpenUI Lang 1.0")
    cvt.add_argument("file", help="Path to JSON element tree file")
    cvt.add_argument("-o", "--output", default=None, help="Optional output .oui path")
    cvt.add_argument("--stats", action="store_true", help="Print JSON vs OpenUI UTF-8 byte savings")
    exp = sub.add_parser("export", help="Compile an OpenUI Lang 1.0 file into a standalone Streamlit .py app")
    exp.add_argument("file", help="Path to input .oui file")
    exp.add_argument("-o", "--output", required=True, help="Output Python script path")
    exp.add_argument("--title", default=None, help="Optional app title")
    exp.add_argument("--streaming", action="store_true", help="Include a Replay Stream button in exported app")
    bnc = sub.add_parser("bench", help="Benchmark UTF-8 byte savings and streaming parse latency")
    bnc.add_argument("--file", default=None, help="Optional path to .oui file (defaults to built-in benchmark)")
    bnc.add_argument("--iterations", type=int, default=10, help="Benchmark iterations (1-100)")
    bnc.add_argument("--chunk-size", type=int, default=32, help="Simulated stream chunk size in chars")
    sck = sub.add_parser("stream-check", help="CI gate verifying a .oui file streams cleanly at every chunk boundary")
    sck.add_argument("file", help="Path to .oui file")
    sck.add_argument("--chunk-size", type=int, default=16, help="Chunk step size in chars (1-512)")
    sck.add_argument("--strict", action="store_true", help="Treat warnings as failures (matches check --strict)")
    sck.add_argument("--json", action="store_true", help="Output streaming report as JSON")
    rpr = sub.add_parser("repair", help="Auto-heal fuzzy component/@function typos using closed-loop diagnostics")
    rpr.add_argument("file", help="Path to .oui file")
    rpr.add_argument("-o", "--output", default=None, help="Optional output path for repaired .oui program")
    rpr.add_argument("--cutoff", type=float, default=0.6, help="Fuzzy match similarity cutoff (0.1-1.0)")
    rpr.add_argument("--prompt", action="store_true", help="Include the generated LLM repair prompt for remaining errors")
    rpr.add_argument("--json", action="store_true", help="Output repair report as JSON")
    sub.add_parser("demo", help="Launch the interactive Streamlit showcase")

    args = parser.parse_args(argv)
    if args.command == "info":
        return _cmd_info()
    if args.command == "components":
        return _cmd_components(as_json=args.json)
    if args.command == "coverage":
        return _cmd_coverage(as_json=args.json)
    if args.command == "doctor":
        return _cmd_doctor(as_json=args.json)
    if args.command == "init":
        return _cmd_init(args.output, template=args.template, streaming=args.streaming, force=args.force)
    if args.command == "prompt":
        return _cmd_prompt()
    if args.command == "check":
        return _cmd_check(args.file, strict=args.strict)
    if args.command == "trace":
        return _cmd_trace(args.file)
    if args.command == "merge":
        return _cmd_merge(args.base, args.patch, output_path=args.output)
    if args.command == "convert":
        return _cmd_convert(args.file, output_path=args.output, stats=args.stats)
    if args.command == "export":
        return _cmd_export(args.file, args.output, args.title, streaming=args.streaming)
    if args.command == "bench":
        return _cmd_bench(args.file, iterations=args.iterations, chunk_size=args.chunk_size)
    if args.command == "stream-check":
        return _cmd_stream_check(args.file, chunk_size=args.chunk_size, as_json=args.json, strict=args.strict)
    if args.command == "repair":
        return _cmd_repair(
            args.file,
            output_path=args.output,
            as_json=args.json,
            show_prompt=args.prompt,
            cutoff=args.cutoff,
        )
    if args.command == "demo":
        return _cmd_demo()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
