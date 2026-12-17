import test from "node:test";
import assert from "node:assert/strict";
import { createLiveController } from "../live-controller.mjs";

const session = { schema_version: "jarvis-local-session-v1", authenticated: true,
  session_ref: "session://web-live/" + "a".repeat(32), csrf_token: "b".repeat(64),
  expires_in_seconds: 900, last_ticket: null };
const group = "group-" + "c".repeat(32), run = "group-run-" + "d".repeat(32);
const envelope = { schema_version: "jarvis-group-run-v1", run_id: run, status: "running",
  recipient_ids: ["agent-" + "e".repeat(32)], parent_message_id: null, error_code: null };
const response = (value, status = 200) => new Response(JSON.stringify(value), { status,
  headers: { "content-type": "application/json; charset=utf-8" } });
async function withClient(callback) {
  const calls = [], queue = [response(session)];
  const client = createLiveController({ transport: async (path, options) => {
    calls.push({ path, options }); const value = queue.shift();
    assert.ok(value, "unexpected " + path); if (value instanceof Error) throw value;
    return typeof value === "function" ? value() : value;
  } });
  try { await client.initialize(); await callback({ client, calls, queue }); }
  finally { client.pageHide(); }
}

test("group submission uses bounded local transport and existing CSRF, never private conversation identity", async () => withClient(async ({ client, calls, queue }) => {
  queue.push(response(envelope, 202));
  const body = { content: "@Pesquisador olá", recipient_ids: [], consent: true,
    parent_message_id: null, delegation_consent: false };
  assert.deepEqual(await client.groupChatRequest(`/api/groups/${group}/messages`, { method: "POST", body }), envelope);
  assert.deepEqual(JSON.parse(calls.at(-1).options.body), body);
  assert.equal(calls.at(-1).options.headers["X-Jarvis-CSRF"], session.csrf_token);
  assert.equal(calls.at(-1).options.headers["X-Jarvis-Conversation"], undefined);
  assert.equal(client.getState().ticket, null);
}));

test("lost group POST is never repeated; recovery is only same-run GET", async () => withClient(async ({ client, calls, queue }) => {
  queue.push(new Error("lost"));
  await assert.rejects(client.groupChatRequest(`/api/groups/${group}/messages`, { method: "POST", body: {} }), /network_error/);
  queue.push(response(envelope));
  await client.groupChatRequest(`/api/group-runs/${run}`);
  assert.deepEqual(calls.map(row => row.options.method), ["GET", "POST", "GET"]);
}));

for (const path of ["https://evil.invalid/api/groups", `/api/groups/${group}/chat?owner=x`,
  `/api/groups/${group}/chat\n`, `/api/group-runs/${run}/cancel`, "/api/dialogue"]) {
  test("group transport rejects unrelated/noncanonical GET " + JSON.stringify(path), async () => withClient(async ({ client, calls }) => {
    await assert.rejects(client.groupChatRequest(path), /invalid_response/);
    assert.equal(calls.length, 1);
  }));
}

test("group response after pagehide cannot revive authenticated context", async () => withClient(async ({ client, queue }) => {
  let release; const held = new Promise(resolve => { release = resolve; });
  queue.push(() => held);
  const pending = client.groupChatRequest(`/api/group-runs/${run}`);
  await Promise.resolve(); client.pageHide(); release(response(envelope));
  await assert.rejects(pending);
  assert.equal(client.getState().sessionRef, null);
}));
