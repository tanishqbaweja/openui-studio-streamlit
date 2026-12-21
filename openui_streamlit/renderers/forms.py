"""Interactive Form, Input, Selection, and Button renderers for Streamlit."""

import datetime
from typing import Any, Dict, List, Optional

import streamlit as st

from .context import RenderContext, icon_glyph


def _widget_key(node: Dict[str, Any], ctx: RenderContext, role: str) -> str:
    return ctx.next_key(node, role)


def render_form(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    form_name = str(p.get("name") or "form")
    fctx = ctx.child_context(form_name=form_name)
    with st.container(border=True):
        raw_fields = p.get("fields")
        fields = raw_fields if isinstance(raw_fields, list) else []
        for f in fields:
            fctx.render_node(f)
        buttons = p.get("buttons")
        if buttons is not None:
            fctx.render_node(buttons)


def render_form_control(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    label = str(p.get("label") or "")
    inp = p.get("input")
    hint = p.get("hint")
    if label:
        st.markdown(f"**{label}**")
    ctx.render_node(inp)
    if hint:
        st.caption(str(hint))


def render_label(node: Dict[str, Any], _ctx: RenderContext) -> None:
    st.markdown(f"**{node['props'].get('text', '')}**")


def render_input(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    name = str(p.get("name") or "input")
    placeholder = str(p.get("placeholder") or "")
    itype = str(p.get("type") or "text")
    rules = p.get("rules")
    field = ctx.resolve_field(name, p.get("value"), "input")
    wkey = _widget_key(node, ctx, f"input_{name}")
    current = "" if field["value"] is None else str(field["value"])
    ctx.sync_widget_state(wkey, current)

    def _on_change() -> None:
        val = st.session_state.get(wkey, "")
        field["setValue"](val)
        st.session_state[f"__sync_{wkey}"] = val

    st.text_input(
        label=name,
        placeholder=placeholder,
        type="password" if itype == "password" else "default",
        key=wkey,
        on_change=_on_change,
        label_visibility="collapsed",
    )

    err_slot = st.empty()

    def _validate() -> Optional[str]:
        err = ctx.check_field_rules(st.session_state.get(wkey, ""), rules)
        if err:
            err_slot.error(err)
        else:
            err_slot.empty()
        return err

    ctx.register_validator(ctx.form_name, _validate)


def render_text_area(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    name = str(p.get("name") or "textarea")
    placeholder = str(p.get("placeholder") or "")
    raw_rows = p.get("rows")
    if isinstance(raw_rows, bool) or raw_rows is None:
        rows = 3
    else:
        try:
            rows = max(1, min(30, int(raw_rows)))
        except (TypeError, ValueError, OverflowError):
            rows = 3
    rules = p.get("rules")
    field = ctx.resolve_field(name, p.get("value"), "textarea")
    wkey = _widget_key(node, ctx, f"textarea_{name}")
    current = "" if field["value"] is None else str(field["value"])
    ctx.sync_widget_state(wkey, current)

    def _on_change() -> None:
        val = st.session_state.get(wkey, "")
        field["setValue"](val)
        st.session_state[f"__sync_{wkey}"] = val

    st.text_area(
        label=name,
        placeholder=placeholder,
        height=max(80, rows * 28),
        key=wkey,
        on_change=_on_change,
        label_visibility="collapsed",
    )

    err_slot = st.empty()

    def _validate() -> Optional[str]:
        err = ctx.check_field_rules(st.session_state.get(wkey, ""), rules)
        if err:
            err_slot.error(err)
        else:
            err_slot.empty()
        return err

    ctx.register_validator(ctx.form_name, _validate)


def render_select(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    name = str(p.get("name") or "select")
    items = [
        it
        for it in (p.get("items") or [])
        if isinstance(it, dict) and isinstance(it.get("props"), dict) and it["props"].get("value") is not None
    ] if isinstance(p.get("items"), list) else []
    options = [str(it["props"]["value"]) for it in items]
    labels = {str(it["props"]["value"]): str(it["props"].get("label", "")) for it in items}
    rules = p.get("rules")
    field = ctx.resolve_field(name, p.get("value"), "select")
    wkey = _widget_key(node, ctx, f"select_{name}")
    cur = field["value"] if field["value"] in options else (options[0] if options else None)
    if options:
        ctx.sync_widget_state(wkey, cur)

    def _on_change() -> None:
        val = st.session_state.get(wkey)
        field["setValue"](val)
        st.session_state[f"__sync_{wkey}"] = val

    st.selectbox(
        label=name,
        options=options,
        format_func=lambda v: labels.get(v, v),
        placeholder=str(p.get("placeholder") or "Choose an option"),
        key=wkey,
        on_change=_on_change,
        label_visibility="collapsed",
    )

    err_slot = st.empty()

    def _validate() -> Optional[str]:
        err = ctx.check_field_rules(st.session_state.get(wkey), rules)
        if err:
            err_slot.error(err)
        else:
            err_slot.empty()
        return err

    ctx.register_validator(ctx.form_name, _validate)


def render_date_picker(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    name = str(p.get("name") or "date")
    mode = str(p.get("mode") or "single")
    rules = p.get("rules")
    field = ctx.resolve_field(name, p.get("value"), "datepicker")
    wkey = _widget_key(node, ctx, f"date_{name}")
    default_val: Any = datetime.date.today() if mode == "single" else (datetime.date.today(), datetime.date.today())
    raw_date = field["value"]
    if isinstance(raw_date, str) and raw_date:
        try:
            default_val = datetime.date.fromisoformat(raw_date[:10])
        except ValueError:
            pass
    elif mode == "range" and isinstance(raw_date, list) and raw_date:
        parsed_dates: List[datetime.date] = []
        for item in raw_date[:2]:
            if isinstance(item, str) and item:
                try:
                    parsed_dates.append(datetime.date.fromisoformat(item[:10]))
                except ValueError:
                    pass
        if len(parsed_dates) == 2:
            d0, d1 = parsed_dates[0], parsed_dates[1]
            default_val = (d0, d1) if d0 <= d1 else (d1, d0)
        elif len(parsed_dates) == 1:
            default_val = (parsed_dates[0],)
    val = st.date_input(label=name, value=default_val, key=wkey, label_visibility="collapsed")
    if isinstance(val, tuple):
        serialized = [d.isoformat() for d in val]
    elif val is not None:
        serialized = val.isoformat()
    else:
        serialized = None
    if serialized != field["value"]:
        field["setValue"](serialized)

    err_slot = st.empty()

    def _validate() -> Optional[str]:
        err = ctx.check_field_rules(serialized, rules)
        if err:
            err_slot.error(err)
        else:
            err_slot.empty()
        return err

    ctx.register_validator(ctx.form_name, _validate)


def _safe_float(val: Any, fallback: float) -> float:
    if isinstance(val, bool):
        return fallback
    try:
        num = float(val)
    except (TypeError, ValueError):
        return fallback
    return num if (num == num and num not in (float("inf"), float("-inf"))) else fallback


def render_slider(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    name = str(p.get("name") or "slider")
    mn = _safe_float(p.get("min"), 0.0) if p.get("min") is not None else 0.0
    mx = _safe_float(p.get("max"), 100.0) if p.get("max") is not None else 100.0
    if mn > mx:
        mn, mx = mx, mn
    step = _safe_float(p.get("step"), 1.0) if p.get("step") is not None else 1.0
    if step <= 0:
        step = 1.0
    if mx > mn and step > (mx - mn):
        step = mx - mn
    default_arr = p.get("defaultValue") if isinstance(p.get("defaultValue"), list) and p.get("defaultValue") else [mn]
    field = ctx.resolve_field(name, p.get("value"), "slider", default_arr)
    raw = field["value"]
    raw_head = raw[0] if isinstance(raw, list) and raw else raw
    cur_num = _safe_float(raw_head, mn)
    cur_num = max(mn, min(mx, cur_num))
    if mn == int(mn) and mx == int(mx) and step == int(step):
        cur_v: Any = int(cur_num)
        mn_v: Any = int(mn)
        mx_v: Any = int(mx)
        step_v: Any = int(step)
    else:
        cur_v, mn_v, mx_v, step_v = cur_num, mn, mx, step

    wkey = _widget_key(node, ctx, f"slider_{name}")
    if mn == mx:
        if field["value"] != [cur_v]:
            field["setValue"]([cur_v])
        st.number_input(
            label=str(p.get("label") or name),
            value=cur_v,
            disabled=True,
            key=wkey,
        )
        return
    ctx.sync_widget_state(wkey, cur_v)

    def _on_change() -> None:
        v = st.session_state.get(wkey)
        field["setValue"]([v])
        st.session_state[f"__sync_{wkey}"] = v

    st.slider(
        label=str(p.get("label") or name),
        min_value=mn_v,
        max_value=mx_v,
        step=step_v,
        key=wkey,
        on_change=_on_change,
    )


def render_checkbox_group(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    name = str(p.get("name") or "checkboxes")
    items = [it for it in (p.get("items") or []) if isinstance(it, dict) and isinstance(it.get("props"), dict)] if isinstance(p.get("items"), list) else []
    defaults = {str(it["props"]["name"]): bool(it["props"].get("defaultChecked", False)) for it in items if it["props"].get("name")}
    field = ctx.resolve_field(name, p.get("value"), "checkbox", defaults)
    state_map = dict(field["value"]) if isinstance(field["value"], dict) else dict(defaults)
    rules = p.get("rules")

    changed = False
    for it in items:
        ip = it.get("props", {})
        iname = str(ip.get("name") or ip.get("label") or "item")
        lbl = str(ip.get("label") or iname)
        desc = ip.get("description")
        wkey = _widget_key(it, ctx, f"chk_{name}_{iname}")
        checked = st.checkbox(lbl, value=bool(state_map.get(iname, False)), help=str(desc) if desc else None, key=wkey)
        if checked != state_map.get(iname):
            state_map[iname] = checked
            changed = True
    if changed:
        field["setValue"](state_map)
        st.rerun()

    err_slot = st.empty()

    def _validate() -> Optional[str]:
        err = ctx.check_field_rules(state_map, rules)
        if err:
            err_slot.error(err)
        else:
            err_slot.empty()
        return err

    ctx.register_validator(ctx.form_name, _validate)


def render_radio_group(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    name = str(p.get("name") or "radio")
    items = [
        it
        for it in (p.get("items") or [])
        if isinstance(it, dict) and isinstance(it.get("props"), dict) and it["props"].get("value") is not None
    ] if isinstance(p.get("items"), list) else []
    options = [str(it["props"]["value"]) for it in items]
    labels = {
        str(it["props"]["value"]): (
            f"{it['props'].get('label', '')} — {it['props'].get('description')}"
            if it["props"].get("description")
            else str(it["props"].get("label", ""))
        )
        for it in items
    }
    field = ctx.resolve_field(name, p.get("value"), "radio", p.get("defaultValue"))
    wkey = _widget_key(node, ctx, f"radio_{name}")
    cur = field["value"] if field["value"] in options else (options[0] if options else None)
    if options:
        ctx.sync_widget_state(wkey, cur)

    def _on_change() -> None:
        v = st.session_state.get(wkey)
        field["setValue"](v)
        st.session_state[f"__sync_{wkey}"] = v

    if options:
        st.radio(
            label=name,
            options=options,
            format_func=lambda v: labels.get(v, v),
            key=wkey,
            on_change=_on_change,
            label_visibility="collapsed",
        )


def render_switch_group(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    name = str(p.get("name") or "switches")
    items = [it for it in (p.get("items") or []) if isinstance(it, dict) and isinstance(it.get("props"), dict)] if isinstance(p.get("items"), list) else []
    defaults = {str(it["props"]["name"]): bool(it["props"].get("defaultChecked", False)) for it in items if it["props"].get("name")}
    field = ctx.resolve_field(name, p.get("value"), "switch", defaults)
    state_map = dict(field["value"]) if isinstance(field["value"], dict) else dict(defaults)

    changed = False
    with st.container(border=(p.get("variant") != "clear")):
        for it in items:
            ip = it.get("props", {})
            iname = str(ip.get("name") or "switch")
            lbl = str(ip.get("label") or iname)
            wkey = _widget_key(it, ctx, f"sw_{name}_{iname}")
            desc = ip.get("description")
            val = st.toggle(lbl, value=bool(state_map.get(iname, False)), help=str(desc) if desc else None, key=wkey)
            if val != state_map.get(iname):
                state_map[iname] = val
                changed = True
    if changed:
        field["setValue"](state_map)
        st.rerun()


def render_chips(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    name = str(p.get("name") or "chips")
    items = [
        it
        for it in (p.get("items") or [])
        if isinstance(it, dict) and isinstance(it.get("props"), dict) and it["props"].get("value") is not None
    ] if isinstance(p.get("items"), list) else []
    options = [str(it["props"]["value"]) for it in items]
    labels = {str(it["props"]["value"]): str(it["props"].get("label", "")) for it in items}
    multi = p.get("type") == "multiple"
    field = ctx.resolve_field(name, p.get("value"), "chips", p.get("defaultValue"))
    wkey = _widget_key(node, ctx, f"chips_{name}")
    if not options:
        return
    opt_set = set(options)
    default_val = field["value"]
    if multi:
        if default_val is None:
            default_val = options[:1]
        elif not isinstance(default_val, list):
            default_val = [str(default_val)]
        default_val = [str(v) for v in default_val if str(v) in opt_set]
    else:
        if isinstance(default_val, list):
            default_val = default_val[0] if default_val else options[0]
        if default_val is None or str(default_val) not in opt_set:
            default_val = options[0]
        else:
            default_val = str(default_val)
    selected = st.pills(
        label=name,
        options=options,
        selection_mode="multi" if multi else "single",
        default=default_val,
        format_func=lambda v: labels.get(v, v),
        key=wkey,
        label_visibility="collapsed",
    )
    if selected is not None and selected != field["value"]:
        field["setValue"](selected)


def render_option_cards(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    name = str(p.get("name") or "option_cards")
    raw_items = p.get("items")
    items = [it for it in (raw_items if isinstance(raw_items, list) else []) if isinstance(it, dict)]
    if not items:
        return
    multi = p.get("type") == "multiple"
    field = ctx.resolve_field(name, p.get("value"), "option_cards", p.get("defaultValue"))
    cur = field["value"]
    selected_set = {str(x) for x in (cur if isinstance(cur, list) else ([cur] if cur is not None else []))}

    cols = st.columns(min(len(items), 3))
    for i, it in enumerate(items):
        ip = it.get("props") if isinstance(it.get("props"), dict) else {}
        raw_val = ip.get("value")
        val = str(raw_val) if raw_val is not None else str(i)
        title = str(ip.get("title") or val)
        sub = ip.get("subtitle")
        is_sel = val in selected_set
        with cols[i % len(cols)]:
            with st.container(border=True):
                if ip.get("topContent"):
                    ctx.render_node(ip["topContent"])
                st.markdown(f"**{'✅ ' if is_sel else ''}{title}**")
                if sub:
                    st.caption(str(sub))
                if st.button(
                    "Selected" if is_sel else "Select",
                    key=_widget_key(it, ctx, f"opt_{name}_{val}"),
                    type="primary" if is_sel else "secondary",
                    disabled=bool(ip.get("disabled")),
                    width="stretch",
                ):
                    if multi:
                        nxt = sorted(selected_set ^ {val})
                    else:
                        nxt = val
                    field["setValue"](nxt)
                    st.rerun()


def render_button(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    label = str(p.get("label") or "Action")
    variant = str(p.get("variant") or "primary")
    btn_type = "primary" if variant == "primary" else "secondary"
    wkey = _widget_key(node, ctx, "btn")
    if st.button(label, key=wkey, type=btn_type):
        ctx.trigger_action(label, p.get("action"))


def render_buttons(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    raw_btns = p.get("buttons")
    btns = [b for b in (raw_btns if isinstance(raw_btns, list) else []) if isinstance(b, dict)]
    if not btns:
        return
    if p.get("direction") == "column":
        for b in btns:
            ctx.render_node(b)
    else:
        cols = st.columns(len(btns))
        for col, b in zip(cols, btns):
            with col:
                ctx.render_node(b)


def render_icon_button(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    icon_node = p.get("icon") or {}
    icon_props = icon_node.get("props") if isinstance(icon_node, dict) and isinstance(icon_node.get("props"), dict) else {}
    g = icon_glyph(icon_props.get("name") if isinstance(icon_node, dict) else str(icon_node))
    name = str(p.get("name") or "Action")
    wkey = _widget_key(node, ctx, f"iconbtn_{name}")
    if st.button(g, key=wkey, help=name):
        ctx.trigger_action(name, p.get("action"))


def render_noop(_node: Dict[str, Any], _ctx: RenderContext) -> None:
    return None


FORM_RENDERERS = {
    "Form": render_form,
    "FormControl": render_form_control,
    "Label": render_label,
    "Input": render_input,
    "TextArea": render_text_area,
    "Select": render_select,
    "SelectItem": render_noop,
    "DatePicker": render_date_picker,
    "Slider": render_slider,
    "CheckBoxGroup": render_checkbox_group,
    "CheckBoxItem": render_noop,
    "RadioGroup": render_radio_group,
    "RadioItem": render_noop,
    "SwitchGroup": render_switch_group,
    "SwitchItem": render_noop,
    "Chips": render_chips,
    "ChipItem": render_noop,
    "OptionCards": render_option_cards,
    "OptionCard": render_noop,
    "Button": render_button,
    "Buttons": render_buttons,
    "IconButton": render_icon_button,
}
