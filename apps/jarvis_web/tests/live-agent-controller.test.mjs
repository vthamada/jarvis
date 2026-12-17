import test from "node:test";
import assert from "node:assert/strict";
import { createLiveController } from "../live-controller.mjs";

const sessionRef = "session://web-live/" + "a".repeat(32), csrf = "b".repeat(64);
const agent = "agent-" + "c".repeat(32), conversation = "conversation-" + "d".repeat(32);
const session = { schema_version: "jarvis-local-session-v1", authenticated: true, session_ref: sessionRef,
  csrf_token: csrf, expires_in_seconds: 900, last_ticket: null };
const snapshot = { schema_version: "jarvis-agent-profiles-v1", agents: [], groups: [],
  models: [{ model_ref: "default", label: "Modelo autorizado do host" }] };
const response = (value, status = 200) => new Response(JSON.stringify(value), { status,
  headers: { "content-type": "application/json; charset=utf-8" } });
async function run(fn) {
  const calls = [], queue = [response(session)];
  const client = createLiveController({ transport: async (path, options) => {
    calls.push({ path, options }); const item = queue.shift();
    assert.ok(item, `unexpected request ${path}`); if (item instanceof Error) throw item;
    return typeof item === "function" ? item() : item;
  } });
  try { await client.initialize(); await fn({ client, calls, queue }); }
  finally { client.pageHide(); }
}

test("agent info is negotiated only on the paired catalog GET, never a mutation or agent context", async () => run(async ({ client, calls, queue }) => {
  const info = { ...snapshot, destinations: [{ model_ref: "default", kind: "codex_native", state: "configured",
    remaining: 4, test_transport: false }] };
  queue.push(response(info), response(snapshot), response(snapshot, 201), response({}));
  assert.deepEqual(await client.agentProfilesRequest("/api/agents"), info);
  assert.deepEqual(await client.agentProfilesRequest("/api/agents"), snapshot);
  await client.agentProfilesRequest("/api/agents", { method: "POST", body: {} });
  await client.agentProfilesRequest("/api/agent-context");
  assert.deepEqual(calls.map(({ options }) => options.headers["X-Jarvis-Agent-Info"]),
    [undefined, "1", "1", undefined, undefined]);
  assert.equal(calls[1].options.body, undefined);
  assert.equal(calls[1].options.headers["X-Jarvis-CSRF"], csrf);
  assert.equal(calls[1].options.mode, "same-origin");
  assert.equal(calls[1].options.redirect, "error");
}));

test("profile request preserves nested arrays and sends CSRF without account data", async () => run(async ({ client, calls, queue }) => {
  queue.push(response(snapshot, 201));
  const body = { name: "Revisor", role: "Revise com cuidado.", model_ref: "default" };
  assert.deepEqual(await client.agentProfilesRequest("/api/agents", { method: "POST", body }), snapshot);
  const last = calls.at(-1);
  assert.equal(last.options.headers["X-Jarvis-CSRF"], csrf);
  assert.equal(last.options.credentials, "same-origin");
  assert.deepEqual(JSON.parse(last.options.body), body);
  assert.equal(client.getState().ticket, null);
}));

test("agent conversation selection binds subsequent ticket to confirmed metadata", async () => run(async ({ client, calls, queue }) => {
  queue.push(response({ schema_version: "jarvis-local-conversation-selection-v1", conversation_id: conversation }, 201));
  await client.agentProfilesRequest(`/api/agents/${agent}/conversations`, { method: "POST", body: {} });
  queue.push(response({ error_code: "conversation_unavailable" }, 409));
  await client.submitDialogue("Olá", { consent: true });
  assert.equal(calls.at(-1).path, "/api/dialogue-tickets");
  assert.equal(calls.at(-1).options.headers["X-Jarvis-Conversation"], conversation);
}));

test("destination refusal requires the exact conflict before admitting a conversation or ticket", async () => run(async ({ client, calls, queue }) => {
  const detail = { error_code: "agent_destination_unavailable" };
  const create = () => client.agentProfilesRequest(`/api/agents/${agent}/conversations`, { method: "POST", body: {} });
  queue.push(response(detail, 409), response(detail, 503), response({ ...detail, account: "PRIVATE" }, 409),
    new Error(detail.error_code), response(detail, 409));
  await assert.rejects(create(), { message: detail.error_code });
  await assert.rejects(create(), { message: "invalid_response" });
  await assert.rejects(create(), { message: "invalid_response" });
  await assert.rejects(create(), { message: "network_error" });
  await assert.rejects(client.agentProfilesRequest("/api/groups", { method: "POST", body: {} }), { message: "invalid_response" });
  const before = calls.length;
  for (const send of [client.submit, client.submitGenerative, client.submitConversation, client.submitDialogue]) {
    queue.push(response(detail, 409));
    const result = await send("Olá", { consent: true });
    assert.equal(result.errorCode, detail.error_code);
    assert.equal(result.ticket, null);
    assert.equal(result.sessionRef, sessionRef);
  }
  assert.deepEqual(calls.slice(before).map(c => c.path),
    ["/api/tickets", "/api/generative-tickets", "/api/conversation-tickets", "/api/dialogue-tickets"]);
  queue.push(new Error(detail.error_code));
  assert.equal((await client.submitDialogue("Olá", { consent: true })).errorCode, "network_error");
}));

test("failed profile mutation is never replayed or converted to a model call", async () => run(async ({ client, calls, queue }) => {
  queue.push(new Error("lost response"));
  await assert.rejects(client.agentProfilesRequest("/api/agents", { method: "POST", body: {} }), /network_error/);
  assert.deepEqual(calls.map(row => row.path), ["/api/session", "/api/agents"]);
}));

for (const path of ["https://evil.invalid/api/agents", "/api/agents?owner=x", "/api/agents/other/status", "/api/dialogue"]) {
  test(`profile transport refuses nonlocal or unrelated path ${path}`, async () => run(async ({ client, calls }) => {
    await assert.rejects(client.agentProfilesRequest(path), /invalid_response/);
    assert.equal(calls.length, 1);
  }));
}

test("agent context must match the confirmed conversation and bounded profile", async () => run(async ({ client, queue }) => {
  queue.push(response({ schema_version: "jarvis-local-conversation-selection-v1", conversation_id: conversation }, 201));
  await client.agentProfilesRequest(`/api/agents/${agent}/conversations`, { method: "POST", body: {} });
  const profile = { agent_id: agent, name: "Revisor", role: "Revise.", status: "active", model_ref: "default" };
  queue.push(response({ schema_version: "jarvis-agent-context-v1", conversation_id: conversation, agent: profile }));
  assert.deepEqual((await client.readAgentContext()).agent, profile);
  const local = { ...profile, model_ref: "ollama-qwen" };
  queue.push(response({ schema_version: "jarvis-agent-context-v1", conversation_id: conversation, agent: local }));
  assert.deepEqual((await client.readAgentContext()).agent, local);
  queue.push(response({ schema_version: "jarvis-agent-context-v1", conversation_id: conversation,
    agent: { ...profile, model_ref: "other" } }));
  await assert.rejects(client.readAgentContext(), /invalid_response/);
  queue.push(response({ schema_version: "jarvis-agent-context-v1", conversation_id: null, agent: profile }));
  await assert.rejects(client.readAgentContext(), /invalid_response/);
}));
