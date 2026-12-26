#!/usr/bin/env python3
"""Check the public ARSENAL lockfile and report manual updates."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

LOCK_URL = "https://raw.githubusercontent.com/triwahyu45/ARSENAL/main/skills.lock"
MAX_LOCK_BYTES = 1024 * 1024
OFFLINE_BACKOFF = timedelta(hours=24)
SLUG = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}\Z", re.ASCII)
COMMIT = re.compile(r"(?:[a-fA-F0-9]{40}|[a-fA-F0-9]{64})\Z", re.ASCII)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_lock() -> dict:
    opener = build_opener(ProxyHandler({}), NoRedirect())
    request = Request(
        LOCK_URL, method="GET", headers={"User-Agent": "arsenal-update-check/1.0"}
    )
    with opener.open(request, timeout=5) as response:
        payload = response.read(MAX_LOCK_BYTES + 1)
    if len(payload) > MAX_LOCK_BYTES:
        raise ValueError("lockfile too large")
    lock = json.loads(payload)
    if not isinstance(lock, dict) or not isinstance(lock.get("skills"), dict):
        raise ValueError("invalid lockfile")
    return lock["skills"]


def read_object(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    return data


def load_state(path: Path) -> dict:
    raw = read_object(path)
    state = {
        "enabled": raw.get("enabled", True),
        "interval_days": raw.get("interval_days", 7),
        "last_checked_at": raw.get("last_checked_at"),
        "last_error_at": raw.get("last_error_at"),
        "last_status": raw.get("last_status", "ok"),
        "updates": raw.get("updates", []),
    }
    if (
        type(state["enabled"]) is not bool
        or type(state["interval_days"]) is not int
        or not 7 <= state["interval_days"] <= timedelta.max.days
        or state["last_status"] not in ("ok", "offline", "disabled")
        or not isinstance(state["updates"], list)
    ):
        raise ValueError("invalid update settings")
    return state


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    )
    temp_path = Path(temp.name)
    try:
        with temp:
            json.dump(state, temp, indent=2)
            temp.write("\n")
        temp_path.replace(path)
    finally:
        temp_path.unlink(missing_ok=True)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def elapsed_since(stamp: str | None, now: datetime) -> timedelta:
    if not stamp:
        return timedelta.max
    parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return now - parsed


def commit_id(entry: object) -> str | None:
    value = entry.get("commit") if isinstance(entry, dict) else entry
    if isinstance(value, str) and COMMIT.fullmatch(value):
        return value.lower()
    return None


def git_head(directory: Path) -> str | None:
    try:
        result = subprocess.run(
            ["git", "-C", str(directory), "rev-parse", "HEAD"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return commit_id(result.stdout.strip()) if result.returncode == 0 else None


def find_updates(locked: dict, skills_dir: Path, installed_path: Path) -> list[dict]:
    installed = read_object(installed_path)
    installed = installed.get("skills", installed)
    if not isinstance(installed, dict):
        raise ValueError("invalid installed skills metadata")

    updates = []
    for slug, entry in sorted(locked.items()):
        if not SLUG.fullmatch(slug):
            continue
        target = commit_id(entry) if isinstance(entry, dict) else None
        directory = skills_dir / slug
        if target is None or not directory.is_dir():
            continue
        is_git = (directory / ".git").exists()
        current = git_head(directory) if is_git else commit_id(installed.get(slug))
        if current and current != target:
            updates.append({
                "skill": slug,
                "installed_commit": current,
                "locked_commit": target,
                "install_type": "git" if is_git else "zip",
            })
    return updates


def manual_command(directory: Path, install_type: str) -> str:
    path = str(directory)
    if install_type != "git" or not path.isprintable():
        return "re-run the ARSENAL install script"
    if os.name == "nt":
        quoted = "'" + re.sub(r"['\u2018-\u201b]", lambda match: match[0] * 2, path) + "'"
    else:
        quoted = shlex.quote(path)
    return f"git -C {quoted} pull --ff-only"


def show_result(args, state: dict, reason: str, skills_dir: Path, wanted: set[str]) -> int:
    updates = []
    if state["enabled"] and reason not in ("offline", "backoff", "enabled"):
        for entry in state["updates"]:
            slug = entry.get("skill") if isinstance(entry, dict) else None
            if not isinstance(slug, str) or not SLUG.fullmatch(slug):
                continue
            if wanted and slug not in wanted:
                continue
            updates.append({
                **entry,
                "manual_update": manual_command(skills_dir / slug, entry.get("install_type")),
            })

    if args.json:
        print(json.dumps({
            **state, "reason": reason, "checked": reason in ("checked", "offline"),
            "updates": updates,
        }))
    elif args.quiet:
        if reason == "checked" and updates:
            actions = dict.fromkeys(item["manual_update"] for item in updates)
            names = ", ".join(item["skill"] for item in updates)
            print(f"ARSENAL updates available ({names}): {'; '.join(actions)}")
    elif updates:
        for item in updates:
            print(f"{item['skill']}: {item['manual_update']}")
    else:
        messages = {
            "disabled": "ARSENAL update checks are disabled.",
            "enabled": "ARSENAL update checks are enabled.",
            "offline": "ARSENAL lockfile unavailable. Retry in 24 hours.",
            "backoff": "ARSENAL update check is waiting for the 24-hour retry window.",
            "throttled": "ARSENAL update check is within its configured interval.",
            "checked": "No ARSENAL updates found.",
        }
        print(messages[reason])
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--force", action="store_true", help="Ignore the normal check interval.")
    parser.add_argument("--skill", help="Comma-separated skill names to show.")
    parser.add_argument("--skills-dir", type=Path, default=Path.home() / ".gemini/config/skills",
                        help="Skill directory. Use a separate ARSENAL_UPDATE_CONFIG for a separate cache.")
    parser.add_argument("--json", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--status", action="store_true")
    mode.add_argument("--enable", action="store_true")
    mode.add_argument("--disable", action="store_true")
    args = parser.parse_args(argv)

    config_dir = Path.home() / ".config/arsenal"
    config_path = Path(os.environ.get("ARSENAL_UPDATE_CONFIG") or
                       config_dir / "update_check.json").expanduser()
    skills_dir = args.skills_dir.expanduser().absolute()
    wanted = {name.strip().casefold() for name in (args.skill or "").split(",") if name.strip()}

    try:
        state = load_state(config_path)
        if args.status:
            print(json.dumps(state, indent=2))
            return 0
        now = utc_now()
        if args.disable or args.enable:
            state["enabled"] = args.enable
            if args.disable:
                state["last_status"] = "disabled"
            elif state["last_status"] == "disabled":
                failed = elapsed_since(state["last_error_at"], now)
                checked = elapsed_since(state["last_checked_at"], now)
                state["last_status"] = "offline" if failed < checked else "ok"
            save_state(config_path, state)
            reason = "enabled" if args.enable else "disabled"
        elif not state["enabled"]:
            reason = "disabled"
        elif state["last_status"] == "offline" and elapsed_since(
            state["last_error_at"], now
        ) < OFFLINE_BACKOFF:
            reason = "backoff"
        elif state["last_status"] != "offline" and not args.force and elapsed_since(
            state["last_checked_at"], now
        ) < timedelta(days=state["interval_days"]):
            reason = "throttled"
        else:
            try:
                locked = fetch_lock()
            except (OSError, HTTPException, ValueError):
                state.update(last_status="offline", last_error_at=utc_now().isoformat())
                reason = "offline"
            else:
                updates = find_updates(locked, skills_dir, config_dir / "installed.json")
                state.update(last_status="ok", last_checked_at=utc_now().isoformat(), updates=updates)
                reason = "checked"
            save_state(config_path, state)
        return show_result(args, state, reason, skills_dir, wanted)
    except (OSError, ValueError, TypeError):
        if args.json:
            print(json.dumps({"reason": "local_error", "checked": False, "updates": []}))
        elif not args.quiet:
            print("Could not read or write ARSENAL update settings or installed metadata.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
