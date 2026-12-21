"""Native Streamlit integration: `render_openui` and live streaming `render_stream`."""

import math
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional
from urllib.parse import urlparse

import streamlit as st

from .lang_core import RendererRuntime
from .lang_core.query_manager import ToolProviderLike
from .library import Library
from .renderers import STANDARD_RENDERERS, RenderContext
from .standard_library import openui_library


def _is_safe_http_url(url: str) -> bool:
    try:
        parsed = urlparse(url.strip())
        return parsed.scheme.lower() in ("http", "https") and bool(parsed.netloc)
    except ValueError:
        return False


def _get_or_create_runtime(
    key: str,
    library: Library,
    tools: Optional[ToolProviderLike],
    on_action: Optional[Callable[[Dict[str, Any]], None]],
    initial_state: Optional[Dict[str, Any]],
    on_error: Optional[Callable[[List[Dict[str, Any]]], None]] = None,
) -> RendererRuntime:
    rt_key = f"__openui_rt_{key}"
    lib_sig = (
        getattr(library, "id", None),
        getattr(library, "root", None),
        tuple(sorted(library.components.keys())),
        tuple(sorted(getattr(library, "functions", {}).keys())),
        tuple(sorted(getattr(library, "actions", {}).keys())),
    )
    sig_key = f"__openui_libsig_{key}"
    events_key = f"__openui_events_{key}"
    errors_key = f"__openui_errors_{key}"
    url_key = f"__openui_open_url_{key}"

    if events_key not in st.session_state:
        st.session_state[events_key] = []
    if errors_key not in st.session_state:
        st.session_state[errors_key] = []

    def _handle_action(event: Dict[str, Any]) -> None:
        evs = st.session_state[events_key]
        evs.append(event)
        if len(evs) > 200:
            del evs[:-200]
        url_val = (event.get("params") or {}).get("url") or event.get("url")
        if event.get("type") == "open_url" and url_val and _is_safe_http_url(str(url_val)):
            st.session_state[url_key] = str(url_val).strip()
        if on_action is not None:
            on_action(event)

    def _handle_error(errs: List[Dict[str, Any]]) -> None:
        st.session_state[errors_key] = errs
        if on_error is not None:
            on_error(errs)

    if rt_key not in st.session_state or st.session_state.get(sig_key) != lib_sig:
        rt = RendererRuntime(
            library=library,
            tool_provider=tools,
            on_action=_handle_action,
            on_error=_handle_error,
            initial_state=initial_state,
        )
        st.session_state[rt_key] = rt
        st.session_state[sig_key] = lib_sig
    else:
        rt = st.session_state[rt_key]
        rt.library = library
        rt.on_action = _handle_action
        rt.on_error = _handle_error
        if tools is not None:
            rt.query_manager.set_provider(tools)

    return rt


def _render_tree(
    tree: Dict[str, Any],
    rt: RendererRuntime,
    key: str,
    show_errors: bool = True,
    persist_errors: bool = True,
) -> List[Dict[str, Any]]:
    renderers = dict(STANDARD_RENDERERS)
    for cname, cdef in rt.library.components.items():
        if cdef.renderer is not None:
            renderers[cname] = cdef.renderer

    ctx = RenderContext(runtime=rt, key_prefix=key, renderers=renderers)
    root_el = tree.get("root")
    if root_el is not None:
        ctx.render_node(root_el)

    pending_url = st.session_state.pop(f"__openui_open_url_{key}", None)
    if pending_url and _is_safe_http_url(str(pending_url)):
        st.link_button(f"Open {pending_url}", url=str(pending_url))

    q_errs = tree.get("queryErrors") or []
    r_errs = tree.get("runtimeErrors") or []
    parse_res = tree.get("parseResult") or {}
    p_errs = [e for e in (parse_res.get("meta", {}).get("errors") or []) if e.get("severity") != "warning"]
    combined: List[Dict[str, Any]] = []
    seen = set()
    for err in [*p_errs, *r_errs, *q_errs, *ctx.last_errors]:
        sig = (err.get("code"), err.get("statementId"), err.get("message")) if isinstance(err, dict) else (None, None, str(err))
        if sig not in seen:
            combined.append(err)
            seen.add(sig)
    combined = combined[-100:]

    if persist_errors:
        errors_key = f"__openui_errors_{key}"
        prev = st.session_state.get(errors_key, [])
        if prev != combined:
            st.session_state[errors_key] = combined
            had_render_err = any(isinstance(e, dict) and e.get("code") == "render-error" for e in prev)
            if rt.on_error is not None and (ctx.last_errors or had_render_err):
                rt.on_error(combined)

    if show_errors and combined:
        with st.expander("OpenUI Diagnostics", expanded=False):
            for err in combined:
                st.caption(f"`{err.get('code')}` ({err.get('statementId') or 'program'}): {err.get('message')}")
    return list(ctx.last_errors)


def render_openui(
    response: str,
    library: Library = openui_library,
    is_streaming: bool = False,
    tools: Optional[ToolProviderLike] = None,
    on_action: Optional[Callable[[Dict[str, Any]], None]] = None,
    on_error: Optional[Callable[[List[Dict[str, Any]]], None]] = None,
    initial_state: Optional[Dict[str, Any]] = None,
    key: str = "openui",
    show_errors: bool = False,
) -> Dict[str, Any]:
    """Parse, evaluate, and natively render an OpenUI Lang program in Streamlit."""
    rt = _get_or_create_runtime(key, library, tools, on_action, initial_state, on_error=on_error)
    tree = rt.update(response, is_streaming=is_streaming, tool_provider=tools)
    _render_tree(tree, rt, key=key, show_errors=show_errors)
    return {
        "tree": tree,
        "runtime": rt,
        "events": list(st.session_state.get(f"__openui_events_{key}", [])),
        "state": rt.store.get_snapshot(),
        "errors": list(st.session_state.get(f"__openui_errors_{key}", [])),
    }


@dataclass(frozen=True)
class StreamFrame:
    """Measurements for one parser update. No source text or widget values."""

    characters: int
    statements: int
    unresolved: int
    elapsed_ms: float
    update_ms: float
    has_root: bool
    rendered: bool
    final: bool


def render_stream(
    chunks: Iterable[str],
    library: Library = openui_library,
    tools: Optional[ToolProviderLike] = None,
    on_action: Optional[Callable[[Dict[str, Any]], None]] = None,
    on_error: Optional[Callable[[List[Dict[str, Any]]], None]] = None,
    initial_state: Optional[Dict[str, Any]] = None,
    key: str = "openui_stream",
    delay_sec: float = 0.0,
    show_errors: bool = False,
    on_chunk: Optional[Callable[[str, Dict[str, Any]], None]] = None,
    *,
    max_fps: Optional[float] = None,
    on_frame: Optional[Callable[[StreamFrame], None]] = None,
) -> str:
    """Stream OpenUI, optionally limiting preview redraws during token bursts.

    All chunks reach the runtime and on_chunk. The first root and final render
    bypass the limit. on_frame observes updates including skipped redraws.
    """
    if max_fps is not None and (not math.isfinite(max_fps) or max_fps <= 0):
        raise ValueError("max_fps must be finite and positive")
    rt = _get_or_create_runtime(key, library, tools, on_action, initial_state, on_error=on_error)
    slot = st.empty()
    buf = ""
    start = time.perf_counter()
    last_draw = -math.inf
    seen_root = False

    def update(index: int, final: bool) -> None:
        nonlocal last_draw, seen_root
        before = time.perf_counter()
        tree = rt.update(buf, is_streaming=not final, tool_provider=tools)
        now = time.perf_counter()
        has_root = tree.get("root") is not None
        draw = (final or max_fps is None or (has_root and not seen_root)
                or now - last_draw >= 1 / max_fps)
        if on_chunk is not None:
            on_chunk(buf, tree)
        if draw:
            last_draw = now
            seen_root |= has_root
            with slot.container():
                if final:
                    _render_tree(tree, rt, key=key, show_errors=show_errors)
                else:
                    _render_tree(tree, rt, key=f"{key}_f{index}", show_errors=False, persist_errors=False)
        if on_frame is not None:
            meta = (tree.get("parseResult") or {}).get("meta") or {}
            on_frame(StreamFrame(
                characters=len(buf), statements=meta.get("statementCount", 0),
                unresolved=len(meta.get("unresolved") or []),
                elapsed_ms=(time.perf_counter() - start) * 1000, update_ms=(now - before) * 1000,
                has_root=has_root, rendered=draw, final=final,
            ))

    for idx, chunk in enumerate(chunks):
        if chunk is None:
            continue
        buf += str(chunk)
        update(idx, False)
        if delay_sec > 0:
            time.sleep(delay_sec)
    update(-1, True)
    return buf
