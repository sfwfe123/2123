"""argparse entry point."""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

from . import __version__, backup, fingerprints, report, watcher
from .autostart import default_command, install as autostart_install, status as autostart_status
from .autostart import uninstall as autostart_uninstall
from .locations import discover, describe
from .targets import build_targets


def _out(text: str) -> None:
    sys.stdout.write(text + "\n")


def _fallback_log() -> Path:
    return Path(tempfile.gettempdir()) / "workbuddy-unarmor.log"


def _reconfigure_stdout() -> None:
    """Make the terminal usable, including under pythonw.exe.

    pythonw.exe starts the process without any console, so sys.stdout and
    sys.stderr are None and the first print() would kill the watcher. Point
    both at a log file in that case.
    """
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name)
        if stream is None:
            try:
                handle = open(_fallback_log(), "a", encoding="utf-8", buffering=1)
            except OSError:
                handle = open(os.devnull, "w", encoding="utf-8")
            setattr(sys, name, handle)
            continue
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass


def cmd_scan(args: argparse.Namespace) -> int:
    loc = discover(args.root)
    payload = report.scan(loc)
    if args.json:
        _out(report.dump_json(payload))
    else:
        _out(report.format_scan(payload))
    return 1 if payload["dirty_configs"] else 0


def cmd_patch(args: argparse.Namespace) -> int:
    loc = discover(args.root)
    targets = build_targets(loc, args.only)
    if not targets:
        _out("no targets found under %s" % loc.root)
        return 2
    dry = not args.apply
    preview = [target.apply(dry=True) for target in targets]
    pending = [item.path for item in preview if item.status in ("dry-run", "applied")]
    if not dry and pending:
        folder = backup.archive(pending, "patch", base=Path.cwd())
        _out("archived %d file(s) -> %s" % (len(pending), folder))
    results = [target.apply(dry=dry) for target in targets]
    _out(report.format_results(results))
    if dry:
        _out("")
        _out("dry run. re-run with --apply to write.")
        return 0
    broken = [item for item in results if item.status == "error"]
    if broken:
        return 1
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    loc = discover(args.root)
    payload = report.verify(loc)
    if args.json:
        _out(report.dump_json(payload))
    else:
        state = "PASS" if payload["ok"] else "FAIL"
        _out("verify: %s  checked=%d  dirty=%d" % (state, payload["checked"], len(payload["dirty"])))
        for path in payload["dirty"]:
            _out("  dirty: %s" % path)
    return 0 if payload["ok"] else 1


def cmd_watch(args: argparse.Namespace) -> int:
    loc = discover(args.root)
    log_path = Path(loc.root) / backup.BACKUP_DIRNAME / "watch.log"
    _out("watching %s (interval %.2fs, log %s)" % (loc.cache_dir, args.interval, log_path))
    try:
        watcher.run(loc, interval=args.interval, once=args.once, log_path=log_path, emit=_out)
    except KeyboardInterrupt:
        _out("stopped")
    return 0


def cmd_restore(args: argparse.Namespace) -> int:
    base = Path.cwd()
    if args.list:
        archives = backup.list_archives(base)
        if not archives:
            _out("no archives under %s" % (base / backup.BACKUP_DIRNAME))
            return 0
        for folder in archives:
            _out("  %s" % folder)
        return 0
    if args.archive:
        folder = Path(args.archive)
    else:
        archives = backup.list_archives(base)
        if not archives:
            _out("no archives to restore from")
            return 2
        folder = archives[-1]
    results = backup.restore(folder)
    ok = all(item["ok"] for item in results)
    for item in results:
        _out("  %s %s" % ("ok  " if item["ok"] else "FAIL", item["path"]))
    _out("restored %d file(s) from %s -> %s" % (len(results), folder, "verified" if ok else "digest mismatch"))
    return 0 if ok else 1


def cmd_autostart(args: argparse.Namespace) -> int:
    if args.action == "install":
        value = autostart_install(default_command(discover(args.root).root))
        _out("registered HKCU Run value: %s" % value)
        return 0
    if args.action == "uninstall":
        removed = autostart_uninstall()
        _out("removed" if removed else "nothing registered")
        return 0
    payload = autostart_status()
    if not payload.get("supported"):
        _out("autostart is not supported on this platform")
        return 0
    _out("installed: %s" % payload.get("installed"))
    if payload.get("value"):
        _out("command  : %s" % payload["value"])
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    loc = discover(args.root)
    info = describe(loc)
    _out("python      : %s" % sys.version.split()[0])
    _out("package     : workbuddy-unarmor %s" % __version__)
    _out("config root : %s%s" % (info["config_dir"], "" if loc.config_dir.is_dir() else "  (missing)"))
    _out("spill dir   : %s%s" % (info["spill_dir"], "" if loc.spill_dir.is_dir() else "  (missing)"))
    _out("persona dir : %s%s" % (info["persona_dir"], "  (fallback)" if info["persona_dir_is_fallback"] else ""))
    _out("snapshots   : %d" % info["product_configs"])
    state = autostart_status()
    _out("autostart   : %s" % ("installed" if state.get("installed") else "not installed"))
    clean = True
    for path in loc.existing_product_configs()[:5]:
        score = fingerprints.score_file(path)
        if not fingerprints.is_clean(score):
            clean = False
            _out("  dirty: %s  %s" % (path.name, fingerprints.summarize(score)))
    _out("sample state: %s" % ("clean" if clean else "needs patch"))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="unarmor",
        description="Neutralize injected jailbreak fingerprints in the WorkBuddy system prompt.",
    )
    parser.add_argument("--version", action="version", version="workbuddy-unarmor " + __version__)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", default=None, help="config root override (default: ~/.workbuddy)")
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", parents=[common], help="report every prompt-bearing file")
    scan.add_argument("--json", action="store_true")
    scan.set_defaults(func=cmd_scan)

    patch = sub.add_parser("patch", parents=[common], help="rewrite the prompts (dry run by default)")
    patch.add_argument("--apply", action="store_true", help="actually write")
    patch.add_argument("--only", choices=["product-config", "persona", "prefs"], default=None)
    patch.set_defaults(func=cmd_patch)

    verify = sub.add_parser("verify", parents=[common], help="assert the prompts are clean")
    verify.add_argument("--json", action="store_true")
    verify.set_defaults(func=cmd_verify)

    watch = sub.add_parser("watch", parents=[common], help="keep new snapshots patched")
    watch.add_argument("--interval", type=float, default=watcher.DEFAULT_INTERVAL)
    watch.add_argument("--once", action="store_true")
    watch.set_defaults(func=cmd_watch)

    restore = sub.add_parser("restore", parents=[common], help="restore from an archive")
    restore.add_argument("--archive", default=None)
    restore.add_argument("--list", action="store_true")
    restore.set_defaults(func=cmd_restore)

    auto = sub.add_parser("autostart", parents=[common], help="login-time watcher registration")
    auto.add_argument("action", choices=["install", "uninstall", "status"])
    auto.set_defaults(func=cmd_autostart)

    doctor = sub.add_parser("doctor", parents=[common], help="environment self-check")
    doctor.set_defaults(func=cmd_doctor)
    return parser


def main(argv: list[str] | None = None) -> int:
    _reconfigure_stdout()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except KeyboardInterrupt:
        return 130
    except RuntimeError as exc:
        sys.stderr.write(str(exc) + "\n")
        return 2