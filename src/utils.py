"""Small shared helpers."""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np

SEASON_BY_MONTH = {
    12: "Winter", 1: "Winter", 2: "Winter",
    3: "Spring", 4: "Spring", 5: "Spring",
    6: "Summer", 7: "Summer", 8: "Summer",
    9: "Fall", 10: "Fall", 11: "Fall",
}


def haversine_miles(lat1, lon1, lat2, lon2):
    """Great-circle distance in statute miles (vectorised)."""
    radius = 3958.8
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dphi = p2 - p1
    dlmb = np.radians(np.asarray(lon2) - np.asarray(lon1))
    a = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dlmb / 2) ** 2
    return 2 * radius * np.arcsin(np.sqrt(a))


def load_named_queries(path) -> dict[str, dict[str, str]]:
    """Parse a .sql file where each query is introduced by `-- name: <id>`.

    An optional `-- title: <text>` line directly below the name is kept as the
    query's human-readable title.  Returns {name: {"title": str, "sql": str}}.
    """
    text = Path(path).read_text(encoding="utf-8")
    parts = re.split(r"^-- name:\s*(\w+)\s*$", text, flags=re.MULTILINE)
    queries: dict[str, dict[str, str]] = {}
    for name, body in zip(parts[1::2], parts[2::2]):
        title = name
        sql_lines = []
        for line in body.splitlines():
            if line.startswith("-- title:"):
                title = line.split(":", 1)[1].strip()
            else:
                sql_lines.append(line)
        sql = "\n".join(sql_lines).strip().rstrip(";").strip()
        queries[name] = {"title": title, "sql": sql}
    return queries
