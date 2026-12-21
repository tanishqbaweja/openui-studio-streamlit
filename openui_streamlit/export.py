"""Compile an OpenUI Lang 1.0 program into a standalone, runnable Streamlit Python script."""

import json
from typing import Optional

from .lang_core import RendererRuntime
from .standard_library import openui_library


def export_to_streamlit_py(
    program: str,
    title: str = "OpenUI Generated App",
    include_tools_stub: bool = True,
    streaming_replay: bool = False,
) -> str:
    """Validate an OpenUI Lang program and emit a self-contained Streamlit `.py` app."""
    rt = RendererRuntime(library=openui_library)
    tree = rt.update(program, is_streaming=False)
    pr = tree.get("parseResult") or {}
    stmts = list(pr.get("queryStatements") or []) + list(pr.get("mutationStatements") or [])

    tool_names = []
    for stmt in stmts:
        t_ast = stmt.get("toolAST") if isinstance(stmt, dict) else None
        if isinstance(t_ast, dict) and t_ast.get("k") == "Str" and t_ast.get("v"):
            tname = str(t_ast["v"])
            if tname not in tool_names:
                tool_names.append(tname)

    # Normalize line endings and escape backslashes/triple quotes so literals like \n or Windows paths survive export
    safe_program = (
        program.replace("\r\n", "\n")
        .replace("\r", "\n")
        .strip()
        .replace("\\", "\\\\")
        .replace('"""', '\\"\\"\\"')
    )
    safe_title_lit = json.dumps(title.replace("\r", " ").replace("\n", " "))
    imports = (
        "from openui_streamlit import openui_library, render_openui, render_stream"
        if streaming_replay
        else "from openui_streamlit import openui_library, render_openui"
    )

    lines = [
        '"""Standalone Streamlit app exported by `openui-streamlit export`."""',
        "",
        "import streamlit as st",
        imports,
        "",
        f"st.set_page_config(page_title={safe_title_lit}, layout=\"wide\")",
        f"st.title({safe_title_lit})",
        "",
        'PROGRAM = """',
        safe_program,
        '"""',
        "",
    ]

    if include_tools_stub and tool_names:
        lines.append("TOOLS = {")
        for tn in tool_names:
            lines.append(f'    {json.dumps(tn)}: lambda _args: {{"rows": [], "items": []}},  # Replace with live API/Monid tool')
        lines.append("}")
        lines.append("")
        call_expr = "render_openui(PROGRAM, library=openui_library, tools=TOOLS)"
        stream_expr = "render_stream((PROGRAM[i:i+28] for i in range(0, len(PROGRAM), 28)), library=openui_library, tools=TOOLS)"
    else:
        call_expr = "render_openui(PROGRAM, library=openui_library)"
        stream_expr = "render_stream((PROGRAM[i:i+28] for i in range(0, len(PROGRAM), 28)), library=openui_library)"

    if streaming_replay:
        lines.extend([
            'if st.button("▶ Replay Stream", type="primary"):',
            f"    {stream_expr}",
            "else:",
            f"    {call_expr}",
        ])
    else:
        lines.append(call_expr)

    lines.append("")
    return "\n".join(lines)


def write_exported_app(
    program: str,
    out_path: str,
    title: Optional[str] = None,
    streaming_replay: bool = False,
) -> str:
    from pathlib import Path

    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    code = export_to_streamlit_py(
        program,
        title=title or p.stem.replace("_", " ").title(),
        streaming_replay=streaming_replay,
    )
    p.write_text(code, encoding="utf-8")
    return str(p)
