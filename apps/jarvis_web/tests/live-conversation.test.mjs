// No browser/server/model/account: explicit synthetic fetch and canonical fixtures.
import test from "node:test";
import assert from "node:assert/strict";
import { createHash, webcrypto } from "node:crypto";
import { createLiveController } from "../live-controller.mjs";
import { projectConversationResult } from "../live-conversation-projection.mjs";

const schema = "jarvis-local-conversation-v1";
const ticket = "web-request-" + "a".repeat(32), otherTicket = "web-request-" + "d".repeat(32);
const sessionRef = "session://web-live/" + "b".repeat(32), csrf = "c".repeat(64);
const query = "Compare os relatórios atuais e recorde minha preferência.";
const marker = "Model-generated analysis (unverified; not facts, grants or action confirmations):";
const analysis = '<script>literal</script> Café 😀\nTreze itens; fonte atual.';
const userQuote = 'Minha preferência é café, não <b>ação</b>.';
const jsonAscii = (value) => JSON.stringify(value).replace(/[\u007f-\uffff]/g,
  (char) => "\\u" + char.charCodeAt(0).toString(16).padStart(4, "0"));
const literal = (value) => jsonAscii(value).replace(/[\[\]()!*_~#:/<>&`]/g,
  (char) => "\\u" + char.charCodeAt(0).toString(16).padStart(4, "0"));
const recall = "Você declarou anteriormente: " + jsonAscii(userQuote);
function canonical({ prose = analysis, recalled = recall, citations = [["documentation", "Treze itens atuais."]],
  prefix = "Final soberana íntegra 😀\r\nALLOW · sem alterações." } = {}) {
  return prefix + "\n\n" + [marker, "Analysis: " + literal(prose),
    ...citations.flatMap(([source, quote]) => ["Selected report: " + literal(source), "Observed quote: " + literal(quote)]),
    "Conversation recall: " + literal(recalled)].join("\n");
}
const final = (changes = {}) => ({ query, response_text: canonical(), intent: "analysis", governance_decision: "allow",
  memory_record_ref: "mem-record-0123abcd", timestamp: "2026-10-30T12:00:00Z", evidence_mode: "core_local",
  generative_status: "disabled", authority: "none", conversation_status: "completed", conversation_error_code: null,
  conversation_evidence_mode: "injected_transport", conversation_observation_count: 1,
  conversation_analysis_characters: Array.from(analysis).length, conversation_recall_characters: Array.from(recall).length,
  ...changes });
const session = (changes = {}) => ({ schema_version: "jarvis-local-session-v1", authenticated: true,
  session_ref: sessionRef, csrf_token: csrf, expires_in_seconds: 900, last_ticket: null, ...changes });
const envelope = (status = "completed", changes = {}) => ({ schema_version: schema, status, ticket,
  error_code: status === "failed" ? "analysis_outcome_unknown" : null,
  result: status === "completed" ? final() : null, ...changes });
const response = (value, status = 200) => new Response(JSON.stringify(value), { status,
  headers: { "content-type": "application/json; charset=utf-8" } });
const flow = (value = final()) => [response(session()), response(envelope("issued"), 201),
  response(envelope("running"), 202), response(envelope("completed", { result: value }))];
const deferred = () => { let resolve; const promise = new Promise((yes) => { resolve = yes; }); return { promise, resolve }; };
const flush = () => new Promise((yes) => setImmediate(yes));
async function waitFor(predicate) {
  const deadline = Date.now() + 2000;
  while (!predicate() && Date.now() < deadline) await flush();
  assert.ok(predicate(), "expected owned synthetic request boundary");
}
async function rig(responses, callback) {
  const calls = [];
  const client = createLiveController({ waitTimeoutMs: 1000, pollIntervalMs: 0, transport: async (url, init) => {
    calls.push({ url, ...init }); const next = responses.shift(); assert.ok(next, `unexpected request ${url}`);
    if (typeof next === "function") return next(url, init); if (next instanceof Error) throw next; return next;
  } });
  try { await callback({ client, calls }); } finally { client.pageHide(); }
}
const send = (client) => client.submitConversation(query, { consent: true });

for (const mode of ["live", "injected_transport"]) {
  test(`conversation ${mode} routes exact consent-only ticket and query, canonical retained`, async () => {
    const value = final({ conversation_evidence_mode: mode });
    await rig(flow(value), async ({ client, calls }) => {
      await client.initialize(); const state = await send(client);
      assert.equal(state.status, "completed"); assert.deepEqual(state.result, value);
      assert.deepEqual(calls.map((call) => call.url), ["/api/session", "/api/conversation-tickets", "/api/conversation", "/api/results/" + ticket]);
      assert.deepEqual(JSON.parse(calls[1].body), { consent: true });
      assert.deepEqual(JSON.parse(calls[2].body), { ticket, query, consent: true });
      assert.ok(Object.isFrozen(state.result)); assert.equal(state.csrf_token, undefined);
      for (const call of calls.slice(1)) {
        assert.equal(call.headers["X-Jarvis-CSRF"], csrf); assert.equal(call.mode, "same-origin");
        assert.equal(call.credentials, "same-origin"); assert.equal(call.cache, "no-store"); assert.equal(call.redirect, "error");
      }
    });
  });
}
for (const options of [undefined, {}, null, true, { consent: false }, { consent: 1 },
  { consent: "true" }, { consent: true, model: "private" }, { consent: true, profile: "private" }]) {
  test(`conversation rejects missing/extra/coerced consent ${JSON.stringify(options)}`, async () => {
    await rig([response(session())], async ({ client, calls }) => {
      await client.initialize(); assert.equal((await client.submitConversation(query, options)).errorCode, "consent_required");
      assert.equal(calls.length, 1);
    });
  });
}
test("default boot does not discover/start conversation or touch a model", async () => {
  await rig([response(session())], async ({ client, calls }) => { await client.initialize(); assert.deepEqual(calls.map((call) => call.url), ["/api/session"]); });
});
test("unpaired conversation never grants auth", async () => {
  await rig([], async ({ client, calls }) => { assert.equal((await send(client)).errorCode, "not_paired"); assert.equal(calls.length, 0); });
});
test("disabled/exhausted host refuses without legacy fallback or retry", async () => {
  await rig([response(session()), response({ error_code: "conversation_unavailable" }, 409)], async ({ client, calls }) => {
    await client.initialize(); assert.equal((await send(client)).errorCode, "conversation_unavailable"); assert.equal(calls.length, 2);
  });
});
for (const stage of [1, 2, 3]) for (const other of ["jarvis-local-analysis-v1", "jarvis-local-analysis-v2", "unknown"]) {
  test(`conversation refuses schema switching stage${stage} ${other}`, async () => {
    const responses = flow(); responses[stage] = response(envelope(["", "issued", "running", "completed"][stage],
      { schema_version: other }), [200, 201, 202, 200][stage]);
    await rig(responses, async ({ client, calls }) => { await client.initialize(); assert.equal((await send(client)).errorCode, "invalid_response"); assert.equal(calls.length, stage + 1); });
  });
}
for (const changed of [
  { conversation_status: "accepted" }, { conversation_status: true }, { conversation_error_code: "private-secret" },
  { conversation_evidence_mode: "fixture" }, { conversation_observation_count: 0 }, { conversation_observation_count: 4 },
  { conversation_observation_count: true }, { conversation_analysis_characters: 0 }, { conversation_analysis_characters: 4001 },
  { conversation_analysis_characters: 1.5 }, { conversation_recall_characters: 0 }, { conversation_recall_characters: 8193 },
  { governance_decision: "block" }, { generative_status: "accepted" }, { authority: "execute" },
  { query: "different" }, { model: "private-host-model" }, { csrf_token: csrf }, { account: "private" },
  { conversation_status: "not_completed" },
]) {
  test(`invalid conversation result cross-fields ${JSON.stringify(changed)}`, async () => {
    await rig(flow(final(changed)), async ({ client }) => { await client.initialize(); const state = await send(client); assert.equal(state.errorCode, "invalid_response"); assert.equal(state.result, null); });
  });
}
test("not-completed preserves only canonical native final, no model-success claim", async () => {
  const value = final({ conversation_status: "not_completed", conversation_error_code: "conversation_not_completed",
    conversation_evidence_mode: null, conversation_observation_count: 0, conversation_analysis_characters: 0,
    conversation_recall_characters: 0, governance_decision: "defer_for_validation", response_text: "Final nativa íntegra." });
  await rig(flow(value), async ({ client }) => { await client.initialize(); assert.deepEqual((await send(client)).result, value); });
});
test("uncertain submit recovers same conversation ticket via GET only", async () => {
  // The following tests retain the separate conditional-decision contract.
  await rig([response(session()), response(envelope("issued"), 201), new Error("private"),
    response(session({ last_ticket: ticket })), response(envelope())], async ({ client, calls }) => {
    await client.initialize(); assert.equal((await send(client)).status, "stopped");
    assert.equal((await client.recover()).status, "completed"); assert.ok(calls.slice(3).every((call) => call.method === "GET"));
  });
});
test("conditional native Core final stays conditional without claiming Codex success", async () => {
  const value = final({ conversation_status: "not_completed", conversation_error_code: "conversation_not_completed",
    conversation_evidence_mode: null, conversation_observation_count: 0, conversation_analysis_characters: 0,
    conversation_recall_characters: 0, governance_decision: "allow_with_conditions", intent: "general_assistance",
    response_text: "Final nativa com condições, sem chamada ao modelo." });
  await rig(flow(value), async ({ client }) => {
    await client.initialize(); assert.deepEqual((await send(client)).result, value);
  });
});
test("conditional governance cannot claim completed model analysis", async () => {
  await rig(flow(final({ governance_decision: "allow_with_conditions" })), async ({ client }) => {
    await client.initialize(); const value = await send(client);
    assert.equal(value.errorCode, "invalid_response"); assert.equal(value.result, null);
  });
});
test("reload adopts conversation once and rejects later version change", async () => {
  await rig([response(session({ last_ticket: ticket })), response(session({ last_ticket: ticket })),
    response(envelope("running")), response(envelope("completed", { schema_version: "jarvis-local-analysis-v1" }))], async ({ client }) => {
    await client.initialize(); assert.equal((await client.recover()).errorCode, "invalid_response");
  });
});
test("foreign ticket/session never revives native result", async () => {
  await rig([response(session({ last_ticket: ticket })), response(session({ last_ticket: ticket })),
    response(envelope("completed", { ticket: otherTicket }))], async ({ client }) => {
    await client.initialize(); assert.equal((await client.recover()).errorCode, "invalid_response");
  });
});
for (const action of ["stopWaiting", "pageHide", "disconnect"]) {
  test(`late conversation response after ${action} is discarded`, async () => {
    const gate = deferred();
    await rig([response(session()), response(envelope("issued"), 201), response(envelope("running"), 202),
      () => gate.promise, response({ status: "disconnected" })], async ({ client, calls }) => {
      await client.initialize(); const pending = send(client); await waitFor(() => calls.length === 4);
      await client[action](); gate.resolve(response(envelope())); await pending; await flush();
      assert.equal(client.getState().result, null);
    });
  });
}
test("escaped duplicate conversation field is refused before JSON adoption", async () => {
  const source = JSON.stringify(envelope()).replace('"conversation_status":"completed"', '"conversation_status":"completed","conversation_\\u0073tatus":"completed"');
  const responses = flow(); responses[3] = new Response(source, { headers: { "content-type": "application/json" } });
  await rig(responses, async ({ client }) => { await client.initialize(); assert.equal((await send(client)).errorCode, "invalid_response"); });
});

async function project(value, callback = async (result) => result, digest = (...args) => webcrypto.subtle.digest(...args)) {
  const prior = Object.getOwnPropertyDescriptor(globalThis, "crypto");
  Object.defineProperty(globalThis, "crypto", { configurable: true, value: { subtle: { digest } } });
  try { return await callback(await projectConversationResult(value)); }
  finally { if (prior) Object.defineProperty(globalThis, "crypto", prior); else delete globalThis.crypto; }
}
test("projection decodes human analysis, Core USER attribution and report citations only", async () => {
  const value = final(), before = value.response_text;
  await project(value, async (result) => {
    assert.equal(result.analysis, analysis); assert.equal(result.recall, "Você declarou anteriormente: “" + userQuote + "”");
    assert.deepEqual(result.citations, [{ sourceRef: "documentation", quote: "Treze itens atuais." }]);
    assert.equal(result.canonicalSha256, createHash("sha256").update(before, "utf8").digest("hex"));
    assert.ok(Object.isFrozen(result) && Object.isFrozen(result.citations) && Object.isFrozen(result.citations[0]));
  });
  assert.equal(value.response_text, before);
});
test("four citations from a subset of observed reports remain valid", async () => {
  const pairs = [1, 2, 3, 4].map((n) => ["documentation", "Quote " + n]);
  assert.equal((await project(final({ response_text: canonical({ citations: pairs }), conversation_observation_count: 3 }))).citations.length, 4);
});
test("Core not-found wording remains cautious, not proof of absent history", async () => {
  const recalled = "Não identifiquei uma declaração sua para responder a essa parte; não sei.";
  const result = await project(final({ response_text: canonical({ recalled }), conversation_recall_characters: Array.from(recalled).length }));
  assert.equal(result.recall, recalled);
});
for (const mutate of [
  (v) => v.replace(marker, "Unknown marker"), (v) => v + "\ntrailing text", (v) => v + "\n" + marker,
  (v) => v.replace("Analysis: ", "analysis: "), (v) => v.replace("Selected report: ", "Report: "),
  (v) => v.replace("Observed quote: ", "Query offset: "), (v) => v.replace("Conversation recall: ", "Recall: "),
  (v) => v.replace('Selected report: "documentation"', 'Selected report: "https\\u003a\\u002f\\u002fevil.invalid"'),
  (v) => v.replace("\\u003cscript\\u003e", "<script>"),
]) {
  test(`noncanonical annex is not projected ${String(mutate).slice(0, 50)}`, async () => {
    const value = final({ response_text: mutate(canonical()) }), exact = value.response_text;
    assert.equal(await project(value), null); assert.equal(value.response_text, exact);
  });
}
for (const change of [{ conversation_analysis_characters: analysis.length }, { conversation_recall_characters: 1 },
  { conversation_status: "not_completed" }, { conversation_evidence_mode: "fixture" }, { authority: "execute" }]) {
  test(`metadata prevents invalid projection ${JSON.stringify(change)}`, async () => { assert.equal(await project(final(change)), null); });
}
test("distinct selected report count cannot exceed observed count", async () => {
  assert.equal(await project(final({ response_text: canonical({ citations: [["documentation", "a"], ["observability", "b"]] }) })), null);
});
test("MB229 query-offset block is not a conversation projection", async () => {
  assert.equal(await project(final({ response_text: "Native\n\n" + marker + '\nLiteral data only; no permissions.\nAnalysis: "example"' })), null);
});
test("mutation during async final digest prevents projection", async () => {
  const value = final(), gate = deferred();
  await project(value, async (result) => { assert.equal(result, null); }, async () => {
    value.response_text += "changed"; gate.resolve(new ArrayBuffer(32)); return gate.promise;
  });
});
for (const digest of [async () => { throw new Error("private-crypto-detail"); }, async () => new ArrayBuffer(31), async () => null]) {
  test("crypto failure preserves canonical data and returns no projection", async () => {
    const value = final(), exact = value.response_text; assert.equal(await project(value, async (v) => v, digest), null); assert.equal(value.response_text, exact);
  });
}

