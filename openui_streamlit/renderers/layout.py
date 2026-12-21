"""Layout renderers: Stack, Card, CardHeader, Tabs, TabItem, Accordion, AccordionItem, Steps, StepsItem, Carousel, Separator, Modal, InlineHeader."""

import inspect
from typing import Any, Dict, List

import streamlit as st

from .context import RenderContext


def _render_children_flow(children: Any, ctx: RenderContext, direction: str = "column", wrap: bool = False) -> None:
    if not isinstance(children, list) or not children:
        return
    valid = [c for c in children if c is not None]
    if not valid:
        return
    if direction == "row":
        if wrap and len(valid) > 4:
            for start in range(0, len(valid), 4):
                chunk = valid[start : start + 4]
                cols = st.columns(len(chunk))
                for col, child in zip(cols, chunk):
                    with col:
                        ctx.render_node(child)
        else:
            cols = st.columns(len(valid))
            for col, child in zip(cols, valid):
                with col:
                    ctx.render_node(child)
    else:
        for child in valid:
            ctx.render_node(child)


def render_stack(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    _render_children_flow(p.get("children"), ctx, direction=p.get("direction", "column"), wrap=bool(p.get("wrap", False)))


def render_card(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    variant = p.get("variant", "card")
    with st.container(border=(variant != "clear")):
        _render_children_flow(p.get("children"), ctx, direction=p.get("direction", "column"), wrap=bool(p.get("wrap", False)))


def render_card_header(node: Dict[str, Any], _ctx: RenderContext) -> None:
    p = node["props"]
    title = p.get("title")
    subtitle = p.get("subtitle")
    if title:
        st.subheader(str(title))
    if subtitle:
        st.caption(str(subtitle))


def render_inline_header(node: Dict[str, Any], _ctx: RenderContext) -> None:
    p = node["props"]
    heading = p.get("heading")
    desc = p.get("description")
    if heading:
        st.markdown(f"**{heading}**")
    if desc:
        st.caption(str(desc))


def render_tabs(node: Dict[str, Any], ctx: RenderContext) -> None:
    raw_items = node["props"].get("items")
    items = [it for it in raw_items if isinstance(it, dict) and isinstance(it.get("props"), dict)] if isinstance(raw_items, list) else []
    if not items:
        return
    labels = [str(it["props"].get("trigger") or f"Tab {i + 1}") for i, it in enumerate(items)]
    tabs = st.tabs(labels)
    for tab, item in zip(tabs, items):
        with tab:
            ctx.render_node(item["props"].get("content"))


def render_tab_item(node: Dict[str, Any], ctx: RenderContext) -> None:
    ctx.render_node(node["props"].get("content"))


def render_accordion(node: Dict[str, Any], ctx: RenderContext) -> None:
    raw_items = node["props"].get("items")
    items = [it for it in raw_items if isinstance(it, dict) and isinstance(it.get("props"), dict)] if isinstance(raw_items, list) else []
    for idx, item in enumerate(items):
        ip = item["props"]
        trigger = str(ip.get("trigger") or f"Section {idx + 1}")
        with st.expander(trigger, expanded=(idx == 0)):
            ctx.render_node(ip.get("content"))


def render_accordion_item(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    with st.expander(str(p.get("trigger") or "Item")):
        ctx.render_node(p.get("content"))


def render_steps(node: Dict[str, Any], _ctx: RenderContext) -> None:
    raw_items = node["props"].get("items")
    items = [it for it in raw_items if isinstance(it, dict) and isinstance(it.get("props"), dict)] if isinstance(raw_items, list) else []
    for idx, item in enumerate(items, start=1):
        ip = item["props"]
        title = ip.get("title", "")
        details = ip.get("details", "")
        with st.container(border=True):
            st.markdown(f"**Step {idx}: {title}**")
            if details:
                st.markdown(str(details))


def render_steps_item(node: Dict[str, Any], _ctx: RenderContext) -> None:
    p = node["props"]
    st.markdown(f"**{p.get('title', '')}**")
    if p.get("details"):
        st.markdown(str(p["details"]))


def render_carousel(node: Dict[str, Any], ctx: RenderContext) -> None:
    raw_slides = node["props"].get("children")
    slides: List[Any] = [s for s in raw_slides if s is not None] if isinstance(raw_slides, list) else []
    if not slides:
        return
    ckey = ctx.next_key(node, "carousel_idx")
    raw_idx = st.session_state.get(ckey, 0)
    idx = (int(raw_idx) if isinstance(raw_idx, (int, float)) and not isinstance(raw_idx, bool) else 0) % len(slides)
    c1, c2, c3 = st.columns([1, 4, 1])
    with c1:
        if st.button("◀ Prev", key=f"{ckey}_prev", disabled=len(slides) <= 1):
            st.session_state[ckey] = (idx - 1) % len(slides)
            st.rerun()
    with c2:
        st.caption(f"Slide {idx + 1} of {len(slides)}")
    with c3:
        if st.button("Next ▶", key=f"{ckey}_next", disabled=len(slides) <= 1):
            st.session_state[ckey] = (idx + 1) % len(slides)
            st.rerun()
    with st.container(border=True):
        ctx.render_node(slides[idx])


def render_separator(node: Dict[str, Any], _ctx: RenderContext) -> None:
    if node["props"].get("orientation") == "vertical":
        st.markdown("│")
    else:
        st.divider()


def render_modal(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    title = str(p.get("title") or "Dialog")
    open_val = p.get("open")
    field = ctx.resolve_field(ctx.next_key(node, "open"), open_val, "modal")
    is_open = bool(field["value"])
    if not is_open:
        return

    children = p.get("children")

    dialog_kwargs: Dict[str, Any] = {"width": "large" if p.get("size") == "lg" else "small"}
    if "on_dismiss" in inspect.signature(st.dialog).parameters:
        dialog_kwargs["on_dismiss"] = lambda: field["setValue"](False)

    @st.dialog(title, **dialog_kwargs)
    def _show() -> None:
        ctx.render_node(children)
        if st.button("Close", key=ctx.next_key(node, "close_modal")):
            field["setValue"](False)
            st.rerun()

    try:
        _show()
    except Exception:
        with st.container(border=True):
            st.subheader(title)
            ctx.render_node(children)


LAYOUT_RENDERERS = {
    "Stack": render_stack,
    "Card": render_card,
    "CardHeader": render_card_header,
    "InlineHeader": render_inline_header,
    "Tabs": render_tabs,
    "TabItem": render_tab_item,
    "Accordion": render_accordion,
    "AccordionItem": render_accordion_item,
    "Steps": render_steps,
    "StepsItem": render_steps_item,
    "Carousel": render_carousel,
    "Separator": render_separator,
    "Modal": render_modal,
}
