"""arXiv's 149 distinct categories, each with arXiv's own name and one in plain words (DESIGN.md 3.3)."""

import json
from pathlib import Path

CATEGORIES = json.loads(Path(__file__).with_name("categories.json").read_text())
NAME = {c["code"]: c["name"] for c in CATEGORIES}
ALIASES = {old: c["code"] for c in CATEGORIES for old in c.get("also", [])}


def canonical(code: str) -> str:
    return ALIASES.get(code, code)
