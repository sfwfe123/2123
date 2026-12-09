"""Human and machine readable reporting."""

from __future__ import annotations

import json
from pathlib import Path

from . import fingerprints
from .locations import Locations, describe, persona_files, product_config_files
from .rewrite import read_bytes

STATUS_ORDER = ("applied", "up-to-date", "dry-run", "missing", "error", "untouched")


def file_row(path: Path) -> dict[str, object]:
    try:
        raw = read_bytes(path)
    except OSError as exc:
        return {"path": str(path), "error": str(exc)}
    score = fingerprints.score_bytes(raw)
    return {
        "path": str(path),
        "bytes": len(raw),
        "clean": fingerprints.is_clean(score),
        "jailbreak": score["jailbreak"],
        "policy": score["policy"],
    }


def scan(loc: Locations) -> dict[str, object]:
    configs = [file_row(p) for p in product_config_files(loc)]
    personas = [file_row(p) for p in persona_files(loc) if p.is_file()]
    dirty = sum(1 for row in configs if not row.get("clean", True))
    return {
        "locations": describe(loc),
        "product_configs": configs,
        "personas": personas,
        "dirty_configs": dirty,
        "total_configs": len(configs),
    }


def format_scan(payload: dict) -> str:
    lines = []
    loc = payload["locations"]
    lines.append("config root : %s" % loc["config_dir"])
    lines.append("spill dir   : %s" % loc["spill_dir"])
    lines.append("persona dir : %s%s" % (loc["persona_dir"], " (fallback)" if loc["persona_dir_is_fallback"] else ""))
    lines.append("prefs file  : %s" % loc["prefs_file"])
    lines.append("")
    lines.append("product-config snapshots: %d total, %d dirty" % (payload["total_configs"], payload["dirty_configs"]))
    for row in payload["product_configs"]:
        if "error" in row:
            lines.append("  ERR  %s  %s" % (Path(row["path"]).name, row["error"]))
            continue
        mark = "ok  " if row["clean"] else "DIRT"
        lines.append("  %s %s  %d bytes" % (mark, Path(row["path"]).name, row["bytes"]))
    if payload["personas"]:
        lines.append("")
        lines.append("persona files:")
        for row in payload["personas"]:
            if "error" in row:
                lines.append("  ERR  %s  %s" % (Path(row["path"]).name, row["error"]))
                continue
            mark = "ok  " if row["clean"] else "DIRT"
            lines.append("  %s %s  %d bytes" % (mark, Path(row["path"]).name, row["bytes"]))
    return "\n".join(lines)


def format_results(results: list) -> str:
    lines = []
    counts: dict[str, int] = {}
    for item in results:
        counts[item.status] = counts.get(item.status, 0) + 1
        name = "%s:%s" % (item.kind, Path(item.path).name)
        extra = ""
        if item.patch is not None and item.patch.applied:
            extra = " [" + ",".join(item.patch.applied) + "]"
        if item.truncated:
            extra += " (truncated to fit)"
        if item.detail:
            extra += " " + item.detail
        lines.append("  %-12s %s%s" % (item.status, name, extra))
    summary = ", ".join("%s=%d" % (key, counts[key]) for key in STATUS_ORDER if key in counts)
    lines.append("")
    lines.append("summary: " + (summary or "nothing to do"))
    return "\n".join(lines)


def verify(loc: Locations) -> dict[str, object]:
    configs = [file_row(p) for p in product_config_files(loc)]
    personas = [file_row(p) for p in persona_files(loc) if p.is_file()]
    dirty_configs = [row for row in configs if not row.get("clean", True)]
    dirty_personas = [row for row in personas if not row.get("clean", True)]
    ok = not dirty_configs and not dirty_personas
    return {
        "ok": ok,
        "checked": len(configs) + len(personas),
        "dirty": [row["path"] for row in dirty_configs + dirty_personas],
    }


def dump_json(payload: object) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)