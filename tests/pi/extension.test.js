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
  const ctx = { cwd: dir, sessionManager: { getSessionId: () => "sess-1" } };
  return { dir, ctx };
}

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
  assert.match(String(messages[0].message.content), /数/);
});
