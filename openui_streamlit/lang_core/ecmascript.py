"""ECMA-262 coercion, equality, formatting, and sorting helpers for OpenUI Lang 1.0 parity."""

import math
import re
import unicodedata
from typing import Any, Tuple, Union

_HEX_RE = re.compile(r"^0[xX][0-9a-fA-F]+$")
_BIN_RE = re.compile(r"^0[bB][01]+$")
_OCT_RE = re.compile(r"^0[oO][0-7]+$")
_DECIMAL_RE = re.compile(r"^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$")


def normalize_num(val: Union[int, float]) -> Union[int, float]:
    if isinstance(val, bool):
        return 1 if val else 0
    if isinstance(val, float):
        if math.isnan(val) or math.isinf(val):
            return val
        if val == 0.0:
            return 0
        if val.is_integer() and abs(val) < 1e16:
            return int(val)
    return val


def to_number(val: Any) -> Union[int, float]:
    """ECMA-262 ToNumber / OpenUI toNumber (NaN never appears; returns 0 instead)."""
    if isinstance(val, bool):
        return 1 if val else 0
    if isinstance(val, (int, float)):
        if isinstance(val, float) and math.isnan(val):
            return 0
        return normalize_num(val)
    if isinstance(val, str):
        s = val.strip()
        if s == "":
            return 0
        if s in ("Infinity", "+Infinity"):
            return math.inf
        if s == "-Infinity":
            return -math.inf
        if _HEX_RE.match(s):
            return int(s, 16)
        if _BIN_RE.match(s):
            return int(s, 2)
        if _OCT_RE.match(s):
            return int(s, 8)
        if not _DECIMAL_RE.match(s):
            return 0
        try:
            f = float(s)
            if math.isnan(f):
                return 0
            return normalize_num(f)
        except ValueError:
            return 0
    return 0


def _strict_str_to_number(val: str) -> float:
    """ECMA-262 StringNumericLiteral conversion used by IsLooselyEqual (returns nan on invalid)."""
    s = val.strip()
    if s == "":
        return 0.0
    if s in ("Infinity", "+Infinity"):
        return math.inf
    if s == "-Infinity":
        return -math.inf
    if _HEX_RE.match(s):
        return float(int(s, 16))
    if _BIN_RE.match(s):
        return float(int(s, 2))
    if _OCT_RE.match(s):
        return float(int(s, 8))
    if not _DECIMAL_RE.match(s):
        return math.nan
    try:
        return float(s)
    except ValueError:
        return math.nan


def js_truthy(val: Any) -> bool:
    """ECMA-262 ToBoolean: [] and {} and ElementNodes are truthy."""
    if val is None:
        return False
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        if isinstance(val, float) and math.isnan(val):
            return False
        return val != 0
    if isinstance(val, str):
        return len(val) > 0
    return True


def to_js_string(val: Any) -> str:
    """ECMA-262 ToString / String(val ?? '') for + concatenation and display."""
    if val is None:
        return ""
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, (int, float)):
        if isinstance(val, float):
            if math.isnan(val):
                return "NaN"
            if math.isinf(val):
                return "Infinity" if val > 0 else "-Infinity"
            if val == 0.0:
                return "0"
            if val.is_integer() and abs(val) < 1e21:
                return str(int(val))
        return str(val)
    if isinstance(val, str):
        return val
    if isinstance(val, list):
        return ",".join(to_js_string(x) for x in val)
    if isinstance(val, dict):
        return "[object Object]"
    return str(val)


def js_loose_eq(a: Any, b: Any) -> bool:
    """ECMA-262 IsLooselyEqual (==)."""
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    if isinstance(a, bool):
        return js_loose_eq(1 if a else 0, b)
    if isinstance(b, bool):
        return js_loose_eq(a, 1 if b else 0)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
            return False
        return a == b
    if isinstance(a, str) and isinstance(b, str):
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, str):
        nb = _strict_str_to_number(b)
        return not math.isnan(nb) and a == nb
    if isinstance(a, str) and isinstance(b, (int, float)):
        na = _strict_str_to_number(a)
        return not math.isnan(na) and na == b
    if isinstance(a, (list, dict)) and isinstance(b, (list, dict)):
        return a is b
    return False


def js_round(x: float) -> int:
    """ECMA-262 Math.round: halves round toward +Infinity."""
    if math.isnan(x) or math.isinf(x):
        return 0
    return math.floor(x + 0.5)


def is_js_numeric_value(val: Any) -> bool:
    """Matches JS check used by @Sort: number or non-empty string that parses as a finite/valid number."""
    if isinstance(val, bool):
        return False
    if isinstance(val, (int, float)):
        return not (isinstance(val, float) and math.isnan(val))
    if isinstance(val, str) and val != "":
        return not math.isnan(_strict_str_to_number(val))
    return False


def locale_sort_key(val: Any) -> Tuple[str, str, str]:
    """Approximates JS localeCompare collation: base letters ('é'->'e' < 'Z'), then diacritics, then lowercase < uppercase."""
    s = "" if val is None else to_js_string(val)
    folded = s.casefold()
    base = "".join(ch for ch in unicodedata.normalize("NFKD", folded) if not unicodedata.combining(ch))
    return (base, folded, s.swapcase())
