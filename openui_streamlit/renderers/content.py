"""Content & typography renderers."""

import html
from typing import Any, Dict

import streamlit as st

from .context import RenderContext, icon_glyph, is_safe_image_src


def render_text_content(node: Dict[str, Any], _ctx: RenderContext) -> None:
    p = node["props"]
    text = str(p.get("text") or "")
    size = p.get("size", "default")
    if size == "small":
        st.caption(text)
    elif size == "small-heavy":
        st.markdown(f"**<small>{html.escape(text)}</small>**", unsafe_allow_html=True)
    elif size == "large":
        st.markdown(f"#### {text}")
    elif size == "large-heavy":
        st.markdown(f"## {text}")
    else:
        st.markdown(text)


def render_markdown(node: Dict[str, Any], _ctx: RenderContext) -> None:
    p = node["props"]
    variant = p.get("variant", "clear")
    text = str(p.get("textMarkdown") or "")
    if variant == "clear":
        st.markdown(text)
    else:
        with st.container(border=True):
            st.markdown(text)


def _render_callout_box(variant: str, title: str, description: str) -> None:
    body = f"**{title}**\n\n{description}" if (title and description) else (title or description)
    if variant == "info":
        st.info(body)
    elif variant == "warning":
        st.warning(body)
    elif variant in ("error", "danger"):
        st.error(body)
    elif variant == "success":
        st.success(body)
    else:
        with st.container(border=True):
            st.markdown(body)


def render_callout(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    vis = p.get("visible")
    if vis is not None:
        field = ctx.resolve_field(ctx.next_key(node, "visible"), vis, "callout")
        if field["value"] is False:
            return
    _render_callout_box(
        str(p.get("variant") or "info"),
        str(p.get("title") or ""),
        str(p.get("description") or ""),
    )


def render_text_callout(node: Dict[str, Any], _ctx: RenderContext) -> None:
    p = node["props"]
    _render_callout_box(
        str(p.get("variant") or "neutral"),
        str(p.get("title") or ""),
        str(p.get("description") or ""),
    )


def render_image(node: Dict[str, Any], _ctx: RenderContext) -> None:
    p = node["props"]
    src = is_safe_image_src(p.get("src"))
    alt = p.get("alt") or ""
    if src:
        st.image(src, caption=alt if alt else None, width="stretch")
    elif alt:
        st.caption(f"🖼️ {alt}")


def render_image_block(node: Dict[str, Any], _ctx: RenderContext) -> None:
    p = node["props"]
    src = is_safe_image_src(p.get("src"))
    alt = p.get("alt") or ""
    if src:
        st.image(src, caption=alt if alt else None, width="stretch")
    elif alt:
        st.caption(f"🖼️ {alt}")


def render_image_gallery(node: Dict[str, Any], _ctx: RenderContext) -> None:
    raw_images = node["props"].get("images")
    images = [
        (safe, img.get("alt") or img.get("details"))
        for img in (raw_images if isinstance(raw_images, list) else [])
        if isinstance(img, dict) and (safe := is_safe_image_src(img.get("src")))
    ]
    if not images:
        return
    cols = st.columns(min(len(images), 3))
    for i, (src, cap) in enumerate(images):
        with cols[i % len(cols)]:
            st.image(src, caption=cap, width="stretch")


def render_code_block(node: Dict[str, Any], _ctx: RenderContext) -> None:
    p = node["props"]
    lang = str(p.get("language") or "text")
    code = str(p.get("codeString") or "")
    st.code(code, language=lang)


def render_text_inline(node: Dict[str, Any], _ctx: RenderContext) -> None:
    p = node["props"]
    val = str(p.get("value") or "")
    sub = p.get("subtext")
    is_bold = node["typeName"] == "BoldText"
    if p.get("subtextVariant") == "metric":
        st.metric(label=str(sub or ""), value=val)
    else:
        st.markdown(f"**{val}**" if is_bold else val)
        if sub:
            st.caption(str(sub))


def render_icon(node: Dict[str, Any], _ctx: RenderContext) -> None:
    st.write(icon_glyph(node["props"].get("name")))


def render_icon_text(node: Dict[str, Any], _ctx: RenderContext) -> None:
    p = node["props"]
    icon_node = p.get("icon") or {}
    icon_props = icon_node.get("props") if isinstance(icon_node, dict) and isinstance(icon_node.get("props"), dict) else {}
    glyph = icon_glyph(icon_props.get("name") if isinstance(icon_node, dict) else str(icon_node))
    title = str(p.get("title") or "")
    sub = p.get("subtitle")
    text = f"{glyph} **{title}**" if p.get("bold") else f"{glyph} {title}"
    st.markdown(text)
    if sub:
        st.caption(str(sub))


def render_image_text(node: Dict[str, Any], _ctx: RenderContext) -> None:
    p = node["props"]
    src = is_safe_image_src(p.get("src"))
    title = str(p.get("title") or "")
    sub = p.get("subtitle")
    c1, c2 = st.columns([1, 4])
    with c1:
        if src:
            raw_sz = p.get("imageSize")
            try:
                img_w = 48 if (raw_sz is None or isinstance(raw_sz, bool) or raw_sz == 0 or raw_sz == "") else max(16, min(512, int(raw_sz)))
            except (TypeError, ValueError, OverflowError):
                img_w = 48
            st.image(src, width=img_w)
    with c2:
        st.markdown(f"**{title}**" if p.get("bold", True) else title)
        if sub:
            st.caption(str(sub))


def render_image_text_large(node: Dict[str, Any], _ctx: RenderContext) -> None:
    p = node["props"]
    src = is_safe_image_src(p.get("src"))
    if src:
        st.image(src, width="stretch")
    st.markdown(f"**{p.get('title', '')}**")
    if p.get("subtitle"):
        st.caption(str(p["subtitle"]))


def render_metric_indicator(node: Dict[str, Any], _ctx: RenderContext) -> None:
    p = node["props"]
    val = str(p.get("value") or "")
    sub = str(p.get("subtext") or "")
    prev = p.get("previousValue")
    trend = p.get("trend")
    safe_val = html.escape(val)
    safe_sub = html.escape(sub)
    badge_html = ""
    if isinstance(trend, dict) and trend.get("value") is not None and not isinstance(trend.get("value"), bool):
        d = trend.get("direction", "up")
        is_up = d == "up"
        arrow = "↑" if is_up else "↓"
        sign = "+" if is_up else "-"
        bg = "rgba(34,197,94,0.16)" if is_up else "rgba(248,113,113,0.16)"
        fg = "#4ade80" if is_up else "#f87171"
        val_txt = str(trend["value"]).strip().lstrip("+-")
        pct_txt = val_txt if val_txt.endswith("%") else f"{val_txt}%"
        badge_html = (
            f'<div style="margin-top:6px;"><span style="display:inline-block;padding:2px 8px;'
            f'border-radius:999px;font-size:0.75rem;font-weight:600;background:{bg};color:{fg};">'
            f'{arrow} {sign}{html.escape(pct_txt)}</span></div>'
        )
    elif prev:
        badge_html = (
            f'<div style="margin-top:4px;font-size:0.78rem;color:#9ca3af;'
            f'text-decoration:line-through;">was {html.escape(str(prev))}</div>'
        )
    sub_html = (
        f'<div style="font-size:0.78rem;color:#9ca3af;line-height:1.3;margin-bottom:4px;'
        f'white-space:normal;overflow-wrap:anywhere;">{safe_sub}</div>'
        if safe_sub
        else ""
    )
    st.markdown(
        f'<div style="padding:2px 0 4px 0;">{sub_html}'
        f'<div style="font-size:clamp(1.1rem,1.65vw,1.55rem);font-weight:700;line-height:1.15;'
        f'white-space:nowrap;overflow:visible;">{safe_val}</div>{badge_html}</div>',
        unsafe_allow_html=True,
    )


CONTENT_RENDERERS = {
    "TextContent": render_text_content,
    "MarkDownRenderer": render_markdown,
    "Callout": render_callout,
    "TextCallout": render_text_callout,
    "Image": render_image,
    "ImageBlock": render_image_block,
    "ImageGallery": render_image_gallery,
    "CodeBlock": render_code_block,
    "Text": render_text_inline,
    "BoldText": render_text_inline,
    "Icon": render_icon,
    "IconText": render_icon_text,
    "ImageText": render_image_text,
    "ImageTextLarge": render_image_text_large,
    "MetricIndicatorInline": render_metric_indicator,
    "MetricIndicatorWithStrikethrough": render_metric_indicator,
}
