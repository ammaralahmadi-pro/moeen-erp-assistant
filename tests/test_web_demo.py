"""The in-browser live demo (web-demo/): its file list is current, and its bridge answers like the service."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "web-demo"))

import build_manifest  # noqa: E402


def test_manifest_lists_every_file_the_service_needs():
    listed = json.loads((ROOT / "web-demo" / "manifest.json").read_text(encoding="utf-8"))["files"]
    assert listed == build_manifest.files(), "run: python web-demo/build_manifest.py"
    for f in ("service.py", "rules.py", "moeen.py", "approvals.py", "data/erp.json", "static/index.html"):
        assert f in listed
    assert not any(f.startswith("tests/") or f == ".env" for f in listed)


def test_ui_uses_relative_paths_so_it_works_under_any_base():
    for f in (ROOT / "static").glob("*.*"):
        t = f.read_text(encoding="utf-8")
        assert 'src="/' not in t and 'href="/' not in t and 'fetch("/' not in t, f.name


BRIDGE_RUN = r"""
import asyncio, json, sys
sys.path.insert(0, "web-demo")
import bridge
async def go():
    s, h, b = await bridge.handle("GET", "/health", "", "[]", None)
    assert s == 200 and json.loads(b)["provider"] == "scripted", b
    body = json.dumps({"employee_id": "E1007", "fields": {"item": "x", "quantity": 5, "estimated_total": 900000, "quotes": 3}}).encode()
    s, h, b = await bridge.handle("POST", "/erp/purchasing/submit", "", json.dumps([["content-type", "application/json"]]), body)
    assert s == 200 and "H01.3" in json.loads(b)["citations"], b
    s, h, b = await bridge.handle("GET", "/login", "", "[]", None)
    assert s == 200 and b"./static/app.js" in b
    print("ok")
asyncio.run(go())
"""


def test_bridge_runs_the_real_app_without_threads():
    env = {**os.environ, "MOEEN_APP_DIR": str(ROOT)}
    r = subprocess.run([sys.executable, "-c", BRIDGE_RUN], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and r.stdout.strip().endswith("ok"), r.stderr[-2000:]


def test_sign_in_list_is_served_without_waiting_for_python(tmp_path):
    """The demo's service worker answers GET /employees from a static copy made from the real service at build time."""
    import importlib.util

    sw = (ROOT / "web-demo" / "sw.js").read_text(encoding="utf-8")
    assert '"/employees": "api/employees.json"' in sw
    spec = importlib.util.spec_from_file_location("build_site", ROOT / "web-demo" / "build_site.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    items = mod.employees()["items"]
    assert len(items) >= 10 and all({"id", "name_en", "department"} <= set(x) for x in items)
