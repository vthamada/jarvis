import test from "node:test";
import assert from "node:assert/strict";
import { createLiveController } from "../live-controller.mjs";

const id = "conversation-" + "a".repeat(32), other = "conversation-" + "f".repeat(32);
const sessionRef = "session://web-live/" + "b".repeat(32), ticket = "web-request-" + "c".repeat(32);
const auth = { schema_version: "jarvis-local-session-v1", authenticated: true, session_ref: sessionRef,
  csrf_token: "d".repeat(64), expires_in_seconds: 900, last_ticket: null };
const result = { query: "Pergunta <img>", response_text: "Final canônica 😀", intent: "analysis",
  governance_decision: "allow", memory_record_ref: "mem-record-0123abcd", timestamp: "2026-11-15T12:00:00Z",
  evidence_mode: "core_local", generative_status: "disabled", authority: "none" };
const page = () => ({ schema_version: "jarvis-local-conversation-turns-v1", conversation_id: id,
  turns: [{ request_ref: ticket, schema_version: "jarvis-local-analysis-v1", result }], next_cursor: null });
const list = { schema_version: "jarvis-local-conversation-list-v1", selected_conversation_id: id,
  conversations: [{ conversation_id: id, created_at: "2026-11-15T12:00:00Z" }], next_cursor: null };
const selected = { schema_version: "jarvis-local-conversation-selection-v1", conversation_id: id };
const response = (value, status = 200) => new Response(JSON.stringify(value), { status,
  headers: { "content-type": "application/json; charset=utf-8" } });
const flush = () => new Promise(resolve => setImmediate(resolve));
async function run(values, action) {
  const calls = [];
  const client = createLiveController({ transport: async (url, init) => {
    calls.push({ url, ...init }); const value = values.shift(); assert.ok(value, url);
    return typeof value === "function" ? value() : value;
  } });
  try { await action(client, calls); } finally { client.pageHide(); }
}
test("history is authenticated, bounded, GET-only and never revives an archived ticket", async () => {
  await run([response(auth), response(list), response(page())], async (client, calls) => {
    await client.initialize(); assert.deepEqual(await client.readConversationList(), list);
    assert.deepEqual(await client.readConversationTurns(id), page());
    assert.equal(client.getState().ticket, null); assert.equal(client.getState().result, null);
    assert.equal(client.getState().status, "ready");
    assert.deepEqual(calls.map(call => call.method), ["GET", "GET", "GET"]);
    assert.equal(calls[2].headers["X-Jarvis-CSRF"], auth.csrf_token);
  });
});
test("selection/create send exactly empty bodies and no question, model or identity", async () => {
  await run([response(auth), response(selected), response(selected, 201)], async (client, calls) => {
    await client.initialize(); assert.deepEqual(await client.selectConversation(id), selected);
    client.clearConversationView(); assert.deepEqual(await client.createConversation(), selected);
    assert.deepEqual(calls.slice(1).map(call => [call.url, call.method, JSON.parse(call.body)]),
      [["/api/conversations/" + id + "/select", "POST", {}], ["/api/conversations", "POST", {}]]);
  });
});
for (const bad of ["../memory.db", "conversation-" + "A".repeat(32), null, [id]]) {
  test(`invalid conversation path refused before network ${JSON.stringify(bad)}`, async () => {
    await run([response(auth)], async (client, calls) => {
      await client.initialize(); await assert.rejects(client.readConversationTurns(bad)); assert.equal(calls.length, 1);
    });
  });
}
test("pagination uses validated exact decimal cursors without unsafe numeric conversion", async () => {
  await run([response(auth), response(list), response(page())], async (client, calls) => {
    await client.initialize(); await client.readConversationList({ before: "9223372036854775807" });
    await client.readConversationTurns(id, { before: "9223372036854775807" });
    assert.ok(calls[1].url.endsWith("/page/9223372036854775807"));
    assert.ok(calls[2].url.endsWith("/before/9223372036854775807"));
    await assert.rejects(client.readConversationList({ before: "9223372036854775808" }));
    assert.equal(calls.length, 3);
  });
});
for (const mutate of [value => { value.conversation_id = other; }, value => { value.turns.push(value.turns[0]); },
  value => { value.turns[0].result.authority = "admin"; }, value => { value.next_cursor = "../db"; },
  value => { value.turns[0].schema_version = "unknown"; }]) {
  test("malformed archival page fails closed without changing active state", async () => {
    const value = structuredClone(page()); mutate(value);
    await run([response(auth), response(value)], async client => {
      await client.initialize(); await assert.rejects(client.readConversationTurns(id), /invalid_response/);
      assert.equal(client.getState().ticket, null); assert.equal(client.getState().result, null);
    });
  });
}
test("history JSON rejects duplicate escaped keys, despite supporting bounded arrays", async () => {
  const raw = JSON.stringify(page()).replace('"authority":"none"', '"authority":"none","\\u0061uthority":"admin"');
  await run([response(auth), new Response(raw, { headers: { "content-type": "application/json" } })], async client => {
    await client.initialize(); await assert.rejects(client.readConversationTurns(id), /invalid_response/);
  });
});
test("pagehide fences late archive completion and never adopts the old authentication", async () => {
  let resolve;
  await run([response(auth), () => new Promise(yes => { resolve = yes; })], async client => {
    await client.initialize(); const pending = client.readConversationTurns(id); await flush(); client.pageHide();
    resolve(response(page())); await assert.rejects(pending); assert.equal(client.getState().sessionRef, null);
  });
});
test("archive GET never runs before pairing", async () => {
  await run([], async (client, calls) => {
    await assert.rejects(client.readConversationList(), /not_paired/); assert.equal(calls.length, 0);
  });
});
test("uncertain selection keeps the last confirmed ticket binding until a GET reconciles it", async () => {
  const changed = { ...list, selected_conversation_id: other };
  await run([response(auth), response(list), () => { throw new Error("transport_lost"); },
    response({ error_code: "conversation_history_refused" }, 403), response(changed),
    response({ error_code: "analysis_busy" }, 409)], async (client, calls) => {
    await client.initialize(); await client.readConversationList();
    await assert.rejects(client.selectConversation(other), /network_error/);
    await client.submit("Não redirecionar este pedido");
    assert.equal(calls[3].headers["X-Jarvis-Conversation"], id);
    assert.equal(client.getState().errorCode, "conversation_history_refused");
    assert.equal(calls.some(call => call.url === "/api/analysis"), false);
    await client.readConversationList(); await client.submit("Pedido após reconciliação");
    assert.equal(calls[5].headers["X-Jarvis-Conversation"], other);
    assert.equal(client.getState().ticket, null);
  });
});
