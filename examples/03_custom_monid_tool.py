"""Extending openui_library with a custom Streamlit component and Monid live Query()."""

import json
import os
import streamlit as st
from openui_streamlit import create_monid_tool, define_component, openui_library, render_openui

BadgeMetric = define_component(
    name="BadgeMetric",
    description="Compact SLA badge metric card.",
    props_schema={
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "value": {"type": "string"},
            "note": {"type": "string"},
        },
        "required": ["title", "value"],
    },
    renderer=lambda node, _ctx: st.metric(
        node["props"]["title"],
        node["props"]["value"],
        node["props"].get("note"),
    ),
)

custom_lib = openui_library.extend(add=[BadgeMetric])

tools = {
    "reddit_intel": (
        create_monid_tool("scrapecreators", "/reddit/search", max_cost=0.005)
        if os.environ.get("MONID_API_KEY")
        else lambda args: {
            "posts": [
                {"title": f"{(args.get('queryParams') or {}).get('query', 'OpenUI')} community discussion", "score": 94},
                {"title": "Monid Query() cost cap demo ($0.0020)", "score": 88},
            ]
        }
    )
}

st.title("Custom Component + Monid Query() Example")
query_text = st.text_input("Topic", "OpenUI Streamlit")

program = f"""
root = Stack([RowPanel, ListCard])
RowPanel = Stack([BadgeMetric("Renderer", "Native Python", "82 components"), BadgeMetric("Monid Tool", "Ready", "Query()-wired")], "row")
intel = Query("reddit_intel", {{queryParams: {{query: {json.dumps(query_text)}, filter: "posts", sort: "relevance"}}}}, {{posts: []}})
ListCard = Card([CardHeader("Field Signals"), Table([Col("Thread", intel.posts.title), Col("Score", intel.posts.score, "number")])])
"""

render_openui(program, library=custom_lib, tools=tools)
