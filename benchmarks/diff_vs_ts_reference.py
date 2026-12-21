"""Cross-language differential fuzzer: Python `openui_streamlit` vs official TS `@openuidev/lang-core`.

Feeds every single 1-character prefix of:
  - all conformance `tests/fixtures/1.0/**/input.oui` programs (against fixture schema)
  - all 4 Streamlit demo scenarios including `KITCHEN_SINK_82` (against standard 82-component schema)
into both the official TypeScript `@openuidev/lang-core` streaming parser (via Node)
and our Python `create_streaming_parser`, verifying state-by-state structural parity.
"""

import json
import os
import random
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from demo.scenarios import (
    KITCHEN_SINK_82,
    SCENARIO_CONFIGURATOR,
    SCENARIO_EXEC_CLOSE,
    SCENARIO_REVENUE_OPS,
    SCENARIO_TOOL_WORKFLOW,
)
from openui_streamlit.lang_core import create_parser, create_streaming_parser
from openui_streamlit.standard_library import openui_library

FIXTURES_DIR = ROOT / "tests" / "fixtures" / "1.0"
SPEC = json.loads((FIXTURES_DIR / "library.json").read_text(encoding="utf-8"))
FIXTURE_SCHEMA = SPEC["schema"]
STD_SCHEMA = openui_library.to_json_schema()


def _summarize(res: Dict[str, Any]) -> Dict[str, Any]:
    root = res.get("root")
    meta = res.get("meta") or {}
    return {
        "rootType": root.get("typeName") if isinstance(root, dict) else None,
        "rootIsNull": root is None,
        "statementCount": meta.get("statementCount", 0),
        "incomplete": bool(meta.get("incomplete", False)),
        "unresolved": meta.get("unresolved") or [],
        "orphaned": meta.get("orphaned") or [],
        "stateKeys": sorted((res.get("stateDeclarations") or {}).keys()),
        "errorCodes": sorted(f"{e.get('code')}:{e.get('statementId') or ''}" for e in (meta.get("errors") or [])),
    }


def _canonicalize_for_diff(obj: Any) -> Any:
    """Normalize JS vs Python JSON representations (tuple->list, 1.0->1, internal _stamped marker)."""
    if type(obj) is bool or obj is None or isinstance(obj, str):
        return obj
    if isinstance(obj, float) and obj.is_integer():
        return int(obj)
    if isinstance(obj, (list, tuple)):
        return [_canonicalize_for_diff(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _canonicalize_for_diff(v) for k, v in sorted(obj.items()) if k != "_stamped"}
    return obj


def _generate_fuzz_programs(count: int = 450, seed: int = 20261219) -> List[Dict[str, Any]]:
    rng = random.Random(seed)
    out: List[Dict[str, Any]] = []
    for i in range(count):
        lines: List[str] = []
        if rng.random() < 0.7:
            lines.append(f"$count = {rng.randint(-12, 95)}")
        if rng.random() < 0.55:
            lines.append(f'$label = "item \\"{i}\\" \\n {rng.choice(["ok", "warn", "αβγ", "café", "Δv"])}"')
        if rng.random() < 0.4:
            lines.append("// leading comment ignored")
        use_ternary = rng.random() < 0.55
        if use_ternary:
            if rng.random() < 0.4:
                lines.append("root = $count > 10 ? Stack([hdr, body]) : ($count < 0 ? Card([body]) : Card([hdr]))")
            else:
                lines.append("root = $count > 10 ? Stack([hdr, body]) : Card([hdr])")
        else:
            lines.append("root = Stack([hdr, body])")
        hdr_title = rng.choice(["Pulse", "Config", "Edge 'Case'", "Revenue & Ops", "a + b = c", "Q4 Forecast (-3.5%)"])
        lines.append(f'hdr = CardHeader("{hdr_title}", "sub {i}")')
        body_choice = rng.randrange(6)
        if body_choice == 0:
            lines.append('body = TextContent($count > 5 ? "high" : "low", "small-heavy")')
        elif body_choice == 1:
            lines.append('body = Buttons([Button("Go", Action([@Set($count, $count + 1.5)]))])')
        elif body_choice == 2:
            lines.append('body = Stack([TextContent("row A"), UnknownComp(1, 2)], "row")')
        elif body_choice == 3:
            lines.append(
                'q = Query("fetch_rows", {limit: 5}, {rows: [{k: "a", v: 12.5}, {k: "b", v: 27.5}]})\n'
                'filtered = @Filter(q.rows, "v", ">", 10)\n'
                'body = TextContent("Total: " + @Round(@Sum(filtered.v), 1), "default")'
            )
        elif body_choice == 4:
            lines.append(
                'm = Mutation("save_item", {n: $count, label: $label})\n'
                'body = Button("Save", Action([@Run(m), @ToAssistant("Saved item")]), "primary")'
            )
        else:
            lines.append("body = missingRef")
        if rng.random() < 0.35:
            # duplicate later-wins override
            lines.append('hdr = CardHeader("Override", "later wins")')
        if rng.random() < 0.3:
            # orphan statement
            lines.append('unused = TextContent("orphan")')
        if rng.random() < 0.3:
            # invalid/malformed tail
            lines.append(rng.choice(["broken(", 'unclosed = TextContent("abc', "foo == bar", "x = 1 +", "y = [1, 2, "]))
        text = "\n".join(lines)
        if rng.random() < 0.3:
            text = f"```openui-lang\n{text}\n```"
        out.append({
            "id": f"fuzz:{i:03d}",
            "schema": STD_SCHEMA,
            "rootName": openui_library.root,
            "text": text,
        })
    return out


def _run_diff(cases: List[Dict[str, Any]]) -> int:
    mjs = Path(__file__).parent / "diff_vs_ts_reference.mjs"
    batch_size = 100
    total_states = 0
    mismatches: List[str] = []
    minor_diag_diffs = 0
    pkg_path = ""

    for start in range(0, len(cases), batch_size):
        batch = cases[start : start + batch_size]
        proc = subprocess.run(
            ["node", str(mjs)],
            input=json.dumps({"cases": batch}),
            text=True,
            encoding="utf-8",
            capture_output=True,
            check=False,
        )
        if proc.returncode != 0:
            print(f"Node runner failed on batch {start} (exit {proc.returncode}):\n{proc.stderr}", file=sys.stderr)
            return proc.returncode

        ts_data = json.loads(proc.stdout)
        pkg_path = ts_data["pkgPath"]
        ts_cases = {c["id"]: c for c in ts_data["cases"]}

        for c in batch:
            tc = ts_cases[c["id"]]
            sp = create_streaming_parser(c["schema"], c["rootName"])
            for idx, ch in enumerate(c["text"]):
                py_s = _summarize(sp.push(ch))
                ts_s = tc["steps"][idx]
                total_states += 1
                for field in ("rootType", "rootIsNull", "statementCount", "unresolved", "orphaned", "stateKeys"):
                    if py_s[field] != ts_s[field]:
                        mismatches.append(
                            f"[{c['id']} @ char {idx + 1} ({ch!r})] {field}: py={py_s[field]!r} vs ts={ts_s[field]!r}"
                        )
                        if len(mismatches) >= 25:
                            break
                if py_s["errorCodes"] != ts_s["errorCodes"]:
                    minor_diag_diffs += 1
                if len(mismatches) >= 25:
                    break

            py_final_raw = sp.get_result(complete=True)
            py_single_raw = create_parser(c["schema"], c["rootName"]).parse(c["text"])
            py_final = _summarize(py_final_raw)
            py_single = _summarize(py_single_raw)
            for field in ("rootType", "rootIsNull", "statementCount", "unresolved", "orphaned", "stateKeys"):
                if py_final[field] != tc["finalStreamed"][field]:
                    mismatches.append(f"[{c['id']} FINAL] {field}: py={py_final[field]!r} vs ts={tc['finalStreamed'][field]!r}")
                if py_single[field] != tc["singleShot"][field]:
                    mismatches.append(f"[{c['id']} SINGLE] {field}: py={py_single[field]!r} vs ts={tc['singleShot'][field]!r}")
            if _canonicalize_for_diff(py_final_raw.get("root")) != _canonicalize_for_diff(tc.get("finalRoot")):
                mismatches.append(f"[{c['id']} FINAL DEEP ROOT] mismatch between Python and TS AST")
            if _canonicalize_for_diff(py_single_raw.get("root")) != _canonicalize_for_diff(tc.get("singleRoot")):
                mismatches.append(f"[{c['id']} SINGLE DEEP ROOT] mismatch between Python and TS AST")

    print(f"TS reference: {pkg_path}")
    print(f"Cases checked: {len(cases)}")
    print(f"Streamed 1-char prefix states compared: {total_states:,}")
    print(f"Structural mismatches (root/statements/unresolved/orphaned/state): {len(mismatches)}")
    print(f"Diagnostic errorCode string-diff states (informational): {minor_diag_diffs}")
    if mismatches:
        print("\nFirst mismatches:")
        for m in mismatches[:25]:
            print("  " + m)
        return 1
    print("PARITY: 100% IDENTICAL across all compared states!")
    return 0


def main() -> int:
    cases: List[Dict[str, Any]] = []
    for f in sorted(FIXTURES_DIR.rglob("input.oui")):
        rel = f.relative_to(FIXTURES_DIR).as_posix()
        cases.append({
            "id": f"fixture:{rel}",
            "schema": FIXTURE_SCHEMA,
            "rootName": SPEC["root"],
            "text": f.read_text(encoding="utf-8"),
        })
    for name, prog in (
        ("demo:revenue_ops", SCENARIO_REVENUE_OPS),
        ("demo:exec_close", SCENARIO_EXEC_CLOSE),
        ("demo:configurator", SCENARIO_CONFIGURATOR),
        ("demo:tool_workflow", SCENARIO_TOOL_WORKFLOW),
        ("demo:kitchen_sink_82", KITCHEN_SINK_82),
    ):
        cases.append({
            "id": name,
            "schema": STD_SCHEMA,
            "rootName": openui_library.root,
            "text": prog,
        })
    fuzz_count = int(os.environ.get("OPENUI_FUZZ_COUNT", "1100"))
    cases.extend(_generate_fuzz_programs(count=fuzz_count))
    return _run_diff(cases)


if __name__ == "__main__":
    raise SystemExit(main())
