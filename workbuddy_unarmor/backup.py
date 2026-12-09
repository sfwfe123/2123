"""Archiving and byte-exact restore.

Every file is copied into .unarmor-backup/<timestamp>-<tag>/ together with a
manifest carrying the before/after digests, so restore can prove it put the
exact original bytes back.
"""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

from .rewrite import sha256_bytes, sha256_file, write_atomic

BACKUP_DIRNAME = ".unarmor-backup"


def backup_root(base: Path) -> Path:
    return Path(base) / BACKUP_DIRNAME


def archive(paths: list[Path], tag: str, base: Path | None = None) -> Path:
    """Copy paths into a fresh timestamped folder and write a manifest."""
    if not paths:
        raise ValueError("nothing to archive")
    base_dir = Path(base) if base else Path.cwd()
    stamp = time.strftime("%Y%m%d-%H%M%S")
    folder = backup_root(base_dir) / ("%s-%s" % (stamp, tag))
    folder.mkdir(parents=True, exist_ok=True)
    entries = []
    for index, path in enumerate(paths):
        if not path.is_file():
            continue
        stored = folder / ("%03d-%s" % (index, path.name))
        shutil.copy2(path, stored)
        entries.append({
            "original": str(path),
            "stored": stored.name,
            "sha256": sha256_file(stored),
            "bytes": stored.stat().st_size,
        })
    manifest = {"created": stamp, "tag": tag, "entries": entries}
    write_atomic(folder / "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))
    return folder


def list_archives(base: Path) -> list[Path]:
    root = backup_root(base)
    if not root.is_dir():
        return []
    return sorted(p for p in root.iterdir() if p.is_dir() and (p / "manifest.json").is_file())


def restore(folder: Path) -> list[dict]:
    """Put every archived file back and verify the digest."""
    manifest_path = folder / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    results = []
    for entry in manifest.get("entries", []):
        stored = folder / entry["stored"]
        target = Path(entry["original"])
        data = stored.read_bytes()
        write_atomic(target, data)
        actual = sha256_bytes(target.read_bytes())
        results.append({
            "path": str(target),
            "expected": entry["sha256"],
            "actual": actual,
            "ok": actual == entry["sha256"],
        })
    return results