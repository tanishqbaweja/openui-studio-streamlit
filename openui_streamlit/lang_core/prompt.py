"""System prompt generator matching OpenUI 1.0 LibrarySpec (spec/prompt.md)."""

import json
from typing import Any, Dict, List, Optional

from .builtins import BUILTIN_STEPS, BUILTINS

PREAMBLE = (
    "You are an AI assistant that responds using openui-lang, a declarative UI language. "
    "Your ENTIRE response must be valid openui-lang code — no markdown, no explanations, just openui-lang."
)


def _json_schema_type_str(schema: Dict[str, Any]) -> str:
    t = schema.get("type")
    if t == "string":
        enum_vals = schema.get("enum")
        if isinstance(enum_vals, list):
            return " | ".join(f'"{v}"' for v in enum_vals)
        return "string"
    if t in ("number", "integer"):
        return "number"
    if t == "boolean":
        return "boolean"
    if t == "array":
        items = schema.get("items")
        if isinstance(items, dict):
            return f"{_json_schema_type_str(items)}[]"
        return "any[]"
    if t == "object":
        props = schema.get("properties")
        if isinstance(props, dict) and props:
            req = set(schema.get("required") or [])
            fields = [f"{k}{'' if k in req else '?'}: {_json_schema_type_str(v)}" for k, v in props.items()]
            return "{" + ", ".join(fields) + "}"
        return "object"
    return "any"


def _default_for_schema(schema: Dict[str, Any]) -> Any:
    t = schema.get("type")
    if t == "string":
        return ""
    if t in ("number", "integer"):
        return 0
    if t == "boolean":
        return False
    if t == "array":
        return []
    if t == "object":
        props = schema.get("properties")
        if isinstance(props, dict) and props:
            return {k: _default_for_schema(v) for k, v in props.items()}
        return {}
    return None


def _function_line(sig: str, desc: Optional[str] = None) -> str:
    return f"@{sig} — {desc}" if desc else f"@{sig}"


def _syntax_rules(root_name: str, supports_expressions: bool, bindings: bool) -> str:
    lines = [
        "## Syntax Rules",
        "",
        "1. Each statement is on its own line: `identifier = Expression`",
        f"2. `root` is the entry point — every program must define `root = {root_name}(...)`",
        '3. Expressions are: strings ("..."), numbers, booleans (true/false), null, arrays ([...]), objects ({...}), or component calls TypeName(arg1, arg2, ...)',
        "4. Use references for readability: define `name = ...` on one line, then use `name` later",
        "5. EVERY variable (except root) MUST be referenced by at least one other variable. Unreferenced variables are silently dropped and will NOT render. Always include defined variables in their parent's children/items array.",
        '6. Arguments are POSITIONAL (order matters, not names). Write `SomeComp([children], "row", "l")` NOT `SomeComp([children], direction: "row", gap: "l")` — colon syntax is NOT supported and silently breaks',
        "7. Optional arguments can be omitted from the end",
    ]
    n = 8
    if bindings:
        lines.append(f"{n}. Declare mutable state with `$varName = defaultValue`. Components marked with `$binding` can read/write these. Undeclared $variables are auto-created with null default.")
        n += 1
    if supports_expressions:
        for rule in (
            'String concatenation: `"text" + $var + "more"`',
            "Dot member access: `query.field` reads a field; on arrays it extracts that field from every element",
            "Index access: `arr[0]`, `data[index]`",
            "Arithmetic operators: +, -, *, /, % (work on numbers; + is string concat when either side is a string)",
            "Comparison: ==, !=, >, <, >=, <=",
            "Logical: &&, ||, ! (prefix)",
            "Ternary: `condition ? valueIfTrue : valueIfFalse`",
            "Parentheses for grouping: `(a + b) * c`",
        ):
            lines.append(f"{n}. {rule}")
            n += 1
    lines.append("- Strings use double quotes with backslash escaping")
    return "\n".join(lines)


def _component_signatures(spec: Dict[str, Any], tool_calls: bool, bindings: bool, uses_action_expr: bool) -> str:
    components = spec.get("components") or {}
    lines = [
        "## Component Signatures",
        "",
        "Arguments marked with ? are optional. Sub-components can be inline or referenced; prefer references for better streaming.",
    ]
    if uses_action_expr:
        steps = [s.name for s in BUILTIN_STEPS.values() if not (s.name == "Run" and not tool_calls) and not (s.name in ("Set", "Reset") and not bindings)]
        steps.extend((spec.get("actions") or {}).keys())
        lines.append(
            f"Props typed `ActionExpression` accept one @step, or Action([@steps...]) for several. "
            f"See the Action section for available steps ({', '.join('@' + s for s in steps)})."
        )
    if bindings or any("$binding" in (c.get("signature") or "") for c in components.values()):
        lines.append("Props marked `$binding<type>` accept a `$variable` reference for two-way binding.")

    def fmt(comp: Dict[str, Any]) -> str:
        desc = comp.get("description")
        return f"{comp['signature']} — {desc}" if desc else comp["signature"]

    groups = spec.get("componentGroups") or []
    if groups:
        grouped = set()
        for grp in groups:
            lines.extend(["", f"### {grp['name']}"])
            for name in grp.get("components") or []:
                if name in grouped or name not in components:
                    continue
                grouped.add(name)
                lines.append(fmt(components[name]))
            for note in grp.get("notes") or []:
                lines.append(note)
        ungrouped = [n for n in components if n not in grouped]
        if ungrouped:
            lines.extend(["", "### Other"])
            for name in ungrouped:
                lines.append(fmt(components[name]))
    else:
        lines.append("")
        for comp in components.values():
            lines.append(fmt(comp))
    return "\n".join(lines)


def generate_system_prompt(library: Any, prompt_options: Optional[Dict[str, Any]] = None) -> str:
    spec = library.to_spec() if hasattr(library, "to_spec") else dict(library)
    opts = dict(prompt_options or {})
    merged = {**spec, **opts}

    root_name = merged.get("root") or "Root"
    tools = merged.get("tools") or []
    has_tools = bool(tools)
    tool_calls = merged.get("toolCalls", has_tools)
    bindings = merged.get("bindings", tool_calls)
    supports_expressions = bool(tool_calls or bindings)
    components = merged.get("components") or {}
    uses_action_expr = any("ActionExpression" in (c.get("signature") or "") or ": @" in (c.get("signature") or "") or "| @" in (c.get("signature") or "") for c in components.values())

    parts: List[str] = [
        merged.get("preamble") or PREAMBLE,
        "",
        _syntax_rules(root_name, supports_expressions, bool(bindings)),
        "",
        _component_signatures(merged, bool(tool_calls), bool(bindings), uses_action_expr),
    ]

    custom_fns = [_function_line(f["signature"], f.get("description")) for f in (merged.get("functions") or {}).values()]
    if merged.get("builtinFunctions", supports_expressions):
        fn_lines = [_function_line(b.signature, b.description) for b in BUILTINS.values()] + custom_fns
        parts.extend(
            [
                "",
                "## Built-in Functions\n\nData functions prefixed with `@` to distinguish from components. "
                "These are the ONLY functions available — do NOT invent new ones.\n\n"
                + "\n".join(fn_lines),
            ]
        )
    elif custom_fns:
        parts.extend(["", "## Built-in Functions\n\n" + "\n".join(custom_fns)])

    if tool_calls:
        parts.extend(
            [
                "",
                "## Query — Live Data Fetching\n\n"
                "`metrics = Query(\"tool_name\", {arg1: value, arg2: $binding}, {defaultField: 0}, refreshInterval?)`",
                "",
                "## Mutation — Write Operations\n\n"
                "`result = Mutation(\"tool_name\", {arg1: $binding})` — triggered via `@Run(result)`.",
            ]
        )

    custom_actions = [f"- {_function_line(a['signature'], a.get('description'))}" for a in (merged.get("actions") or {}).values()]
    if uses_action_expr or custom_actions:
        step_lines = [
            f"- {_function_line(s.signature, s.description)}"
            for s in BUILTIN_STEPS.values()
            if not (s.name == "Run" and not tool_calls) and not (s.name in ("Set", "Reset") and not bindings)
        ] + custom_actions
        parts.extend(
            [
                "",
                "## Action — Button Behavior\n\n"
                "Pass one `@`-prefixed step bare or `Action([...])` for multiple steps.\n\nAvailable steps:\n"
                + "\n".join(step_lines),
            ]
        )

    if tools:
        t_lines = ["## Available Tools", ""]
        for t in tools:
            if isinstance(t, str):
                t_lines.append(f"- {t}")
            else:
                t_lines.append(f"- {t['name']}: {t.get('description', '')}")
        parts.extend(["", "\n".join(t_lines)])

    parts.extend(
        [
            "",
            "## Hoisting & Streaming (CRITICAL)\n\n"
            f"Always write `root = {root_name}(...)` first so the UI shell appears immediately as tokens stream in.",
        ]
    )

    examples = list(merged.get("examples") or []) + list(merged.get("toolExamples") or [])
    if examples:
        parts.extend(["", "## Examples", ""] + examples)

    if merged.get("editMode"):
        parts.extend(["", "## Edit Mode\n\nOutput ONLY statements that changed or are new. Everything else is kept automatically."])

    if merged.get("inlineMode"):
        parts.extend(["", "## Inline Mode\n\nWrap openui-lang code in triple-backtick fences (`openui-lang`)."])

    for rule in merged.get("additionalRules") or []:
        parts.append(f"- {rule}")

    return "\n".join(parts)
