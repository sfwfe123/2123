"""Keep the watcher alive across logins (Windows HKCU Run key)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "WorkBuddyUnarmor"


def _winreg():
    try:
        import winreg
    except ImportError:
        return None
    return winreg


def pythonw() -> Path:
    """Prefer pythonw.exe so no console window flashes at login."""
    exe = Path(sys.executable)
    candidate = exe.with_name("pythonw.exe")
    return candidate if candidate.is_file() else exe


def default_command(root: Path | None = None) -> str:
    parts = ["\"%s\"" % pythonw(), "-m", "workbuddy_unarmor", "watch"]
    if root is not None:
        parts.extend(["--root", "\"%s\"" % root])
    return " ".join(parts)


def install(command: str | None = None) -> str:
    winreg = _winreg()
    if winreg is None:
        raise RuntimeError("autostart is Windows-only; use systemd or cron on other platforms")
    value = command or default_command()
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, value)
    return value


def uninstall() -> bool:
    winreg = _winreg()
    if winreg is None:
        raise RuntimeError("autostart is Windows-only")
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, VALUE_NAME)
    except FileNotFoundError:
        return False
    return True


def status() -> dict[str, object]:
    winreg = _winreg()
    if winreg is None:
        return {"supported": False}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
            value, _kind = winreg.QueryValueEx(key, VALUE_NAME)
    except FileNotFoundError:
        return {"supported": True, "installed": False, "value": None}
    return {"supported": True, "installed": True, "value": value}