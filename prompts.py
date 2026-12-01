"""prompts.py: prompts are versioned files with an owner (Day 1), rendered with named values.

    prompts.render("extract", received="2026-11-15", ...)

A missing value stops the call instead of sending a prompt with a hole in it."""
from __future__ import annotations

import re
import string
from pathlib import Path

DIR = Path(__file__).resolve().parent / "prompts"


def load(name: str, version: int | None = None) -> tuple[dict, str]:
    """(header, body) of prompts/<name>.v<version>.md; the highest version when none is given."""
    files = sorted(DIR.glob(f"{name}.v*.md"), key=lambda p: int(re.search(r"\.v(\d+)\.md$", p.name).group(1)))
    path = DIR / f"{name}.v{version}.md" if version else files[-1]
    _, head, body = path.read_text(encoding="utf-8").split("---\n", 2)
    header = dict(line.split(": ", 1) for line in head.strip().splitlines())
    return header, body.strip()


def render(name: str, version: int | None = None, **values: str) -> str:
    _, body = load(name, version)
    needed = {f for _, f, _, _ in string.Formatter().parse(body) if f}
    missing = needed - set(values)
    if missing:
        raise KeyError(f"prompt {name} needs {sorted(missing)}")
    return body.format(**values)
