# zhtw-hooks

AI agent 寫入檔案後，zhtw-hooks 會找出這次寫入的文字裡的簡體字，告訴 agent 在哪一行、應該是哪個字，並記到 log。它不會修改你的檔案，要不要改、什麼時候改，由 agent 決定。

## 安裝

需要 Python 3.8 以上，只用標準函式庫，不需要另外安裝套件。

Claude Code：

```bash
claude plugin marketplace add humorless/zhtw-hooks
claude plugin install zhtw-hooks@zhtw-hooks
```

`hooks/run.sh` 依序找 `python3`、`python`、`py -3`；都找不到時不做任何檢查，也不輸出訊息，寫入照常進行。

pi：

```bash
pi install git:github.com/humorless/zhtw-hooks
```

pi 擴充用同樣的順序找 Python，找不到就停用。

如果你原本在 `settings.json` 裡有自己的檢查 hook（例如用 `iconv -t BIG5` 檢查），可以在確認 zhtw-hooks 正常運作後移除。

## 使用方式

### agent 收到的訊息

agent 用寫檔或編輯工具寫入後，如果這次寫入的行裡有簡體字，agent 會收到像這樣的訊息：

```text
zhtw-hooks：剛寫入的 /home/me/proj/README.md 有簡體字，這份檔案其他部分是繁體中文：
- 第 3 行：会 → 會
- 第 3 行：资 → 資
已記錄到 /home/me/.local/state/zhtw-hooks/log.jsonl。可以現在修正，也可以之後執行 report 指令（Claude Code：/zhtw-hooks:report；pi：/zhtw-report）一次列出所有還沒改的地方。如果是刻意引用的簡體原文，可以忽略。
```

log 寫不進去時（例如目錄沒有寫入權限、`ZHTW_HOOKS_LOG` 指到不存在的位置），訊息照樣送出，只是「已記錄到……」那一句會換成「無法寫入 log（路徑），這次沒有記錄。」。清理舊記錄失敗不影響這次的記錄，下次寫入時會再清理。

同一行裡同一個字只列一次。一次最多列 20 處，其餘寫進 log，訊息最後會加上「……另有 N 處，見 log」。

### log

log 的位置依下列順序決定：

1. 環境變數 `ZHTW_HOOKS_LOG`（完整檔案路徑）
2. Windows：`%LOCALAPPDATA%\zhtw-hooks\log.jsonl`
3. `$XDG_STATE_HOME/zhtw-hooks/log.jsonl`
4. `~/.local/state/zhtw-hooks/log.jsonl`

log 是 JSON Lines，每個簡體字一行：

```json
{"ts": "2026-12-20T06:28:33Z", "agent": "claude-code", "session": "…", "cwd": "/home/me/proj", "path": "/home/me/proj/README.md", "line": 3, "char": "会", "suggestions": ["會"]}
```

`ts` 是 UTC 時間，`agent` 是哪個 agent 寫的，`session` 是 agent 的 session ID，`cwd` 是當時的工作目錄，`path` 是檔案的絕對路徑（已解開符號連結，例如 macOS 的 `/tmp` 記成 `/private/tmp`），`line` 是行號，`char` 是簡體字，`suggestions` 是對應的繁體字。Claude Code 與 pi 共用同一份 log。每次寫入 log 時，超過 30 天的記錄會被刪掉。

### report 指令

report 指令會重新讀取 log 裡的檔案，列出這個工具報過、而且現在還在檔案裡的簡體字。已經改掉的、檔案已經不存在的，都不會列。

- Claude Code：`/zhtw-hooks:report`。這個指令會執行一行 shell 指令，第一次使用時 Claude Code 會請你核准。
- pi：`/zhtw-report`。有還沒改的簡體字時，結果連同修正指示（依清單修正，刻意引用的簡體原文保留）送進對話，讓 agent 處理；沒有要改的地方、或 Python 執行失敗時，只在 pi 介面顯示通知，不會讓 agent 開始新的一輪。

預設只列目前專案目錄底下的檔案；加上 `--all`（例如 `/zhtw-hooks:report --all`）會列出 log 裡所有檔案。輸出長這樣：

```text
zhtw-hooks：1 個檔案還有簡體字
/home/me/proj/README.md
- 第 3 行：会 → 會
- 第 3 行：资 → 資
```

沒有要改的地方時輸出 `zhtw-hooks：沒有還沒改的簡體字。`。

## 怎麼判斷

- **字表**：依據 OpenCC `ver.1.4.2` 的 `STCharacters.txt`，只收「轉換後的繁體字裡沒有它自己、它本身也不是繁體字」的字。原檔放在 `data/opencc/`，產生的字表是 `data/simplified.json` 與 `data/traditional_only.txt`，可以用 `scripts/gen_tables.py` 重新產生。使用者不需要安裝 OpenCC。
- **整份是繁中才檢查**：寫入後的整份檔案至少要有一個繁體專用字（例如「這」「們」）才檢查。純簡中的檔案、沒有中文的檔案都不會報。
- **只看這次寫入的行**：編輯時只看改動的部分，覆寫整份檔案時只看和寫入前不同的行，舊內容不會重複報。
- **排除程式碼與網址**：` ``` ` 或 `~~~` 圍起來的區塊、行內程式碼和 `http://`、`https://` 開頭的網址不檢查。網址到空白或全形標點（例如「，」「。」）為止，後面的文字照樣檢查。
- **一律跳過**：不是合法 UTF-8 的檔案、含 NUL 位元組的檔案、超過 1 MB 的檔案、lockfile（例如 `package-lock.json`、`uv.lock`）。

不會報的例子：「干擾」「皇后」「公里」「台灣」「一隻」「只有」。干、后、里、台、只 在繁體中文裡也是正確的字，不在字表內。

會漏掉的例子：「后来」只會報「来」，不會報「后」，因為「后」在「皇后」裡是正確的繁體字，只看單字分不出來。同樣的道理，該寫「裡」卻寫成「里」、該寫「幹」卻寫成「干」，都不會被報。

## 沒有做的事

- **大陸用語**（例如「軟件」「視頻」）：誤報風險比字表高，第一版不做，之後可能補上。需要的話，[zhtw-guard](https://github.com/zzoraemon043/zhtw-guard) 的 `mainland-term` 規則、保護詞清單與 `tw-terms.json` 可以利用。
- **檢查 agent 的回覆**（Stop hook）：之後再做。[claude-code-chinese-guard](https://github.com/rookiestudio1/claude-code-chinese-guard) 已經在檢查回覆。
- **其他 agent**：目前只支援 Claude Code 與 pi。
- **透過 shell 指令修改的檔案**：只檢查寫檔與編輯工具寫入的檔案；agent 用 `sed`、`echo >` 之類的指令改的檔案不會被檢查。

已知限制：

- 只用 CR（`\r`）換行的檔案，行號會算錯。
- 程式碼區塊的判斷很簡單：去掉行首空白後以 ` ``` ` 或 `~~~` 開頭的行就當作區塊的開始或結束；同一行後面又出現相同記號（例如 ` ```x``` 說明 `）視為行內程式碼，不開區塊。

## 驗證

```bash
python3 -m unittest discover -s tests   # Python 單元測試
node --test tests/pi/                   # pi 擴充的測試
```

行為 eval 的做法見 [`evals/README.md`](evals/README.md)。結果（2026-12-20，模型 claude-opus-5-5，每邊 3 次，完整跑了兩次，分數相同）：

| 案例 | 有裝 | 沒裝 | Δ |
| --- | --- | --- | --- |
| `draft-mixed` | 1.00 | 1.00 | 0.00 |

兩邊分數一樣：agent 整理草稿時自己就把混入的簡體字改掉了，寫出來的檔案沒有簡體字，plugin 沒有東西可報。所以這個案例看不出 plugin 有沒有差別。eval 模擬的是「輸入裡混了簡體字」，不是 agent 自己寫出簡體字。待辦是設計更難的案例。

其他驗證：

- Claude Code：實際跑過一次 Claude Code，確認 hook 收到的資料（`Write` 建立新檔時 `originalFile` 是 null，`Edit` 時是改動前的全文），以及 report 指令可以執行。
- pi：擴充只用模擬的 pi 物件測試過，還沒有在真的 pi 上跑過。

## 先前作品與致謝

- [zzoraemon043/zhtw-guard](https://github.com/zzoraemon043/zhtw-guard)：用相同的字表方法檢查簡體字，另有大陸用語規則。
- [rookiestudio1/claude-code-chinese-guard](https://github.com/rookiestudio1/claude-code-chinese-guard)：檢查 agent 的回覆；Windows cp950 的處理參考了它。
- [OpenCC](https://github.com/BYVoid/OpenCC)：字表來源。

## 授權

MIT，見 [`LICENSE`](LICENSE)。`data/opencc/` 裡的 OpenCC 原檔為 Apache-2.0，見 [`NOTICE`](NOTICE)。
