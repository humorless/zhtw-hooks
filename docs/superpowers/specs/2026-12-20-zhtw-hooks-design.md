# zhtw-hooks 設計文件

日期：2026-12-20
狀態：待審

## 1. 為什麼要做

AI agent 寫繁體中文（台灣）檔案時，偶爾會混進簡體字，例如在繁中文件裡寫出「数据」「这个」。
作者原本用全域 PostToolUse hook 搭配 `iconv -t BIG5` 檢查 `.md` 檔，問題有三個：

- Big5 是編碼，不是繁體字清單。簡繁同形的字（后、里、干、台）會漏掉，✅、✓、é、堃、喆 又會誤報。
- 每次都檢查整份檔案，舊內容一直重複被報。
- 只要求用 Big5 能表示，跟「是不是簡體字」沒有直接關係。

OpenCC（1.4.2，`s2t`、`s2tw`、`s2twp` 結果相同）也不能拿來「轉換後比對差異」：把本來就是繁中的文字丟進去，
「干擾」會變成「幹擾」，「台灣」會變成「臺灣」。所以不能用轉換差異判斷，也絕對不能自動修正。

zhtw-hooks 是一個 plugin，在 agent 寫入檔案後，找出這次寫入的文字裡的簡體字，告訴 agent，並寫進 log，
讓 agent 可以馬上改，也可以之後一次改完。

## 2. 目標、非目標、反目標

### 目標

- 在 Claude Code 與 pi 寫入檔案後，報告這次寫入的文字中的簡體專用字。
- 不誤報：干擾、皇后、公里、台灣、一隻、只有 這類詞永遠不報；✅、✓、é、堃、喆 這類字元不報。
- 只報告，不修改檔案。
- 寫 log，讓 agent 或使用者之後能一次找出所有還沒改的地方。
- 使用者不需要安裝 OpenCC 或任何套件，只需要 Python 3。
- 用 `claude plugin eval` 做有裝／沒裝對照，證明它有效。

### 非目標（第一版不做，之後可能做）

- Stop hook：檢查 agent 最後一則回覆。
- 大陸用語（軟件、視頻）。誤報風險比字表高，需要保護詞清單。README 要說明這個取捨，
  並指出 zhtw-guard（zzoraemon043/zhtw-guard）的 `mainland-term` 規則、保護詞與 `tw-terms.json` 可以利用。
- Codex CLI、Gemini CLI 等其他 agent。核心要保持不認識特定 agent，方便之後加轉接層。
- 檢查透過 Bash（`sed`、`cat >`）修改的檔案。

### 反目標（就算能跑，這樣也算失敗）

- 自動修正或改寫使用者的檔案。
- 誤報繁中正確用字，讓使用者想把它關掉。
- 擋住 agent 的工作：hook 出錯、找不到 Python、檔案太大時，一律放行。
- 一直重複報同一份檔案裡的舊問題。
- 動到使用者全域的 `~/.claude/settings.json`。

## 3. 判斷方法（已決定）

### 3.1 字表

- 從 OpenCC 的 `STCharacters.txt`（簡→繁字元表）產生。
- 只收「轉成繁體後不可能還是自己」的字：候選繁體字裡沒有這個字本身，而且這個字本身也不是任何繁體字。
  例：数→數、这→這、们→們、发→發／髮。
- 一對多且包含自己的字（干、后、里、台、只、面、云、范、准、系、着、么）不收。「后来」這類錯會漏掉，這是接受的取捨。
- 產生時套用 `TWVariants.txt`，讓建議寫法是台灣字形；判斷「本身是不是繁體字」時，
  參考 `TSCharacters.txt` 與 `TWVariants.txt` 的繁體字集合。zhtw-guard 的 `scripts/import-opencc.mjs` 是同樣的方法，可以參考。
- 每個簡體字對應一個或多個建議寫法（例：发 → 發、髮）。多個時全部列出，由 agent 判斷。
- OpenCC 原始字表檔原封不動放進 repo，附 Apache-2.0 授權全文與出處（版本、目錄）；產生的字表也放進 repo，
  另附重新產生的腳本。使用者執行時不需要 OpenCC。

### 3.2 什麼時候檢查一份檔案

- 寫入後的整份檔案裡至少有一個「繁體專用字」，才認定這份檔案應該是繁中，才繼續檢查。純簡中的檔案不受影響。
  繁體專用字＝在 OpenCC `TSCharacters.txt`（繁→簡）裡只會轉成別的字、不會轉成自己的字（例：這、們、數、發）。
  原則是「看到它就確定是繁體」；精確推導方式由 builder 決定。前提條件看整份檔案，不只看這次寫入的文字，
  因為這次寫入的片段可能整段都是簡體。
- 只報告「這次寫入的文字」裡的簡體字：Edit／MultiEdit 是每個 `new_string`（pi 的 edit 是對應的新文字）。
  Write 建立新檔時是整份 `content`；Write 覆寫既有檔案時，只報和舊內容相比有變動的行。檔案裡原本就有的問題不重複報。
  （決定者：Claude，依據反目標「不重複報舊問題」。Claude Code 從 hook 輸入取得舊內容，pi 在 `tool_call` 時先保存舊內容；
  實際取得方式由 builder 確認。）
- 排除程式碼區塊（含沒有閉合的）、行內程式碼與 URL 裡的文字。
- 一律跳過：不是合法 UTF-8 的檔案、二進位檔、超過 1 MB 的檔案、lockfile。
- 不設副檔名白名單；前提條件本身就會讓沒有中文的程式碼檔跳過。

### 3.3 發現簡體字時

1. 回報給 agent：Claude Code 用 PostToolUse 的 `additionalContext`（不用 `decision: "block"`）；
   pi 在 `tool_result` 把訊息附加到工具結果後面。訊息內容：檔案、行號、簡體字、建議寫法、log 位置，
   並說明可以現在改，也可以之後用 report 指令一次處理。語氣是告知，不是命令。
2. 寫一筆 log。
3. 由 agent 自行判斷要馬上改，還是之後用 log 一次改。

## 4. Log 與 report（已決定）

- 位置：不屬於任何 agent 的共用位置，預設 `~/.local/state/zhtw-hooks/log.jsonl`
  （遵守 `XDG_STATE_HOME`；可用環境變數覆寫，eval 與測試會用到）。Windows 的預設位置由 builder 決定。
- 每筆：時間、agent（claude-code／pi）、session、專案目錄、檔案路徑、行號、簡體字、建議寫法。
- 清理：每次寫 log 時刪掉超過 30 天的記錄。不需要排程或背景程式。
- report：讀 log，重新檢查那些檔案，只列出「現在還在」的問題；已經改好或檔案已刪除的不列。
  預設只列目前專案目錄底下的檔案，加 `--all` 才列全部，避免 agent 去改別的專案。（決定者：Claude）
  Claude Code 提供 `/zhtw-hooks:report`，pi 用 `registerCommand` 提供同樣的指令；兩者都呼叫同一個核心。
- README 的使用說明要講清楚有這份 log、在哪裡、怎麼用 report 一次改完。

## 5. 架構（已決定）

```mermaid
flowchart LR
    CC[Claude Code<br/>PostToolUse Edit/Write/MultiEdit] --> A1[Claude Code 轉接層<br/>hooks.json]
    PI[pi<br/>tool_result write/edit] --> A2[pi 轉接層<br/>TypeScript 擴充]
    A1 --> CORE[核心 Python 腳本<br/>字表、前提條件、log、report]
    A2 -->|pi.exec python3| CORE
    CORE --> LOG[(共用 log<br/>~/.local/state/zhtw-hooks)]
```

- 核心：一支 Python 3.8+ 腳本，只用標準函式庫，不認識任何特定 agent。輸入「檔案路徑＋這次寫入的文字」，
  輸出找到的問題；另有 report 子命令。
- Claude Code 轉接層：plugin 的 `hooks/hooks.json`，PostToolUse matcher `Edit|Write|MultiEdit`。
  repo 本身也是單一 plugin 的 marketplace（同 jit-context 的做法）。
- pi 轉接層：pi package（`package.json` 的 `pi.extensions`），一個很薄的擴充，在 `tool_result` 時以 `pi.exec` 呼叫核心。
- 同一個 repo 同時可以用 `claude plugin install` 與 `pi install git:...` 安裝。
- 執行環境：python3。Windows 上通常只有 `python` 或 `py`，指令要能找到可用的 Python；
  hook 擋下時會以非零代碼結束，所以不能單純用 `||` 串接。stdin 一律以 UTF-8 解碼，輸出 JSON 跳脫成 ASCII（cp950 相容）。
  找不到 Python 時放行。
- 任何錯誤寫到 stderr 並放行，不擋住 agent。

## 6. 怎麼證明它有效（已決定）

### 6.1 單元測試（結果固定）

- 一定要報：数、这、们、发，包括繁中句子裡只出現一個的情況。
- 一定不報：干擾、皇后、公里、台灣、一隻、只有；✅、✓、é、堃、喆。
- 不檢查：純簡中檔案；程式碼區塊、行內程式碼、URL 裡的字。
- 只報這次寫入的文字；檔案原有的問題不重複報。
- log：會寫入；30 天前的記錄會被清掉；report 只列出還在的問題。
- 兩個轉接層：用模擬的 Claude Code hook JSON 與模擬的 pi `tool_result` 事件測試。

### 6.2 行為 eval（`claude plugin eval`，有裝／沒裝對照）

- 參考 jit-context（`~/repo/jit-context/evals/`）的結構。
- 情境：交給 agent 一份「同事的繁中草稿」，裡面零星混了幾個簡體字，也有 干擾、台灣、一隻 等容易誤改的詞，請它整理進 README。
- 評分：最後的檔案沒有簡體專用字；干擾、台灣 等詞沒有被改成 幹擾、臺灣。
  「log 有記錄」沒裝 plugin 時不可能通過，所以只當作「plugin 有觸發」的指標（`arm: with-only`，不計分），同 jit-context 的 `plugin-fired`。（決定者：Claude）
- 已知：jit-context 的筆記指出 hook 的 `additionalContext` 不會出現在 trace，不能用 regex 比對 trace 判斷 plugin 有沒有觸發；
  要改看檔案內容或 log。plan 階段要先實際確認 grader 能讀到什麼。
- 如果有裝／沒裝兩邊分數一樣：照實記錄結果，列為待辦，之後另外開一個 subagent 深入探討（例如更不顯眼的字、更長的草稿）。
  分數一樣不擋住發布。（決定者：使用者）
- 限制（README 要照實寫）：模擬的是「輸入裡混了簡體字」，不是「模型自己寫出簡體字」；pi 沒有對應的 eval，
  只有單元測試與手動執行 `pi -e ./`。

## 7. 文件與流程限制

- README 用繁體中文（台灣），語氣平實，不自我吹捧。公開文案寫「AI agent」，只有說明安裝方式時才提 Claude Code 與 pi。
- README 要有：使用方式（含 log 與 report）、判斷方法與會漏掉的情況、「沒有做的事」（大陸用語與 zhtw-guard、Stop hook）、
  先前作品與致謝（zhtw-guard 用了相同的字表方法；rookiestudio1/claude-code-chinese-guard 處理回覆）、OpenCC 授權聲明。
- 所有架構上的選擇記錄在 `docs/decisions.md`。
- 完成前跑 linter 與 formatter，零錯誤零警告（Python、Markdown、TypeScript 各自的工具由 builder 選定）。
- 不在本機 merge 進 main：開 branch、push，再開 PR。
- 開發與驗證期間不改使用者的 `~/.claude/settings.json`；何時移除舊的 Big5 hook 由使用者決定。

## 8. 留給 builder 決定的事

- 檔案結構、腳本與函式命名、log 的 JSON 欄位名稱。
- Python 指令在各平台的找法。
- Windows 上 log 的預設位置。
- 「繁體專用字」集合的精確推導方式（原則見 3.2）。
- pi 擴充用 TypeScript 或 JavaScript，以及各語言的 linter／formatter。
- 回報訊息的確切措辭（原則見 3.3）。
