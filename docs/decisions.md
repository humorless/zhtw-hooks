# Decisions

## 2026-12-20 — 自己做一個獨立的 plugin，不包裝 zhtw-guard，也不併入 jit-context

Before: 使用者原本用全域 PostToolUse hook 加上 `iconv -t BIG5` 檢查 `.md` 檔。現有專案有 zzoraemon043/zhtw-guard（npx linter，字表方法相同）、rookiestudio1/claude-code-chinese-guard（只查回覆）、zhtw-mcp／twlinter／rajatim/zhtw（用語 linter 或轉換器）。
Decision: 自己做 zhtw-hooks，判斷核心很小，自己寫；README 註明 zhtw-guard 用了相同方法，之後可以去 zhtw-guard 開 issue 提議「整份是繁中才檢查」。不和 jit-context 合併，只借用它的做法（per-session 紀錄、出錯放行、eval 結構）。
Reason: 調查結果見 `docs/superpowers/specs/2026-12-20-zhtw-hooks-design.md`。zhtw-guard 的差距都在整合層：它檢查整份檔案（舊問題會重複報）、沒有「這份檔案是繁中」的前提、不是 plugin、需要 Node 22 與 npx 下載，而且它的設計文件要求保持 agent-neutral。jit-context 做的是注入規則而不是檢查內容，又需要 Babashka，對象是單一開發者的 Clojure 工作流程。

## 2026-12-20 — 用 OpenCC 字表判斷簡體專用字，不用 Big5，也不用轉換差異

Before: Big5 hook 會漏掉簡繁同形的字（后、里、干、台），又會誤報 ✅、✓、é、堃、喆。OpenCC 1.4.2 的 `s2t`／`s2tw`／`s2twp` 會把繁中原文的「干擾」轉成「幹擾」、「台灣」轉成「臺灣」。
Decision: 從 OpenCC `STCharacters.txt` 產生字表，只收候選繁體字不含自己、本身也不是繁體字的字；字表打包進 repo，附 Apache-2.0 聲明與重新產生的腳本。絕不自動修正。
Reason: 使用者以 OpenCC 1.4.2 實測過上述誤轉；在 zhtw-guard 的同法字表中確認 干、后、里、台、只 都不在表內。接受「后来」這類錯會漏掉。

## 2026-12-20 — 整份檔案有繁體專用字才檢查，而且只報這次寫入的文字

Superseded by: 2026-12-20 — 核心輸入是「檔案路徑＋寫入前內容」，用 difflib 找出變動行

Before: Big5 hook 每次檢查整份檔案，舊內容一直被重複報；純簡中檔案也會被報。
Decision: 寫入後的整份檔案至少有一個繁體專用字才檢查。只報 Edit／MultiEdit 的 `new_string`、新檔 Write 的內容，以及 Write 覆寫時有變動的行。排除程式碼區塊、行內程式碼與 URL。不設副檔名白名單。
Reason: 使用者規則：「有繁體專用字就認定整份應該是繁中」。Write 覆寫只報變動行是 builder check 指出的矛盾（整份重報會違反反目標「不重複報舊問題」）。

## 2026-12-20 — PostToolUse 只報告並寫 log，由 agent 自行決定何時修正

Before: 曾考慮在 PreToolUse 讀取要寫入的文字，發現簡體字就擋下（jit-context 的 deny-once 做法）。
Decision: PostToolUse：檔案先寫入，再用 `additionalContext`（不用 `decision: "block"`）告知 agent，同時寫一筆 log。agent 可以馬上改，也可以之後用 report 一次改。
Reason: 使用者選擇「先寫進去再報告」，並要求 log，避免 compaction 後遺失資訊，也方便之後一次修正；告知語氣符合「只報告、不修正」的原則。

## 2026-12-20 — 共用 log 放在 agent 之外，30 天清理，report 重新檢查

Before: 原本打算仿照 jit-context，把 log 放在 `~/.claude/logs/`。
Decision: log 放在 `~/.local/state/zhtw-hooks/log.jsonl`（遵守 `XDG_STATE_HOME`，可用環境變數覆寫），每次寫入時刪掉超過 30 天的記錄。report 重新檢查 log 裡的檔案，只列出仍存在的問題，預設只列目前專案，加 `--all` 列全部。
Reason: 要同時支援 Claude Code 與 pi，一份共用 log 讓任一 agent 都看得到全部問題。只列目前專案，是為了避免 agent 去改別的 repo（builder check 提出）。

## 2026-12-20 — 執行環境用 python3，只用標準函式庫

Before: 曾建議用 Node，因為用 npm 安裝 Claude Code 的人一定有 Node。
Decision: 用 Python 3.8 以上，只用標準函式庫。指令要能在 Windows 找到 `python` 或 `py`；stdin 一律以 UTF-8 解碼，輸出 JSON 跳脫成 ASCII；找不到 Python 時放行。
Reason: 使用者決定。不用 Babashka，因為一般使用者不會有。cp950 的處理參考 rookiestudio1/claude-code-chinese-guard。

## 2026-12-20 — 同時支援 Claude Code 與 pi：中立的核心加上兩個轉接層

Before: 原本只做 Claude Code plugin。
Decision: 核心是一支不認識任何特定 agent 的 Python 腳本。Claude Code 透過 plugin 的 `hooks.json` 呼叫它；pi 透過 pi package 裡的薄擴充，在 `tool_result` 時以 `pi.exec` 呼叫它。同一個 repo 同時是 Claude Code marketplace 與 pi package。其他 agent（Codex CLI、Gemini CLI）之後再做。
Reason: 使用者要求支援 pi。pi 文件（badlogic/pi-mono `packages/coding-agent/docs/extensions.md`）提供可以修改結果的 `tool_result` 事件，以及用來執行外部程式的 `pi.exec`。

## 2026-12-20 — 第一版範圍：只做檔案檢查

Before: 原本的構想包含 Stop hook（檢查最後一則回覆）與大陸用語第二層。
Decision: 第一版只做寫入檔案的簡體字檢查、log 與 report。Stop hook 與大陸用語之後再做；README 說明這個取捨，並指出 zhtw-guard 的 `mainland-term` 規則與詞表可以利用。
Reason: 使用者決定。大陸用語的誤報風險比字表高（zhtw-guard 為此另外維護保護詞清單，zhtw-mcp 有 1100 多條規則）；範圍小，也比較容易證明有效。

## 2026-12-20 — 用單元測試加上 `claude plugin eval` 對照來證明有效

Before: 原本只打算用 `claude plugin eval` 做有裝／沒裝對照。
Decision: 單元測試驗證判斷是否正確（必須報、不能誤報、只報新文字、log）。eval 用「同事的繁中草稿裡混了簡體字」的情境做對照；「log 有記錄」只當作不計分的 plugin 觸發指標。如果兩邊分數一樣，照實記錄、列為待辦，之後另外開 subagent 探討，不擋住發布。
Reason: 模型自己寫出簡體字的情況無法在 sandbox 裡穩定重現。jit-context 的 eval 筆記指出 `additionalContext` 不會出現在 trace 裡。分數一樣時怎麼處理由使用者決定。

## 2026-12-20 — 字表產生後一併提交，執行時只讀 JSON 與文字檔

Before: 可以在使用者執行時直接解析 OpenCC 原檔，或在安裝時才產生字表。
Decision: `scripts/gen_tables.py` 從 `data/opencc/` 原檔產生 `data/simplified.json`（3795 字）與 `data/traditional_only.txt`（3170 字），產生結果也提交進 repo；`zhtw_hooks/tables.py` 只讀這兩個檔案並用 `lru_cache` 快取。`tests/` 放 `__init__.py`，避免被 pyenv site-packages 裡另一個叫 `tests` 的套件蓋掉。
Reason: 使用者不需要 OpenCC，也不需要任何安裝步驟；產生結果可以在 diff 中審閱。

## 2026-12-20 — log 清理放在寫入之後，只在最舊一筆過期時才重寫

Before: 可以每次寫入都重寫整個 log，或另外排程清理。
Decision: `log.append` 先以 `"a"` 模式一次寫入所有行，再檢查檔案第一筆的 `ts`；只有它早於 30 天前才讀全部、過濾，寫到同目錄暫存檔後 `os.replace`。`ts` 缺漏或無法解析的行一律保留。訊息最多列 20 筆，其餘寫進 log 並提示「另有 N 處」。
Reason: 平常寫入只是附加，不動既有檔案；清理失敗不影響已寫入的記錄（呼叫端對任何錯誤都放行）。log 依時間順序附加，第一筆最舊，所以看第一筆就足以決定要不要清理。

## 2026-12-20 — report 只重新掃 log 裡出現過的字，並共用 check 的讀檔與列格式

Before: report 可以直接掃 log 裡的檔案並列出所有簡體字，或只把 log 內容原樣印出。
Decision: `report.build` 取 log 的 `path` 與 `char`，重新讀檔、對整份檔案跑 `find_simplified`（不套繁中判斷），只保留 log 出現過的字；檔案不見或問題已改就不列。「在目前專案內」以路徑元件比較（`os.path.commonpath`），`/a/bc` 不算在 `/a/b` 底下。讀檔規則與列格式與 check 共用（`check.read_text`、`check.format_row`）。
Reason: 只報這個工具曾經報過的字，才不會把使用者刻意保留的其他簡體字當成待辦；用同一份讀檔與格式，兩邊的跳過規則和輸出才不會分歧。

## 2026-12-20 — Claude Code 轉接層：真實 PostToolUse 欄位，以及 run.sh 不依賴外部指令

Before: 計畫假設 `tool_response.originalFile` 存在，`Write` 建立新檔時是 null，沒有實測過。
Decision: 用 scratch 目錄實際跑 `claude --plugin-dir`，傾印 hook 的 stdin。確認 `Write`（`tool_response.type` 為 `create`）的 `originalFile` 是 null，`Edit` 的 `originalFile` 是改動前全文，另有 `structuredPatch`、`filePath`、`oldString`、`newString`；`session_id`、`cwd` 在最上層。所以 `cli.py` 照計畫以 `originalFile` 為主，只有它不是字串時才退回 `new_string`／`edits[].new_string`。`hooks/run.sh` 用 `${0%/*}` 而不是 `dirname`，找 Python 用 `case` 比對 `--version` 輸出而不是 `grep`，這樣 PATH 裡什麼都沒有時也安靜放行。`${CLAUDE_PLUGIN_ROOT}` 在 `commands/report.md` 的 `!` 指令裡有被代換成安裝路徑。
Reason: 計畫要求以實測為準。放行必須安靜：缺少 Python 時不能在 stderr 留下訊息。

## 2026-12-20 — `commands/report.md` 不預先授權 shell 指令

Before: 可以在 frontmatter 加 `allowed-tools: Bash(sh *)`，讓 `/zhtw-hooks:report` 在非互動模式不用核准。
Decision: 不加。非互動（`-p`）模式下，`!` 指令會因為需要核准而失敗；互動模式由使用者核准一次即可。
Reason: `Bash(sh *)` 會替所有 sh 指令預先授權，範圍太大；是否預先授權應由使用者在自己的 settings 決定。

## 2026-12-20 — 行為 eval：不加 plugin-fired 指標，分數相同照實記錄

Before: 計畫是在 `draft-mixed` 加一個 `arm: with-only` 的 grader，讀 sandbox HOME 底下的 log 當作「plugin 有觸發」的指標。
Decision: 不加。實測兩邊 agent 都先把簡體字改成繁體才寫檔，plugin 沒有東西可報，log 檔不存在，這個 grader 會一律失敗；log 在工作目錄之外，grader 讀不讀得到也沒有確認。完整執行兩次（每邊各 3 次，模型 claude-opus-5-5），有裝與沒裝都是 1.00，照實寫進 `evals/README.md`，並列為待辦：之後用更不顯眼的簡體字、更長的草稿再探討。
Reason: 一個永遠失敗的指標沒有資訊；分數相同是實測結果，不修改案例去製造差距。

## 2026-12-20 — pi 轉接層：純 JavaScript、Biome，Python 查找結果快取

Superseded by: 2026-12-20 — 授權：程式碼 MIT，OpenCC 資料 Apache-2.0 另以 NOTICE 說明

Before: 可以用 TypeScript 寫 pi extension（pi 文件範例都是 .ts），lint 用 ESLint，或每次 tool_result 都重新找 Python。
Decision: `extensions/zhtw-hooks.js` 用純 JavaScript（ESM，`package.json` 設 `"type": "module"`），pi 直接載入，不需要建置步驟，也不需要 devDependencies；測試用內建的 `node:test`，lint 與格式化用 Biome（`biome.json` 只設兩空白縮排與行寬 120，不寫 `$schema` 以免綁死版本）。`tool_call` 只記下改動前內容、不回傳值（不擋）；`tool_result` 用 `pi.exec` 呼叫 `bin/zhtw-hooks.py check`，因為 `pi.exec` 無法傳 stdin，所以輸入寫成 `os.tmpdir()` 底下的暫存檔，用完即刪。Python 依 `python3`、`python`、`py -3` 查找，結果（含「找不到」）快取在閉包裡，找不到就整個停用。`package.json` 暫不寫 `license`，等授權檔定案再補。
Reason: 少一層建置，使用者安裝（`pi install`）後立即可用；只放行不阻擋，與「只報告，絕不修改使用者的檔案」一致；找不到 Python 時安靜放行，與 Claude Code 端的 `hooks/run.sh` 行為一致。

## 2026-12-20 — 核心輸入是「檔案路徑＋寫入前內容」，用 difflib 找出變動行

Before: 設計文件寫的是只報 Edit／MultiEdit 的每個 `new_string`（pi 的 edit 是對應的新文字），也就是直接看工具輸入裡新寫入的文字片段。
Decision: 核心 `check.check_write` 只收檔案路徑與寫入前的全文（新檔為 null），寫入後再讀檔，以 `difflib.SequenceMatcher`（`autojunk=False`）比對，取 `replace`／`insert` 的行當作這次寫入的行；行號一律從寫入後的檔案算。只有拿不到寫入前內容、又有編輯片段時，才在寫入後的檔案裡找片段出現的行（`snippet_lines`）。Claude Code 端用 `tool_response.originalFile`，pi 端在 `tool_call` 時自己讀檔留下寫入前內容。
Reason: 兩個 agent 的工具輸入格式不同，「路徑＋寫入前內容」是兩邊都拿得到的共同形式，核心因此不需要認識任何 agent；直接看寫入後的檔案，行號才會和 report 一致，Write 覆寫也只報有變動的行。

## 2026-12-20 — 授權：程式碼 MIT，OpenCC 資料 Apache-2.0 另以 NOTICE 說明

Before: `package.json` 暫時沒有 `license`，等授權檔定案再補。
Decision: `LICENSE` 用 MIT（Copyright 2026 humorless），`package.json` 與 `.claude-plugin/plugin.json` 都寫 `"license": "MIT"`。`NOTICE` 說明 `data/opencc/` 是 OpenCC `ver.1.4.2` 的原檔（Apache-2.0，Copyright Carbo Kuo and contributors），`data/simplified.json` 與 `data/traditional_only.txt` 由它產生；Apache-2.0 全文放在 `data/opencc/LICENSE`。
Reason: 主控端裁示用 MIT。Apache-2.0 允許與 MIT 程式碼一起散布，只要保留授權全文與出處，NOTICE 讓這點在 repo 根目錄就看得到。

## 2026-12-20 — README 照實寫出 eval 分數相同與 pi 尚未實機測試

Before: README 可以只列單元測試與 eval 分數。
Decision: README 的「驗證」一節寫明 eval 有裝／沒裝都是 1.00，原因是 agent 自己改掉了草稿裡的簡體字，這個案例分不出差別，待辦是設計更難的案例；也寫明 pi 擴充只用模擬的 pi 物件測試過，還沒在真的 pi 上跑。markdownlint 檢查排除 `.superpowers/`（git 忽略的工作檔）與 `evals/results/`。
Reason: 對使用者照實報告驗證範圍；沒做過的驗證不寫成做過。

## 2026-12-20 — 入口程式移到 `hooks/`；log 寫不進去時照樣送出訊息

Before: 入口程式是 `bin/zhtw-hooks.py`。`check.check_write` 呼叫 `log.append` 時如果發生 `OSError`（目錄沒有寫入權限、`ZHTW_HOOKS_LOG` 指到不能用的位置、清理舊記錄失敗），例外一路傳到 `cli.main`，agent 收不到任何訊息。
Decision: 用 `git mv` 把入口程式移到 `hooks/zhtw-hooks.py`，`sys.path` 一樣往上兩層指到 repo 根目錄；`hooks/run.sh`、`extensions/zhtw-hooks.js`、`package.json` 的 `files` 與計畫文件跟著改，`bin/` 不再存在。`check_write` 用 `try` 包住 `log.append`，發生 `OSError` 時訊息照樣回傳，只把「已記錄到 {log_path}。」換成「無法寫入 log（{log_path}），這次沒有記錄。」，其餘文字（包括 report 指令那句）不變。`log.append` 自己吞掉清理舊記錄時的 `OSError`，因為新記錄已經寫進去了，下次寫入會再清理；所以 `check_write` 看到的 `OSError` 一定代表這次沒有記錄。
Reason: `claude plugin validate . --strict` 指出 claude.ai 不接受含 `bin/` 檔案的 plugin。告知 agent 是這個工具的主要目的，log 只是輔助，log 壞掉不應該讓告知消失；訊息照實說沒有記錄，agent 才不會以為之後跑 report 找得到。

## 2026-12-20 — 網址遮蔽停在空白與全形標點，不限 ASCII

Before: `scan.py` 用 `https?://\S+` 遮蔽網址，會把後面的全形逗號和整段中文一起吃掉。審查建議改成只比對 ASCII（`https?://[!-~]+`）並去掉結尾的 `.,;:)!?`。
Decision: 網址遇到空白、CJK 標點（U+3000–U+303F）或全形字元（U+FF00–U+FFEF）就結束，結尾的 ASCII `.,;:)!?` 不算網址；網址路徑裡的中文字（例如 `https://example.com/这个`）仍然算網址的一部分，不檢查。
Reason: 只限 ASCII 會讓既有測試 `test_inline_code_and_url_ignored`（路徑含中文的網址不報）失敗，維基百科之類的網址常直接貼中文路徑，報出來是誤報。改成以全形標點為界，一樣修好 `請見 https://example.com，这里有说明。` 漏報的問題。

## 2026-12-20 — 網址結尾標點改在程式裡修剪；同一行收尾的 ``` 不開區塊

Before: 網址 regex 用惰性比對加上「後面接結尾標點再接空白或行尾」的 lookahead，遇到 `https://a` 後面接兩萬個 `.` 這類輸入是二次方時間（約 5 秒）。以 ```x``` 開頭的單行寫法會被當成區塊開始，把後面整個檔案都遮掉。
Decision: regex 只貪婪比對到空白或全形標點為止，再用 `rstrip(".,;:)!?")` 把結尾的 ASCII 標點留成一般文字。行首記號（``` 或 ~~~）在同一行後面又出現同一個記號時，當作行內程式碼，不開區塊；沒有收尾的記號仍然遮到檔案結尾。
Reason: 線性時間才不會被很長的輸入拖慢 hook（測試：兩萬個點的輸入 < 0.5 秒）；單行 ```x``` 是常見寫法，不該讓整份檔案漏檢。既有網址與區塊測試全數維持通過。
