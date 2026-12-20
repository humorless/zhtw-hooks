from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUN = str(ROOT / "hooks" / "run.sh")

OLD = "這是繁體中文的說明文件，內容關於資料處理與測試。\n第二行還沒有問題。\n"
NEW_ONE = "這是繁體中文的說明文件，內容關於資料處理與測試。\n第二行有个数字問題。\n"


class CliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.d = os.path.realpath(self._tmp.name)
        self.log = os.path.join(self.d, "state", "log.jsonl")

    def tearDown(self):
        self._tmp.cleanup()

    def make(self, name: str, content: str) -> str:
        p = os.path.join(self.d, name)
        Path(p).write_text(content, encoding="utf-8")
        return p

    def run_cli(self, args, stdin="", env=None):
        e = dict(os.environ)
        e["ZHTW_HOOKS_LOG"] = self.log
        e.update(env or {})
        return subprocess.run(
            ["/bin/sh", RUN] + args,
            input=stdin.encode("utf-8"),
            capture_output=True,
            check=False,
            env=e,
            cwd=self.d,
        )

    def hook(self, tool_name, tool_input, tool_response, env=None):
        payload = {
            "session_id": "s1",
            "cwd": self.d,
            "hook_event_name": "PostToolUse",
            "tool_name": tool_name,
            "tool_input": tool_input,
            "tool_response": tool_response,
        }
        return self.run_cli(
            ["claude-hook"], json.dumps(payload, ensure_ascii=False), env
        )

    def context(self, proc) -> str:
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout.decode("utf-8"))
        spec = out["hookSpecificOutput"]
        self.assertEqual(spec["hookEventName"], "PostToolUse")
        return spec["additionalContext"]

    def test_edit_reports(self):
        p = self.make("a.md", NEW_ONE)
        proc = self.hook(
            "Edit",
            {"file_path": p, "old_string": "x", "new_string": "y"},
            {"originalFile": OLD},
        )
        ctx = self.context(proc)
        self.assertIn("第 2 行：个 → 個", ctx)
        self.assertIn("第 2 行：数 → 數", ctx)
        self.assertNotIn("第 1 行", ctx)

    def test_write_create(self):
        p = self.make("a.md", "這是繁體中文的說明文件。\n內容關於資料处理與測試。\n")
        proc = self.hook(
            "Write", {"file_path": p, "content": "x"}, {"originalFile": None}
        )
        self.assertIn("第 2 行：处 → 處", self.context(proc))

    def test_write_overwrite_old_problem_silent(self):
        old = "這是繁體中文的說明文件。\n舊的数字還在這裡。\n內容關於資料與測試。\n"
        new = (
            "這是繁體中文的說明文件。\n舊的数字還在這裡。\n內容關於資料與測試，更新。\n"
        )
        p = self.make("a.md", new)
        proc = self.hook(
            "Write", {"file_path": p, "content": new}, {"originalFile": old}
        )
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, b"")

    def test_multiedit(self):
        text = "這是繁體中文的說明文件。\n第二行有个字。\n內容關於資料與測試。\n第四行有处理。\n"
        p = self.make("a.md", text)
        proc = self.hook(
            "MultiEdit",
            {
                "file_path": p,
                "edits": [
                    {"old_string": "a", "new_string": "第二行有个字。"},
                    {"old_string": "b", "new_string": "第四行有处理。"},
                ],
            },
            {},
        )
        ctx = self.context(proc)
        self.assertIn("第 2 行：个 → 個", ctx)
        self.assertIn("第 4 行：处 → 處", ctx)

    def test_edit_without_original_file(self):
        text = "這是繁體中文的說明文件。\n第二行有个字。\n內容關於資料与測試。\n"
        p = self.make("a.md", text)
        proc = self.hook(
            "Edit",
            {"file_path": p, "old_string": "a", "new_string": "第二行有个字。"},
            {},
        )
        ctx = self.context(proc)
        self.assertIn("第 2 行：个 → 個", ctx)
        self.assertNotIn("第 3 行", ctx)

    def test_other_tool_ignored(self):
        p = self.make("a.md", NEW_ONE)
        proc = self.hook("Read", {"file_path": p}, {})
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, b"")

    def test_bad_input_passes(self):
        proc = self.run_cli(["claude-hook"], "not json")
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, b"")
        self.assertIn(b"zhtw-hooks:", proc.stderr)

    def test_cp950_env(self):
        p = self.make("a.md", NEW_ONE)
        proc = self.hook(
            "Edit",
            {"file_path": p, "old_string": "x", "new_string": "y"},
            {"originalFile": OLD},
            env={"PYTHONIOENCODING": "cp950", "PYTHONUTF8": "0"},
        )
        raw = proc.stdout.decode("ascii")
        self.assertIn("數", json.loads(raw)["hookSpecificOutput"]["additionalContext"])

    def test_check_subcommand(self):
        p = self.make("a.md", NEW_ONE)
        spec = self.make(
            "in.json",
            json.dumps(
                {
                    "path": p,
                    "before": OLD,
                    "agent": "pi",
                    "session": "s2",
                    "cwd": self.d,
                },
                ensure_ascii=False,
            ),
        )
        proc = self.run_cli(["check", "--input", spec])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout.decode("utf-8")
        self.assertIn("第 2 行：数 → 數", out)
        self.assertFalse(out.startswith("{"))
        rec = json.loads(Path(self.log).read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual(rec["agent"], "pi")

    def test_check_clean_is_silent(self):
        p = self.make("a.md", OLD)
        spec = self.make(
            "in.json",
            json.dumps(
                {
                    "path": p,
                    "before": None,
                    "agent": "pi",
                    "session": "s",
                    "cwd": self.d,
                }
            ),
        )
        proc = self.run_cli(["check", "--input", spec])
        self.assertEqual((proc.returncode, proc.stdout), (0, b""))

    def test_check_failure_passes(self):
        proc = self.run_cli(["check", "--input", os.path.join(self.d, "missing.json")])
        self.assertEqual((proc.returncode, proc.stdout), (0, b""))
        self.assertIn(b"zhtw-hooks:", proc.stderr)

    def test_log_error_passes(self):
        p = self.make("a.md", NEW_ONE)
        blocker = self.make("blocker", "")
        proc = self.hook(
            "Edit",
            {"file_path": p, "old_string": "x", "new_string": "y"},
            {"originalFile": OLD},
            env={"ZHTW_HOOKS_LOG": os.path.join(blocker, "log.jsonl")},
        )
        self.assertIn("無法寫入 log", self.context(proc))
        self.assertIn("第 2 行：数 → 數", self.context(proc))

    def test_report_subcommand(self):
        p = self.make("a.md", NEW_ONE)
        self.hook(
            "Edit",
            {"file_path": p, "old_string": "x", "new_string": "y"},
            {"originalFile": OLD},
        )
        self.assertTrue(Path(self.log).exists())
        proc = self.run_cli(["report", "--cwd", self.d])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout.decode("utf-8")
        self.assertIn("数 → 數", out)
        other = self.run_cli(["report", "--cwd", os.path.join(self.d, "nowhere")])
        self.assertNotIn("数", other.stdout.decode("utf-8"))
        everything = self.run_cli(
            ["report", "--all", "--cwd", os.path.join(self.d, "nowhere")]
        )
        self.assertIn("数 → 數", everything.stdout.decode("utf-8"))

    def test_entry_script_runs_from_any_cwd(self):
        self.assertFalse((ROOT / "bin").exists())
        proc = subprocess.run(
            [
                sys.executable,
                str(ROOT / "hooks" / "zhtw-hooks.py"),
                "report",
                "--cwd",
                self.d,
            ],
            capture_output=True,
            check=False,
            env={**os.environ, "ZHTW_HOOKS_LOG": self.log},
            cwd=self.d,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            proc.stdout.decode("utf-8"), "zhtw-hooks：沒有還沒改的簡體字。\n"
        )

    def test_hook_has_timeout(self):
        spec = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        [group] = spec["hooks"]["PostToolUse"]
        [command] = group["hooks"]
        self.assertEqual(command["timeout"], 15)

    def test_no_python_passes(self):
        empty = os.path.join(self.d, "empty")
        os.makedirs(empty)
        proc = self.run_cli(["claude-hook"], "not json", env={"PATH": empty})
        self.assertEqual((proc.returncode, proc.stdout, proc.stderr), (0, b"", b""))


if __name__ == "__main__":
    unittest.main()
