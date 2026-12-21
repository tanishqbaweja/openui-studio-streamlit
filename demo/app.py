"""Source entry point for Streamlit Community Cloud and local development."""

import runpy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
runpy.run_module("openui_streamlit.showcase.app", run_name="__main__")
