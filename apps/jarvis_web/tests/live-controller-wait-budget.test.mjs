// Virtual browser time over the real controller; no account/model/network IO.
import test from "node:test";
import assert from "node:assert/strict";
import { createLiveController } from "../live-controller.mjs";

const ticket = "web-request-" + "a".repeat(32);
const sessionRef = "session://web-live/" + "b".repeat(32);
const query = "Compare os relatórios do piloto.";
const plain = "jarvis-local-dialogue-v1", tools = "jarvis-local-dialogue-tools-v1";
const adaptive = "jarvis-local-dialogue-tools-v2";
const native = "jarvis-local-analysis-v1";
const session = (last_ticket = null) => ({ schema_version: "jarvis-local-session-v1", authenticated: true,
  session_ref: sessionRef, csrf_token: "c".repeat(64), expires_in_seconds: 900, last_ticket });
const final = (schema, text = "Resposta canônica intacta.") => ({ query, response_text: text,
  intent: schema === tools ? "analysis" : "general_assistance", governance_decision: "allow",
  memory_record_ref: "mem-record-0123abcd", timestamp: "2026-11-06T12:00:00Z",
  evidence_mode: "core_local", generative_status: "disabled", authority: "none",
  ...(schema === plain ? { dialogue_status: "completed", dialogue_error_code: null,
    dialogue_evidence_mode: "injected_transport", dialogue_reply_characters: 5, dialogue_recall_characters: 5 } : {}),
  ...([tools, adaptive].includes(schema) ? { dialogue_tools_status: "completed", dialogue_tools_error_code: null,
    dialogue_tools_evidence_mode: "injected_transport", dialogue_tools_reply_kind: "report_analysis",
    dialogue_tools_observation_count: 2, dialogue_tools_reply_characters: 5,
    dialogue_tools_recall_characters: 5 } : {}) });
const envelope = (schema, status, text) => ({ schema_version: schema, status, ticket, error_code: null,
  result: status === "completed" ? final(schema, text) : null });
const response = (value, status = 200) => new Response(JSON.stringify(value), { status,
  headers: { "content-type": "application/json" } });
const deferred = () => { let resolve; const promise = new Promise((yes) => { resolve = yes; }); return { promise, resolve }; };
const flush = () => new Promise((yes) => setImmediate(yes));
async function settle() { for (let n = 0; n < 8; n++) await flush(); }
function rig(context, answers, options = {}) {
  context.mock.timers.enable({ apis: ["setTimeout", "Date"], now: 0 });
  const calls = [], client = createLiveController({ ...options, transport: async (url, init) => {
    calls.push({ url, ...init });
    assert.ok(answers.length, `unexpected request ${url}`);
    const answer = answers.shift(); return typeof answer === "function" ? answer(url, init) : answer;
  } });
  context.after(() => client.pageHide());
  return { client, calls };
}
const start = (schema, gate) => [response(session()), response(envelope(schema, "issued"), 201),
  response(envelope(schema, "running"), 202), () => gate.promise];
function oneSubmission(calls) {
  assert.equal(calls.filter((call) => call.url === "/api/dialogue-tickets").length, 1);
  assert.equal(calls.filter((call) => call.url === "/api/dialogue").length, 1);
}

for (const schema of [plain, tools, adaptive]) {
  test(`${schema}: native dialogue completes after the former 30s UI cutoff`, async (context) => {
    const gate = deferred(), { client, calls } = rig(context, start(schema, gate));
    await client.initialize();
    const pending = client.submitDialogue(query, { consent: true }); await settle();
    assert.equal(client.getState().status, "waiting");
    context.mock.timers.tick(35000); await settle();
    assert.equal(client.getState().status, "waiting"); assert.equal(client.getState().errorCode, null);
    gate.resolve(response(envelope(schema, "completed")));
    assert.equal((await pending).status, "completed"); assert.deepEqual(client.getState().result, final(schema));
    oneSubmission(calls);
  });

  test(`${schema}: dialogue has one hard 110s limit and ignores a late final`, async (context) => {
    const gate = deferred(), { client, calls } = rig(context, start(schema, gate));
    await client.initialize(); const pending = client.submitDialogue(query, { consent: true }); await settle();
    context.mock.timers.tick(109999); await settle();
    assert.equal(client.getState().status, "waiting");
    context.mock.timers.tick(1); await settle();
    const state = await pending;
    assert.equal(state.status, "stopped"); assert.equal(state.errorCode, "wait_timeout");
    assert.equal(state.ticket, ticket); assert.equal(calls.at(-1).signal.aborted, true);
    gate.resolve(response(envelope(schema, "completed"))); await settle();
    assert.equal(client.getState().result, null); oneSubmission(calls);
  });

  test(`${schema}: recovery of the known ticket also waits beyond 30s without a new POST`, async (context) => {
    const old = deferred(), recovered = deferred();
    const answers = [...start(schema, old), response(session(ticket)), () => recovered.promise];
    const { client, calls } = rig(context, answers);
    await client.initialize(); const first = client.submitDialogue(query, { consent: true }); await settle();
    client.stopWaiting(); await first;
    const recovery = client.recover(); await settle();
    context.mock.timers.tick(35000); await settle();
    assert.equal(client.getState().status, "waiting");
    recovered.resolve(response(envelope(schema, "completed", "Resultado recuperado.")));
    assert.equal((await recovery).status, "completed");
    old.resolve(response(envelope(schema, "completed", "Resultado antigo não publicável."))); await settle();
    assert.equal(client.getState().result.response_text, "Resultado recuperado.");
    assert.ok(calls.slice(4).every((call) => call.method === "GET")); oneSubmission(calls);
  });

  test(`${schema}: recovery remains bounded by 110s`, async (context) => {
    const old = deferred(), recovered = deferred();
    const { client, calls } = rig(context, [...start(schema, old), response(session(ticket)), () => recovered.promise]);
    await client.initialize(); const first = client.submitDialogue(query, { consent: true }); await settle();
    client.stopWaiting(); await first;
    const pending = client.recover(); await settle();
    context.mock.timers.tick(109999); await settle(); assert.equal(client.getState().status, "waiting");
    context.mock.timers.tick(1); await settle();
    assert.equal((await pending).errorCode, "wait_timeout");
    recovered.resolve(response(envelope(schema, "completed"))); old.resolve(response(envelope(schema, "completed")));
    await settle(); assert.equal(client.getState().result, null); oneSubmission(calls);
  });
}

for (const [mode, schema] of [["submit", native], ["submitGenerative", "jarvis-local-analysis-v2"],
  ["submitConversation", "jarvis-local-conversation-v1"]]) {
  test(`legacy ${mode} keeps its 30s wait and never reposts`, async (context) => {
    const gate = deferred(), { client, calls } = rig(context, start(schema, gate));
    await client.initialize(); const pending = client[mode](query, { consent: true }); await settle();
    context.mock.timers.tick(29999); await settle(); assert.equal(client.getState().status, "waiting");
    context.mock.timers.tick(1); await settle();
    assert.equal((await pending).errorCode, "wait_timeout");
    gate.resolve(response(envelope(schema, "running"))); await settle();
    assert.equal(client.getState().result, null); assert.equal(calls.filter((call) => call.method === "POST").length, 2);
  });
}

test("pairing keeps the legacy 30s bound, without issuing a turn", async (context) => {
  const gate = deferred(), { client, calls } = rig(context, [() => gate.promise]);
  const pending = client.pair("d".repeat(64)); await settle();
  context.mock.timers.tick(30000); await settle();
  assert.equal((await pending).errorCode, "wait_timeout"); assert.equal(client.getState().sessionRef, null);
  gate.resolve(response(session())); await settle(); assert.equal(client.getState().sessionRef, null);
  assert.deepEqual(calls.map((call) => call.url), ["/api/pair"]);
});

test("reload without a known schema keeps the existing 30s GET-only recovery bound", async (context) => {
  const gate = deferred();
  const { client, calls } = rig(context, [response(session(ticket)), response(session(ticket)), () => gate.promise]);
  await client.initialize(); const pending = client.recover(); await settle();
  context.mock.timers.tick(30000); await settle(); assert.equal((await pending).errorCode, "wait_timeout");
  gate.resolve(response(envelope(tools, "completed"))); await settle();
  assert.equal(client.getState().result, null); assert.ok(calls.every((call) => call.method === "GET"));
});

for (const action of ["stopWaiting", "pageHide", "disconnect", "initialize"]) {
  test(`long dialogue ${action} prevents a late final from being rendered`, async (context) => {
    const gate = deferred(), answers = start(tools, gate);
    if (action === "disconnect") answers.push(response({ status: "disconnected" }));
    if (action === "initialize") answers.push(response(session(ticket)));
    const { client, calls } = rig(context, answers);
    await client.initialize(); const pending = client.submitDialogue(query, { consent: true }); await settle();
    context.mock.timers.tick(35000); await settle(); assert.equal(client.getState().status, "waiting");
    await client[action](); await pending;
    gate.resolve(response(envelope(tools, "completed"))); await settle();
    assert.equal(client.getState().result, null);
    context.mock.timers.tick(110000); await settle();
    assert.equal(client.getState().result, null); oneSubmission(calls);
  });
}

test("an explicit smaller dialogue budget remains bounded and does not change the legacy budget", async (context) => {
  const gate = deferred(), { client } = rig(context, start(plain, gate), { dialogueWaitTimeoutMs: 45000 });
  await client.initialize(); const pending = client.submitDialogue(query, { consent: true }); await settle();
  context.mock.timers.tick(44999); await settle(); assert.equal(client.getState().status, "waiting");
  context.mock.timers.tick(1); await settle(); assert.equal((await pending).errorCode, "wait_timeout");
  gate.resolve(response(envelope(plain, "completed"))); await settle(); assert.equal(client.getState().result, null);
});

for (const value of [0, -1, 110001, NaN, Infinity, "110000", true, null, {}, []]) {
  test(`invalid dialogue budget is refused: ${String(value)}`, () => {
    assert.throws(() => createLiveController({ dialogueWaitTimeoutMs: value }), /invalid_live_options/);
  });
}

test("legacy budget maximum is not widened by dialogue support", () => {
  assert.throws(() => createLiveController({ waitTimeoutMs: 30001 }), /invalid_live_options/);
});
