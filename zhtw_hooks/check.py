"""Check a file an agent just wrote and report new Simplified characters."""

from __future__ import annotations

import os
from datetime import datetime, timezone

from . import log
from .diff import changed_lines, snippet_lines
from .scan import Finding, find_simplified, is_traditional_doc

LOCKFILES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "bun.lock",
    "bun.lockb",
    "Cargo.lock",
    "poetry.lock",
    "uv.lock",
    "Pipfile.lock",
    "Gemfile.lock",
    "composer.lock",
    "go.sum",
    "flake.lock",
}
MAX_BYTES = 1_048_576
MAX_LISTED = 20


def format_row(finding: Finding) -> str:
    return f"- 第 {finding.line} 行：{finding.char} → {'／'.join(finding.suggestions)}"


def read_text(path: str) -> str | None:
    if os.path.basename(path) in LOCKFILES:
        return None
    try:
        if os.path.getsize(path) > MAX_BYTES:
            return None
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        return None
    if b"\0" in data:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def check_write(
    path: str,
    before: str | None,
    *,
    snippets: list[str] | None = None,
    agent: str,
    session: str,
    cwd: str,
    now: datetime,
) -> str | None:
    after = read_text(path)
    if after is None or not is_traditional_doc(after):
        return None
    if before is None and snippets:
        lines = snippet_lines(after, snippets)
    else:
        lines = changed_lines(before, after)
    findings = find_simplified(after, lines)
    if not findings:
        return None

    # realpath, not abspath: on macOS /tmp is /private/tmp, and report compares
    # this path against a resolved cwd.
    abs_path = os.path.realpath(path)
    ts = now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    entries = [
        {
            "ts": ts,
            "agent": agent,
            "session": session,
            "cwd": cwd,
            "path": abs_path,
            "line": f.line,
            "char": f.char,
            "suggestions": list(f.suggestions),
        }
        for f in findings
    ]
    try:
        log.append(entries, now)
        logged = f"已記錄到 {log.log_path()}。"
    except OSError:
        # Never lose the notice because the log is unwritable.
        logged = f"無法寫入 log（{log.log_path()}），這次沒有記錄。"

    rows = [format_row(f) for f in findings[:MAX_LISTED]]
    if len(findings) > MAX_LISTED:
        rows.append(f"……另有 {len(findings) - MAX_LISTED} 處，見 log")
    return (
        f"zhtw-hooks：剛寫入的 {abs_path} 有簡體字，這份檔案其他部分是繁體中文：\n"
        + "\n".join(rows)
        + f"\n{logged}可以現在修正，也可以之後執行 report 指令"
        "（Claude Code：/zhtw-hooks:report；pi：/zhtw-report）"
        "一次列出所有還沒改的地方。如果是刻意引用的簡體原文，可以忽略。"
    )
