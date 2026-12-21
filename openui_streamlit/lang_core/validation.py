"""Schema validation and form field rule validation for OpenUI Lang 1.0."""

import json
import math
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from .ast_nodes import is_ast_node, is_element_node
from .builtins import ParamDef


class _InvalidSentinel:
    pass


INVALID = _InvalidSentinel()
_UNDEFINED = object()
SCALAR_TYPES = frozenset({"string", "number", "boolean"})


def _js_type(value: Any) -> str:
    if isinstance(value, list):
        return "array"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if value is None:
        return "object"  # typeof null === "object" in JS
    return "object"


def _ref_name(s: Dict[str, Any]) -> Optional[str]:
    ref = s.get("$ref")
    if isinstance(ref, str):
        return ref.split("/")[-1]
    return None


def _is_composite_schema(s: Dict[str, Any]) -> bool:
    return any(k in s for k in ("$ref", "anyOf", "oneOf", "allOf"))


def get_scalar_type_info(s: Dict[str, Any]) -> Dict[str, Any]:
    if isinstance(s.get("enum"), list):
        return {"enumValues": s["enum"]}
    if "const" in s:
        return {"enumValues": [s["const"]]}
    t = s.get("type")
    if t == "string":
        return {"expectedType": "string"}
    if t in ("number", "integer"):
        return {"expectedType": "number"}
    if t == "boolean":
        return {"expectedType": "boolean"}
    return {}


def get_schema_default_value(prop: Any) -> Tuple[bool, Any]:
    if not isinstance(prop, dict):
        return False, None
    if "default" in prop:
        return True, prop["default"]
    return False, None


def get_type_from_schema(prop: Any) -> Optional[str]:
    if not isinstance(prop, dict):
        return None
    ref = _ref_name(prop)
    if ref:
        return ref
    leaf = get_scalar_type_info(prop)
    if "enumValues" in leaf:
        return "|".join(json.dumps(v) for v in leaf["enumValues"])
    if "expectedType" in leaf:
        return leaf["expectedType"]
    return prop.get("type") if isinstance(prop.get("type"), str) else None


def build_params_signature(component: str, params: List[ParamDef]) -> str:
    parts: List[str] = []
    for p in params:
        t = get_type_from_schema(p.schema)
        marked = f"{p.name}*" if p.required else p.name
        parts.append(f"{marked}: {t}" if t else marked)
    return f"{component}({', '.join(parts)})"


def _check_type_mismatch(value: Any, info: Dict[str, Any]) -> Optional[Dict[str, str]]:
    actual = _js_type(value)
    if "enumValues" in info:
        if actual not in SCALAR_TYPES:
            return None
        # Exact Python match respecting bool vs int
        for ev in info["enumValues"]:
            if type(ev) is bool and type(value) is bool and ev == value:
                return None
            if type(ev) is not bool and type(value) is not bool and ev == value:
                return None
        return {
            "expected": f"one of [{', '.join(json.dumps(v) for v in info['enumValues'])}]",
            "actual": json.dumps(value),
        }
    exp = info.get("expectedType")
    if exp and exp != actual:
        return {"expected": exp, "actual": actual}
    return None


def _validation_message(component: str, path: str, issue: Dict[str, Any]) -> str:
    code = issue["code"]
    if code == "type-mismatch":
        return f'field "{path}" expects {issue["expected"]} but got {issue["actual"]}'
    if code == "missing-required":
        sig = issue.get("signature")
        return f'missing required field "{path}"' + (f" — signature: {sig}" if sig else "")
    if code == "null-required":
        sig = issue.get("signature")
        return f'required field "{path}" cannot be null' + (f" — signature: {sig}" if sig else "")
    if code == "unknown-component":
        avail = issue.get("available")
        return f'Unknown component "{component}" — not found in catalog or builtins' + (
            f". Available components: {', '.join(avail)}" if avail else ""
        )
    if code == "inline-reserved":
        return f"{component}() must be declared as a top-level statement, not used inline as a value"
    if code == "excess-args":
        declared = issue["declared"]
        got = issue["got"]
        return f"{component} takes {declared} arg(s), got {got} ({got - declared} excess dropped)"
    if code == "unknown-function":
        return f'Unknown function "@{component}": not a built-in or action step. The call evaluates to null'
    if code == "query-cycle":
        return f"Queries {', '.join(issue['cycle'])} read each other's results, so none of them can run first. They do not run"
    if code == "no-root":
        reason = issue.get("reason")
        if reason == "not-component":
            return "root does not evaluate to a component"
        if reason == "fallback":
            return f"No root statement. Rendering the first statement that calls the root component {component}"
        return f"No root statement, and no statement calls the root component {component}" if component else "No root statement"
    return code


def push_validation_issue(ctx: Dict[str, Any], component: str, path: str, issue: Dict[str, Any]) -> None:
    err: Dict[str, Any] = {
        "code": issue["code"],
        "component": component,
        "path": path,
        "message": _validation_message(component, path, issue),
        "statementId": ctx.get("currentStatementId"),
    }
    if issue["code"] == "no-root" and issue.get("reason") == "fallback":
        err["severity"] = "warning"
    ctx["errors"].append(err)


def resolve_invalid_value(required: bool, has_default: bool, default_value: Any) -> Any:
    if has_default:
        return default_value
    return INVALID if required else _UNDEFINED


def _validate_element_position(element: Dict[str, Any], s: Dict[str, Any], component: str, path: str, ctx: Dict[str, Any]) -> bool:
    if _is_composite_schema(s):
        return False
    if isinstance(s.get("type"), str) or isinstance(s.get("enum"), list) or "const" in s:
        push_validation_issue(
            ctx,
            component,
            path,
            {
                "code": "type-mismatch",
                "expected": s["type"] if isinstance(s.get("type"), str) else "a literal value",
                "actual": f'component "{element["typeName"]}"',
            },
        )
        return True
    return False


def _slot_ref_names(s: Dict[str, Any]) -> List[Optional[str]]:
    opts = s.get("anyOf") or s.get("oneOf") or [s]
    return [_ref_name(o) if isinstance(o, dict) else None for o in opts]


def _is_only_component_slot(s: Dict[str, Any], ctx: Dict[str, Any]) -> bool:
    cat = ctx.get("cat")
    if not cat:
        return False
    comps = cat.get("components", {})
    names = _slot_ref_names(s)
    return len(names) > 0 and all(n is not None and n in comps for n in names)


def _validate_object_value(value: Any, s: Dict[str, Any], component: str, path: str, ctx: Dict[str, Any]) -> Any:
    if not isinstance(value, dict):
        push_validation_issue(ctx, component, path, {"code": "type-mismatch", "expected": "object", "actual": _js_type(value)})
        return INVALID
    props = s.get("properties") if isinstance(s.get("properties"), dict) else {}
    required = s.get("required") if isinstance(s.get("required"), list) else []
    out: Optional[Dict[str, Any]] = None
    invalid = False

    if not ctx.get("partial"):
        for key in required:
            present = key in value
            if not present or value[key] is None:
                has_def, fallback = get_schema_default_value(props.get(key))
                if has_def:
                    if out is None:
                        out = dict(value)
                    out[key] = fallback
                    continue
                push_validation_issue(
                    ctx,
                    component,
                    f"{path}/{key}",
                    {"code": "null-required" if present else "missing-required"},
                )
                invalid = True

    for key, sub in props.items():
        if key not in value:
            continue
        next_val = validate_schema_value(value[key], sub, component, f"{path}/{key}", ctx)
        if next_val is INVALID:
            has_def, def_val = get_schema_default_value(sub)
            next_val = resolve_invalid_value(key in required, has_def, def_val)
            if next_val is INVALID:
                invalid = True
                continue
        if next_val is value[key]:
            continue
        if out is None:
            out = dict(value)
        if next_val is _UNDEFINED:
            out.pop(key, None)
        else:
            out[key] = next_val

    return INVALID if invalid else (out if out is not None else value)


def _validate_array_value(value: Any, s: Dict[str, Any], component: str, path: str, ctx: Dict[str, Any]) -> Any:
    if not isinstance(value, list):
        push_validation_issue(ctx, component, path, {"code": "type-mismatch", "expected": "array", "actual": _js_type(value)})
        return INVALID
    items = s.get("items")
    if not isinstance(items, dict):
        return value
    out: Optional[List[Any]] = None
    for i, item in enumerate(value):
        next_val = validate_schema_value(item, items, component, f"{path}/{i}", ctx)
        if next_val is not item and out is None:
            out = list(value[:i])
        if out is not None and next_val is not INVALID:
            out.append(next_val)
    return out if out is not None else value


def _validate_leaf_value(value: Any, s: Dict[str, Any], component: str, path: str, ctx: Dict[str, Any]) -> bool:
    leaf = get_scalar_type_info(s)
    if "expectedType" not in leaf and "enumValues" not in leaf:
        return False
    if "enumValues" in leaf and ctx.get("partial"):
        return False
    mismatch = _check_type_mismatch(value, leaf)
    if mismatch:
        push_validation_issue(ctx, component, path, {"code": "type-mismatch", **mismatch})
        return True
    return False


def validate_schema_value(value: Any, schema: Any, component: str, path: str, ctx: Dict[str, Any]) -> Any:
    if not isinstance(schema, dict):
        return value
    if value is None:
        return value
    if is_ast_node(value):
        return value
    if is_element_node(value):
        return INVALID if _validate_element_position(value, schema, component, path, ctx) else value
    if _is_composite_schema(schema):
        if not _is_only_component_slot(schema, ctx):
            return value
        names = [n or "" for n in _slot_ref_names(schema)]
        actual = "array" if isinstance(value, list) else ("plain object" if isinstance(value, dict) else _js_type(value))
        push_validation_issue(
            ctx,
            component,
            path,
            {"code": "type-mismatch", "expected": " | ".join(names), "actual": actual},
        )
        return INVALID

    t = schema.get("type")
    if t == "object":
        return _validate_object_value(value, schema, component, path, ctx)
    if t == "array":
        return _validate_array_value(value, schema, component, path, ctx)
    return INVALID if _validate_leaf_value(value, schema, component, path, ctx) else value


# ─── Form Field Validation Rules (spec 5.4) ──────────────────────────────────

_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_FLOAT_PREFIX_RE = re.compile(r"^\s*[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")


def _is_empty_field(value: Any) -> bool:
    if value is None or value == "":
        return True
    if isinstance(value, list) and len(value) == 0:
        return True
    if isinstance(value, dict):
        if "value" in value:
            return _is_empty_field(value["value"])
        if len(value) == 0:
            return True
    return False


def _parse_float_js(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return None if isinstance(value, float) and math.isnan(value) else float(value)
    if isinstance(value, str):
        m = _FLOAT_PREFIX_RE.match(value)
        if not m:
            return None
        try:
            return float(m.group(0).strip())
        except ValueError:
            return None
    return None


def parse_structured_rules(rules: Any) -> List[Dict[str, Any]]:
    if not isinstance(rules, dict):
        return []
    out: List[Dict[str, Any]] = []
    for key, val in rules.items():
        if val is False or val is None:
            continue
        if val is True:
            out.append({"type": key})
        else:
            out.append({"type": key, "arg": val})
    return out


def validate_field(value: Any, rules: List[Dict[str, Any]]) -> Optional[str]:
    for rule in rules:
        rtype = rule.get("type")
        arg = rule.get("arg")
        if rtype == "required":
            if _is_empty_field(value):
                return "This field is required"
            if isinstance(value, dict):
                vals = list(value.values())
                if vals and all(isinstance(v, bool) for v in vals) and not any(vals):
                    return "At least one option is required"
        elif rtype == "email":
            if _is_empty_field(value):
                continue
            if not isinstance(value, str) or not _EMAIL_RE.match(value):
                return "Please enter a valid email"
        elif rtype == "url":
            if _is_empty_field(value):
                continue
            if not isinstance(value, str):
                return "Please enter a valid URL"
            try:
                parsed = urlparse(value)
                if not parsed.scheme or not parsed.netloc:
                    return "Please enter a valid URL"
            except Exception:
                return "Please enter a valid URL"
        elif rtype == "numeric":
            if _is_empty_field(value):
                continue
            if _parse_float_js(value) is None:
                return "Must be a number"
        elif rtype == "min":
            if _is_empty_field(value) or isinstance(arg, bool):
                continue
            n = _parse_float_js(value)
            if n is None:
                continue
            try:
                m = float(arg)
            except (TypeError, ValueError):
                continue
            if math.isnan(m):
                continue
            if n < m:
                return f"Must be at least {arg}"
        elif rtype == "max":
            if _is_empty_field(value) or isinstance(arg, bool):
                continue
            n = _parse_float_js(value)
            if n is None:
                continue
            try:
                m = float(arg)
            except (TypeError, ValueError):
                continue
            if math.isnan(m):
                continue
            if n > m:
                return f"Must be no more than {arg}"
        elif rtype == "minLength":
            if _is_empty_field(value) or not isinstance(value, str) or isinstance(arg, bool):
                continue
            try:
                limit = int(arg)
            except (TypeError, ValueError, OverflowError):
                continue
            if len(value) < limit:
                return f"Must be at least {limit} characters"
        elif rtype == "maxLength":
            if _is_empty_field(value) or not isinstance(value, str) or isinstance(arg, bool):
                continue
            try:
                limit = int(arg)
            except (TypeError, ValueError, OverflowError):
                continue
            if len(value) > limit:
                return f"Must be no more than {limit} characters"
        elif rtype == "pattern":
            if _is_empty_field(value) or not isinstance(value, str) or not isinstance(arg, str):
                continue
            try:
                if not re.search(arg, value):
                    return "Invalid format"
            except re.error:
                continue
    return None
