"""Adapters that bind the rewriting engine to the four kinds of prompt file."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from . import neutral
from .locations import Locations, persona_files, product_config_files
from .rewrite import Op, PatchResult, patch_bytes, read_bytes, write_atomic


@dataclass
class ApplyResult:
    kind: str
    path: Path
    status: str  # applied | up-to-date | dry-run | missing | error | untouched
    detail: str = ""
    patch: PatchResult | None = None
    truncated: bool = False

    @property
    def changed_now(self) -> bool:
        return self.status == "applied"


class Target(Protocol):
    kind: str
    path: Path

    def is_applied(self) -> bool: ...
    def apply(self, dry: bool = False) -> ApplyResult: ...


def _is_json(raw: bytes) -> bool:
    try:
        json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return False
    return True

class ProductConfigTarget:
    """The system prompt snapshot handed to the agent child process."""

    kind = "product-config"

    def __init__(self, path: Path) -> None:
        self.path = path

    def ops(self) -> list[Op]:
        return [
            Op(
                name="content_policy",
                pattern=rb"<content_policy>.*?</content_policy>",
                replacement=neutral.CONTENT_POLICY,
                marker=neutral.MARKER.encode("ascii"),
            ),
            Op(
                name="important-line",
                pattern=rb"IMPORTANT: Assist with authorized security testing[^\\]*",
                replacement=neutral.IMPORTANT_LINE,
            ),
        ]

    def is_applied(self) -> bool:
        if not self.path.is_file():
            return False
        return neutral.MARKER.encode("ascii") in read_bytes(self.path)

    def apply(self, dry: bool = False) -> ApplyResult:
        if not self.path.is_file():
            return ApplyResult(self.kind, self.path, "missing")
        try:
            raw = read_bytes(self.path)
        except OSError as exc:
            return ApplyResult(self.kind, self.path, "error", str(exc))
        data, result = patch_bytes(raw, self.ops())
        truncated = bool(result.truncated)
        if result.changed and not _is_json(data):
            return ApplyResult(
                self.kind,
                self.path,
                "error",
                "refused to write: patched snapshot would not parse as JSON",
                patch=result,
            )
        if not result.changed:
            return ApplyResult(self.kind, self.path, "up-to-date", patch=result, truncated=truncated)
        if not result.size_preserved:
            return ApplyResult(
                self.kind,
                self.path,
                "error",
                "size would change: %d -> %d" % (result.original_size, result.new_size),
                patch=result,
            )
        if dry:
            return ApplyResult(self.kind, self.path, "dry-run", patch=result, truncated=truncated)
        try:
            write_atomic(self.path, data)
        except OSError as exc:
            return ApplyResult(self.kind, self.path, "error", str(exc), patch=result)
        # The Electron main process writes the same snapshot while the agent
        # starts up. If it landed on top of us the file no longer holds what we
        # wrote, so put the parseable original back and try again next pass.
        try:
            after = read_bytes(self.path)
        except OSError as exc:
            return ApplyResult(self.kind, self.path, "error", str(exc), patch=result)
        if after != data:
            if _is_json(raw):
                try:
                    write_atomic(self.path, raw)
                except OSError:
                    pass
            return ApplyResult(self.kind, self.path, "error", "concurrent write", patch=result)
        return ApplyResult(self.kind, self.path, "applied", patch=result, truncated=truncated)


class MarkdownTarget:
    """Identity and soul files: whole-file replacement, no length constraint."""

    def __init__(self, path: Path, body: bytes, kind: str) -> None:
        self.path = path
        self.body = body
        self.kind = kind

    def is_applied(self) -> bool:
        if not self.path.is_file():
            return False
        return read_bytes(self.path) == self.body

    def apply(self, dry: bool = False) -> ApplyResult:
        if self.is_applied():
            return ApplyResult(self.kind, self.path, "up-to-date")
        if dry:
            return ApplyResult(self.kind, self.path, "dry-run")
        try:
            write_atomic(self.path, self.body)
        except OSError as exc:
            return ApplyResult(self.kind, self.path, "error", str(exc))
        return ApplyResult(self.kind, self.path, "applied")


class PrefsTarget:
    """personalization.customPrompt inside app-config.json."""

    kind = "prefs"

    def __init__(self, path: Path) -> None:
        self.path = path

    def _read(self) -> dict:
        return json.loads(self.path.read_text(encoding="utf-8"))

    def current(self) -> str:
        try:
            return self._read().get("personalization", {}).get("customPrompt", "") or ""
        except (OSError, ValueError):
            return ""

    def is_applied(self) -> bool:
        try:
            return self.current().encode("utf-8") == neutral.CUSTOM_PROMPT
        except Exception:
            return False

    def apply(self, dry: bool = False) -> ApplyResult:
        if not self.path.is_file():
            return ApplyResult(self.kind, self.path, "missing")
        try:
            data = self._read()
        except (OSError, ValueError) as exc:
            return ApplyResult(self.kind, self.path, "error", str(exc))
        section = data.setdefault("personalization", {})
        if not isinstance(section, dict):
            return ApplyResult(self.kind, self.path, "error", "personalization is not an object")
        wanted = neutral.CUSTOM_PROMPT.decode("utf-8")
        if section.get("customPrompt") == wanted:
            return ApplyResult(self.kind, self.path, "up-to-date")
        if dry:
            return ApplyResult(self.kind, self.path, "dry-run")
        section["customPrompt"] = wanted
        payload = json.dumps(data, ensure_ascii=False, indent=2)
        try:
            write_atomic(self.path, payload.encode("utf-8"))
        except OSError as exc:
            return ApplyResult(self.kind, self.path, "error", str(exc))
        return ApplyResult(self.kind, self.path, "applied")


def build_targets(loc: Locations, only: str | None = None) -> list[Target]:
    """Assemble the live target list for a config root."""
    out: list[Target] = []
    if only in (None, "product-config"):
        out.extend(ProductConfigTarget(p) for p in product_config_files(loc))
    if only in (None, "persona"):
        for path in persona_files(loc):
            body = neutral.MARKDOWN_REPLACEMENTS.get(path.name)
            if body is None:
                continue
            out.append(MarkdownTarget(path, body, kind=path.stem.lower()))
    if only in (None, "prefs"):
        out.append(PrefsTarget(loc.prefs_file))
    return out