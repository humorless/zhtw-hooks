"""Command line entry: Claude Code hook adapter, generic check, and report."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

from . import check, report

EDIT_TOOLS = {"Edit", "Write", "MultiEdit"}


def _read_stdin() -> str:
    return sys.stdin.buffer.read().decode("utf-8")


def _snippets(tool_input: dict) -> list[str] | None:
    if isinstance(tool_input.get("new_string"), str):
        return [tool_input["new_string"]]
    edits = tool_input.get("edits")
    if isinstance(edits, list):
        found = [e["new_string"] for e in edits if isinstance(e.get("new_string"), str)]
        return found or None
    return None


def claude_hook() -> None:
    payload = json.loads(_read_stdin())
    if payload.get("tool_name") not in EDIT_TOOLS:
        return
    tool_input = payload.get("tool_input") or {}
    response = payload.get("tool_response")
    original = response.get("originalFile") if isinstance(response, dict) else None
    before = original if isinstance(original, str) else None
    # Edit/MultiEdit with no original file: fall back to the new text itself.
    snippets = _snippets(tool_input) if before is None else None
    message = check.check_write(
        tool_input["file_path"],
        before,
        snippets=snippets,
        agent="claude-code",
        session=str(payload.get("session_id", "")),
        cwd=str(payload.get("cwd", "")),
        now=datetime.now(timezone.utc),
    )
    if message:
        out = {
            "hookSpecificOutput": {
                "hookEventName": "PostToolUse",
                "additionalContext": message,
            }
        }
        sys.stdout.write(json.dumps(out, ensure_ascii=True))


def check_input(path: str) -> None:
    with open(path, "r", encoding="utf-8") as fh:
        spec = json.load(fh)
    message = check.check_write(
        spec["path"],
        spec.get("before"),
        snippets=spec.get("snippets"),
        agent=spec["agent"],
        session=spec["session"],
        cwd=spec["cwd"],
        now=datetime.now(timezone.utc),
    )
    if message:
        sys.stdout.write(message)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="zhtw-hooks")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("claude-hook")
    p_check = sub.add_parser("check")
    p_check.add_argument("--input", required=True)
    p_report = sub.add_parser("report")
    p_report.add_argument("--all", action="store_true")
    p_report.add_argument("--cwd", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure:
        reconfigure(encoding="utf-8")
    try:
        args = _parser().parse_args(argv)
        if args.command == "claude-hook":
            claude_hook()
        elif args.command == "check":
            check_input(args.input)
        else:
            sys.stdout.write(report.build(args.cwd or os.getcwd(), args.all))
            sys.stdout.write("\n")
    except (Exception, SystemExit) as exc:  # noqa: BLE001 - never block a write
        if isinstance(exc, SystemExit) and not exc.code:
            return 0
        sys.stderr.write(f"zhtw-hooks: {exc!r}\n")
    return 0
