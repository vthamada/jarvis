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
async function withClient(callback, allowGroupResume = false) {
  const calls = [], queue = [response(session)];
  const client = createLiveController({ allowGroupResume, transport: async (path, options) => {
    calls.push({ path, options }); const value = queue.shift();
    assert.ok(value, "unexpected " + path); if (value instanceof Error) throw value;
    return typeof value === "function" ? value() : value;
  } });
  try { await client.initialize(); await callback({ client, calls, queue }); }
  finally { client.pageHide(); }
}

test("resume uses a separate closed route, session and explicit confirmation", async () => {
  const path = "/api/groups/" + group + "/runs/" + run + "/resume";
  const body = { proof: "a".repeat(64), recipient_ids: [...envelope.recipient_ids], consent: true };
  await withClient(async ({ client, calls }) => {
    await assert.rejects(client.groupChatRequest(path));
    await assert.rejects(client.groupChatRequest(path, { method: "POST", body }));
    assert.equal(calls.length, 1);
  });
  await withClient(async ({ client, calls, queue }) => {
    const post = change => client.groupChatRequest(path, { method: "POST", body: { ...body, ...change } });
    for (const bad of [{ consent: 1 }, { consent: false }, { proof: "A".repeat(64) },
      { content: "outra tarefa" }, { recipient_ids: [] }, { recipient_ids: ["not an agent"] },
      { recipient_ids: [...body.recipient_ids, ...body.recipient_ids] }]) await assert.rejects(post(bad));
    assert.equal(calls.length, 1);
    queue.push(response({ proof: body.proof }), response(envelope, 202));
    assert.deepEqual(await client.groupChatRequest(path), { proof: body.proof });
    assert.deepEqual(await post({}), envelope);
    assert.deepEqual(JSON.parse(calls[2].options.body), body);
    for (const { path: target, options } of calls.slice(1)) {
      assert.equal(target, path);
      assert.equal(options.headers["X-Jarvis-CSRF"], session.csrf_token);
      assert.equal(options.mode, "same-origin");
    }
  }, true);
});

test("all reports binds only one initial keyed recipient", async () => withClient(async ({ client, calls, queue }) => {
  const path = "/api/groups/" + group + "/messages";
  const body = { content: "@Lia confira", recipient_ids: envelope.recipient_ids, consent: true,
    parent_message_id: null, delegation_consent: false, send_key: "f".repeat(32), coverage: "all_authorized" };
  const {send_key, ...unkeyed} = body;
  for (const invalid of [unkeyed, {...body, coverage: ["documentation"]}, {...body, required_reports: []},
    {...body, recipient_ids: []}, {...body, recipient_ids: [...body.recipient_ids, "agent-" + send_key]},
    {...body, delegation_consent: true}, {...body, review_key: send_key}]) {
    await assert.rejects(client.groupChatRequest(path, { method:"POST", body:invalid }), /invalid_response/);
  }
  assert.equal(calls.length, 1);
  queue.push(response(envelope, 202));
  assert.deepEqual(await client.groupChatRequest(path, { method:"POST", body }), envelope);
  assert.deepEqual(JSON.parse(calls.at(-1).options.body), body);
}));

test("review return opt-in is limited to local transcript reads including pagination and recovery", async () => withClient(async ({ client, calls, queue }) => {
  const chat = `/api/groups/${group}/chat`, receipt = `/api/group-runs/${run}`, post = { method: "POST", body: {} };
  queue.push(response({}), response({}), response(envelope, 202), response(envelope), response({}), response(envelope));
  await client.groupChatRequest(chat);
  await client.groupChatRequest(chat + "/before/7");
  await client.groupChatRequest(`/api/groups/${group}/messages`, post);
  await client.groupChatRequest(receipt);
  await client.groupChatRequest(chat);
  await client.groupChatRequest(receipt + "/cancel", post);
  assert.deepEqual(calls.map(({ options }) => options.headers["X-Jarvis-Review-Return"]),
    [undefined, "1", "1", undefined, undefined, "1", undefined]);
  assert.deepEqual(calls.map(({ options }) => options.headers["X-Jarvis-Group-Receipts"]),
    [undefined, "1", "1", undefined, undefined, "1", undefined]);
  for (const { options } of calls.slice(1)) {
    assert.equal(options.mode, "same-origin");
    assert.equal(options.redirect, "error");
    assert.equal(options.headers["X-Jarvis-CSRF"], session.csrf_token);
  }
}));

test("interrupted work is read-only, scoped and paired, never a submission or review", async () => withClient(async ({ client, calls, queue }) => {
  const path = "/api/groups/" + group + "/interruptions";
  queue.push(response({}), response({}));
  await client.groupChatRequest(path);
  await client.groupChatRequest(path + "/before/3");
  for (const {options} of calls.slice(1)) {
    assert.equal(options.method, "GET");
    assert.equal(options.headers["X-Jarvis-Group-Receipts"], "1");
    assert.equal(options.headers["X-Jarvis-CSRF"], session.csrf_token);
    assert.equal(options.headers["X-Jarvis-Review-Return"], undefined);
    assert.equal(options.headers["X-Jarvis-Conversation"], undefined);
    assert.equal(options.body, undefined);
  }
  for (const suffix of ["/before/0", "/before/01", "?room=2", "/messages", "/cancel"]) {
    await assert.rejects(client.groupChatRequest(path + suffix), /invalid_response/);
  }
  await assert.rejects(client.groupChatRequest(path, {method:"POST",body:{}}), /invalid_response/);
  await assert.rejects(client.groupChatRequest(path, {body:{}}), /invalid_response/);
  assert.equal(calls.length, 3);
}));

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

test("a group profile refusal is bound to its own review POST, not a generic send, read or recycled exception", async () =>
  withClient(async ({ client, queue }) => {
    const detail = { error_code: "group_profile_unavailable" }, path = `/api/groups/${group}/messages`;
    const post = { method: "POST", body: { review_key: "b".repeat(32), parent_message_id: "chat-message-" + "a".repeat(32) } };
    queue.push(response(detail, 409), response(detail, 409), response(detail, 409), response(detail, 409));
    await assert.rejects(client.groupChatRequest(path, { method: "POST", body: {} }), /invalid_response/);
    await assert.rejects(client.groupChatRequest(`/api/group-runs/${run}`), /invalid_response/);
    await assert.rejects(client.groupChatRequest(`/api/group-runs/${run}/cancel`, post), /invalid_response/);
    await assert.rejects(client.groupChatRequest(path, post), error => {
      assert.equal(error.message, detail.error_code);
      queue.push(error);
      return true;
    });
    await assert.rejects(client.groupChatRequest(path, post), /network_error/);
  }));

test("only a group send conflict can identify an unavailable destination, never a missing receipt", async () => withClient(async ({ client, calls, queue }) => {
  const detail = { error_code: "agent_destination_unavailable" }, post = { method: "POST", body: {} };
  const send = () => client.groupChatRequest(`/api/groups/${group}/messages`, post);
  queue.push(response(detail, 409), response(detail, 409), response(detail, 409), response(detail, 504),
    response({ ...detail, private: "PRIVATE" }, 409), new Error(detail.error_code));
  await assert.rejects(send(), { message: detail.error_code });
  await assert.rejects(client.groupChatRequest(`/api/group-runs/${run}`), { message: "invalid_response" });
  await assert.rejects(client.groupChatRequest(`/api/group-runs/${run}/cancel`, post), { message: "invalid_response" });
  await assert.rejects(send(), { message: "invalid_response" });
  await assert.rejects(send(), { message: "invalid_response" });
  await assert.rejects(send(), { message: "network_error" });
  assert.equal(calls.length, 7);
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
