import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { mkdtempSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { promisify } from "node:util";

import extension from "../../extensions/zhtw-hooks.js";

const run = promisify(execFile);

// A fake pi that collects handlers and runs commands for real.
function makePi(exec) {
  const handlers = {};
  const commands = {};
  const messages = [];
  const pi = {
    on: (name, fn) => {
      handlers[name] = fn;
    },
    registerCommand: (name, options) => {
      commands[name] = options;
    },
    sendMessage: (message, options) => {
      messages.push({ message, options });
    },
    exec:
      exec ??
      (async (cmd, args) => {
        try {
          const { stdout, stderr } = await run(cmd, args);
          return { stdout, stderr, code: 0, killed: false };
        } catch (error) {
          const code = typeof error.code === "number" ? error.code : 127;
          return { stdout: "", stderr: String(error.stderr ?? ""), code, killed: false };
        }
      }),
  };
  extension(pi);
  return { handlers, commands, messages };
}

function setup() {
  const dir = mkdtempSync(join(tmpdir(), "zhtw-pi-"));
  process.env.ZHTW_HOOKS_LOG = join(dir, "log.jsonl");
  const notes = [];
  const ctx = {
    cwd: dir,
    sessionManager: { getSessionId: () => "sess-1" },
    ui: { notify: (text, level) => notes.push({ text, level }) },
  };
  return { dir, ctx, notes };
}

const HAN = /\p{Script=Han}/u;

const GOOD = "這是繁體中文的測試文件，內容都是臺灣常用的字。\n";

async function write_(h, ctx, dir, name, content, extra = {}) {
  const path = join(dir, name);
  const input = { path: name, content, ...extra };
  const call = { toolCallId: "t1", toolName: "write", input };
  await h.tool_call(call, ctx);
  writeFileSync(path, content);
  return h.tool_result(
    { toolCallId: "t1", toolName: "write", input, content: [{ type: "text", text: "ok" }], isError: false },
    ctx,
  );
}

test("edit with simplified char appends notice", async () => {
  const { dir, ctx } = setup();
  const { handlers } = makePi();
  writeFileSync(join(dir, "a.md"), `${GOOD}舊的一行\n`);
  const input = { path: "a.md", edits: [{ oldText: "舊的一行", newText: "数據" }] };
  await handlers.tool_call({ toolCallId: "e1", toolName: "edit", input }, ctx);
  writeFileSync(join(dir, "a.md"), `${GOOD}数據\n`);
  const result = await handlers.tool_result(
    { toolCallId: "e1", toolName: "edit", input, content: [{ type: "text", text: "ok" }], isError: false },
    ctx,
  );
  assert.equal(result.content[0].text, "ok");
  assert.match(result.content.at(-1).text, /第 2 行：数 → 數/);
  const log = readFileSync(process.env.ZHTW_HOOKS_LOG, "utf8");
  assert.match(log, /"agent": ?"pi"/);
  assert.match(log, /"session": ?"sess-1"/);
});

test("clean write returns undefined", async () => {
  const { dir, ctx } = setup();
  const { handlers } = makePi();
  assert.equal(await write_(handlers, ctx, dir, "b.md", GOOD), undefined);
  assert.deepEqual(
    readdirSync(tmpdir()).filter((f) => f.startsWith("zhtw-hooks-")),
    [],
  );
});

test("overwrite keeps old problem silent", async () => {
  const { dir, ctx } = setup();
  const { handlers } = makePi();
  writeFileSync(join(dir, "c.md"), `${GOOD}数據\n`);
  const result = await write_(handlers, ctx, dir, "c.md", `${GOOD}数據\n新增的繁體行\n`);
  assert.equal(result, undefined);
});

test("python missing disables quietly", async () => {
  const { dir, ctx } = setup();
  let calls = 0;
  const { handlers } = makePi(async () => {
    calls += 1;
    return { stdout: "", stderr: "", code: 127, killed: false };
  });
  assert.equal(await write_(handlers, ctx, dir, "d.md", `${GOOD}数據\n`), undefined);
  const first = calls;
  assert.equal(await write_(handlers, ctx, dir, "d.md", `${GOOD}数據\n`), undefined);
  assert.equal(calls, first, "python lookup is cached after failing");
});

test("tool error is ignored", async () => {
  const { dir, ctx } = setup();
  const { handlers } = makePi();
  const input = { path: "e.md", content: "数據" };
  await handlers.tool_call({ toolCallId: "t9", toolName: "write", input }, ctx);
  writeFileSync(join(dir, "e.md"), `${GOOD}数據\n`);
  const result = await handlers.tool_result(
    { toolCallId: "t9", toolName: "write", input, content: [], isError: true },
    ctx,
  );
  assert.equal(result, undefined);
});

test("zhtw-report command sends the report into the conversation", async () => {
  const { dir, ctx } = setup();
  const { handlers, commands, messages } = makePi();
  await write_(handlers, ctx, dir, "f.md", `${GOOD}数據\n`);
  await commands["zhtw-report"].handler("--all", ctx);
  assert.equal(messages.length, 1);
  const content = String(messages[0].message.content);
  assert.match(content, /^以下是 zhtw-hooks 記錄中、目前還沒改的簡體字。請依清單修正。/);
  assert.match(content, /刻意引用的簡體原文；是的話就保留，不要改。\n\nzhtw-hooks：1 個檔案還有簡體字\n/);
  assert.match(content, /数 → 數/);
  assert.deepEqual(messages[0].options, { triggerTurn: true });
});

test("zhtw-report with nothing left notifies instead of starting a turn", async () => {
  const { ctx, notes } = setup();
  const { commands, messages } = makePi();
  await commands["zhtw-report"].handler("", ctx);
  assert.equal(messages.length, 0);
  assert.deepEqual(notes, [{ text: "zhtw-hooks：沒有還沒改的簡體字。", level: "info" }]);
});

test("zhtw-report reports a Python failure", async () => {
  const { ctx, notes } = setup();
  const { commands, messages } = makePi(async (_cmd, args) =>
    args.includes("--version")
      ? { stdout: "Python 3.12.0", stderr: "", code: 0, killed: false }
      : { stdout: "", stderr: "zhtw-hooks: OSError('boom')", code: 0, killed: false },
  );
  await commands["zhtw-report"].handler("", ctx);
  assert.equal(messages.length, 0);
  assert.equal(notes.length, 1);
  assert.equal(notes[0].level, "error");
  assert.match(notes[0].text, /^zhtw-hooks：Python 執行報告失敗：.*boom/);
});

test("zhtw-report without Python notifies in Traditional Chinese", async () => {
  const { ctx, notes } = setup();
  const { commands, messages } = makePi(async () => ({ stdout: "", stderr: "", code: 127, killed: false }));
  await commands["zhtw-report"].handler("", ctx);
  assert.equal(messages.length, 0);
  assert.deepEqual(notes, [{ text: "zhtw-hooks：找不到 Python 3，無法產生報告。", level: "warning" }]);
});

test("package files include the license and notice", () => {
  const pkg = JSON.parse(readFileSync(new URL("../../package.json", import.meta.url), "utf8"));
  for (const name of ["LICENSE", "NOTICE", "hooks", "zhtw_hooks", "data", "extensions"]) {
    assert.ok(pkg.files.includes(name), name);
  }
  assert.ok(!pkg.files.includes("bin"));
});

test("zhtw-report description is Traditional Chinese", () => {
  const { commands } = makePi();
  assert.equal(commands["zhtw-report"].description, "列出 zhtw-hooks 記錄中還沒改的簡體字");
  assert.match(commands["zhtw-report"].description, HAN);
});
