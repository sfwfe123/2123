"""Byte-exact rewriting primitives.

Three invariants hold everywhere in this module:
  1. the file keeps its original byte length (replacements are space-padded),
  2. replacements are applied right-to-left so earlier spans stay valid,
  3. a marker inside the file means the span was already rewritten, so the
     operation is a no-op and the tool is idempotent.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Op:
    """One search-and-replace over the raw bytes of a file."""

    name: str
    pattern: bytes
    replacement: bytes
    marker: bytes | None = None


@dataclass
class PatchResult:
    original_size: int = 0
    new_size: int = 0
    applied: list[str] = field(default_factory=list)
    already: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    truncated: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return bool(self.applied)

    @property
    def size_preserved(self) -> bool:
        return self.original_size == self.new_size


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def replace_span(raw: bytes, start: int, end: int, body: bytes) -> tuple[bytes, bool]:
    """Splice body into [start, end) keeping the total length identical.

    Returns the new buffer and a truncated flag. When the replacement is longer
    than the span it is cut to fit - the length invariant wins over the text.
    """
    span = end - start
    if span < 0:
        raise ValueError("end must not be before start")
    if len(body) >= span:
        return raw[:start] + body[:span] + raw[end:], len(body) > span
    padding = b" " * (span - len(body))
    return raw[:start] + body + padding + raw[end:], False


def patch_bytes(raw: bytes, ops: list[Op]) -> tuple[bytes, PatchResult]:
    """Apply every op that still matches, right-to-left."""
    result = PatchResult(original_size=len(raw), new_size=len(raw))
    pending: list[tuple[int, int, Op]] = []
    for op in ops:
        if op.marker and op.marker in raw:
            result.already.append(op.name)
            continue
        match = re.search(op.pattern, raw)
        if not match:
            result.missing.append(op.name)
            continue
        pending.append((match.start(), match.end(), op))
    pending.sort(key=lambda item: item[0], reverse=True)
    data = raw
    for start, end, op in pending:
        data, truncated = replace_span(data, start, end, op.replacement)
        result.applied.append(op.name)
        if truncated:
            result.truncated.append(op.name)
    result.new_size = len(data)
    return data, result


def write_inplace(path: Path, data: bytes) -> None:
    """Overwrite the file through its existing handle.

    Windows refuses to rename over a file another process holds open, so the
    atomic-replace path fails with WinError 5 while WorkBuddy is running.
    Rewriting in place keeps the same file identity and cannot lose the race
    with an open reader. Callers must hand in bytes of equal length.
    """
    with open(path, "r+b") as stream:
        stream.seek(0)
        stream.write(data)
        stream.truncate(len(data))
        stream.flush()
        os.fsync(stream.fileno())


def write_atomic(path: Path, data: bytes) -> None:
    """Write through a sibling temp file so a reader never sees a half file.

    Falls back to an in-place rewrite when the rename is refused because the
    target is open in another process. The fallback is only used when the new
    payload is the same size as the file already on disk.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if path.exists():
            shutil.copymode(path, tmp)
        os.replace(tmp, path)
    except PermissionError:
        if path.exists() and path.stat().st_size == len(data):
            write_inplace(path, data)
        else:
            raise
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def read_bytes(path: Path) -> bytes:
    with open(path, "rb") as handle:
        return handle.read()