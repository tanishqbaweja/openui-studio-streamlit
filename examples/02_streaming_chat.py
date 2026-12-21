"""Streaming chat app in Streamlit powered by OpenUI Lang 1.0 and live Query()."""

import os
import streamlit as st
from openui_streamlit import (
    generate_system_prompt,
    openui_library,
    openui_prompt_options,
    render_stream,
    stream_openai_compatible,
)

st.set_page_config(page_title="OpenUI Chat Streaming", layout="wide")
st.title("Burn The Chat — Native Streamlit Chat")

SAMPLE_PROGRAM = """
$q = ""
root = Card([CardHeader("Live Account Directory", "Type to filter client-side using @Filter"), search, tbl])
search = FormControl("Filter accounts", Input("q", "Acme, Northstar...", "text", null, $q))
data = Query("fetch_accounts", {}, {rows: []})
rows = $q == "" ? data.rows : @Filter(data.rows, "name", "contains", $q)
tbl = Table([Col("Account", rows.name), Col("ARR ($)", rows.arr, "number"), Col("Status", rows.status)])
"""

TOOLS = {
    "fetch_accounts": lambda _args: {
        "rows": [
            {"name": "Acme Cloud", "arr": 144000, "status": "healthy"},
            {"name": "Northstar Fintech", "arr": 218000, "status": "healthy"},
            {"name": "Cobalt Media", "arr": 64000, "status": "watch"},
        ]
    }
}

prompt = st.chat_input("Ask for a dashboard or workflow...")
if prompt:
    with st.chat_message("user"):
        st.write(prompt)
    with st.chat_message("assistant"):
        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if api_key:
            sys_prompt = generate_system_prompt(openui_library, openui_prompt_options)
            chunks = stream_openai_compatible(prompt, sys_prompt, api_key)
        else:
            chunks = (SAMPLE_PROGRAM[i : i + 24] for i in range(0, len(SAMPLE_PROGRAM), 24))
        render_stream(chunks, library=openui_library, tools=TOOLS, delay_sec=0.015)
else:
    st.info("Send any message in chat to stream a native Streamlit OpenUI program.")
