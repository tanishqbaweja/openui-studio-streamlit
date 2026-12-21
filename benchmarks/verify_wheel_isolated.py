"""Clean-room wheel verification: installs dist/*.whl into a temp directory and tests outside repo root."""

import glob
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WHEELS = sorted(glob.glob(str(ROOT / "dist" / "*.whl")))


def main() -> int:
    if not WHEELS:
        print("No wheel found in dist/", file=sys.stderr)
        return 1
    whl = WHEELS[-1]
    sample_oui = ROOT / "examples" / "revenue_ops.oui"
    exec_oui = ROOT / "examples" / "exec_close.oui"
    with tempfile.TemporaryDirectory() as tmp:
        install_dir = Path(tmp) / "site"
        rc = subprocess.call(
            [sys.executable, "-m", "pip", "install", "--no-deps", "--quiet", "--target", str(install_dir), whl]
        )
        if rc != 0:
            return rc
        env = dict(os.environ)
        env["PYTHONPATH"] = str(install_dir)
        # Run from tmp (NOT repo root) to prove zero hidden source-tree imports
        code = f"""
import io, json
from contextlib import redirect_stdout
from pathlib import Path
import openui_streamlit as oui
from openui_streamlit.cli import main as cli_main
from openui_streamlit import export_to_streamlit_py

from inspect import signature
assert hasattr(oui, 'StreamFrame')
assert callable(oui.render_replay)
from streamlit.testing.v1 import AppTest
demo_path = Path(oui.__file__).resolve().parent / "showcase" / "app.py"
assert demo_path.is_relative_to(Path.cwd()) and demo_path.is_file()
app = AppTest.from_file(str(demo_path), default_timeout=40).run()
assert not app.exception, str(app.exception)
assert any(btn.label == "Play stream" for btn in app.button)
print("INSTALLED SHOWCASE OK")
assert 'max_fps' in signature(oui.render_stream).parameters
assert 'on_frame' in signature(oui.render_stream).parameters
assert hasattr(oui, 'stream_nebius')
assert hasattr(oui, 'parse_message')
assert hasattr(oui, 'parse_response_bundle')
assert cli_main(['info']) == 0
assert cli_main(['components', '--json']) == 0
assert cli_main(['coverage', '--json']) == 0
assert cli_main(['doctor', '--json']) == 0
_pbuf = io.StringIO()
with redirect_stdout(_pbuf):
    assert cli_main(['prompt']) == 0
assert 'openui-lang' in _pbuf.getvalue()
assert cli_main(['init', 'starter.py', '--template', 'close', '--streaming']) == 0
assert 'render_stream' in Path('starter.py').read_text(encoding='utf-8')
assert cli_main(['check', '--strict', {str(sample_oui)!r}]) == 0
assert cli_main(['check', '--strict', {str(exec_oui)!r}]) == 0
assert cli_main(['stream-check', {str(sample_oui)!r}, '--chunk-size', '24', '--json']) == 0
assert cli_main(['stream-check', {str(exec_oui)!r}, '--chunk-size', '24', '--json']) == 0
assert cli_main(['trace', {str(sample_oui)!r}]) == 0
assert cli_main(['export', {str(sample_oui)!r}, '-o', 'exp.py', '--streaming']) == 0
assert 'render_stream' in Path('exp.py').read_text(encoding='utf-8')
assert cli_main(['bench', '--iterations', '2']) == 0
p_base, p_patch, p_out = Path('b.oui'), Path('p.oui'), Path('m.oui')
p_base.write_text('root = Card([a])\\na = CardHeader("Old")\\n', encoding='utf-8')
p_patch.write_text('a = CardHeader("New")\\n', encoding='utf-8')
assert cli_main(['merge', str(p_base), str(p_patch), '-o', str(p_out)]) == 0
assert 'New' in p_out.read_text(encoding='utf-8')
rt = oui.RendererRuntime(library=oui.openui_library)
tree = rt.update('root = Card([CardHeader("OK")])', is_streaming=False)
p_json, p_oui = Path('t.json'), Path('c.oui')
p_json.write_text(json.dumps(tree['root']), encoding='utf-8')
assert cli_main(['convert', str(p_json), '-o', str(p_oui), '--stats']) == 0
assert cli_main(['check', '--strict', str(p_oui)]) == 0
p_brk, p_heal = Path('broken.oui'), Path('healed.oui')
p_brk.write_text('root = Stack([m])\\nm = PyeChart(["A", "B"], [1, 2])\\n', encoding='utf-8')
assert cli_main(['repair', str(p_brk), '-o', str(p_heal), '--json']) == 0
assert 'PieChart(' in p_heal.read_text(encoding='utf-8')
assert 'render_stream' in export_to_streamlit_py('root = Card([CardHeader("OK")])', streaming_replay=True)
print('CLEAN-ROOM WHEEL OK')
"""
        out = subprocess.run([sys.executable, "-c", code], cwd=tmp, env=env, text=True, capture_output=True)
        print(out.stdout)
        if out.returncode != 0:
            print(out.stderr, file=sys.stderr)
            return out.returncode
        mod_out = subprocess.run(
            [sys.executable, "-m", "openui_streamlit", "--version"],
            cwd=tmp,
            env=env,
            text=True,
            capture_output=True,
        )
        print(mod_out.stdout.strip())
        if mod_out.returncode != 0 or "1.0.0" not in mod_out.stdout:
            print(mod_out.stderr, file=sys.stderr)
            return mod_out.returncode or 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
