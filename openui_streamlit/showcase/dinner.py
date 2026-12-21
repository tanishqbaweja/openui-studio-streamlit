import streamlit as st

from openui_streamlit import render_replay

# Each entry is an appended delta. The field arrives before its dependent views.
CHUNKS = [
    '$name = ""\n$guests = [4]\nroot = Stack([name, size, summary, chart, note])\n'
    'name = FormControl("Dinner host", Input("host", "Type your name here", "text", null, $name))\n',
    'size = FormControl("Guests", Slider("guests", "discrete", 2, 12, 1, [4], "Guests", null, $guests))\n',
    'people = $guests[0]\n',
    'dinner = people * 18\n',
    'drinks = people * 4\n',
    'dessert = people * 6\n',
    'total = dinner + drinks + dessert\n',
    'hostLabel = $name == "" ? "Your dinner" : $name + " hosts dinner"\n',
    'summary = Card([CardHeader(hostLabel, "" + people + " guests"), TextContent("Total $" + total)])\n',
    'costs = [dinner, drinks, dessert]\n',
    'chart = BarChart(["Dinner", "Drinks", "Dessert"], [Series("Cost", costs)])\n',
    'note = Callout("info", "Ready", "Change the guest count to update the plan.")\n',
]

def show_dinner():
    st.subheader("Plan a dinner while the interface arrives")
    st.caption("Press Play stream, type your name and press Enter. Set the guest count before the chart arrives.")
    render_replay(CHUNKS, key="dinner", interval_sec=1.0)


if __name__ == "__main__":
    show_dinner()
