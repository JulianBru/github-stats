"""Remember the last complete line count.

GitHub computes line counts in the background and sometimes does not finish in
time. The card then keeps the last complete number instead of a partial one.
"""

import json
from dataclasses import replace
from pathlib import Path

from .stats import Stats


def fill_from_last_run(stats: Stats, path: Path) -> Stats:
    if stats.lines_complete:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"lines_changed": stats.lines_changed}) + "\n", encoding="utf-8")
        return stats
    if not path.exists():
        return stats
    last = json.loads(path.read_text(encoding="utf-8"))["lines_changed"]
    return replace(stats, lines_changed=last)
