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
  queue.push(response({ schema_version: "jarvis-agent-context-v1", conversation_id: null, agent: profile }));
  await assert.rejects(client.readAgentContext(), /invalid_response/);
}));
