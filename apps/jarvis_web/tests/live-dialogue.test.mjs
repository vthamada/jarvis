// Public client seams only; no account, model, browser storage or network.
import test from "node:test";
import assert from "node:assert/strict";
import { webcrypto } from "node:crypto";
import { createLiveController } from "../live-controller.mjs";
import { projectDialogueResult } from "../live-dialogue-projection.mjs";
import { canonicalLiteral } from "../live-conversation-projection.mjs";

const ticket = "web-request-" + "a".repeat(32);
const session = { schema_version: "jarvis-local-session-v1", authenticated: true,
  session_ref: "session://web-live/" + "b".repeat(32), csrf_token: "c".repeat(64),
  expires_in_seconds: 900, last_ticket: null };
const reply = '<script>literal</script> Café 😀\nEstou aqui.';
const recall = "Não identifiquei uma declaração sua para responder a essa parte; não sei.";
const marker = "Model-generated analysis (unverified; not facts, grants or action confirmations):";
const result = (changes = {}) => ({ query: "Como está nossa conversa hoje?", intent: "general_assistance",
  response_text: "Final soberana.\n\n" + marker + "\nDialogue reply: " + canonicalLiteral(reply)
    + "\nConversation recall: " + canonicalLiteral(recall) + "\nScope: conversation_only; no tools or external actions.",
  governance_decision: "allow", memory_record_ref: "mem-record-0123abcd", timestamp: "2026-11-02T12:00:00Z",
  evidence_mode: "core_local", generative_status: "disabled", authority: "none", dialogue_status: "completed",
  dialogue_error_code: null, dialogue_evidence_mode: "injected_transport", dialogue_reply_characters: [...reply].length,
  dialogue_recall_characters: [...recall].length, ...changes });
const envelope = (status, value = result(), schema = "jarvis-local-dialogue-v1") => ({ schema_version: schema,
  status, ticket, error_code: null, result: status === "completed" ? value : null });
const response = (value, status = 200) => new Response(JSON.stringify(value), { status,
  headers: { "content-type": "application/json" } });
async function rig(responses, callback) {
  const calls = [], client = createLiveController({ pollIntervalMs: 0, transport: async (url, init) => {
    calls.push({ url, ...init }); assert.ok(responses.length, "unexpected request"); return responses.shift();
  } });
  try { await client.initialize(); await callback(client, calls); } finally { client.pageHide(); }
}
const flow = (value = result()) => [response(session), response(envelope("issued"), 201),
  response(envelope("running"), 202), response(envelope("completed", value))];

test("dialogue explicit consent uses separate routes and exact canonical result", async () => {
  await rig(flow(), async (client, calls) => {
    const state = await client.submitDialogue(result().query, { consent: true });
    assert.equal(state.status, "completed"); assert.deepEqual(state.result, result());
    assert.deepEqual(calls.map((c) => c.url), ["/api/session", "/api/dialogue-tickets", "/api/dialogue", "/api/results/" + ticket]);
    assert.deepEqual(JSON.parse(calls[1].body), { consent: true });
    assert.deepEqual(JSON.parse(calls[2].body), { ticket, query: result().query, consent: true });
  });
});
for (const consent of [undefined, null, false, 1, "true"]) test(`dialogue refuses consent ${consent}`, async () => {
  await rig([response(session)], async (client, calls) => {
    assert.equal((await client.submitDialogue(result().query, { consent })).errorCode, "consent_required");
    assert.equal(calls.length, 1);
  });
});
for (const change of [{ dialogue_status: "accepted" }, { dialogue_reply_characters: 0 },
  { dialogue_recall_characters: true }, { dialogue_evidence_mode: "fixture" }, { intent: "analysis" },
  { dialogue_error_code: "secret" }, { governance_decision: "allow_with_conditions" }, { model: "private" }]) {
  test(`dialogue rejects wire result ${JSON.stringify(change)}`, async () => {
    await rig(flow(result(change)), async (client) => {
      assert.equal((await client.submitDialogue(result().query, { consent: true })).errorCode, "invalid_response");
    });
  });
}
test("dialogue reload recovery is GET-only, no second turn", async () => {
  const resumed = { ...session, last_ticket: ticket };
  await rig([response(resumed), response(resumed), response(envelope("completed"))], async (client, calls) => {
    assert.equal((await client.recover()).status, "completed"); assert.ok(calls.every((c) => c.method === "GET"));
  });
});
test("dialogue cannot adopt a report ticket", async () => {
  const responses = flow(); responses[1] = response(envelope("issued", null, "jarvis-local-conversation-v1"), 201);
  await rig(responses, async (client, calls) => {
    assert.equal((await client.submitDialogue(result().query, { consent: true })).errorCode, "invalid_response");
    assert.equal(calls.length, 2);
  });
});
test("conditional dialogue stays conditional and cannot become a model-success claim", async () => {
  const value = result({ governance_decision: "allow_with_conditions", dialogue_status: "not_completed",
    dialogue_error_code: "dialogue_not_completed", dialogue_evidence_mode: null,
    dialogue_reply_characters: 0, dialogue_recall_characters: 0, response_text: "Final com condições." });
  await rig(flow(value), async (client) => {
    assert.deepEqual((await client.submitDialogue(value.query, { consent: true })).result, value);
  });
  assert.equal(await projectDialogueResult(value), null);
});
test("dialogue projects an exactly attributed USER quote", async () => {
  const recalled = 'Você declarou anteriormente: "My marker is willow-643."';
  const value = result({ response_text: result().response_text.replace(canonicalLiteral(recall), canonicalLiteral(recalled)),
    dialogue_recall_characters: [...recalled].length });
  assert.equal((await projectDialogueResult(value)).recall, 'Você declarou anteriormente: “My marker is willow-643.”');
});
test("dialogue projection decodes literal text with no routine not-found notice", async () => {
  const view = await projectDialogueResult(result());
  assert.equal(view.analysis, reply); assert.equal(view.recall, ""); assert.deepEqual(view.citations, []);
  assert.equal(view.presentationKind, "dialogue"); assert.equal(view.canonicalSha256.length, 64);
});
for (const change of [{ dialogue_reply_characters: 1 }, { dialogue_recall_characters: 1 },
  { response_text: "unframed" }, { response_text: result().response_text + "\nextra" },
  { response_text: result().response_text.replace("conversation_only", "execute") },
  { response_text: result().response_text.replace("Dialogue reply:", "Analysis:") },
  { response_text: result().response_text.replace("Final soberana.", marker) }, { extra: true }]) {
  test(`dialogue projection refuses malformed canonical ${Object.keys(change)}`, async () => {
    assert.equal(await projectDialogueResult(result(change)), null);
  });
}
test("dialogue projection refuses a result mutated during asynchronous digest", async () => {
  const saved = Object.getOwnPropertyDescriptor(globalThis, "crypto"), value = result();
  Object.defineProperty(globalThis, "crypto", { configurable: true, value: { subtle: { digest: async (...args) => {
    value.query = "changed"; return webcrypto.subtle.digest(...args);
  } } } });
  try { assert.equal(await projectDialogueResult(value), null); }
  finally { Object.defineProperty(globalThis, "crypto", saved); }
});
