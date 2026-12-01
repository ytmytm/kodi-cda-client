"""Bounded, local search history; never part of the add-on package or logs."""

import json
import os
import tempfile
from pathlib import Path

LIMIT = 50


def load(profile):
    try:
        items = json.loads((Path(profile) / "search_history.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, str) and item.strip()][:LIMIT]


def record(profile, query):
    query = " ".join(query.split())
    if not query:
        return
    items = [query] + [item for item in load(profile) if item.casefold() != query.casefold()]
    profile = Path(profile)
    profile.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=profile,
                                         prefix=".search_history-", delete=False) as output:
            temp = Path(output.name)
            json.dump(items[:LIMIT], output, ensure_ascii=False)
        os.replace(temp, profile / "search_history.json")
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def clear(profile):
    (Path(profile) / "search_history.json").unlink(missing_ok=True)
