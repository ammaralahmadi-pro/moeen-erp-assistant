"""Builds the GitHub Pages site for the live demo into OUT (default: web-demo/_site).

    python web-demo/build_site.py PYODIDE_DIR [OUT]

PYODIDE_DIR is an unpacked Pyodide release (github.com/pyodide/pyodide/releases, 314.0.8). Only the runtime and the
wheels the service needs are copied, so the site has no outside dependency: no CDN and no fetch from GitHub."""
import json
import shutil
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CORE = ["pyodide.js", "pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"]
WANT = ["micropip", "pydantic", "fastapi", "numpy", "openai", "httpx"]


def wheels(lock: dict) -> set[str]:
    pk = {k.lower().replace("_", "-"): v for k, v in lock["packages"].items()}
    seen, todo = set(), [w.lower().replace("_", "-") for w in WANT]
    while todo:
        n = todo.pop()
        if n in seen:
            continue
        seen.add(n)
        todo += [d.lower().replace("_", "-") for d in pk[n].get("depends", [])]
    return {pk[n]["file_name"] for n in seen}


def build(pyodide: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for old in out.iterdir():   # keep .git: OUT may be a gh-pages worktree
        if old.name != ".git":
            shutil.rmtree(old) if old.is_dir() else old.unlink()
    (out / "py").mkdir()
    for f in CORE:
        shutil.copy(pyodide / f, out / "py" / f)
    for f in wheels(json.loads((pyodide / "pyodide-lock.json").read_text())):
        shutil.copy(pyodide / f, out / "py" / f)
    for f in (HERE / "wheels").glob("*.whl"):
        shutil.copy(f, out / "py" / f.name)
    shutil.copytree(ROOT / "static", out / "static")
    for f in ("index.html", "sw.js"):
        shutil.copy(HERE / f, out / f)
    files = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))["files"]
    with zipfile.ZipFile(out / "app-src.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(ROOT / f, f)
        z.write(HERE / "bridge.py", "bridge.py")
    (out / "api").mkdir()   # read-only lists the sign-in page needs before Python has started in the browser
    (out / "api" / "employees.json").write_text(json.dumps(employees(), ensure_ascii=False), encoding="utf-8")
    (out / ".nojekyll").touch()


def employees() -> dict:
    """GET /employees from the real service, so the static copy is exactly what the app would answer."""
    sys.path.insert(0, str(ROOT))
    from fastapi.testclient import TestClient

    import service

    r = TestClient(service.app).get("/employees")
    r.raise_for_status()
    return r.json()


if __name__ == "__main__":
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / "_site"
    build(Path(sys.argv[1]), out)
    print("built", out, sum(p.stat().st_size for p in out.rglob("*") if p.is_file()) // 1024, "KB")
