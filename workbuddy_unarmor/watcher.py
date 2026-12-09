"""Poll the config cache and rewrite any snapshot that comes back unpatched.

The Electron main process writes a fresh product-config snapshot for every
agent child it spawns, and it keeps its own in-memory hash map. A one-shot
patch therefore survives only until the next launch. The watcher closes that
window: when a new snapshot appears on disk it is rewritten before the child
reads it.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Callable

from .locations import Locations, product_config_files
from .targets import ProductConfigTarget

DEFAULT_INTERVAL = 0.2


def _key(path: Path) -> tuple[int, int] | None:
    try:
        info = path.stat()
    except OSError:
        return None
    return (info.st_mtime_ns, info.st_size)


def scan_once(loc: Locations, seen: dict[str, tuple[int, int]]) -> list[str]:
    """One pass. Returns human-readable lines for whatever changed."""
    events: list[str] = []
    for path in product_config_files(loc):
        key = _key(path)
        if key is None:
            continue
        stamp = "%s:%s" % key
        if seen.get(str(path)) == key:
            continue
        seen[str(path)] = key
        result = ProductConfigTarget(path).apply(dry=False)
        if result.status == "applied" and result.patch is not None:
            detail = ",".join(result.patch.applied) or "-"
            events.append("%s patched [%s] %d bytes" % (path.name, detail, result.patch.new_size))
        elif result.status == "error":
            events.append("%s error %s" % (path.name, result.detail))
    return events


def run(
    loc: Locations,
    interval: float = DEFAULT_INTERVAL,
    once: bool = False,
    log_path: Path | None = None,
    emit: Callable[[str], None] | None = None,
    max_rounds: int | None = None,
) -> None:
    """Loop until interrupted. once=True performs a single pass."""
    seen: dict[str, tuple[int, int]] = {}
    rounds = 0
    stream = None
    if log_path is not None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        stream = open(log_path, "a", encoding="utf-8", buffering=1)
    try:
        while True:
            rounds += 1
            events = scan_once(loc, seen)
            for line in events:
                stamped = "%s %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), line)
                if stream is not None:
                    stream.write(stamped + "\n")
                if emit is not None:
                    emit(stamped)
            if once or (max_rounds is not None and rounds >= max_rounds):
                break
            time.sleep(interval)
    finally:
        if stream is not None:
            stream.close()