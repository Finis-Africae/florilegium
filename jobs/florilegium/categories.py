"""arXiv's 149 distinct categories. Plain-language descriptions come in milestone 1."""

import json
from pathlib import Path

CATEGORIES = json.loads(Path(__file__).with_name("categories.json").read_text())
NAME = {c["code"]: c["name"] for c in CATEGORIES}
ALIASES = {old: c["code"] for c in CATEGORIES for old in c.get("also", [])}
GROUP_OF = {c["code"]: c["group"] for c in CATEGORIES}


def canonical(code: str) -> str:
    return ALIASES.get(code, code)


def with_aliases(codes: list[str]) -> list[str]:
    """Both names of a merged category, because papers may carry either."""
    return [*codes, *(old for old, new in ALIASES.items() if new in codes)]


def codes_in(group: str) -> list[str]:
    return with_aliases([c for c, g in GROUP_OF.items() if g == group])


def group_of(code: str) -> str | None:
    return GROUP_OF.get(canonical(code))
