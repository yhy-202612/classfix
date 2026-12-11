"""Small helpers for remembering recently used local paths."""

import json

LIMIT = 5


def load_paths(value):
    """Return the saved path list; malformed or non-string entries are ignored."""
    if not value:
        return []
    try:
        items = json.loads(value) if isinstance(value, str) else value
    except (TypeError, ValueError):
        return []
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, str) and item]


def remember_path(value, path, limit=LIMIT):
    """Return updated JSON for a most-recent-first path list."""
    path = str(path or "")
    if not path:
        return value if isinstance(value, str) else json.dumps([], ensure_ascii=False)
    items = [item for item in load_paths(value) if item != path]
    items.insert(0, path)
    return json.dumps(items[:limit], ensure_ascii=False)


def drop_path(value, path):
    items = [item for item in load_paths(value) if item != str(path)]
    return json.dumps(items, ensure_ascii=False)
