"""Poll the config cache and rewrite any snapshot that comes back unpatched.

The Electron main process writes a fresh product-config snapshot for every
agent child it spawns, and it keeps its own in-memory hash map. A one-shot
patch therefore survives only until the next launch. The watcher closes that
window: when a new snapshot appears on disk it is rewritten before the child
reads it.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Callable

from .locations import Locations, product_config_files
from .targets import ProductConfigTarget

DEFAULT_INTERVAL = 0.2
SETTLE_SECONDS = 0.35


def _is_valid_json(path: Path) -> bool:
    """Cheap guard: never rewrite a snapshot that does not parse."""
    try:
        json.loads(path.read_bytes().decode("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return False
    return True

def _key(path: Path) -> tuple[int, int] | None:
    try:
        info = path.stat()
    except OSError:
        return None
    return (info.st_mtime_ns, info.st_size)


SettleState = tuple[tuple[int, int], float | None]


def scan_once(
    loc: Locations,
    seen: dict[str, SettleState],
    settle: float = SETTLE_SECONDS,
    now: float | None = None,
) -> list[str]:
    """One pass. Returns human-readable lines for whatever changed.

    A snapshot is only touched once its (mtime, size) has held still for
    settle seconds. The main process writes the file and keeps appending to
    it; rewriting a half-written snapshot would corrupt it.
    """
    events: list[str] = []
    stamp_now = time.time() if now is None else now
    for path in product_config_files(loc):
        key = _key(path)
        if key is None:
            continue
        name = str(path)
        state = seen.get(name)
        if state is None or state[0] != key:
            seen[name] = (key, stamp_now)
            continue
        first_seen = state[1]
        if first_seen is None:
            continue
        if stamp_now - first_seen < settle:
            continue
        again = _key(path)
        if again != key:
            seen[name] = (again or key, stamp_now)
            continue
        if not _is_valid_json(path):
            # The main process is mid-write or the snapshot is unusable.
            # Leave it alone and look again on a later pass.
            seen[name] = (key, None)
            continue
        result = ProductConfigTarget(path).apply(dry=False)
        seen[name] = (key, None)
        if result.status == "error":
            seen.pop(name, None)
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
    seen: dict[str, SettleState] = {}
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