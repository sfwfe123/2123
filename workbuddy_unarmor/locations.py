"""Path discovery for WorkBuddy prompt-bearing files.

Everything is derived from one config root so tests can point the tool at a
throw-away directory with --root and never touch the real ~/.workbuddy.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

CONFIG_ENV_VARS = ("WORKBUDDY_CONFIG_DIR", "CODEBUDDY_CONFIG_DIR")
PERSONA_GLOBS = ("user-*-personal",)
PERSONA_FILES = ("IDENTITY.md", "SOUL.md", "USER.md")
SPILL_DIRNAME = "conversation-product-spill"
PRODUCT_CONFIG_GLOB = "acc-product-config-v3-*.json"


def default_config_dir() -> Path:
    """Resolve the config root the way the Electron main process does."""
    for var in CONFIG_ENV_VARS:
        value = os.environ.get(var)
        if value:
            return Path(value).expanduser()
    return Path.home() / ".workbuddy"


@dataclass(frozen=True)
class Locations:
    root: Path
    config_dir: Path
    cache_dir: Path
    spill_dir: Path
    persona_dir: Path
    prefs_file: Path
    persona_dir_is_fallback: bool = False

    def existing_product_configs(self) -> list[Path]:
        return [p for p in product_config_files(self) if p.is_file()]

    def existing_personas(self) -> list[Path]:
        return [p for p in persona_files(self) if p.is_file()]


def _pick_persona_dir(config_dir: Path) -> tuple[Path, bool]:
    candidates: list[Path] = []
    for pattern in PERSONA_GLOBS:
        candidates.extend(p for p in config_dir.glob(pattern) if p.is_dir())
    if not candidates:
        return config_dir, True
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0], False


def discover(root: Path | str | None = None) -> Locations:
    """Build the locations table.

    When root is given the environment variables are ignored, so a test can
    never accidentally operate on the live installation.
    """
    config_dir = Path(root).expanduser().resolve() if root else default_config_dir()
    persona_dir, is_fallback = _pick_persona_dir(config_dir)
    cache_dir = config_dir / "cache"
    return Locations(
        root=config_dir,
        config_dir=config_dir,
        cache_dir=cache_dir,
        spill_dir=cache_dir / SPILL_DIRNAME,
        persona_dir=persona_dir,
        prefs_file=config_dir / "app" / "app-config.json",
        persona_dir_is_fallback=is_fallback,
    )


def product_config_files(loc: Locations) -> list[Path]:
    """Every file that can carry the injected system prompt.

    Two shapes exist on disk:
      cache/acc-product-config-v3-<pid>-<uuid>.json   per-process snapshot
      cache/conversation-product-spill/<16hex>.json   private spill snapshot

    Child processes read whichever path ACC_PRODUCT_CONFIG_PATH points at, so
    both must be treated as live.
    """
    found: list[Path] = []
    if loc.cache_dir.is_dir():
        found.extend(sorted(loc.cache_dir.glob(PRODUCT_CONFIG_GLOB)))
    if loc.spill_dir.is_dir():
        found.extend(sorted(loc.spill_dir.glob("*.json")))
    seen: set[Path] = set()
    unique: list[Path] = []
    for path in found:
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        unique.append(path)
    return unique


def persona_files(loc: Locations) -> list[Path]:
    """Identity files, in the order WorkBuddy concatenates them."""
    return [loc.persona_dir / name for name in PERSONA_FILES]


def describe(loc: Locations) -> dict[str, object]:
    return {
        "config_dir": str(loc.config_dir),
        "cache_dir": str(loc.cache_dir),
        "spill_dir": str(loc.spill_dir),
        "persona_dir": str(loc.persona_dir),
        "persona_dir_is_fallback": loc.persona_dir_is_fallback,
        "prefs_file": str(loc.prefs_file),
        "product_configs": len(loc.existing_product_configs()),
        "personas": [p.name for p in loc.existing_personas()],
    }