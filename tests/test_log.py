from __future__ import annotations

import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from zhtw_hooks import log

NOW = datetime(2026, 12, 20, 6, 0, 0, tzinfo=timezone.utc)
KEYS = ("ZHTW_HOOKS_LOG", "XDG_STATE_HOME", "LOCALAPPDATA", "HOME")


def entry(ts: datetime, line: int = 1) -> dict:
    return {
        "ts": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "agent": "claude-code",
        "session": "s1",
        "cwd": "/tmp",
        "path": "/tmp/a.md",
        "line": line,
        "char": "数",
        "suggestions": ["數"],
    }


class LogTest(unittest.TestCase):
    def setUp(self):
        self._saved = {k: os.environ.get(k) for k in KEYS}
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        for k in KEYS:
            os.environ.pop(k, None)
        os.environ["ZHTW_HOOKS_LOG"] = str(self.dir / "log.jsonl")

    def tearDown(self):
        for k, v in self._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self._tmp.cleanup()

    def test_log_path_precedence(self):
        self.assertEqual(log.log_path(), self.dir / "log.jsonl")
        del os.environ["ZHTW_HOOKS_LOG"]
        os.environ["XDG_STATE_HOME"] = str(self.dir / "xdg")
        self.assertEqual(log.log_path(), self.dir / "xdg" / "zhtw-hooks" / "log.jsonl")
        del os.environ["XDG_STATE_HOME"]
        os.environ["HOME"] = str(self.dir / "home")
        self.assertEqual(
            log.log_path(),
            Path(os.path.expanduser("~"))
            / ".local"
            / "state"
            / "zhtw-hooks"
            / "log.jsonl",
        )

    def test_windows_default(self):
        del os.environ["ZHTW_HOOKS_LOG"]
        os.environ["LOCALAPPDATA"] = str(self.dir / "local")
        with mock.patch.object(log, "_is_windows", return_value=True):
            self.assertEqual(
                log.log_path(), self.dir / "local" / "zhtw-hooks" / "log.jsonl"
            )

    def test_append_creates_dir_and_reads_back(self):
        os.environ["ZHTW_HOOKS_LOG"] = str(self.dir / "sub" / "log.jsonl")
        log.append([entry(NOW, 1), entry(NOW, 2)], NOW)
        self.assertEqual([e["line"] for e in log.read()], [1, 2])

    def test_read_skips_bad_lines_and_missing_file(self):
        self.assertEqual(log.read(), [])
        (self.dir / "log.jsonl").write_text(
            json.dumps(entry(NOW)) + "\n壞掉的一行\n\n", encoding="utf-8"
        )
        self.assertEqual(len(log.read()), 1)

    def test_prune_keeps_recent_and_new(self):
        log.append([entry(NOW - timedelta(days=31), 1)], NOW - timedelta(days=31))
        log.append([entry(NOW - timedelta(days=1), 2)], NOW - timedelta(days=1))
        log.append([entry(NOW, 3)], NOW)
        self.assertEqual([e["line"] for e in log.read()], [2, 3])

    def test_prune_failure_keeps_appended_entries(self):
        log.append([entry(NOW - timedelta(days=31), 1)], NOW - timedelta(days=31))
        with mock.patch.object(log.tempfile, "mkstemp", side_effect=OSError("full")):
            log.append([entry(NOW, 2)], NOW)
        self.assertEqual([e["line"] for e in log.read()], [1, 2])

    def test_no_rewrite_when_nothing_old(self):
        log.append([entry(NOW - timedelta(days=1), 1)], NOW)
        before = os.stat(log.log_path()).st_ino
        log.append([entry(NOW, 2)], NOW)
        self.assertEqual(os.stat(log.log_path()).st_ino, before)
        self.assertEqual(len(log.read()), 2)


if __name__ == "__main__":
    unittest.main()
