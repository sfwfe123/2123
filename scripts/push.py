#!/usr/bin/env python3
"""Push this repository to GitHub over HTTPS without storing the token.

Usage:
    python scripts/push.py --repo OWNER/NAME --token ghp_xxx
    python scripts/push.py --repo OWNER/NAME --token ghp_xxx --branch main

The token is passed to git through a one-shot http.extraheader, so it never
lands in .git/config. The permanent remote is set to the plain https URL.
"""

from __future__ import annotations

import argparse
import base64
import subprocess
import sys
from pathlib import Path


def run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=str(cwd), text=True, capture_output=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Push workbuddy-unarmor to GitHub")
    ap.add_argument("--repo", required=True, help="OWNER/NAME, e.g. sfwfe123/workbuddy-unarmor")
    ap.add_argument("--token", required=True, help="GitHub PAT with contents:write")
    ap.add_argument("--branch", default="main")
    ap.add_argument("--root", default=None, help="repository root (default: parent of scripts/)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    root = Path(args.root).expanduser().resolve() if args.root else Path(__file__).resolve().parent.parent
    if not (root / ".git").exists():
        print(f"not a git repository: {root}", file=sys.stderr)
        return 2

    repo = args.repo.strip()
    if repo.startswith("http"):
        repo = repo.rstrip("/").removesuffix(".git")
        parts = repo.split("github.com/")[-1].split("/")
        repo = "/".join(parts[:2])
    url = f"https://github.com/{repo}.git"

    basic = base64.b64encode(f"x-access-token:{args.token}".encode()).decode()
    push_cmd = [
        "git",
        "-c", f"http.extraheader=Authorization: Basic {basic}",
        "push", "-u", url, args.branch,
    ]

    print(f"root   : {root}")
    print(f"remote : {url}")
    if args.dry_run:
        print("dry-run, nothing sent")
        return 0

    remote_set = run(["git", "remote", "set-url", "origin", url], root)
    if remote_set.returncode != 0 and "No such remote" in (remote_set.stderr or ""):
        run(["git", "remote", "add", "origin", url], root)

    res = run(push_cmd, root)
    out = (res.stdout or "") + (res.stderr or "")
    print(out.strip())
    if res.returncode != 0:
        print(f"push failed with exit code {res.returncode}", file=sys.stderr)
        return res.returncode

    print(f"pushed branch {args.branch} to {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())