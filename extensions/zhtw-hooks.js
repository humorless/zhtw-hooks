// pi adapter: runs hooks/zhtw-hooks.py after write/edit and appends its notice to the tool result.
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { isAbsolute, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const SCRIPT = fileURLToPath(new URL("../hooks/zhtw-hooks.py", import.meta.url));
const CANDIDATES = [["python3"], ["python"], ["py", "-3"]];
const TIMEOUT_MS = 10000;
const REPORT_DESCRIPTION = "列出 zhtw-hooks 記錄中還沒改的簡體字";
// Must match EMPTY in zhtw_hooks/report.py.
const EMPTY_REPORT = "zhtw-hooks：沒有還沒改的簡體字。";
// Same instruction as commands/report.md.
const REPORT_INSTRUCTION =
  "以下是 zhtw-hooks 記錄中、目前還沒改的簡體字。請依清單修正。" +
  "每一處都要自己判斷是不是刻意引用的簡體原文；是的話就保留，不要改。";

export default function (pi) {
  const pending = new Map();
  let pythonLookup = null;

  // Resolves to [cmd, ...prefixArgs] for a Python 3, or null. Cached after the first try.
  function findPython() {
    pythonLookup ??= (async () => {
      for (const [cmd, ...prefix] of CANDIDATES) {
        try {
          const r = await pi.exec(cmd, [...prefix, "--version"], { timeout: TIMEOUT_MS });
          if (r.code === 0 && `${r.stdout}${r.stderr}`.includes("Python 3")) return [cmd, ...prefix];
        } catch {
          // try the next candidate
        }
      }
      return null;
    })();
    return pythonLookup;
  }

  function readBefore(path) {
    try {
      return readFileSync(path, "utf8");
    } catch {
      return null;
    }
  }

  pi.on("tool_call", (event, ctx) => {
    try {
      if (event.toolName !== "write" && event.toolName !== "edit") return;
      const raw = event.input?.path;
      if (typeof raw !== "string") return;
      const path = isAbsolute(raw) ? raw : resolve(ctx.cwd, raw);
      pending.set(event.toolCallId, { path, before: readBefore(path) });
    } catch (error) {
      console.error("zhtw-hooks:", error);
    }
  });

  pi.on("tool_result", async (event, ctx) => {
    const entry = pending.get(event.toolCallId);
    pending.delete(event.toolCallId);
    if (!entry || event.isError) return;
    let dir;
    try {
      const python = await findPython();
      if (!python) return;
      const snippets =
        event.toolName === "edit" && Array.isArray(event.input?.edits)
          ? event.input.edits.map((e) => e.newText).filter((t) => typeof t === "string")
          : [];
      let session = "";
      try {
        session = ctx.sessionManager.getSessionId() ?? "";
      } catch {
        // no session id available
      }
      dir = mkdtempSync(join(tmpdir(), "zhtw-hooks-"));
      const input = join(dir, "input.json");
      writeFileSync(
        input,
        JSON.stringify({ path: entry.path, before: entry.before, snippets, agent: "pi", session, cwd: ctx.cwd }),
      );
      const [cmd, ...prefix] = python;
      const r = await pi.exec(cmd, [...prefix, SCRIPT, "check", "--input", input], { timeout: TIMEOUT_MS });
      const text = (r.stdout ?? "").trim();
      if (!text) return;
      return { content: [...event.content, { type: "text", text }] };
    } catch (error) {
      console.error("zhtw-hooks:", error);
    } finally {
      if (dir) rmSync(dir, { recursive: true, force: true });
    }
  });

  pi.registerCommand("zhtw-report", {
    description: REPORT_DESCRIPTION,
    handler: async (args, ctx) => {
      const notify = (text, level) => ctx.ui?.notify(text, level);
      try {
        const python = await findPython();
        if (!python) {
          notify("zhtw-hooks：找不到 Python 3，無法產生報告。", "warning");
          return;
        }
        const [cmd, ...prefix] = python;
        const flags = String(args ?? "")
          .split(/\s+/)
          .includes("--all")
          ? ["--all"]
          : [];
        const r = await pi.exec(cmd, [...prefix, SCRIPT, "report", ...flags, "--cwd", ctx.cwd], {
          timeout: TIMEOUT_MS,
        });
        const text = (r.stdout ?? "").trim();
        if (r.code !== 0 || r.killed || !text) {
          const detail = String(r.stderr ?? "").trim();
          notify(`zhtw-hooks：Python 執行報告失敗${detail ? `：${detail}` : "。"}`, "error");
          return;
        }
        if (text === EMPTY_REPORT) {
          notify(text, "info");
          return;
        }
        pi.sendMessage(
          { customType: "zhtw-hooks", content: `${REPORT_INSTRUCTION}\n\n${text}`, display: true },
          { triggerTurn: true },
        );
      } catch (error) {
        console.error("zhtw-hooks:", error);
        notify(`zhtw-hooks：產生報告時發生錯誤：${error?.message ?? error}`, "error");
      }
    },
  });
}
