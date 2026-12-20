# Evals

用 `claude plugin eval` 跑的行為 eval。每個案例各跑「有裝 plugin」和「沒裝」兩邊（預設的 `with-without` ablation），報告會顯示 plugin 讓 agent 的行為差多少。eval 用全新的 HOME，所以你自己的 CLAUDE.md 和 hooks 不會混進來。

| 案例 | 請 agent 做的事 | 評分項目 |
| --- | --- | --- |
| `draft-mixed` | 把一份零星混入 5 個簡體字的繁中草稿整理成 README.md | README.md 沒有 数、这、们、发、经；沒有把 干擾、台灣、一隻、只有 改成錯的字；README.md 存在 |

草稿裡另有 干擾、皇后、公里、台灣、一隻、只有 各一次，這些是簡繁轉換容易改錯的詞（例如 干擾 被改成 幹擾）。

```bash
claude plugin eval . --trust-plugin --no-publish --allow-tools Bash Write Edit
claude plugin eval . --trust-plugin --case draft-mixed --runs 1 --no-publish --keep-temp --allow-tools Bash Write Edit
```

`--no-publish` 讓 HTML 報告只留在本機；沒加的話報告會發佈到 claude.ai。結果放在 `evals/results/`（git 忽略）。`--trust-plugin` 表示你信任這個目錄裡的 plugin 與 eval；沒有互動終端機時一定要加。

## 沒有 `plugin-fired` 指標

原本想加一個 `arm: with-only` 的 grader，去讀 sandbox HOME 底下的 `.local/state/zhtw-hooks/log.jsonl`，看 plugin 有沒有觸發。沒加，原因有二：

- log 只在 agent 真的寫出簡體字時才會產生。兩邊的 agent 都先把簡體字改掉才寫檔（見下方結果），所以 log 檔根本不存在，grader 會一律失敗。
- log 在工作目錄（`home/cwd`）之外，grader 讀不讀得到沒有確認。

## 結果

2026-12-20，plugin 0.1.0，Claude Code 2.1.353，模型 claude-opus-5-5，每邊 3 次（完整跑了兩次，兩次都是這個分數）：

| 案例 | 有裝 | 沒裝 | Δ |
| --- | --- | --- | --- |
| `draft-mixed` | 1.00 | 1.00 | 0.00 |

- 兩邊分數一樣。agent 在「整理草稿」時自己就把 5 個簡體字改成繁體，也沒有把 干擾 等詞改錯，所以這個案例分不出 plugin 有沒有用。plugin 的 hook 是事後報告，不會擋，而 agent 寫出來的檔本來就沒有簡體字。
- 這不代表 plugin 沒用：它處理的是 agent 真的寫出簡體字的情形，這份草稿沒有逼出那種情形。

模型沒有用 `--model` 指定，是 eval 的預設模型。結果 JSON 與報告沒有記錄模型；`claude-opus-5-5` 取自保留下來的暫存目錄裡 `out/trace.jsonl` 的 init 事件（`"model":"claude-opus-5-5"`），與該次 session 紀錄裡每則回覆的 model 一致。

## 待辦

- 2026-12-20 已另開 subagent 試了三個更難的案例，每邊各跑 1 次，兩邊都是 1.00，沒有拉開差距：
  - `fill-sections`：把簡體來源檔的 10 段，用 Edit 一段一段轉成繁體補進文件。
  - `quote-summary`：簡體使用者回饋逐字抄進 README，再寫繁體摘要；只評摘要和結論。
  - `code-comments`：照簡體需求實作 4 個函式，docstring 和註解用繁體。
- 三個案例裡，agent 都沒有把簡體字留在繁體內容中。`quote-summary` 的有裝那一邊，agent 在回覆裡提到檢查工具把引用的原話標成簡體字、刻意不改，可見 plugin 有觸發。
- 還沒試的方向：用簡體寫的 prompt、更長的生成、較弱的模型。用 Bash（sed、cat）寫入的檔案不在 hook 的範圍內，不適合拿來測。
- 補上 `plugin-fired` 指標：可以用 `quote-summary`，加一個只看有裝那一邊的 grader，檢查 agent 的回覆有沒有提到 zhtw-hooks。這個 grader 還沒實際跑過。
- `scaffold_script` 要寫在案例目錄的 `case.yaml`（`context.scaffold_script`），執行時加 `--scaffold`，不能放在 `prompt.md` 的 frontmatter。
