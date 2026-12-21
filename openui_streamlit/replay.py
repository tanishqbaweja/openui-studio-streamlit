"""Replay cumulative OpenUI chunks on separate Streamlit runs."""

import math
import time
from hashlib import sha256
from typing import Optional, Sequence

import streamlit as st

from .library import Library
from .standard_library import openui_library
from .streamlit_renderer import render_openui


def render_replay(
    chunks: Sequence[str],
    *,
    key: str,
    interval_sec: float = 0.8,
    library: Library = openui_library,
    show_source: bool = True,
) -> None:
    """Play a finite recording without blocking widget callbacks.

    The first chunk is visible immediately. Each timed fragment or manual
    step renders one cumulative prefix under the same widget namespace.
    Pausing suspends the timer. Replaying the same source keeps field edits.
    """
    if not math.isfinite(interval_sec) or interval_sec < 0.1:
        raise ValueError("interval_sec must be finite and at least 0.1")
    if isinstance(chunks, str) or not chunks or any(not isinstance(c, str) for c in chunks):
        raise ValueError("Pass a nonempty sequence of text chunks")
    source = "".join(chunks)
    offsets = []
    length = 0
    for delta in chunks:
        length += len(delta)
        offsets.append(length)
    revision = sha256(source.encode()).hexdigest()[:16]
    scope = f"replay:{key}:{revision}"
    count = len(chunks)
    state = st.session_state
    cursor_key = f"{scope}:cursor"
    timer_key = f"{scope}:due"
    state[cursor_key] = min(state.get(cursor_key, 1), count)
    state.setdefault(timer_key, None)

    def control(action: str) -> None:
        if action == "restart":
            state[cursor_key] = 1
        elif action == "step":
            state[cursor_key] = min(count, state[cursor_key] + 1)
        state[timer_key] = time.monotonic() + interval_sec if action == "play" else None

    playing = state[timer_key] is not None
    finished = state[cursor_key] == count
    a, b, c = st.columns(3)
    a.button("Pause stream" if playing else "Play stream", type="primary", key=scope + ":play",
             disabled=finished, on_click=control, args=("pause" if playing else "play",))
    b.button("Next chunk", key=scope + ":step", disabled=finished or playing,
             on_click=control, args=("step",))
    c.button("Rewind", key=scope + ":restart", on_click=control, args=("restart",))

    @st.fragment(run_every=interval_sec if playing else None)
    def preview() -> None:
        now = time.monotonic()
        due: Optional[float] = state[timer_key]
        if due is not None and now >= due:
            state[cursor_key] = min(count, state[cursor_key] + 1)
            # A widget event between ticks must not advance the recording.
            state[timer_key] = due + interval_sec
            if state[cursor_key] == count:
                state[timer_key] = None
                st.rerun()  # Remove the timer and refresh the transport buttons.
        index = state[cursor_key]
        prefix = source[:offsets[index - 1]]
        st.progress(index / count, text=f"Chunk {index} of {count} · {len(prefix)} characters")
        if show_source:
            target, code = st.columns([3, 2])
            code.caption("Latest OpenUI chunk")
            code.code(chunks[index - 1], language="text", wrap_lines=True)
        else:
            target = st.container()
        with target:
            render_openui(prefix, library=library, key=scope, is_streaming=index < count,
                          show_errors=index == count)

    preview()
