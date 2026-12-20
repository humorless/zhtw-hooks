# Changelog

## [0.1.0] - 2026-12-20

### Added

- AI agent 寫入檔案後，找出這次寫入的行裡的簡體字並告知 agent；整份檔案是繁體中文才檢查，不修改檔案。
- 字表依據 OpenCC `ver.1.4.2`，原檔與產生的字表一併放在 `data/`。
- 共用 log（`~/.local/state/zhtw-hooks/log.jsonl`，可用 `XDG_STATE_HOME`、`ZHTW_HOOKS_LOG` 改位置），超過 30 天的記錄自動刪除。
- report 指令列出還沒改的簡體字，預設只列目前專案，`--all` 列全部。
- Claude Code plugin（PostToolUse hook 與 `/zhtw-hooks:report`）。
- pi package（`tool_result` 擴充與 `/zhtw-report`）。`/zhtw-report` 沒有要改的地方或執行失敗時只顯示通知。
- log 寫不進去時，訊息照樣送給 agent，並說明這次沒有記錄。
