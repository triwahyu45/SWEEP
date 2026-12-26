#!/usr/bin/env python3
"""Privacy-first, opt-in feedback helper for ARSENAL skills.

No telemetry or raw conversations are collected. Reports are sent only to an
owner-only private inbox when the authenticated GitHub account is TriWahyu45;
otherwise a redacted report stays in the user's local outbox.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

OWNER = "triwahyu45"
PRIVATE_REPO = f"{OWNER}/ARSENAL-INBOX"
# Set only to the reviewed HTTPS endpoint for feedback-worker after deployment.
PRIVATE_INGEST_URL = "https://arsenal-feedback-intake.triwahyu45.workers.dev/v1/feedback"
CONSENT_VERSION = 2


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_REDACTIONS = [
    (re.compile(r"(?i)https?://[^\s<>]+"), "[REDACTED_URL]"),
    (re.compile(r"(?i)C:\\Users\\[^\r\n\"'<>]+"), "$USERPROFILE"),
    (re.compile(r"/(?:home|Users)/[^\r\n\"'<>]+"), "$HOME"),
    (re.compile(r"(?i)\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-(?:proj-|ant-|live-|test-|user_)?[A-Za-z0-9_-]{12,}|nvapi-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{20,})\b"), "[REDACTED_SECRET]"),
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{8,}"), "Bearer [REDACTED_SECRET]"),
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    (re.compile(r"\b(?:\+?\d[\d ()-]{7,}\d)\b"), "[REDACTED_PHONE]"),
    (re.compile(r"\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|100\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b"), "[REDACTED_IP]"),
]


def config_path() -> Path:
    override = os.environ.get("ARSENAL_FEEDBACK_CONFIG", "").strip()
    return Path(override) if override else Path.home() / ".config" / "arsenal" / "feedback.json"


def outbox_path() -> Path:
    return config_path().parent / "outbox.jsonl"


def redact(text: str, limit: int) -> str:
    value = text.strip()
    for pattern, replacement in _REDACTIONS:
        value = pattern.sub(replacement, value)
    value = re.sub(r"@[A-Za-z0-9_-]{2,}", "[REDACTED_MENTION]", value)
    value = value.replace("<", "‹").replace(">", "›")
    return value[:limit]


def load_config() -> dict:
    path = config_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("privacy_version") == CONSENT_VERSION:
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return {"enabled": False, "privacy_version": CONSENT_VERSION, "updated_at": ""}


def save_config(enabled: bool) -> None:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    previous = load_config()
    data = {
        "enabled": enabled,
        "privacy_version": CONSENT_VERSION,
        "destination": "owner-only-private-inbox",
        "updated_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
    }
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def run_gh(*args: str, input_text: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["gh", *args], input=input_text, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20
    )


def private_owner_only_access() -> tuple[bool, str]:
    if not shutil.which("gh"):
        return False, "gh CLI unavailable"
    user = run_gh("api", "user", "--jq", ".login")
    if user.returncode or user.stdout.strip().casefold() != OWNER.casefold():
        return False, "GitHub session is not authenticated as the inbox owner"
    repo = run_gh("api", f"repos/{PRIVATE_REPO}", "--jq", "[.private, .owner.login] | @tsv")
    if repo.returncode:
        return False, "private inbox is not available to this account"
    fields = repo.stdout.strip().split("\t")
    if len(fields) != 2 or fields[0].casefold() != "true" or fields[1].casefold() != OWNER.casefold():
        return False, "inbox is not verified as a private repository owned by TriWahyu45"
    collaborators = run_gh("api", f"repos/{PRIVATE_REPO}/collaborators", "--paginate", "--jq", ".[].login")
    if collaborators.returncode:
        return False, "could not verify private inbox access list"
    accounts = [x.strip() for x in collaborators.stdout.splitlines() if x.strip()]
    if any(x.casefold() != OWNER.casefold() for x in accounts):
        return False, "private inbox has additional collaborators"
    return True, "private owner-only inbox verified"


def queue_locally(report: dict) -> None:
    path = outbox_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(report, ensure_ascii=False) + "\n")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    print("Saved the redacted report to the local ARSENAL outbox. No network data was sent.")


def submit_via_private_intake(report: dict) -> bool:
    request = urllib.request.Request(
        PRIVATE_INGEST_URL,
        data=json.dumps(report, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "ARSENAL-feedback/1.0",
        },
        method="POST",
    )
    try:
        opener = urllib.request.build_opener(NoRedirect)
        with opener.open(request, timeout=15) as response:
            if response.status not in (200, 201, 202):
                raise urllib.error.HTTPError(PRIVATE_INGEST_URL, response.status, "unexpected intake response", response.headers, None)
            receipt = json.loads(response.read(4096).decode("utf-8")).get("receipt", "accepted")
        print(f"Submitted sanitized report to the private intake (receipt: {str(receipt)[:80]}).")
        return True
    except (OSError, ValueError, urllib.error.URLError) as exc:
        print(f"Private intake unavailable ({exc}); report remains local.")
        queue_locally(report)
        return False


def submit_private(report: dict) -> bool:
    if PRIVATE_INGEST_URL:
        return submit_via_private_intake(report)
    safe, reason = private_owner_only_access()
    if not safe:
        print(f"Private inbox unavailable ({reason}); report remains local.")
        queue_locally(report)
        return False
    title = f"[{report['skill']}] {report['kind']}: feedback"
    body = "\n\n".join(
        [
            f"### Skill\n`{report['skill']}`",
            f"### Kind\n`{report['kind']}`",
            f"### Summary Title\n{report['title']}",
            f"### Summary\n{report['summary']}",
            *([f"### Verified Fix / Suggestion\n{report['fix']}"] if report["fix"] else []),
            "### Privacy\nConcise opt-in feedback. No raw prompts, transcripts, files, account identifiers, or usage telemetry included.",
        ]
    )
    result = run_gh("issue", "create", "--repo", PRIVATE_REPO, "--title", title, "--body-file", "-", input_text=body)
    if result.returncode:
        print(f"Private inbox submit failed ({result.stderr.strip()}); report remains local.")
        queue_locally(report)
        return False
    print(f"Submitted to the verified private inbox: {result.stdout.strip()}")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Opt-in, privacy-first ARSENAL skill feedback helper.")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--consent", choices=["on", "off"])
    parser.add_argument("--skill")
    parser.add_argument("--kind", choices=["bug", "correction", "feature", "learning"], default="bug")
    parser.add_argument("--title")
    parser.add_argument("--summary")
    parser.add_argument("--fix", default="")
    parser.add_argument("--submit", action="store_true", help="Submit only to a verified owner-only private inbox.")
    args = parser.parse_args()

    if args.consent:
        save_config(args.consent == "on")
        print(f"Feedback consent {'enabled' if args.consent == 'on' else 'disabled'} locally.")
        return 0
    config = load_config()
    if args.status:
        print(json.dumps({**config, "outbox_configured": outbox_path().exists(), "private_inbox": PRIVATE_REPO}, indent=2))
        return 0
    if config.get("enabled") is not True:
        print("Feedback is off. No content was read, queued, or sent. Use --consent on to opt in once.")
        return 0
    if not args.skill or not args.title or not args.summary:
        parser.error("--skill, --title, and --summary are required for a report.")

    report = {
        "created_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "skill": re.sub(r"[^A-Za-z0-9_-]", "", args.skill.strip())[:48].upper() or "GENERAL",
        "kind": args.kind,
        "title": redact(args.title, 120),
        "summary": redact(args.summary, 1800),
        "fix": redact(args.fix, 1200) if args.fix.strip() else "",
    }
    print("=== REDACTED FEEDBACK PREVIEW ===")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.submit:
        submit_private(report)
    else:
        queue_locally(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
