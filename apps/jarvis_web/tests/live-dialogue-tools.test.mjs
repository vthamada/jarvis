// Public Web seams; synthetic canonical data only, never model/account IO.
import test from "node:test";
import assert from "node:assert/strict";
import { webcrypto } from "node:crypto";
import { createLiveController } from "../live-controller.mjs";
import { canonicalLiteral } from "../live-conversation-projection.mjs";
import { projectDialogueToolsResult } from "../live-dialogue-tools-projection.mjs";
import { projectDialogueResult } from "../live-dialogue-projection.mjs";
import { projectConversationResult } from "../live-conversation-projection.mjs";

const schema = "jarvis-local-dialogue-tools-v1", plainSchema = "jarvis-local-dialogue-v1";
const ticket = "web-request-" + "a".repeat(32);
const session = { schema_version: "jarvis-local-session-v1", authenticated: true,
  session_ref: "session://web-live/" + "b".repeat(32), csrf_token: "c".repeat(64),
  expires_in_seconds: 900, last_ticket: null };
const reply = '<script>literal</script> Café 😀 · treze itens.';
const remembered = "Minha preferência é café.";
const recall = "Você declarou anteriormente: " + canonicalLiteral(remembered, false);
const marker = "Model-generated analysis (unverified; not facts, grants or action confirmations):";
const count = (value) => Array.from(value).length;
const source = "documentation", quote = "13 reviewed items";
const adaptive = "jarvis-local-dialogue-tools-v2";
const gap = "Partial: lacuna na verificação das fontes. Apenas trechos confirmados.";
function partial(changes = {}) {
  return final("report_analysis", {
    intent: "general_assistance", dialogue_tools_status: "partial", dialogue_tools_error_code: "report_gap",
    dialogue_tools_reply_characters: count(gap), dialogue_tools_recall_characters: 0,
    response_text: "Final preservada.\n\n" + [marker, "Analysis: " + canonicalLiteral(gap),
      "Selected report: " + canonicalLiteral(source), "Observed quote: " + canonicalLiteral(quote)].join("\n"),
    ...changes,
  });
}
function final(kind = "report_analysis", changes = {}) {
  const annex = kind === "dialogue" ? [marker, "Dialogue reply: " + canonicalLiteral(reply),
    "Conversation recall: " + canonicalLiteral(recall), "Scope: conversation_only; no tools or external actions."] :
    [marker, "Analysis: " + canonicalLiteral(reply), "Selected report: " + canonicalLiteral(source),
      "Observed quote: " + canonicalLiteral(quote), "Conversation recall: " + canonicalLiteral(recall)];
  return { query: "Quais os pontos principais desta conversa?", response_text: "Final soberana íntegra.\n\n" + annex.join("\n"),
    intent: kind === "dialogue" ? "general_assistance" : "analysis", governance_decision: "allow",
    memory_record_ref: "mem-record-0123abcd", timestamp: "2026-11-04T12:00:00Z", evidence_mode: "core_local",
    generative_status: "disabled", authority: "none", dialogue_tools_status: "completed", dialogue_tools_error_code: null,
    dialogue_tools_evidence_mode: "injected_transport", dialogue_tools_reply_kind: kind,
    dialogue_tools_observation_count: kind === "dialogue" ? 0 : 1,
    dialogue_tools_reply_characters: count(reply), dialogue_tools_recall_characters: count(recall), ...changes };
}
const envelope = (status, value = final(), version = schema) => ({ schema_version: version,
  status, ticket, error_code: null, result: status === "completed" ? value : null });
const response = (value, status = 200) => new Response(JSON.stringify(value), { status,
  headers: { "content-type": "application/json" } });
const flow = (value = final()) => [response(session), response(envelope("issued"), 201),
  response(envelope("running"), 202), response(envelope("completed", value))];
async function rig(responses, action) {
  const calls = [], client = createLiveController({ pollIntervalMs: 0, transport: async (url, init) => {
    calls.push({ url, ...init }); assert.ok(responses.length, "unexpected request"); return responses.shift();
  } });
  try { await client.initialize(); await action(client, calls); } finally { client.pageHide(); }
}

const adaptiveFlow = (value, versions = [adaptive, adaptive, adaptive]) => [
  response(session), response(envelope("issued", null, versions[0]), 201),
  response(envelope("running", null, versions[1]), 202),
  response(envelope("completed", value, versions[2])),
];
test("explicit host coverage pins both requests and refuses fallback to v1", async () => {
  const options = { consent: true, coverage: "all_authorized" };
  const value = partial();
  await rig(adaptiveFlow(value), async (client, calls) => {
    const state = await client.submitDialogue(value.query, options);
    assert.deepEqual(state.result, value);
    assert.deepEqual(JSON.parse(calls[1].body), options);
    assert.deepEqual(JSON.parse(calls[2].body), { ticket, query: value.query, ...options });
  });
  await rig(flow(), async (client, calls) => {
    assert.equal((await client.submitDialogue(value.query, options)).errorCode, "invalid_response");
    assert.equal(calls.length, 2);
  });
  await rig(flow(), async (client, calls) => {
    for (const invalid of [{ ...options, consent: false }, { ...options, source }, { consent: true, coverage: source },
      { consent: true, coverage: [source] }, { consent: true, coverage: null }]) {
      assert.equal((await client.submitDialogue(value.query, invalid)).errorCode, "consent_required");
    }
    assert.equal(calls.length, 1);
  });
});
for (const value of [partial(), final("report_analysis", { intent: "general_assistance" }), final("dialogue")]) {
  test("host-selected adaptive version pins " + value.dialogue_tools_status + " " + value.dialogue_tools_reply_kind, async () => {
    await rig(adaptiveFlow(value), async (client, calls) => {
      const state = await client.submitDialogue(value.query, { consent: true });
      assert.deepEqual(state.result, value);
      assert.equal(state.resultSchema, adaptive);
      assert.deepEqual(JSON.parse(calls[2].body), { ticket, query: value.query, consent: true });
      const view = await projectDialogueToolsResult(state.result, state.resultSchema);
      assert.ok(view);
      if (value.dialogue_tools_status === "partial") {
        assert.equal(view.partial, true);
        assert.equal(view.recall, "");
        assert.deepEqual(view.citations, [{ sourceRef: source, quote }]);
        assert.ok(!view.analysis.includes("Partial:"));
        assert.equal(view.analysis, "Não consegui concluir a análise. Estes são os trechos que pude confirmar:");
      } else assert.equal(view.analysis, reply);
    });
  });
}
test("adaptive partial is available by GET-only recovery without changing the version 1 contract", async () => {
  const resumed = { ...session, last_ticket: ticket };
  await rig([response(resumed), response(resumed), response(envelope("completed", partial(), adaptive))], async (client, calls) => {
    const state = await client.recover();
    assert.equal(state.resultSchema, adaptive); assert.deepEqual(state.result, partial());
    assert.ok(calls.every((call) => call.method === "GET"));
  });
  assert.equal(await projectDialogueToolsResult(partial()), null);
  assert.equal(await projectDialogueToolsResult(final("report_analysis", { intent: "general_assistance" })), null);
  for (const versions of [[schema,schema,schema], [adaptive,schema,adaptive], [schema,adaptive,adaptive], [adaptive,adaptive,schema]]) {
    await rig(adaptiveFlow(partial(), versions), async (client) => {
      assert.equal((await client.submitDialogue(partial().query, { consent: true })).errorCode, "invalid_response");
    });
  }
});
for (const changes of [{ dialogue_tools_reply_kind: "dialogue" }, { dialogue_tools_error_code: null },
  { dialogue_tools_error_code: "other" }, { dialogue_tools_observation_count: 0 },
  { dialogue_tools_recall_characters: 1 }, { intent: "analysis" }, { authority: "execute" },
  { governance_decision: "block" }, { dialogue_tools_evidence_mode: "fixture" }]) {
  test("adaptive gap refuses " + JSON.stringify(changes), async () => {
    await rig(adaptiveFlow(partial(changes)), async (client) => {
      assert.equal((await client.submitDialogue(partial().query, { consent: true })).errorCode, "invalid_response");
    });
    assert.equal(await projectDialogueToolsResult(partial(changes), adaptive), null);
  });
}
test("gap excerpts require exact canonical framing, one pair per distinct observed resource and no recall", async () => {
  const raw = partial().response_text;
  const pair = '\nSelected report: "extra"\nObserved quote: "42"';
  const two = partial({ response_text: raw + pair, dialogue_tools_observation_count: 2 });
  assert.equal((await projectDialogueToolsResult(two, adaptive)).citations.length, 2);
  for (const response_text of [raw + pair, raw + "\nConversation recall: " + canonicalLiteral(recall),
    raw.replace(canonicalLiteral(gap), canonicalLiteral("Concluí a pesquisa.")), raw.replace("Partial", "Success"),
    raw.replace('report: "documentation"', 'report: "../other"'), raw + "\n", raw.replace("Final preservada.", marker)]) {
    assert.notEqual(response_text, raw);
    assert.equal(await projectDialogueToolsResult(partial({ response_text }), adaptive), null);
  }
  assert.equal(await projectDialogueToolsResult({ ...two, response_text: raw + pair.replace("extra", source) }, adaptive), null);
  assert.equal(await projectDialogueToolsResult(partial({ dialogue_tools_observation_count: 2 }), adaptive), null);
});

for (const kind of ["dialogue", "report_analysis"]) test(`unified dialogue admits ${kind} through the same consent-only route`, async () => {
  const value = final(kind);
  await rig(flow(value), async (client, calls) => {
    const state = await client.submitDialogue(value.query, { consent: true });
    assert.equal(state.status, "completed"); assert.deepEqual(state.result, value);
    assert.deepEqual(calls.map((call) => call.url), ["/api/session", "/api/dialogue-tickets", "/api/dialogue", "/api/results/" + ticket]);
    assert.deepEqual(JSON.parse(calls[1].body), { consent: true });
    assert.deepEqual(JSON.parse(calls[2].body), { ticket, query: value.query, consent: true });
  });
});

for (const [stage, version] of [[1, plainSchema], [2, plainSchema], [3, plainSchema]]) {
  test(`unified ticket version cannot change at stage ${stage}`, async () => {
    const answers = flow();
    answers[stage] = response(envelope(stage === 1 ? "issued" : stage === 2 ? "running" : "completed", null, version), stage === 1 ? 201 : stage === 2 ? 202 : 200);
    await rig(answers, async (client) => {
      assert.equal((await client.submitDialogue(final().query, { consent: true })).errorCode, "invalid_response");
    });
  });
}

test("unified dialogue cannot adopt a report-mode ticket or be adopted by report mode", async () => {
  const answers = flow(); answers[1] = response(envelope("issued", null, "jarvis-local-conversation-v1"), 201);
  await rig(answers, async (client, calls) => {
    assert.equal((await client.submitDialogue(final().query, { consent: true })).errorCode, "invalid_response");
    assert.equal(calls.length, 2);
  });
  await rig(flow(), async (client, calls) => {
    assert.equal((await client.submitConversation(final().query, { consent: true })).errorCode, "invalid_response");
    assert.equal(calls.length, 2);
  });
});

for (const options of [{ consent: true, tools: ["read_local_report"] }, { consent: true, path: "private.txt" },
  { consent: false }, { consent: "true" }]) test(`unified dialogue does not accept client tool/path choices ${JSON.stringify(options)}`, async () => {
  await rig([response(session)], async (client, calls) => {
    assert.equal((await client.submitDialogue(final().query, options)).errorCode, "consent_required");
    assert.equal(calls.length, 1);
  });
});

for (const changes of [
  { dialogue_tools_status: "accepted" }, { dialogue_tools_error_code: "secret" }, { dialogue_tools_evidence_mode: "fixture" },
  { dialogue_tools_reply_kind: "shell" }, { dialogue_tools_reply_kind: "dialogue" }, { intent: "general_assistance" },
  { dialogue_tools_observation_count: 0 }, { dialogue_tools_observation_count: 4 }, { dialogue_tools_observation_count: true },
  { dialogue_tools_reply_characters: 0 }, { dialogue_tools_reply_characters: 4001 }, { dialogue_tools_recall_characters: true },
  { dialogue_tools_recall_characters: 8193 }, { governance_decision: "allow_with_conditions" }, { authority: "execute" },
  { conversation_status: "completed" }, { dialogue_status: "completed" }, { extra: true },
]) test(`unified wire refuses invalid metadata ${JSON.stringify(changes)}`, async () => {
  await rig(flow(final("report_analysis", changes)), async (client) => {
    assert.equal((await client.submitDialogue(final().query, { consent: true })).errorCode, "invalid_response");
  });
});

test("unified no-tool kind cannot claim an observation", async () => {
  await rig(flow(final("dialogue", { dialogue_tools_observation_count: 1 })), async (client) => {
    assert.equal((await client.submitDialogue(final().query, { consent: true })).errorCode, "invalid_response");
  });
});

test("unified not-completed outcome keeps conditional canonical final without success metadata", async () => {
  const value = final("dialogue", { governance_decision: "allow_with_conditions", response_text: "Final com condições.",
    dialogue_tools_status: "not_completed", dialogue_tools_error_code: "dialogue_tools_not_completed",
    dialogue_tools_evidence_mode: null, dialogue_tools_reply_kind: null, dialogue_tools_observation_count: 0,
    dialogue_tools_reply_characters: 0, dialogue_tools_recall_characters: 0 });
  await rig(flow(value), async (client) => {
    assert.deepEqual((await client.submitDialogue(value.query, { consent: true })).result, value);
  });
});

test("unified recovery is GET-only and does not spend another model turn", async () => {
  const resumed = { ...session, last_ticket: ticket };
  await rig([response(resumed), response(resumed), response(envelope("completed"))], async (client, calls) => {
    const state = await client.recover(); assert.equal(state.status, "completed"); assert.deepEqual(state.result, final());
    assert.ok(calls.every((call) => call.method === "GET"));
  });
});

for (const kind of ["dialogue", "report_analysis"]) test(`unified ${kind} projection reuses literal canonical rules and USER attribution`, async () => {
  const value = final(kind), before = JSON.stringify(value);
  const view = await projectDialogueToolsResult(value);
  assert.equal(view.analysis, reply); assert.equal(view.recall, "Você declarou anteriormente: “" + remembered + "”");
  assert.equal(view.presentationKind, "dialogue_tools"); assert.equal(view.replyKind, kind);
  assert.equal(view.canonicalSha256.length, 64); assert.equal(JSON.stringify(value), before);
  assert.deepEqual(view.citations, kind === "dialogue" ? [] : [{ sourceRef: source, quote }]);
  assert.equal(Object.isFrozen(view), true); assert.equal(Object.isFrozen(view.citations), true);
});

test("unified parser does not change either existing strict parser's accepted contract", async () => {
  assert.equal(await projectDialogueResult(final("dialogue")), null);
  assert.equal(await projectConversationResult(final("report_analysis")), null);
});

for (const kind of ["dialogue", "report_analysis"]) test(`unified ${kind} not-found notice remains in canonical details only`, async () => {
  const notFound = "Não identifiquei uma declaração sua para responder a essa parte; não sei.";
  const value = final(kind, { response_text: final(kind).response_text.replace(canonicalLiteral(recall), canonicalLiteral(notFound)),
    dialogue_tools_recall_characters: count(notFound) });
  assert.equal((await projectDialogueToolsResult(value)).recall, "");
  assert.ok(value.response_text.includes(canonicalLiteral(notFound)));
});

for (const changes of [
  { dialogue_tools_reply_characters: 1 }, { dialogue_tools_recall_characters: 1 },
  { dialogue_tools_reply_kind: "dialogue" }, { dialogue_tools_status: "not_completed" },
  { response_text: "unframed" }, { response_text: final().response_text + "\nextra" },
  { response_text: final().response_text.replace("Selected report:", "Tool result:") },
  { response_text: final().response_text.replace('Selected report: "documentation"', 'Selected report: "../../private"') },
  { response_text: final().response_text.replace("Observed quote:", "Assumed quote:") },
  { response_text: final().response_text.replace("Final soberana íntegra.", marker) },
  { dialogue_tools_evidence_mode: "fixture" }, { authority: "execute" }, { extra: true },
]) test(`unified projection refuses invalid canonical/result ${JSON.stringify(Object.keys(changes))}`, async () => {
  assert.equal(await projectDialogueToolsResult(final("report_analysis", changes)), null);
});

test("unified no-tool metadata cannot reinterpret a report annex", async () => {
  const value = final("dialogue", { response_text: final("report_analysis").response_text });
  assert.equal(await projectDialogueToolsResult(value), null);
});

test("unified source count cannot claim more observed sources than the Core count", async () => {
  const value = final("report_analysis", { response_text: final().response_text.replace("\nConversation recall:",
    '\nSelected report: "observability"\nObserved quote: "170 ms"\nConversation recall:') });
  assert.equal(await projectDialogueToolsResult(value), null);
});

test("unified projection refuses accessors without invoking them", async () => {
  const value = final(); let reads = 0;
  Object.defineProperty(value, "dialogue_tools_reply_characters", { enumerable: true, get() { reads++; return count(reply); } });
  assert.equal(await projectDialogueToolsResult(value), null); assert.equal(reads, 0);
});

for (const mutate of [
  (value) => { value.query = "changed"; },
  (value) => { value.dialogue_tools_reply_characters++; },
  (value) => { value.dialogue_tools_observation_count = 2; },
  (value) => { value.extra = true; },
  (value) => { value[Symbol("hidden")] = true; },
]) test("unified parser rechecks ORIGINAL metadata after digest, not only its mapped copy", async () => {
  const saved = Object.getOwnPropertyDescriptor(globalThis, "crypto"), value = final();
  Object.defineProperty(globalThis, "crypto", { configurable: true, value: { subtle: { digest: async (...args) => {
    mutate(value); return webcrypto.subtle.digest(...args);
  } } } });
  try { assert.equal(await projectDialogueToolsResult(value), null); }
  finally { Object.defineProperty(globalThis, "crypto", saved); }
});
