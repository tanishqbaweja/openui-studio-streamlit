"""Built-in functions, action steps, and reserved calls for OpenUI Lang 1.0."""

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from .ecmascript import (
    is_js_numeric_value,
    js_loose_eq,
    js_round,
    locale_sort_key,
    normalize_num,
    to_js_string,
    to_number,
)
import math


def resolve_field(obj: Any, path: str) -> Any:
    if not path or obj is None:
        return None
    if "." not in path:
        return obj.get(path) if isinstance(obj, dict) else None
    cur = obj
    for p in path.split("."):
        if cur is None or not isinstance(cur, dict):
            return None
        cur = cur.get(p)
    return cur


def _sum_of(arr: List[Any]) -> float:
    total: float = 0
    for item in arr:
        total += to_number(item)
    return normalize_num(total)


def _elementwise(value: Any, fn: Callable[[Any], Any]) -> Any:
    if isinstance(value, list):
        return [_elementwise(item, fn) for item in value]
    return normalize_num(fn(to_number(value)))


def _fn_count(args: Dict[str, Any]) -> int:
    arr = args.get("array")
    return len(arr) if isinstance(arr, list) else 0


def _fn_first(args: Dict[str, Any]) -> Any:
    arr = args.get("array")
    return arr[0] if isinstance(arr, list) and len(arr) > 0 else None


def _fn_last(args: Dict[str, Any]) -> Any:
    arr = args.get("array")
    return arr[-1] if isinstance(arr, list) and len(arr) > 0 else None


def _fn_sum(args: Dict[str, Any]) -> Any:
    arr = args.get("numbers")
    return _sum_of(arr) if isinstance(arr, list) else 0


def _fn_avg(args: Dict[str, Any]) -> Any:
    arr = args.get("numbers")
    if isinstance(arr, list) and len(arr) > 0:
        return normalize_num(_sum_of(arr) / len(arr))
    return 0


def _fn_min(args: Dict[str, Any]) -> Any:
    arr = args.get("numbers")
    if not isinstance(arr, list) or not arr:
        return 0
    best = to_number(arr[0])
    for item in arr[1:]:
        v = to_number(item)
        if v < best:
            best = v
    return normalize_num(best)


def _fn_max(args: Dict[str, Any]) -> Any:
    arr = args.get("numbers")
    if not isinstance(arr, list) or not arr:
        return 0
    best = to_number(arr[0])
    for item in arr[1:]:
        v = to_number(item)
        if v > best:
            best = v
    return normalize_num(best)


def _fn_sort(args: Dict[str, Any]) -> Any:
    arr = args.get("array")
    if not isinstance(arr, list):
        return arr
    f = to_js_string(args.get("field") if args.get("field") is not None else "")
    desc = to_js_string(args.get("direction") if args.get("direction") is not None else "asc") == "desc"

    def extract(item: Any) -> Any:
        return resolve_field(item, f) if f else item

    # Sort preserves stability in Python; handle mixed numeric vs string groups via comparator
    from functools import cmp_to_key

    def cmp(a: Any, b: Any) -> int:
        av = extract(a)
        bv = extract(b)
        if is_js_numeric_value(av) and is_js_numeric_value(bv):
            na = to_number(av)
            nb = to_number(bv)
            diff = -1 if na < nb else (1 if na > nb else 0)
            return -diff if desc else diff
        ka = locale_sort_key(av)
        kb = locale_sort_key(bv)
        diff = -1 if ka < kb else (1 if ka > kb else 0)
        return -diff if desc else diff

    return sorted(arr, key=cmp_to_key(cmp))


def _fn_filter(args: Dict[str, Any]) -> List[Any]:
    arr = args.get("array")
    if not isinstance(arr, list):
        return []
    f = to_js_string(args.get("field") if args.get("field") is not None else "")
    raw_op = args.get("operator")
    op = to_js_string(raw_op) if raw_op is not None else "=="
    target = args.get("value")

    out: List[Any] = []
    for item in arr:
        v = resolve_field(item, f) if f else item
        matched = False
        if op == "==":
            matched = js_loose_eq(v, target)
        elif op == "!=":
            matched = not js_loose_eq(v, target)
        elif op == ">":
            matched = to_number(v) > to_number(target)
        elif op == "<":
            matched = to_number(v) < to_number(target)
        elif op == ">=":
            matched = to_number(v) >= to_number(target)
        elif op == "<=":
            matched = to_number(v) <= to_number(target)
        elif op == "contains":
            matched = to_js_string(target) in to_js_string(v)
        if matched:
            out.append(item)
    return out


def _fn_round(args: Dict[str, Any]) -> Any:
    number = args.get("number")
    decimals = args.get("decimals")
    d = to_number(decimals) if decimals is not None else 0
    if not math.isfinite(d) or abs(d) > 100:
        return _elementwise(number, lambda n: normalize_num(float(n)))
    try:
        factor = 10 ** d
    except OverflowError:
        return _elementwise(number, lambda n: normalize_num(float(n)))

    def r(n: Any) -> Any:
        try:
            scaled = float(n) * factor
            if not math.isfinite(scaled):
                return normalize_num(float(n))
            val = js_round(scaled) / factor
            return normalize_num(val)
        except (OverflowError, ZeroDivisionError):
            return normalize_num(float(n))

    return _elementwise(number, r)


def _fn_abs(args: Dict[str, Any]) -> Any:
    return _elementwise(args.get("number"), abs)


def _fn_floor(args: Dict[str, Any]) -> Any:
    return _elementwise(args.get("number"), lambda n: n if not math.isfinite(n) else math.floor(n))


def _fn_ceil(args: Dict[str, Any]) -> Any:
    return _elementwise(args.get("number"), lambda n: n if not math.isfinite(n) else math.ceil(n))


@dataclass
class BuiltinFuncDef:
    name: str
    description: str
    signature: str
    params: List[str]
    fn: Optional[Callable[[Dict[str, Any]], Any]] = None
    lazy: bool = False


BUILTINS: Dict[str, BuiltinFuncDef] = {
    "Count": BuiltinFuncDef("Count", "Returns array length", "Count(array: any[]) -> number", ["array"], _fn_count),
    "First": BuiltinFuncDef("First", "Returns first element of array", "First(array: any[]) -> any", ["array"], _fn_first),
    "Last": BuiltinFuncDef("Last", "Returns last element of array", "Last(array: any[]) -> any", ["array"], _fn_last),
    "Sum": BuiltinFuncDef("Sum", "Sum of numeric array", "Sum(numbers: number[]) -> number", ["numbers"], _fn_sum),
    "Avg": BuiltinFuncDef("Avg", "Average of numeric array", "Avg(numbers: number[]) -> number", ["numbers"], _fn_avg),
    "Min": BuiltinFuncDef("Min", "Minimum value in array", "Min(numbers: number[]) -> number", ["numbers"], _fn_min),
    "Max": BuiltinFuncDef("Max", "Maximum value in array", "Max(numbers: number[]) -> number", ["numbers"], _fn_max),
    "Sort": BuiltinFuncDef("Sort", 'Sort array by field. Direction: "asc" (default) or "desc"', 'Sort(array: any[], field: string, direction?: "asc" | "desc") -> any[]', ["array", "field", "direction"], _fn_sort),
    "Filter": BuiltinFuncDef("Filter", "Filter array by field value", 'Filter(array: any[], field: string, operator: "==" | "!=" | ">" | "<" | ">=" | "<=" | "contains", value: any) -> any[]', ["array", "field", "operator", "value"], _fn_filter),
    "Round": BuiltinFuncDef("Round", "Round to N decimal places (default 0)", "Round(number: number | number[], decimals?: number) -> number | number[]", ["number", "decimals"], _fn_round),
    "Abs": BuiltinFuncDef("Abs", "Absolute value", "Abs(number: number | number[]) -> number | number[]", ["number"], _fn_abs),
    "Floor": BuiltinFuncDef("Floor", "Round down to nearest integer", "Floor(number: number | number[]) -> number | number[]", ["number"], _fn_floor),
    "Ceil": BuiltinFuncDef("Ceil", "Round up to nearest integer", "Ceil(number: number | number[]) -> number | number[]", ["number"], _fn_ceil),
    "Each": BuiltinFuncDef(
        "Each",
        "Evaluate template for each element. varName is the loop variable — use it ONLY inside the template expression (inline). Do NOT create a separate statement for the template.",
        "Each(array: any[], varName: string, template: any)",
        ["array", "varName", "template"],
        fn=None,
        lazy=True,
    ),
}

ACTION_STEPS = {
    "Run": "run",
    "ToAssistant": "continue_conversation",
    "OpenUrl": "open_url",
    "Set": "set",
    "Reset": "reset",
}

BUILTIN_ACTION_NAMES = ("Run", "ToAssistant", "OpenUrl", "Set", "Reset")


@dataclass
class BuiltinStepDef:
    name: str
    description: str
    signature: str
    params: List[str]
    lazy: bool = False
    step: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None


BUILTIN_STEPS: Dict[str, BuiltinStepDef] = {
    "Run": BuiltinStepDef(
        "Run",
        "Execute a Mutation or re-fetch a Query (ref must be a declared Query/Mutation)",
        "Run(ref: Query | Mutation)",
        ["ref"],
        lazy=True,
    ),
    "ToAssistant": BuiltinStepDef(
        "ToAssistant",
        'Send a message to the assistant (for conversational buttons like "Tell me more", "Explain this"). The optional context is any value (object, array, string, number) passed to the assistant as hidden data, e.g. @ToAssistant("Show details", {orderId: 42})',
        "ToAssistant(message: string, context?: any)",
        ["message", "context"],
        step=lambda a: {
            "type": ACTION_STEPS["ToAssistant"],
            "message": "" if a.get("message") is None else to_js_string(a.get("message")),
            **({"context": a.get("context")} if a.get("context") is not None else {}),
        },
    ),
    "OpenUrl": BuiltinStepDef(
        "OpenUrl",
        "Navigate to a URL",
        "OpenUrl(url: string)",
        ["url"],
        step=lambda a: {
            "type": ACTION_STEPS["OpenUrl"],
            "url": "" if a.get("url") is None else to_js_string(a.get("url")),
        },
    ),
    "Set": BuiltinStepDef(
        "Set",
        "Set a $variable to a specific value",
        "Set(variable: $variable, value: any)",
        ["variable", "value"],
        lazy=True,
    ),
    "Reset": BuiltinStepDef(
        "Reset",
        'Reset $variables to their declared defaults; pass several to reset each (e.g. @Reset($title, $priority) restores $title="" and $priority="medium")',
        "Reset(variable: $variable)",
        ["variable"],
        lazy=True,
    ),
}

RESERVED_CALLS = frozenset({"Query", "Mutation"})


@dataclass
class ParamDef:
    name: str
    required: bool = False
    default_value: Any = None
    has_default: bool = False
    schema: Any = None


@dataclass
class CallDef:
    kind: str  # "function" | "action"
    params: List[ParamDef]
    builtin: bool = False
    lazy: bool = False


BUILTIN_CALLS: Dict[str, CallDef] = {
    **{
        name: CallDef("function", [ParamDef(name=p) for p in b.params], builtin=True, lazy=b.lazy)
        for name, b in BUILTINS.items()
    },
    **{
        name: CallDef("action", [ParamDef(name=p) for p in s.params], builtin=True, lazy=s.lazy)
        for name, s in BUILTIN_STEPS.items()
    },
    "Action": CallDef("action", [ParamDef(name="steps", required=True)], builtin=True, lazy=True),
}


def get_call_defs(cat: Optional[Dict[str, Any]]) -> Dict[str, CallDef]:
    if cat and isinstance(cat.get("callDefs"), dict):
        return cat["callDefs"]
    return BUILTIN_CALLS


def is_builtin(name: str) -> bool:
    return name in BUILTIN_CALLS


def is_step(name: str, actions: Optional[Dict[str, Any]] = None) -> bool:
    cd = BUILTIN_CALLS.get(name)
    if cd and cd.kind == "action":
        return True
    return bool(actions and name in actions)


def is_reserved_call(name: str) -> bool:
    return name in RESERVED_CALLS
