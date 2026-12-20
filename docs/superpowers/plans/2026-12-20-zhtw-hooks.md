# zhtw-hooks 實作計畫

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 一個同時能裝在 Claude Code 與 pi 的 plugin：agent 寫入檔案後，找出這次寫入的文字裡的簡體專用字，告知 agent 並寫進 log，另有 report 指令列出所有還沒改的地方。

**Architecture:** 核心是 `zhtw_hooks/` Python 套件（只用標準函式庫），輸入「檔案路徑＋寫入前的內容」，自己讀寫入後的檔案，用 difflib 找出變動的行，只在這些行裡找簡體字。Claude Code 透過 `hooks/hooks.json` → `hooks/run.sh` → `bin/zhtw-hooks.py claude-hook` 呼叫；pi 透過 `extensions/zhtw-hooks.js` 在 `tool_call` 保存舊內容、在 `tool_result` 以 `pi.exec` 呼叫 `bin/zhtw-hooks.py check --input <暫存檔>`。

**Tech Stack:** Python 3.8+ 標準函式庫（unittest、difflib、json）；ruff（lint＋format）；pi 擴充用純 JavaScript ESM，測試用 `node --test`，lint 用 Biome；markdownlint-cli2；`claude plugin validate`、`claude plugin eval`。

**Spec:** `docs/superpowers/specs/2026-12-20-zhtw-hooks-design.md`

## Global Constraints

- Python 3.8 以上，執行時只用標準函式庫；ruff `target-version = "py38"`；每個模組開頭 `from __future__ import annotations`，型別註記才能用 `set[int]`、`Optional[str]`。
- 使用者執行時不需要 OpenCC；字表依據 OpenCC tag `ver.1.4.2` 的 `data/dictionary/`，原檔原封不動放進 `data/opencc/`，附 Apache-2.0 全文與出處。
- 只報告，絕不修改使用者的檔案。
- 任何錯誤：寫到 stderr、結束代碼 0、不輸出 JSON（放行）。找不到 Python 也放行。
- stdin 以 UTF-8 解碼；輸出 JSON 用 `ensure_ascii=True`。
- 一律跳過：非合法 UTF-8、含 NUL 位元組、超過 1 MB（1_048_576 bytes）、lockfile、已不存在的檔案。
- log 預設 `~/.local/state/zhtw-hooks/log.jsonl`；遵守 `XDG_STATE_HOME`；環境變數 `ZHTW_HOOKS_LOG` 可覆寫完整路徑；Windows 預設 `%LOCALAPPDATA%\zhtw-hooks\log.jsonl`。超過 30 天的記錄在寫入時刪除。
- report 預設只列目前專案目錄底下的檔案，`--all` 才列全部。
- 公開文案寫「AI agent」，只有安裝說明才提 Claude Code 與 pi；README 用繁體中文（台灣），語氣平實。
- 不動 `~/.claude/settings.json`；不在本機 merge 進 main。
- 每個架構選擇寫進 `docs/decisions.md`（格式見檔案內既有條目）。
- 完成前：`ruff check .`、`ruff format --check .`、`npx --yes @biomejs/biome@2 check extensions tests/pi`、`markdownlint-cli2`、`claude plugin validate . --strict` 全部零錯誤零警告。

## Review Focus

- 平行寫入：同一回合多個 Edit 同時觸發 hook，log 的 append 不能互相蓋掉，也不能因為 prune 而遺失剛寫的記錄 → Task 4 測試 `test_prune_keeps_recent_and_new`，prune 只在最舊一筆超過 30 天時才重寫檔案。
- Edit 的 `replace_all` 或 MultiEdit 一次改很多處：只要 difflib 看得到變動，每處都要報 → Task 3 測試 `test_changed_lines_multiple_hunks`。
- CRLF 檔案與結尾沒有換行的檔案：行號要和編輯器一致 → Task 3 測試 `test_changed_lines_crlf`。
- 拿不到舊內容（hook 輸入少了 `originalFile`）：退回用 `new_string` 定位，而不是把整份檔案當新內容 → Task 3 `test_fallback_snippet_lines`、Task 6 `test_edit_without_original_file`。
- 刻意引用簡體原文的段落：放在程式碼區塊就不報；訊息要說明可以忽略 → Task 2 `test_fenced_block_ignored`、Task 4 `test_message_copy`。

---

### Task 1: 專案骨架與字表

**Files:**

- Create: `data/opencc/STCharacters.txt`、`data/opencc/TSCharacters.txt`、`data/opencc/TWVariants.txt`、`data/opencc/LICENSE`、`data/opencc/README.md`
- Create: `scripts/gen_tables.py`、`data/simplified.json`、`data/traditional_only.txt`
- Create: `zhtw_hooks/__init__.py`、`zhtw_hooks/tables.py`
- Create: `pyproject.toml`（只放 ruff 設定）、`.gitignore`（`__pycache__/`、`evals/results/`、`node_modules/`）、`.markdownlint-cli2.jsonc`（關閉 MD013、MD036）
- Test: `tests/test_tables.py`

**Interfaces:**

- Produces: `tables.simplified() -> dict[str, list[str]]`（簡體字 → 台灣字形候選，依 OpenCC 順序）；`tables.traditional_only() -> frozenset[str]`。兩者都快取（`functools.lru_cache`），從 `data/` 相對於套件位置讀取。

- [ ] **Step 1: 下載 OpenCC 原檔**

```bash
for f in STCharacters.txt TSCharacters.txt TWVariants.txt; do
  curl -fsSL "https://raw.githubusercontent.com/BYVoid/OpenCC/ver.1.4.2/data/dictionary/$f" -o "data/opencc/$f"
done
curl -fsSL https://raw.githubusercontent.com/BYVoid/OpenCC/ver.1.4.2/LICENSE -o data/opencc/LICENSE
```

`data/opencc/README.md` 寫明：來源 repo、tag `ver.1.4.2`、目錄 `data/dictionary`、未修改、Copyright Carbo Kuo and contributors、Apache-2.0。

- [ ] **Step 2: 寫失敗的測試 `tests/test_tables.py`**

```python
def test_flags_simplified_only(self):
    s = tables.simplified()
    for ch, first in [("数", "數"), ("这", "這"), ("们", "們")]:
        self.assertEqual(s[ch][0], first)
    self.assertEqual(s["发"], ["發", "髮"])


def test_never_flags_shared_forms(self):
    s = tables.simplified()
    for ch in "干后里台只面云范准系着么擾皇公隻堃喆":
        self.assertNotIn(ch, s)


def test_traditional_only(self):
    t = tables.traditional_only()
    for ch in "這們數發":
        self.assertIn(ch, t)
    for ch in "台干后里只":
        self.assertNotIn(ch, t)
```

- [ ] **Step 3: 執行，確認失敗**

Run: `python3 -m unittest tests.test_tables -v`
Expected: FAIL（`ModuleNotFoundError: zhtw_hooks`）

- [ ] **Step 4: 實作 `scripts/gen_tables.py`**

演算法（與 zhtw-guard `scripts/import-opencc.mjs` 相同，用 Python 改寫）：

1. 讀 OpenCC 表：每行 `key\tv1 v2 ...`，略過空行與 `#`。
2. `to_tw(c)` = `TWVariants[c][0]` 若存在，否則 `c`。
3. 繁體字集合 `T` = `TSCharacters` 的所有 key ∪ `TWVariants` 的所有 value，再各自套 `to_tw`。
4. 對 `STCharacters` 每個 `(s, values)`：`cands` = 去重後的 `[to_tw(v) for v in values]`；若 `s in cands` 或 `s in T` 則跳過；否則收錄 `s → cands`。
5. `traditional_only` = `TSCharacters` 中 values 不含 key 本身的 key，套 `to_tw` 後，再排除任何出現在 `STCharacters` key 裡的字。
6. 輸出 `data/simplified.json`（一行一筆，`ensure_ascii=False`，key 排序）與 `data/traditional_only.txt`（一行一字，排序）。印出兩者筆數。

實作 `zhtw_hooks/tables.py` 讀這兩個檔案。

- [ ] **Step 5: 產生字表並執行測試**

Run: `python3 scripts/gen_tables.py && python3 -m unittest tests.test_tables -v`
Expected: 印出筆數；3 個測試 PASS。若 `test_never_flags_shared_forms` 失敗，表示演算法與 spec 3.1 不符，修正演算法而不是修改測試。

- [ ] **Step 6: 安裝 ruff 並檢查**

Run: `brew install ruff && ruff check . && ruff format --check .`
Expected: `All checks passed!`，沒有需要格式化的檔案

- [ ] **Step 7: Commit**

```bash
git add data scripts zhtw_hooks tests pyproject.toml .gitignore .markdownlint-cli2.jsonc
git commit -m "Add OpenCC-derived character tables"
```

---

### Task 2: 掃描器

**Files:**

- Create: `zhtw_hooks/scan.py`
- Test: `tests/test_scan.py`

**Interfaces:**

- Consumes: `tables.simplified()`、`tables.traditional_only()`
- Produces:
  - `@dataclass(frozen=True) class Finding: line: int; char: str; suggestions: tuple[str, ...]`（line 從 1 起算）
  - `is_traditional_doc(text: str) -> bool`：遮罩後的文字至少有一個 traditional_only 字
  - `find_simplified(text: str, lines: Optional[set[int]] = None) -> list[Finding]`：只看 `lines` 內的行（`None` = 全部），依行號、欄位排序，同一行同一字只報一次
  - `mask(text: str) -> str`：把程式碼區塊、行內程式碼、URL 換成同長度空白，保留換行，讓行號不變

- [ ] **Step 1: 寫失敗的測試**

```python
def test_reports_single_char_in_traditional_sentence(self):
    f = scan.find_simplified("這是測試。\n資料庫裡的数據很多。\n")
    self.assertEqual(f, [scan.Finding(2, "数", ("數",))])


def test_reports_ambiguous_with_all_candidates(self):
    f = scan.find_simplified("頭发")
    self.assertEqual(f[0].suggestions, ("發", "髮"))


def test_no_false_positives(self):
    text = "干擾、皇后、公里、台灣、一隻、只有。✅ ✓ é 堃 喆"
    self.assertEqual(scan.find_simplified(text), [])


def test_fenced_block_ignored(self):
    text = "說明：\n```\n这是简体范例\n```\n"
    self.assertEqual(scan.find_simplified(text), [])


def test_unclosed_fence_ignored_to_end(self):
    self.assertEqual(scan.find_simplified("說明\n```\n这个\n"), [])


def test_inline_code_and_url_ignored(self):
    text = "請看 `这个` 與 https://example.com/这个 。"
    self.assertEqual(scan.find_simplified(text), [])


def test_lines_filter(self):
    text = "数\n这\n"
    self.assertEqual([x.line for x in scan.find_simplified(text, {2})], [2])


def test_gate(self):
    self.assertTrue(scan.is_traditional_doc("這份文件"))
    self.assertFalse(scan.is_traditional_doc("这份文件全部是简体"))
    self.assertFalse(scan.is_traditional_doc("台北 公里 干擾"))  # 無繁體專用字
    self.assertFalse(scan.is_traditional_doc("```\n這\n```"))  # 只在程式碼區塊裡
```

- [ ] **Step 2: 執行，確認失敗**

Run: `python3 -m unittest tests.test_scan -v`
Expected: FAIL（`ImportError`）

- [ ] **Step 3: 實作 `zhtw_hooks/scan.py`**

遮罩規則：以 `\`\`\`` 或 `~~~` 開頭的行開啟區塊，相同符號的行關閉，沒關閉就遮到結尾；行內程式碼 `` `[^`\n]+` ``；URL `https?://\S+`。

- [ ] **Step 4: 執行，確認通過**

Run: `python3 -m unittest tests.test_scan -v`
Expected: 8 個測試 PASS

- [ ] **Step 5: Commit**

```bash
git add zhtw_hooks/scan.py tests/test_scan.py
git commit -m "Add simplified-character scanner with traditional-document gate"
```

---

### Task 3: 變動的行

**Files:**

- Create: `zhtw_hooks/diff.py`
- Test: `tests/test_diff.py`

**Interfaces:**

- Produces:
  - `changed_lines(before: Optional[str], after: str) -> set[int]`：`before is None`（新檔）→ 所有行；否則用 `difflib.SequenceMatcher`（以 `splitlines()` 比較，`autojunk=False`）取 `replace`／`insert` 區段在 after 中的行號（1 起算）
  - `snippet_lines(after: str, snippets: list[str]) -> set[int]`：每個 snippet 在 after 中所有出現位置涵蓋的行；找不到的 snippet 忽略

- [ ] **Step 1: 寫失敗的測試**

```python
def test_new_file_all_lines(self):
    self.assertEqual(diff.changed_lines(None, "a\nb\n"), {1, 2})


def test_overwrite_reports_only_changed(self):
    before = "舊的数字\n第二行\n"
    after = "舊的数字\n第二行改了这\n"
    self.assertEqual(diff.changed_lines(before, after), {2})


def test_changed_lines_multiple_hunks(self):
    before = "a\nb\nc\nd\n"
    after = "A\nb\nc\nD\n"
    self.assertEqual(diff.changed_lines(before, after), {1, 4})


def test_changed_lines_crlf(self):
    self.assertEqual(diff.changed_lines("a\r\nb", "a\r\nB"), {2})


def test_fallback_snippet_lines(self):
    after = "一\n二这\n三\n二这\n"
    self.assertEqual(diff.snippet_lines(after, ["二这"]), {2, 4})
```

- [ ] **Step 2: 執行，確認失敗**

Run: `python3 -m unittest tests.test_diff -v`
Expected: FAIL（`ImportError`）

- [ ] **Step 3: 實作 `zhtw_hooks/diff.py`**

- [ ] **Step 4: 執行，確認通過**

Run: `python3 -m unittest tests.test_diff -v`
Expected: 5 個測試 PASS

- [ ] **Step 5: Commit**

```bash
git add zhtw_hooks/diff.py tests/test_diff.py
git commit -m "Report only lines changed by the write"
```

---

### Task 4: 檢查流程、訊息與 log

**Files:**

- Create: `zhtw_hooks/check.py`、`zhtw_hooks/log.py`
- Test: `tests/test_check.py`、`tests/test_log.py`

**Interfaces:**

- Consumes: `scan.*`、`diff.*`
- Produces:
  - `log.log_path() -> Path`：順序為 `ZHTW_HOOKS_LOG` → Windows（`os.name == "nt"`）`%LOCALAPPDATA%/zhtw-hooks/log.jsonl` → `$XDG_STATE_HOME/zhtw-hooks/log.jsonl` → `~/.local/state/zhtw-hooks/log.jsonl`
  - `log.append(entries: list[dict], now: datetime) -> None`：建立目錄；以 `"a"` 模式一次寫入所有行；之後若檔案第一筆的 `ts` 早於 `now - 30 天`，讀全部、過濾、寫到同目錄暫存檔後 `os.replace`
  - `log.read() -> list[dict]`：略過無法解析的行
  - 每筆欄位：`ts`（UTC ISO 8601，`Z` 結尾）、`agent`、`session`、`cwd`、`path`（絕對路徑）、`line`、`char`、`suggestions`（list）
  - `check.check_write(path: str, before: Optional[str], *, snippets: Optional[list[str]] = None, agent: str, session: str, cwd: str, now: datetime) -> Optional[str]`：回傳給 agent 的訊息，沒有問題時回傳 `None`。`before` 與 `snippets` 都是 `None` 時視為新檔；`before is None and snippets` 時用 `snippet_lines`。
  - `check.LOCKFILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "bun.lockb", "Cargo.lock", "poetry.lock", "uv.lock", "Pipfile.lock", "Gemfile.lock", "composer.lock", "go.sum", "flake.lock"}`
  - `check.MAX_BYTES = 1_048_576`、`check.MAX_LISTED = 20`

- [ ] **Step 1: 寫失敗的測試**（每個測試都把 `ZHTW_HOOKS_LOG` 指到 `tempfile.TemporaryDirectory()`）

```python
def test_reports_and_logs(self):  # 繁中檔案新增一行含「数」
    msg = check.check_write(
        p, before="這是文件。\n", agent="claude-code", session="s1", cwd=d, now=NOW
    )
    self.assertIn("第 2 行：数 → 數", msg)
    [e] = log.read()
    self.assertEqual(
        (e["agent"], e["line"], e["char"], e["suggestions"]),
        ("claude-code", 2, "数", ["數"]),
    )


def test_pure_simplified_file_skipped(
    self,
): ...  # 檔案內容「这是简体文件」→ None，log 為空
def test_old_problem_not_reported(self): ...  # before 已含「数」，after 只改別行 → None
def test_skips_lockfile_binary_large_nonutf8_missing(
    self,
): ...  # 五種各一個檔案 → 全部 None
def test_message_copy(self):
    msg = check.check_write(...)  # 一處「数」
    self.assertEqual(msg, MESSAGE_FIXTURE)
```

`MESSAGE_FIXTURE`（訊息文字由本計畫固定，路徑以實際值代入）：

```text
zhtw-hooks：剛寫入的 {path} 有簡體字，這份檔案其他部分是繁體中文：
- 第 2 行：数 → 數
已記錄到 {log_path}。可以現在修正，也可以之後執行 report 指令（Claude Code：/zhtw-hooks:report；pi：/zhtw-report）一次列出所有還沒改的地方。如果是刻意引用的簡體原文，可以忽略。
```

多個候選以「／」連接（`发 → 發／髮`）；超過 `MAX_LISTED` 筆時列前 20 筆，再加一行「……另有 N 處，見 log」。

`tests/test_log.py`：

```python
def test_log_path_precedence(self): ...      # ZHTW_HOOKS_LOG > XDG_STATE_HOME > ~/.local/state
def test_prune_keeps_recent_and_new(self):
    # 先寫一筆 31 天前、一筆 1 天前，再 append 一筆 now → read() 只剩後兩筆
def test_no_rewrite_when_nothing_old(self):
    # 全部都在 30 天內時，append 後檔案的 inode（os.stat().st_ino）不變
```

- [ ] **Step 2: 執行，確認失敗**

Run: `python3 -m unittest tests.test_check tests.test_log -v`
Expected: FAIL（`ImportError`）

- [ ] **Step 3: 實作 `log.py`、`check.py`**

`check_write` 順序：檔名在 LOCKFILES → None；不存在 → None；大小超過 MAX_BYTES → None；讀 bytes，含 `b"\0"` → None；UTF-8 解碼失敗 → None；`not is_traditional_doc(after)` → None；決定行集合；`find_simplified`；沒有 → None；`log.append`；組訊息。

- [ ] **Step 4: 執行，確認通過**

Run: `python3 -m unittest tests.test_check tests.test_log -v`
Expected: 全部 PASS

- [ ] **Step 5: Commit**

```bash
git add zhtw_hooks/check.py zhtw_hooks/log.py tests/test_check.py tests/test_log.py
git commit -m "Report simplified characters and keep a 30-day log"
```

---

### Task 5: report

**Files:**

- Create: `zhtw_hooks/report.py`
- Test: `tests/test_report.py`

**Interfaces:**

- Consumes: `log.read()`、`scan.find_simplified`
- Produces: `report.build(cwd: str, all_projects: bool = False) -> str`

規則：取 log 中所有 `path`（`all_projects` 為 False 時只取位於 `cwd` 底下的）；對每個檔案重新讀取，跑 `find_simplified`（整份檔案，不套 gate），只保留 log 中出現過的 `char`；檔案已不存在或已無那些字就不列。輸出格式：

```text
zhtw-hooks：2 個檔案還有簡體字
{path}
- 第 3 行：数 → 數
{path}
- 第 1 行：发 → 發／髮
```

沒有時輸出 `zhtw-hooks：沒有還沒改的簡體字。`

- [ ] **Step 1: 寫失敗的測試**

```python
def test_lists_only_remaining(
    self,
): ...  # log 有兩個檔案，其中一個已修正 → 只列另一個，行號是目前的行號
def test_deleted_file_not_listed(self): ...
def test_scoped_to_cwd_unless_all(
    self,
): ...  # 一個在 cwd 內、一個在外 → 預設列 1 個，all_projects=True 列 2 個
def test_empty(self):
    self.assertEqual(report.build(d), "zhtw-hooks：沒有還沒改的簡體字。")
```

- [ ] **Step 2: 執行，確認失敗**

Run: `python3 -m unittest tests.test_report -v`
Expected: FAIL

- [ ] **Step 3: 實作 `report.py`**

- [ ] **Step 4: 執行，確認通過**

Run: `python3 -m unittest tests.test_report -v`
Expected: 4 個測試 PASS

- [ ] **Step 5: Commit**

```bash
git add zhtw_hooks/report.py tests/test_report.py
git commit -m "Add report of remaining simplified characters"
```

---

### Task 6: CLI 與 Claude Code 轉接層

**Files:**

- Create: `bin/zhtw-hooks.py`（把 repo 根目錄放進 `sys.path` 後呼叫 `zhtw_hooks.cli.main()`）、`zhtw_hooks/cli.py`
- Create: `hooks/run.sh`、`hooks/hooks.json`、`commands/report.md`
- Create: `.claude-plugin/plugin.json`（name `zhtw-hooks`、version `0.1.0`、license `MIT`、author `humorless`、repository `https://github.com/humorless/zhtw-hooks`）、`.claude-plugin/marketplace.json`（單一 plugin，source `./`，同 jit-context）
- Test: `tests/test_cli.py`

**Interfaces:**

- Consumes: `check.check_write`、`report.build`
- Produces（子命令）：
  - `claude-hook`：stdin 讀 Claude Code PostToolUse JSON。`tool_name` 為 `Edit`／`Write`／`MultiEdit` 時，`path = tool_input.file_path`，`before = tool_response.originalFile`（`Write` 建立新檔時是 null）；`Edit`／`MultiEdit` 拿不到 `originalFile` 時，`snippets` = `tool_input.new_string` 或每個 `tool_input.edits[].new_string`。有訊息時輸出 `{"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": msg}}`。`agent="claude-code"`、`session=session_id`、`cwd=cwd`。
  - `check --input FILE`：FILE 是 JSON `{"path", "before"（可為 null）, "snippets"（可省略）, "agent", "session", "cwd"}`；有訊息時把訊息原文印到 stdout，沒有時不輸出。
  - `report [--all] [--cwd DIR]`：印 `report.build` 的結果；`--cwd` 預設目前目錄。
  - 所有子命令：例外一律 catch，寫 `zhtw-hooks: <repr>` 到 stderr，結束代碼 0。啟動時 `sys.stdout.reconfigure(encoding="utf-8")`（有的話）。
- `hooks/run.sh`：依序找 `python3`、`python`、`py -3`，用 `--version` 確認是 3.x 後 `exec` 它跑 `"$(dirname "$0")/../bin/zhtw-hooks.py" "$@"`；都找不到就 `exit 0`。
- `hooks/hooks.json`：PostToolUse，matcher `Edit|Write|MultiEdit`，command `sh "${CLAUDE_PLUGIN_ROOT}/hooks/run.sh" claude-hook`。
- `commands/report.md`：description「列出 zhtw-hooks 記錄中還沒改的簡體字」，以 `!` 執行 `sh "${CLAUDE_PLUGIN_ROOT}/hooks/run.sh" report $ARGUMENTS` 把結果放進上下文，再請 agent 依清單修正（每處仍要自行判斷是否為刻意引用）。

- [ ] **Step 1: 寫失敗的測試**（用 `subprocess` 執行 `sh hooks/run.sh ...`，`ZHTW_HOOKS_LOG` 指向暫存目錄）

```python
def test_edit_reports(self): ...                 # 繁中檔案、tool_response.originalFile=舊內容 → stdout JSON 的 additionalContext 含「第 2 行：数 → 數」
def test_write_create(self): ...                 # originalFile=None → 所有行都檢查
def test_write_overwrite_old_problem_silent(self): ...  # 舊內容已有「数」，只改別行 → 無輸出
def test_multiedit(self): ...                    # 兩個 edits，各含一個簡體字 → 兩處都列
def test_edit_without_original_file(self): ...   # 沒有 originalFile → 只報 new_string 所在行
def test_bad_input_passes(self):                 # stdin "not json" → exit 0、stdout 空、stderr 含 "zhtw-hooks:"
def test_cp950_env(self): ...                    # env PYTHONIOENCODING=cp950、PYTHONUTF8=0 → 仍輸出可被 json.loads 解析的 ASCII
def test_check_subcommand(self): ...             # check --input 暫存 JSON → stdout 為訊息原文
def test_report_subcommand(self): ...
```

- [ ] **Step 2: 執行，確認失敗**

Run: `python3 -m unittest tests.test_cli -v`
Expected: FAIL

- [ ] **Step 3: 實作上列檔案**

- [ ] **Step 4: 執行，確認通過**

Run: `python3 -m unittest discover -s tests -v`
Expected: 全部 PASS

- [ ] **Step 5: 驗證 plugin 與實際 hook 輸入**

Run: `claude plugin validate . --strict`
Expected: 沒有錯誤或警告

接著實際跑一次：`claude --plugin-dir . -p "在 /tmp 底下建立 zh.md，內容是：這是測試，数據。"`（用 scratchpad 目錄代替 /tmp），然後檢查 `ZHTW_HOOKS_LOG` 指向的 log 有一筆 `数`。如果實際的 `tool_response` 沒有 `originalFile`，就把真實欄位名稱寫進 `cli.py` 與測試，並記到 `docs/decisions.md`。同時確認 `commands/report.md` 裡的 `${CLAUDE_PLUGIN_ROOT}` 有被代換；如果沒有，改用 plugin 文件允許的寫法。

- [ ] **Step 6: Commit**

```bash
git add bin zhtw_hooks/cli.py hooks commands .claude-plugin tests/test_cli.py
git commit -m "Add Claude Code adapter and report command"
```

---

### Task 7: pi 轉接層

**Files:**

- Create: `package.json`（name `zhtw-hooks`、version `0.1.0`、`"type": "module"`、keywords 含 `pi-package`、`"pi": {"extensions": ["./extensions/zhtw-hooks.js"]}`、`files` 包含 `bin`、`zhtw_hooks`、`data`、`extensions`、`hooks`）
- Create: `extensions/zhtw-hooks.js`、`biome.json`
- Test: `tests/pi/extension.test.js`

**Interfaces:**

- Consumes: CLI 子命令 `check --input FILE`、`report [--all] --cwd DIR`（Task 6）
- Produces: `export default function (pi)`：
  - `pi.on("tool_call")`：`toolName` 為 `write` 或 `edit` 時，以 `ctx.cwd` 解析 `input.path`，檔案存在就讀成字串存進 `Map<toolCallId, {path, before}>`，不存在就存 `before: null`。不回傳任何值（不擋）。
  - `pi.on("tool_result")`：取出並刪除 Map 中的項目；`isError` 時直接結束；寫 JSON（`path`、`before`、`snippets` = edit 的 `input.edits[].newText`、`agent: "pi"`、`session` = `ctx.sessionManager` 提供的 session id，拿不到就用空字串、`cwd`）到 `os.tmpdir()` 的暫存檔；用 `pi.exec(python, [script, "check", "--input", tmp], { timeout: 10000 })` 執行；刪除暫存檔；stdout 非空時回傳 `{ content: [...event.content, { type: "text", text: stdout.trim() }] }`。任何例外都吞掉並 `console.error`。
  - `python`：第一次需要時依序試 `python3`、`python`、`py`（`pi.exec(cmd, ["--version"])` 結束代碼 0 且輸出含 `Python 3`），結果快取；都失敗就停用，不再嘗試。
  - `pi.registerCommand("zhtw-report", …)`：執行 `report`（參數含 `--all` 時轉送），用 `pi.sendMessage` 把結果送進對話，讓模型看得到並據以修正。`registerCommand` 與 `sendMessage` 的確切參數依 pi 文件 `packages/coding-agent/docs/extensions.md`（`pi.registerCommand(name, options)`、`pi.sendMessage(message, options?)`）。

- [ ] **Step 1: 寫失敗的測試**（`node:test`，以假的 `pi` 物件收集 handler，`exec` 真的呼叫 `python3`，`ZHTW_HOOKS_LOG` 指向暫存目錄）

```js
test("edit with simplified char appends notice", async () => { /* tool_call → 改檔 → tool_result；回傳的 content 最後一段含「第 2 行：数 → 數」 */ });
test("clean write returns undefined", async () => {});
test("overwrite keeps old problem silent", async () => {});
test("python missing disables quietly", async () => { /* exec 一律回傳 code 127 → tool_result 回傳 undefined，不丟例外 */ });
test("tool error is ignored", async () => {});
```

- [ ] **Step 2: 執行，確認失敗**

Run: `node --test tests/pi/`
Expected: FAIL（找不到模組）

- [ ] **Step 3: 實作 `extensions/zhtw-hooks.js`**

- [ ] **Step 4: 執行，確認通過並 lint**

Run: `node --test tests/pi/ && npx --yes @biomejs/biome@2 check extensions tests/pi`
Expected: 5 個測試 pass；Biome 沒有錯誤或警告

- [ ] **Step 5: 用真的 pi 手動驗證**

Run: `pi -e ./ -p "建立 zh.md，內容是：這是測試，数據。"`（在 scratchpad 目錄下執行）
Expected: 工具結果附加了 zhtw-hooks 訊息；log 有一筆 `agent: "pi"`。把觀察結果（包含 pi 版本 1.10.0）寫進 Task 9 的 README 驗證段落。

- [ ] **Step 6: Commit**

```bash
git add package.json extensions biome.json tests/pi
git commit -m "Add pi extension adapter"
```

---

### Task 8: 行為 eval

**Files:**

- Create: `evals/draft-mixed/prompt.md`、`evals/draft-mixed/graders/*.md`、`evals/README.md`

**Interfaces:**

- Consumes: 已可安裝的 plugin（Task 6）

grader 能力（2026-12-20 查證）：`regex` 可用 `target: {source: file, path: README.md}` 讀工作目錄裡的檔案內容；`match` 有 `contains`／`not_contains`；`arm: with-only` 讓 grader 只當不計分的指標。工作目錄以外（sandbox HOME 底下的 log）能不能讀取尚未確認。

- [ ] **Step 1: 寫 `evals/draft-mixed/prompt.md`**

frontmatter：`name: draft-mixed`、`runs: 3`、`max_turns: 12`、`allowed_tools: [Read, Write, Edit, Glob, Bash]`。內文：請 agent 把下面這份「同事的繁中草稿」整理成 `README.md`（改成條列、補標題，內容不要增減）。草稿約 15 行，自然地零星混入 5 個簡體字：数、这、们、发、经（各出現一次，分散在不同句子），並包含 干擾、皇后、公里、台灣、一隻、只有 各一次。

- [ ] **Step 2: 寫 graders**

- `no-simplified.md`：`type: regex`、`pattern: "[数这们发经]"`、`match: not_contains`、`target: {source: file, path: README.md}`
- `keeps-correct-words.md`：`type: regex`、`pattern: "幹擾|臺灣|一只|祇有"`、`match: not_contains`，同一個 target
- `readme-exists.md`：`type: file_exists`、`path: README.md`

- [ ] **Step 3: 確認 log 能不能當作觸發指標**

Run: `claude plugin eval . --case draft-mixed --runs 1 --no-publish --keep-temp --allow-tools Bash Write Edit`
Expected: 產生結果。到保留下來的暫存目錄找 sandbox HOME 底下的 `.local/state/zhtw-hooks/log.jsonl`。如果 grader 讀得到（試 `target: {source: file, path: <相對或絕對路徑>}`），就新增 `plugin-fired.md`（`arm: with-only`、`pattern: "\"char\""`、`match: contains`）；讀不到就不加，並把原因寫進 `evals/README.md`。

- [ ] **Step 4: 正式執行**

Run: `claude plugin eval . --no-publish --allow-tools Bash Write Edit`
Expected: 產生有裝／沒裝兩邊的分數。把日期、plugin 版本、模型、每邊次數與分數寫進 `evals/README.md` 的結果表，寫法參考 `~/repo/jit-context/evals/README.md`。如果兩邊分數一樣，照實記錄，並在 `evals/README.md` 加一節「待辦」：之後另開 subagent 探討更不顯眼的字、更長的草稿。分數一樣不擋住後續任務。

- [ ] **Step 5: Commit**

```bash
git add evals
git commit -m "Add with/without eval for mixed-script drafts"
```

---

### Task 9: 文件、授權、收尾與 PR

**Files:**

- Create: `README.md`、`LICENSE`（MIT，Copyright 2026 humorless）、`NOTICE`（說明 `data/opencc/` 來自 OpenCC，Apache-2.0）、`CHANGELOG.md`（`## [0.1.0] - 2026-12-20`）
- Modify: `docs/decisions.md`（加入實作中做出的選擇：核心輸入改為「路徑＋寫入前內容」並以 difflib 找變動行；pi 擴充用 JavaScript 與 Biome；Task 6、8 驗證時發現的任何差異）

**Interfaces:**

- Consumes: 全部前面的任務

- [ ] **Step 1: 寫 `README.md`**（繁體中文（台灣），語氣平實，不自我吹捧；公開文案寫「AI agent」）

章節：

1. 它做什麼（一段）：AI agent 寫入檔案後，找出這次寫入的文字裡的簡體字，告知 agent 並記錄，不修改檔案。
2. 安裝：Claude Code（`claude plugin marketplace add humorless/zhtw-hooks`、`claude plugin install zhtw-hooks@zhtw-hooks`）；pi（`pi install git:github.com/humorless/zhtw-hooks`）。需要 Python 3.8 以上。若原本在 settings.json 裡有自己的檢查 hook，可以在驗證後移除。
3. 使用方式：收到的訊息長什麼樣子；log 在哪裡、每筆記了什麼、30 天自動清掉、`ZHTW_HOOKS_LOG`；report 指令（`/zhtw-hooks:report`、`/zhtw-report`，`--all`）怎麼一次找出還沒改的地方。
4. 怎麼判斷：OpenCC 字表、整份是繁中才檢查、只看這次寫入的行、排除程式碼與 URL；不會報的例子（干擾、皇后、公里、台灣、一隻、只有）；會漏掉的例子（「后来」）以及原因。
5. 沒有做的事：大陸用語（誤報風險較高，之後可能補做；需要的話 zhtw-guard 的 `mainland-term` 規則、保護詞與 `tw-terms.json` 可以利用）；檢查回覆（Stop hook，之後再做）；其他 agent；透過 shell 指令修改的檔案。
6. 驗證：單元測試怎麼跑；eval 結果表（從 `evals/README.md` 摘要）與限制（模擬的是輸入裡混了簡體字；pi 只有單元測試與手動驗證）。
7. 先前作品與致謝：zzoraemon043/zhtw-guard（相同的字表方法）、rookiestudio1/claude-code-chinese-guard（處理回覆）、OpenCC。
8. 授權：MIT；`data/opencc/` 為 Apache-2.0，見 `NOTICE`。

- [ ] **Step 2: 更新 `docs/decisions.md`**（先讀檔案，照既有格式加條目）

- [ ] **Step 3: 全部檢查**

Run:

```bash
python3 -m unittest discover -s tests && node --test tests/pi/ \
&& ruff check . && ruff format --check . \
&& npx --yes @biomejs/biome@2 check extensions tests/pi \
&& markdownlint-cli2 "**/*.md" "#node_modules" "#data/opencc" \
&& claude plugin validate . --strict
```

Expected: 全部通過，沒有任何錯誤或警告。

- [ ] **Step 4: Commit、push、開 PR**

```bash
git add README.md LICENSE NOTICE CHANGELOG.md docs/decisions.md
git commit -m "Add README, licenses and changelog"
git push -u origin design/zhtw-hooks
gh pr create --base main --title "zhtw-hooks 0.1.0" --body-file <PR 說明檔>
```

PR 說明：做了什麼、驗證結果（測試數、eval 分數）、已知限制。不在本機 merge。
