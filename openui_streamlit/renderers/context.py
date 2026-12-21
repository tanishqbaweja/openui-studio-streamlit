"""Shared Streamlit rendering context and widget-key / state-binding helpers."""

import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlparse

import streamlit as st

from ..lang_core import is_element_node, resolve_state_field, validate_field, parse_structured_rules

_SAFE_DATA_IMAGE_RE = re.compile(r"^data:image/(?:png|jpeg|jpg|gif|webp|avif);base64,[A-Za-z0-9+/=]+$", re.IGNORECASE)


def is_safe_image_src(src: Any) -> Optional[str]:
    """Allow only http(s) URLs and raster base64 data URIs; block local paths, file://, and SVG/XSS URIs."""
    if not isinstance(src, str):
        return None
    cleaned = src.strip()
    if not cleaned or any(ord(ch) < 32 or ch.isspace() for ch in cleaned):
        return None
    if _SAFE_DATA_IMAGE_RE.match(cleaned):
        return cleaned
    try:
        parsed = urlparse(cleaned)
    except ValueError:
        return None
    if parsed.scheme.lower() in ("http", "https") and parsed.netloc:
        return cleaned
    return None


_ICON_MAP = {
    "check": "✅",
    "check-circle": "✅",
    "alert-triangle": "⚠️",
    "alert-circle": "🚨",
    "info": "ℹ️",
    "search": "🔍",
    "sparkles": "✨",
    "flame": "🔥",
    "zap": "⚡",
    "rocket": "🚀",
    "star": "⭐",
    "heart": "❤️",
    "user": "👤",
    "users": "👥",
    "mail": "✉️",
    "calendar": "📅",
    "clock": "🕒",
    "dollar-sign": "💲",
    "trending-up": "📈",
    "trending-down": "📉",
    "bar-chart": "📊",
    "pie-chart": "🥧",
    "database": "🗄️",
    "code": "💻",
    "terminal": "⌨️",
    "settings": "⚙️",
    "trash": "🗑️",
    "edit": "✏️",
    "plus": "➕",
    "minus": "➖",
    "download": "⬇️",
    "upload": "⬆️",
    "external-link": "🔗",
    "globe": "🌐",
    "lock": "🔒",
    "shield": "🛡️",
    "file": "📄",
    "folder": "📁",
    "send": "📨",
    "refresh-cw": "🔄",
    "play": "▶️",
    "pause": "⏸️",
    "x": "✖️",
}


def icon_glyph(name: Optional[str]) -> str:
    if not name:
        return "•"
    key = name.strip().lower()
    if key in _ICON_MAP:
        return _ICON_MAP[key]
    return "🔹"


@dataclass
class RenderContext:
    runtime: Any
    key_prefix: str = "openui"
    form_name: Optional[str] = None
    _counters: Dict[str, int] = field(default_factory=dict)
    form_validators: Dict[str, List[Callable[[], Optional[str]]]] = field(default_factory=dict)
    renderers: Dict[str, Callable[[Dict[str, Any], "RenderContext"], Any]] = field(default_factory=dict)
    last_errors: List[Dict[str, Any]] = field(default_factory=list)

    def next_key(self, node: Dict[str, Any], suffix: str = "") -> str:
        base = node.get("componentId") or node.get("statementId") or node.get("typeName") or "node"
        tag = f"{base}:{suffix}" if suffix else base
        idx = self._counters.get(tag, 0)
        self._counters[tag] = idx + 1
        return f"{self.key_prefix}:{tag}:{idx}"

    def child_context(self, form_name: Optional[str] = None) -> "RenderContext":
        return RenderContext(
            runtime=self.runtime,
            key_prefix=self.key_prefix,
            form_name=form_name if form_name is not None else self.form_name,
            _counters=self._counters,
            form_validators=self.form_validators,
            renderers=self.renderers,
            last_errors=self.last_errors,
        )

    def register_validator(self, form_name: Optional[str], fn: Callable[[], Optional[str]]) -> None:
        if not form_name:
            return
        self.form_validators.setdefault(form_name, []).append(fn)

    def validate_form(self, form_name: Optional[str]) -> bool:
        if not form_name:
            return True
        ok = True
        for fn in self.form_validators.get(form_name, []):
            if fn() is not None:
                ok = False
        return ok

    def render_node(self, node: Any) -> None:
        if node is None:
            return
        if isinstance(node, list):
            for item in node:
                self.render_node(item)
            return
        if isinstance(node, (str, int, float, bool)):
            st.write(node)
            return
        if not is_element_node(node):
            return
        tname = node["typeName"]
        fn = self.renderers.get(tname)
        if fn is None:
            lib = getattr(self.runtime, "library", None)
            comps = getattr(lib, "components", {}) if lib is not None else {}
            comp = comps.get(tname)
            fn = getattr(comp, "renderer", None) if comp else None
        if fn is None:
            self.last_errors.append(
                {
                    "code": "missing-renderer",
                    "component": tname,
                    "statementId": node.get("statementId"),
                    "message": f'No Streamlit renderer registered for component "{tname}"',
                }
            )
            st.caption(f"[{tname}]")
            return
        try:
            fn(node, self)
        except Exception as exc:
            self.last_errors.append(
                {
                    "code": "render-error",
                    "component": tname,
                    "statementId": node.get("statementId"),
                    "message": str(exc),
                }
            )
            st.warning(f"Render error in {tname}: {exc}")

    def resolve_field(self, name: str, binding_value: Any, component_type: str, default_value: Any = None) -> Dict[str, Any]:
        field_info = resolve_state_field(
            name,
            binding_value,
            self.runtime.store,
            self.runtime.evaluation_context,
            lambda fn: self.runtime.get_field_value(self.form_name, fn),
            lambda fn, nxt: self.runtime.set_field_value(self.form_name, component_type, fn, nxt),
        )
        if not field_info["isReactive"]:
            existing = self.runtime.get_field_value(self.form_name, name)
            if existing is None and default_value is not None:
                self.runtime.apply_default(
                    name=name,
                    default_value=default_value,
                    existing_value=existing,
                    form_name=self.form_name,
                    component_type=component_type,
                )
                field_info["value"] = default_value
        return field_info

    def sync_widget_state(self, wkey: str, store_val: Any) -> None:
        sync_key = f"__sync_{wkey}"
        if st.session_state.get(sync_key) != store_val or wkey not in st.session_state:
            st.session_state[wkey] = store_val
            st.session_state[sync_key] = store_val

    def check_field_rules(self, value: Any, rules: Any) -> Optional[str]:
        if not rules:
            return None
        return validate_field(value, parse_structured_rules(rules))

    def trigger_action(self, label: str, action: Any = None) -> None:
        if self.form_name and not self.validate_form(self.form_name):
            st.warning("Please fix the highlighted form validation errors.")
            return
        if self.runtime is None:
            return
        self.runtime.trigger_action_sync(label, self.form_name, action)
        # Check if an open_url action was emitted so we can surface a toast/link
        st.rerun()
