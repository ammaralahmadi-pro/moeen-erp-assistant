"""Writes web-demo/manifest.json: the repo files the in-browser demo loads into Python (run after adding a module)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def files() -> list[str]:
    out = sorted(p.name for p in ROOT.glob("*.py"))
    for folder in ("data", "prompts", "static"):
        out += sorted(str(p.relative_to(ROOT)) for p in (ROOT / folder).rglob("*")
                      if p.is_file() and "__pycache__" not in p.parts and not p.name.endswith(".pyc")
                      and not (folder == "data" and p.parts[-2] == "eval"))
    return out


if __name__ == "__main__":
    (ROOT / "web-demo" / "manifest.json").write_text(json.dumps({"files": files()}, indent=1) + "\n", encoding="utf-8")
    print(len(files()), "files")
