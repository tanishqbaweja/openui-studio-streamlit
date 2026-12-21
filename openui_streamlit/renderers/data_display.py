"""Data display, Tables, EditableTable, Lists, EntityList, Tags, and CardBlock renderers."""

from typing import Any, Dict, List

import pandas as pd
import streamlit as st

from ..lang_core import is_element_node
from .context import RenderContext, icon_glyph, is_safe_image_src


def _unwrap_cell_text(val: Any) -> Any:
    if is_element_node(val):
        tname = val["typeName"]
        vp = val["props"]
        if tname == "Tag":
            return str(vp.get("text") or "")
        if tname in ("Text", "BoldText"):
            return str(vp.get("value") or "")
        if tname == "TextContent":
            return str(vp.get("text") or "")
        if tname == "Button":
            return str(vp.get("label") or "")
        return tname
    return val


def render_table(node: Dict[str, Any], ctx: RenderContext) -> None:
    raw_cols = node["props"].get("columns")
    cols_raw = [c for c in raw_cols if isinstance(c, dict)] if isinstance(raw_cols, list) else []
    if not cols_raw:
        return
    col_defs = [c["props"] for c in cols_raw if isinstance(c.get("props"), dict)]
    if not col_defs:
        return
    has_interactive = any(
        isinstance(c.get("data"), list)
        and any(is_element_node(cell) and cell.get("typeName") in ("Button", "IconButton") for cell in c["data"])
        for c in col_defs
    )

    max_rows = max((len(c.get("data") or []) if isinstance(c.get("data"), list) else 0) for c in col_defs)
    if max_rows == 0:
        st.caption("No table rows yet.")
        return

    if has_interactive:
        headers = st.columns(len(col_defs))
        for hcol, c in zip(headers, col_defs):
            with hcol:
                st.markdown(f"**{c.get('label', '')}**")
        st.divider()
        for r_idx in range(max_rows):
            row_cols = st.columns(len(col_defs))
            for rcol, c in zip(row_cols, col_defs):
                data = c.get("data") if isinstance(c.get("data"), list) else []
                cell = data[r_idx] if r_idx < len(data) else ""
                with rcol:
                    if is_element_node(cell):
                        ctx.render_node(cell)
                    else:
                        st.write("" if cell is None else cell)
        return

    table_data: Dict[str, List[Any]] = {}
    seen_labels: Dict[str, int] = {}
    for c in col_defs:
        raw_lbl = str(c.get("label") or "Col")
        count = seen_labels.get(raw_lbl, 0) + 1
        seen_labels[raw_lbl] = count
        lbl = raw_lbl if count == 1 else f"{raw_lbl} ({count})"
        data = c.get("data") if isinstance(c.get("data"), list) else []
        padded = [_unwrap_cell_text(data[i]) if i < len(data) else None for i in range(max_rows)]
        table_data[lbl] = padded
    st.dataframe(pd.DataFrame(table_data), width="stretch", hide_index=True)


def render_editable_table(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    name = str(p.get("name") or "editable_table")
    raw_cols = p.get("columns")
    raw_rows = p.get("data")
    cols_spec = [c for c in raw_cols if isinstance(c, dict)] if isinstance(raw_cols, list) else []
    rows_spec = [r for r in raw_rows if isinstance(r, dict)] if isinstance(raw_rows, list) else []
    if not cols_spec:
        return
    headers: List[str] = []
    seen_headers: Dict[str, int] = {}
    for i, c in enumerate(cols_spec):
        raw_h = str(c.get("header") or c.get("key") or f"Col {i}")
        count = seen_headers.get(raw_h, 0) + 1
        seen_headers[raw_h] = count
        headers.append(raw_h if count == 1 else f"{raw_h} ({count})")
    records = []
    for row in rows_spec:
        raw_vals = row.get("values")
        vals = raw_vals if isinstance(raw_vals, list) else []
        rec = {headers[i]: (vals[i] if i < len(vals) else None) for i in range(len(headers))}
        records.append(rec)
    df = pd.DataFrame(records, columns=headers)
    col_config = {}
    for h, c in zip(headers, cols_spec):
        ctype = c.get("type")
        if ctype == "select" and isinstance(c.get("options"), list) and c["options"]:
            opts = [o["value"] for o in c["options"] if isinstance(o, dict) and o.get("value") is not None]
            if opts:
                col_config[h] = st.column_config.SelectboxColumn(h, options=opts)
        elif ctype == "number":
            col_config[h] = st.column_config.NumberColumn(h)
        elif ctype == "url":
            col_config[h] = st.column_config.LinkColumn(h)
    edited_df = st.data_editor(
        df,
        column_config=col_config,
        num_rows="dynamic",
        width="stretch",
        key=ctx.next_key(node, f"edtable_{name}"),
    )
    if st.button("Save Changes", key=ctx.next_key(node, f"save_{name}")):
        if ctx.runtime is not None:
            ctx.runtime.set_field_value(ctx.form_name, "editable_table", name, edited_df.to_dict(orient="records"))
        ctx.trigger_action("Save Changes")


def render_tag(node: Dict[str, Any], _ctx: RenderContext) -> None:
    p = node["props"]
    text = str(p.get("text") or "")
    variant = str(p.get("variant") or "neutral")
    color_map = {"info": "blue", "success": "green", "warning": "orange", "danger": "red", "neutral": "gray"}
    icon_node = p.get("icon")
    prefix = ""
    if isinstance(icon_node, dict) and isinstance(icon_node.get("props"), dict):
        prefix = f"{icon_glyph(icon_node['props'].get('name'))} "
    if hasattr(st, "badge"):
        st.badge(f"{prefix}{text}", color=color_map.get(variant, "gray"))
    else:
        st.markdown(f"`{prefix}{text}`")


def render_tag_block(node: Dict[str, Any], _ctx: RenderContext) -> None:
    raw_tags = node["props"].get("tags")
    tags = raw_tags if isinstance(raw_tags, list) else []
    if not tags:
        return
    if hasattr(st, "badge"):
        cols = st.columns(min(len(tags), 6))
        for i, t in enumerate(tags):
            with cols[i % len(cols)]:
                st.badge(str(t))
    else:
        st.markdown(" ".join(f"`{t}`" for t in tags))


def render_entity_list(node: Dict[str, Any], _ctx: RenderContext) -> None:
    p = node["props"]
    header = p.get("header")
    raw_rows = p.get("rows")
    rows = raw_rows if isinstance(raw_rows, list) else []
    footer = p.get("footer")
    with st.container(border=True):
        if isinstance(header, dict):
            c1, c2 = st.columns([3, 2])
            c1.caption(str(header.get("left", "")))
            c2.caption(str(header.get("right", "")))
            st.divider()
        for r in rows:
            if not isinstance(r, dict):
                continue
            c1, c2 = st.columns([3, 2])
            c1.markdown(str(r.get("left", "")))
            c2.markdown(f"**{r.get('right', '')}**")
        if isinstance(footer, dict):
            st.divider()
            c1, c2 = st.columns([3, 2])
            c1.markdown(f"**{footer.get('left', '')}**")
            c2.markdown(f"**{footer.get('right', '')}**")


def render_list_block(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    raw_items = p.get("items")
    items = [it for it in (raw_items if isinstance(raw_items, list) else []) if isinstance(it, dict)]
    variant = p.get("variant", "number")
    for idx, it in enumerate(items, start=1):
        ip = it.get("props") if isinstance(it.get("props"), dict) else {}
        with st.container(border=True):
            c1, c2 = st.columns([4, 1])
            with c1:
                prefix = f"{idx}. " if variant == "number" else ""
                img = ip.get("image")
                img_src = is_safe_image_src(img.get("src")) if isinstance(img, dict) else None
                if img_src:
                    st.image(img_src, width=48)
                st.markdown(f"**{prefix}{ip.get('title', '')}**")
                if ip.get("subtitle"):
                    st.caption(str(ip["subtitle"]))
            with c2:
                if ip.get("actionLabel") or ip.get("action"):
                    lbl = str(ip.get("actionLabel") or "Open")
                    if st.button(lbl, key=ctx.next_key(it, f"li_{idx}")):
                        ctx.trigger_action(lbl, ip.get("action"))


def render_list_item(node: Dict[str, Any], ctx: RenderContext) -> None:
    render_list_block({"props": {"items": [node], "variant": "number"}}, ctx)


def render_follow_up_block(node: Dict[str, Any], ctx: RenderContext) -> None:
    raw_items = node["props"].get("items")
    items = [it for it in (raw_items if isinstance(raw_items, list) else []) if isinstance(it, dict)]
    for it in items:
        ctx.render_node(it)


def render_follow_up_item(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    lbl = str(p.get("text") or p.get("label") or "Follow up")
    if st.button(f"💬 {lbl}", key=ctx.next_key(node, "followup")):
        ctx.trigger_action(lbl, p.get("action"))


def render_section_block(node: Dict[str, Any], ctx: RenderContext) -> None:
    raw_items = node["props"].get("items")
    for it in raw_items if isinstance(raw_items, list) else []:
        ctx.render_node(it)


def render_section_item(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    with st.expander(str(p.get("title") or "Section"), expanded=True):
        if p.get("content"):
            ctx.render_node(p["content"])


def _render_card_grid(items: Any, ctx: RenderContext, renderer_fn) -> None:
    valid = [it for it in items if isinstance(it, dict)] if isinstance(items, list) else []
    if not valid:
        return
    cols = st.columns(min(len(valid), 3))
    for i, it in enumerate(valid):
        with cols[i % len(cols)]:
            with st.container(border=True):
                renderer_fn(it, ctx)


def render_snippet_card_item(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    c1, c2 = st.columns([2, 1])
    with c1:
        ctx.render_node(p.get("lhs"))
    with c2:
        if p.get("rhs"):
            ctx.render_node(p["rhs"])


def render_snippet_card_block(node: Dict[str, Any], ctx: RenderContext) -> None:
    _render_card_grid(node["props"].get("items") or [], ctx, render_snippet_card_item)


def render_overview_card_item(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    ctx.render_node(p.get("top"))
    if p.get("bottom"):
        ctx.render_node(p["bottom"])


def render_overview_card_block(node: Dict[str, Any], ctx: RenderContext) -> None:
    _render_card_grid(node["props"].get("items") or [], ctx, render_overview_card_item)


def render_context_card_item(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    bg_src = is_safe_image_src(p.get("bgImageSrc"))
    if bg_src:
        st.image(bg_src, width="stretch")
    title = p.get("title")
    if is_element_node(title):
        ctx.render_node(title)
    elif title:
        st.markdown(f"**{title}**")
    if p.get("body"):
        st.markdown(str(p["body"]))


def render_context_card_block(node: Dict[str, Any], ctx: RenderContext) -> None:
    _render_card_grid(node["props"].get("items") or [], ctx, render_context_card_item)


def render_composite_card_item(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    if p.get("header"):
        ctx.render_node(p["header"])
    raw_body = p.get("body")
    for b in raw_body if isinstance(raw_body, list) else []:
        ctx.render_node(b)
    footer = p.get("footer")
    if isinstance(footer, dict):
        if footer.get("price"):
            ctx.render_node(footer["price"])
        if footer.get("button"):
            ctx.render_node(footer["button"])


def render_composite_card_block(node: Dict[str, Any], ctx: RenderContext) -> None:
    _render_card_grid(node["props"].get("items") or [], ctx, render_composite_card_item)


def render_visual_card_item(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    bg_src = is_safe_image_src(p.get("bgImageSrc"))
    if bg_src:
        st.image(bg_src, caption=p.get("bgImageAlt"), width="stretch")
    if p.get("tag"):
        ctx.render_node(p["tag"])
    if p.get("body"):
        ctx.render_node(p["body"])


def render_visual_card_block(node: Dict[str, Any], ctx: RenderContext) -> None:
    _render_card_grid(node["props"].get("items") or [], ctx, render_visual_card_item)


def render_col_noop(_node: Dict[str, Any], _ctx: RenderContext) -> None:
    return None


DATA_DISPLAY_RENDERERS = {
    "Table": render_table,
    "Col": render_col_noop,
    "EditableTable": render_editable_table,
    "Tag": render_tag,
    "TagBlock": render_tag_block,
    "EntityList": render_entity_list,
    "ListBlock": render_list_block,
    "ListItem": render_list_item,
    "FollowUpBlock": render_follow_up_block,
    "FollowUpItem": render_follow_up_item,
    "SectionBlock": render_section_block,
    "SectionItem": render_section_item,
    "SnippetCardItem": render_snippet_card_item,
    "SnippetCardBlock": render_snippet_card_block,
    "OverviewCardItem": render_overview_card_item,
    "OverviewCardBlock": render_overview_card_block,
    "ContextCardItem": render_context_card_item,
    "ContextCardBlock": render_context_card_block,
    "CompositeCardItem": render_composite_card_item,
    "CompositeCardBlock": render_composite_card_block,
    "VisualCardItem": render_visual_card_item,
    "VisualCardBlock": render_visual_card_block,
}
