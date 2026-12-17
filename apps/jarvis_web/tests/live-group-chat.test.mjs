import test from "node:test";
import assert from "node:assert/strict";
import { createHash, webcrypto } from "node:crypto";
import { readFileSync } from "node:fs";
import { createGroupChatPanel, formatGroupMessageTime } from "../live-group-chat.mjs";
import { createLiveController } from "../live-controller.mjs";
import { canonicalLiteral } from "../live-conversation-projection.mjs";

const session = "session://web-live/" + "a".repeat(32), other = "session://web-live/" + "b".repeat(32);
const id = (prefix, n) => prefix + n.toString(16).padStart(32, "0");
const groupId = id("group-", 1), agentId = n => id("agent-", n), messageId = n => id("chat-message-", n);
const runId = n => id("group-run-", n), requestId = n => id("web-request-", n);
const agent = (n, changes = {}) => ({ agent_id: agentId(n), name: n === 1 ? "Pesquisador" : "Revisor técnico",
  role: "Analise com cuidado.", model_ref: "default", status: "active", ...changes });
const message = (n, changes = {}) => ({ message_id: messageId(n), speaker_agent_id: null,
  content: "Uma pergunta", created_at: "2026-11-15T12:00:00+00:00", request_id: null,
  parent_message_id: null, projection: null, ...changes });
const run = (status = "running", changes = {}) => ({ schema_version: "jarvis-group-run-v1", run_id: runId(1),
  status, recipient_ids: [agentId(1)], parent_message_id: null, error_code: null, ...changes });
const runRow = (status = "running", changes = {}) => { const { schema_version, ...value } = run(status, changes); return value; };
const reviewId = key => "group-run-" + createHash("sha256").update("jarvis-review-v1:" + key).digest("hex").slice(0, 32);
const sendKey = "1".repeat(32);
const sendId = "group-run-" + createHash("sha256").update("jarvis-group-send-v1:" + sendKey).digest("hex").slice(0, 32);
const sendOptions = { sendReceipts: true, crypto: { subtle: webcrypto.subtle, getRandomValues: bytes => bytes.fill(0x11) } };
function reviewResponses(reply) {
  const target = { recipient_ids: [agentId(2)], parent_message_id: reply.message_id };
  return [
    ({ body }) => {
      target.run_id = reviewId(body.review_key);
      return run("running", target);
    },
    () => run("completed", target),
    () => page({ messages: [reply], runs: [runRow("completed", target)] }),
  ];
}
const page = (changes = {}) => ({ schema_version: "jarvis-group-chat-v1",
  group: { group_id: groupId, title: "Equipe de pesquisa", agent_ids: [agentId(1), agentId(2)] },
  agents: [agent(1), agent(2)], messages: [], next_cursor: null, runs: [], ...changes });
const flush = () => new Promise(resolve => setImmediate(resolve));
const deferred = () => { let resolve; const promise = new Promise(yes => { resolve = yes; }); return { resolve, promise }; };
const ids = ["live-group-chat", "live-group-chat-title", "live-group-chat-status", "live-group-chat-refresh",
  "live-group-chat-older", "live-group-chat-members", "live-group-chat-messages", "live-group-chat-form",
  "live-group-chat-query", "live-group-chat-recipient", "live-group-chat-consent", "live-group-chat-send",
  "live-group-chat-cancel", "live-group-chat-close", "live-group-chat-parent", "live-group-chat-delegation-consent"];
class Element {
  constructor(tag = "div") { this.tagName = tag; this.children = []; this.dataset = {}; this.attributes = {};
    this.disabled = false; this.hidden = false; this.checked = false; this.value = ""; this._text = ""; this.events = new Map(); }
  set textContent(value) { this._text = String(value); this.children = []; if (this.tagName === "select") this.value = ""; }
  get textContent() { return this._text + this.children.map(child => child.textContent).join(""); }
  get firstElementChild() { return this.children[0] ?? null; }
  set innerHTML(_value) { assert.fail("HTML sink forbidden"); }
  append(...children) { this.children.push(...children); }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  addEventListener(name, callback) { this.events.set(name, callback); }
  removeEventListener(name, callback) { if (this.events.get(name) === callback) this.events.delete(name); }
  click() { return this.events.get("click")?.({ preventDefault() {} }); }
  change() { return this.events.get("change")?.({ preventDefault() {} }); }
  input() { return this.events.get("input")?.({ preventDefault() {} }); }
  submit() { return this.events.get("submit")?.({ preventDefault() {} }); }
  focus() { this.focused = true; this.focusCount = (this.focusCount ?? 0) + 1;
    if (this.ownerDocument) { this.ownerDocument.activeElement = this; this.ownerDocument.dispatch("focusin"); } }
}
const buttons = node => node.children.flatMap(child => child.tagName === "button" ? [child] : buttons(child));
function rig(values = [page()], { missingInbox = false, missingReports = false, stages = false, enhanced = false, ...options } = {}) {
  const keys = [...ids, "live-group-chat-scroll", "live-group-chat-empty", "live-group-chat-delegation-wrap", "live-group-chat-destination"];
  if (enhanced) keys.push("live-group-chat-count", "live-group-chat-inline-error",
    "live-group-chat-error-row", "live-group-chat-retry");
  if (!missingInbox) keys.push("live-group-chat-interruptions");
  if (stages) keys.push(...["staged", "stage-option", "stage-order", "stage-second",
    "stage-third", "stage-third-row"].map(key => "live-group-chat-" + key));
  if (!missingReports) keys.push("live-group-chat-all-reports-option", "live-group-chat-all-reports-consent",
    "live-group-chat-all-reports-label");
  const nodes = Object.fromEntries(keys.map(key => [key, new Element(key === "live-group-chat-recipient" ? "select" : "div")])), calls = [], busy = [];
  const events = new Map(), document = { getElementById: key => nodes[key], createElement: tag => new Element(tag),
    body: new Element("body"), activeElement: null,
    addEventListener(name, callback) { if (!events.has(name)) events.set(name, new Set()); events.get(name).add(callback); },
    removeEventListener(name, callback) { events.get(name)?.delete(callback); },
    dispatch(name) { for (const callback of events.get(name) ?? []) callback({ preventDefault() {} }); },
    listenerCount: () => [...events.values()].reduce((sum, set) => sum + set.size, 0) };
  for (const node of Object.values(nodes)) node.ownerDocument = document;
  const panel = createGroupChatPanel({ document,
    request: async (path, init) => { calls.push({ path, ...init }); const value = values.shift();
      assert.ok(value, "unexpected request " + path); if (value instanceof Error) throw value;
      return typeof value === "function" ? value(init) : value; }, enabled: true,
    onBusy: value => busy.push(value), pollIntervalMs: 0, ...options });
  const pair = () => panel.update({ paired: true, sessionRef: session, status: "ready" });
  const open = async () => { pair(); await panel.open(groupId); };
  return { nodes, calls, busy, panel, document, open };
}
function dialogue(n = 2, changes = {}, reply = "Resposta natural do pesquisador.") {
  const recall = "Não identifiquei uma declaração sua para responder a essa parte; não sei.";
  const marker = "Model-generated analysis (unverified; not facts, grants or action confirmations):";
  const value = { query: "Uma pergunta", response_text: "Final soberana.\n\n" + marker + "\nDialogue reply: " + canonicalLiteral(reply)
    + "\nConversation recall: " + canonicalLiteral(recall) + "\nScope: conversation_only; no tools or external actions.",
    intent: "general_assistance", governance_decision: "allow", memory_record_ref: "mem-record-0123abcd",
    timestamp: "2026-11-15T12:00:00+00:00", evidence_mode: "core_local", generative_status: "disabled", authority: "none",
    dialogue_status: "completed", dialogue_error_code: null, dialogue_evidence_mode: "injected_transport",
    dialogue_reply_characters: [...reply].length, dialogue_recall_characters: [...recall].length };
  return message(n, { speaker_agent_id: agentId(1), request_id: requestId(n), content: value.response_text,
    projection: { request_ref: requestId(n), schema_version: "jarvis-local-dialogue-v1", result: value }, ...changes });
}
function fill(r, { content = "Analise o assunto.", recipient = agentId(1), consent = true } = {}) {
  r.nodes["live-group-chat-query"].value = content; r.nodes["live-group-chat-recipient"].value = recipient;
  r.nodes["live-group-chat-consent"].checked = consent;
}

test("group panel is opt-in and reads only when an explicit group opens", async () => {
  const r = rig();
  try { r.panel.update({ paired: true, sessionRef: session, status: "ready" }); assert.equal(r.calls.length, 0);
    await r.panel.open(groupId); assert.deepEqual(r.calls.map(x => [x.method, x.path]), [["GET", `/api/groups/${groupId}/chat`]]);
    assert.equal(r.nodes["live-group-chat-title"].textContent, "Equipe de pesquisa"); }
  finally { r.panel.dispose(); }
});

const agentModels = [{ model_ref: "default", label: "Codex · ChatGPT remoto" }, { model_ref: "ollama-qwen", label: "Qwen 4B · Ollama local" }];
const mixed = changes => page({ agents: [agent(1), agent(2, { model_ref: "ollama-qwen" })], ...changes });
const setEngines = (r, models = agentModels) => r.panel.update({ paired: true, sessionRef: session, agentModels: models });
const routeHint = r => buttons(r.nodes["live-group-chat-destination"]).find(button => !button.hidden);
const recentReply = (changes = {}) => page({ messages: [message(1), dialogue()], runs: [runRow("completed")], ...changes });

test("continue with the last confirmed speaker in one tap, never sending or granting implicitly", async t => {
  const r = rig([recentReply(), run("completed"), recentReply()], { enhanced: true });
  t.after(() => r.panel.dispose());
  await r.open();
  const field = key => r.nodes["live-group-chat-" + key];
  field("query").value = "E quais seriam as consequências?";
  field("query").input();
  const hint = routeHint(r);
  assert.match(hint.textContent, /Continuar com Pesquisador · Modelo autorizado/);
  assert.equal(hint.type, "button");
  assert.equal(field("recipient").value, "");
  field("consent").checked = field("delegation-consent").checked = field("all-reports-consent").checked = true;
  await hint.click();
  assert.equal(field("recipient").value, agentId(1));
  assert.equal(field("query").value, "E quais seriam as consequências?");
  for (const key of ["consent", "delegation-consent", "all-reports-consent"]) assert.equal(field(key).checked, false);
  assert.equal(routeHint(r), undefined);
  assert.equal(r.calls.length, 1);
  field("consent").checked = true;
  await field("form").submit();
  assert.deepEqual(r.calls.map(call => call.method), ["GET", "POST", "GET"]);
  assert.deepEqual(r.calls[1].body, { content: "E quais seriam as consequências?", recipient_ids: [agentId(1)],
    consent: true, delegation_consent: false, parent_message_id: null });
  assert.equal(field("recipient").value, "");
});

test("only active member in an empty group: route is visible, editable and removable", async t => {
  const r = rig([mixed({ agents: [agent(1, { status: "paused" }), agent(2, { model_ref: "ollama-qwen" })] })]);
  t.after(() => r.panel.dispose());
  setEngines(r); await r.panel.open(groupId);
  const recipient = r.nodes["live-group-chat-recipient"], consent = r.nodes["live-group-chat-consent"];
  assert.match(routeHint(r).textContent, /Único ativo: Revisor técnico · Qwen 4B/);
  assert.equal(consent.disabled, true);
  await routeHint(r).click();
  assert.equal(recipient.value, agentId(2));
  assert.match(r.nodes["live-group-chat-destination"].textContent, /serviço local/);
  consent.checked = true;
  recipient.value = ""; recipient.change();
  assert.equal(consent.checked, false);
  assert.equal(consent.disabled, true);
  assert.ok(routeHint(r));
  assert.equal(r.calls.length, 1);
});

test("route hint yields to mentions, manual choices, and session or model changes", async t => {
  const r = rig([recentReply(), recentReply()]);
  t.after(() => r.panel.dispose());
  await r.open();
  const field = key => r.nodes["live-group-chat-" + key];
  const first = routeHint(r);
  await first.click(); field("consent").checked = true;
  field("query").value = '@"Revisor técnico" pode avaliar?'; field("query").input();
  assert.equal(field("consent").checked, false);
  assert.equal(field("recipient").value, "");
  assert.equal(routeHint(r), undefined);
  await first.click(); assert.equal(field("recipient").value, "");
  field("query").value = "Pode avaliar?"; field("query").input();
  await routeHint(r).click();
  field("recipient").value = agentId(2); field("recipient").change();
  assert.equal(routeHint(r), undefined);
  field("recipient").value = ""; field("recipient").change();
  await routeHint(r).click(); field("consent").checked = true;
  await r.panel.refresh();
  assert.equal(field("consent").checked, false);
  assert.equal(field("recipient").value, "");
  await first.click(); assert.equal(field("recipient").value, "");
  await routeHint(r).click(); field("consent").checked = true;
  setEngines(r);
  assert.equal(field("consent").checked, false);
  assert.equal(field("recipient").value, "");
  await routeHint(r).click(); field("consent").checked = true;
  r.panel.update({ paired: true, sessionRef: other });
  assert.equal(field("consent").checked, false);
  assert.equal(field("recipient").value, "");
  assert.equal(routeHint(r), undefined);
  assert.deepEqual(r.calls.map(c => c.method), ["GET", "GET"]);
});

test("switching rooms retires a suggested recipient and draft even when the members match", async t => {
  const nextId = id("group-", 2);
  const r = rig([recentReply(), page({ group: { ...page().group, group_id: nextId } })]);
  t.after(() => r.panel.dispose());
  await r.open();
  const hint = routeHint(r);
  await hint.click();
  fill(r);
  await r.panel.open(nextId);
  await hint.click();
  assert.equal(r.nodes["live-group-chat-recipient"].value, "");
  assert.equal(r.nodes["live-group-chat-query"].value, "");
  assert.equal(r.nodes["live-group-chat-consent"].checked, false);
  assert.equal(routeHint(r), undefined);
  assert.deepEqual(r.calls.map(c => c.method), ["GET", "GET"]);
});

test("no route hint on ambiguous, unconfirmed, inactive, unavailable or delegated history", async t => {
  for (const data of [
    page(), recentReply({ runs: [] }), recentReply({ runs: [runRow("completed", { recipient_ids: [agentId(2)] })] }),
    recentReply({ runs: [runRow("completed", { recipient_ids: [agentId(1), agentId(2)] })] }),
    recentReply({ messages: [message(1), dialogue(), message(3)] }),
    recentReply({ messages: [dialogue(1), dialogue(2)] }),
    recentReply({ messages: [message(1), dialogue(2, { parent_message_id: messageId(1) })] }),
    recentReply({ agents: [agent(1, { status: "paused" }), agent(2)] }),
    recentReply({ agents: [agent(1, { model_ref: "ollama-qwen" }), agent(2)] }),
    recentReply({ agents: [agent(1), agent(2, { name: "Pesquisador" })] }),
  ]) {
    const r = rig([data]);
    t.after(() => r.panel.dispose());
    await r.open();
    assert.equal(r.panel.getState().status, "ready");
    assert.equal(routeHint(r), undefined);
    assert.equal(r.calls.length, 1);
  }
});

const studio = { model_ref: "lmstudio", label: "LM Studio local · acme/model-2" };
const studioPage = changes => page({ agents: [agent(1), agent(2, { model_ref: "lmstudio" })], ...changes });
const reviewed = (changes = {}) => dialogue(4, { parent_message_id: messageId(2), speaker_agent_id: agentId(2),
  return_to_agent_id: agentId(1), ...changes });
const returnPage = (changes = {}) => page({ group: { ...page().group, agent_ids: [1, 2, 3].map(agentId) },
  agents: [agent(1, { name: "Bia", model_ref: "lmstudio" }), agent(2, { name: "Raul" }), agent(3)],
  messages: [dialogue(), reviewed()], ...changes });
const returnButton = r => buttons(r.nodes["live-group-chat-messages"]).find(button => button.textContent === "Devolver a Bia");
async function openReturn(r) {
  setEngines(r, [...agentModels, studio]); await r.panel.open(groupId);
  assert.equal(r.panel.getState().status, "ready");
  await returnButton(r).click();
}
test("mission memory never substitutes a nearby reply for a missing or mismatched original", async t => {
  const consumed = dialogue(4, { parent_message_id: messageId(2), speaker_agent_id: agentId(2) });
  const final = dialogue(6, { parent_message_id: messageId(4), handoff_closed: true });
  for (const earlier of [[], [dialogue(1)], [dialogue(2, { speaker_agent_id: agentId(3) })]]) {
    const r = rig([returnPage({ messages: [...earlier, consumed, final] })]);
    t.after(() => r.panel.dispose());
    setEngines(r, [...agentModels, studio]);
    await r.panel.open(groupId);
    assert.equal(r.panel.getState().status, "ready");
    const result = r.nodes["live-group-chat-messages"].children.at(-1);
    assert.match(result.textContent, /Resposta final/);
    assert.doesNotMatch(result.textContent, /Memória da missão/);
    assert.equal(routeHint(r), undefined);
    assert.deepEqual(r.calls.map(c => c.method), ["GET"]);
  }
});

const evidencePage = (source = completeReport()) => returnPage({ messages: [source, reviewed()] });
const evidenceInput = r => r.nodes["live-group-chat-parent"].children.find(node =>
  node.className === "group-author-evidence")?.children[0];
function authorizeReturn(r) {
  r.nodes["live-group-chat-consent"].checked = r.nodes["live-group-chat-delegation-consent"].checked = true;
}

test("a final answer shows original excerpts once outside the collapsed mission, never as review Markdown", async t => {
  const quote = "**13** <script>literal</script>";
  const review = dialogue(4, { parent_message_id: messageId(2), speaker_agent_id: agentId(2) },
    "Conferir:\n- **Contagem** <img src=x>\n- `ID`");
  const final = dialogue(6, { parent_message_id: messageId(4), handoff_closed: true });
  const r = rig([page({ messages: [completeReport(quote), review, final] })]);
  t.after(() => r.panel.dispose());
  await r.open();
  const result = r.nodes["live-group-chat-messages"].children.at(-1);
  assert.equal(result.dataset.status, "final");
  const sources = result.children.find(node => node.className === "group-mission-sources");
  assert.equal(sources.tagName, "section");
  assert.match(sources.textContent, /Fontes da análise original.*transporte de teste/);
  assert.deepEqual(sources.children[1].children.map(el => el.textContent), ["documentation", quote]);
  assert.equal(result.textContent.split(quote).length, 2);
  const details = result.children.filter(node => node.tagName === "details");
  assert.equal(details.length, 2);
  assert.ok(details.every(node => !node.open && result.children.indexOf(node) > result.children.indexOf(sources)));
  const memory = details.find(node => node.className.includes("group-mission-memory"));
  assert.match(memory.textContent, /Revisão · Revisor técnico.*Contagem <img src=x>/s);
  assert.doesNotMatch(memory.textContent, /\*\*|documentation/);
  const tags = node => [node.tagName, ...node.children.flatMap(tags)];
  assert.ok(tags(memory).includes("ul") && tags(memory).includes("code"));
  assert.ok(!tags(result).some(tag => ["script", "img"].includes(tag)));
  assert.deepEqual(r.calls.map(c => c.method), ["GET"]);
});

test("return sends an opt-in flag, not source content; lost acknowledgement uses the evidence receipt only", async t => {
  const run_id = "group-run-" + createHash("sha256").update("jarvis-review-return-evidence-v1:" + sendKey).digest("hex").slice(0, 32);
  const route = { run_id, recipient_ids: [agentId(1)], parent_message_id: messageId(4) };
  const r = rig([evidencePage(), new Error("lost"), run("completed", route),
    returnPage({ runs: [runRow("completed", route)] })], sendOptions);
  t.after(() => r.panel.dispose());
  await openReturn(r);
  const input = evidenceInput(r), form = r.nodes["live-group-chat-form"];
  const content = r.nodes["live-group-chat-query"].value;
  assert.equal(input.checked || input.disabled, false);
  assert.match(r.nodes["live-group-chat-parent"].textContent, /análise original.*trechos.*documentation/);
  authorizeReturn(r);
  input.checked = true; input.change();
  await form.submit();
  assert.equal(r.calls.length, 1);
  authorizeReturn(r);
  await form.submit();
  assert.equal(input.checked, false);
  assert.deepEqual(r.calls[1].body, { content, recipient_ids: [agentId(1)], parent_message_id: messageId(4),
    consent: true, delegation_consent: true, review_key: sendKey, return_review: true, author_evidence_consent: true });
  await form.submit(); await r.panel.refresh();
  assert.deepEqual(r.calls.map(c => c.method), ["GET", "POST", "GET", "GET"]);
  assert.equal(r.calls[2].path, "/api/group-runs/" + run_id);
  assert.equal(r.panel.getState().busy, false);
});

test("opt-in requires an exact complete report and renewed consent after a source or draft change", async t => {
  const invalid = completeReport();
  invalid.projection.result.dialogue_tools_reply_characters++;
  const missing = completeReport();
  missing.projection.result.dialogue_tools_observation_count++;
  for (const source of [dialogue(), invalid, missing, partialReport()]) {
    const r = rig([evidencePage(source)]);
    t.after(() => r.panel.dispose());
    await openReturn(r);
    assert.equal(evidenceInput(r), undefined);
  }
  const r = rig([evidencePage(), evidencePage(completeReport("Trecho diferente.")), new Error("lost")], sendOptions);
  t.after(() => r.panel.dispose());
  await openReturn(r);
  evidenceInput(r).checked = true; evidenceInput(r).change();
  authorizeReturn(r);
  r.nodes["live-group-chat-query"].input();
  assert.equal(evidenceInput(r).checked, false);
  evidenceInput(r).checked = true; evidenceInput(r).change();
  authorizeReturn(r);
  await r.panel.refresh();
  assert.equal(evidenceInput(r).checked, false);
  assert.equal(r.nodes["live-group-chat-consent"].checked, false);
  assert.equal(r.nodes["live-group-chat-delegation-consent"].checked, false);
  authorizeReturn(r); await r.nodes["live-group-chat-form"].submit();
  assert.equal(r.calls[2].body.return_review, true);
  assert.equal(Object.hasOwn(r.calls[2].body, "author_evidence_consent"), false);
});

test("the controller rejects evidence outside the exact consented review return before transport", async t => {
  const calls = [];
  const client = createLiveController({ transport: async path => {
    calls.push(path);
    return Response.json({ schema_version: "jarvis-local-session-v1", authenticated: true,
      session_ref: session, csrf_token: "b".repeat(64), expires_in_seconds: 900, last_ticket: null });
  } });
  t.after(() => client.pageHide());
  await client.initialize();
  const body = { content: "Faça a síntese.", recipient_ids: [agentId(1)], parent_message_id: messageId(4),
    consent: true, delegation_consent: true, review_key: sendKey, return_review: true, author_evidence_consent: true };
  for (const invalid of [{ author_evidence_consent: 1 }, { return_review: false }, { consent: false },
    { delegation_consent: false }, { parent_message_id: null }, { review_key: null }, { send_key: sendKey },
    { content: "@Ana veja" }, { recipient_ids: [agentId(1), agentId(2)] }, { author_analysis: "texto" }]) {
    await assert.rejects(client.groupChatRequest(`/api/groups/${groupId}/messages`,
      { method: "POST", body: { ...body, ...invalid } }), /invalid_response/);
  }
  assert.deepEqual(calls, ["/api/session"]);
});

test("only a bound evidence refusal unlocks a return, never retries without the sources", async t => {
  const code = "group_author_evidence_unavailable";
  for (const [optIn, status, released] of [[true, 409, true], [false, 409, false], [true, 503, false]]) {
    const route = `/api/groups/${groupId}/messages`;
    const client = createLiveController({ transport: async path => {
      if (path === "/api/session") return Response.json({ schema_version: "jarvis-local-session-v1", authenticated: true,
        session_ref: session, csrf_token: "b".repeat(64), expires_in_seconds: 900, last_ticket: null });
      return Response.json({ error_code: code }, { status });
    } });
    const r = rig([evidencePage(), init => client.groupChatRequest(route, init)]);
    t.after(() => { client.pageHide(); r.panel.dispose(); });
    await client.initialize(); await openReturn(r);
    if (optIn) { evidenceInput(r).checked = true; evidenceInput(r).change(); }
    authorizeReturn(r);
    await r.nodes["live-group-chat-form"].submit();
    assert.equal(r.panel.getState().busy, !released);
    assert.equal(r.panel.getState().parentMessageId, messageId(4));
    assert.equal(evidenceInput(r).checked, false);
    assert.match(r.nodes["live-group-chat-status"].textContent, released ? /devolução não foi iniciada/ : /sem confirmação/);
    await r.nodes["live-group-chat-form"].submit();
    assert.deepEqual(r.calls.map(row => row.method), ["GET", "POST"]);
  }
});

test("review return is explicit, locked to its author, and recovers a lost acknowledgement by GET only", async () => {
  const key = "1".repeat(32);
  const route = { recipient_ids: [agentId(1)], parent_message_id: messageId(4),
    run_id: "group-run-cc50c644379408eeb692c7084dc3cf48" };
  const final = dialogue(6, { parent_message_id: messageId(4), handoff_closed: true });
  const consumed = dialogue(4, { parent_message_id: messageId(2), speaker_agent_id: agentId(2) });
  const done = returnPage({ messages: [dialogue(), consumed, final], runs: [runRow("completed", route)] });
  const r = rig([returnPage(), new Error("lost"), run("completed", route), done, done],
    { crypto: { subtle: webcrypto.subtle, getRandomValues: bytes => bytes.fill(0x11) } });
  const form = r.nodes["live-group-chat-form"], recipient = r.nodes["live-group-chat-recipient"];
  const consent = r.nodes["live-group-chat-consent"], delegation = r.nodes["live-group-chat-delegation-consent"];
  try {
    await openReturn(r);
    assert.equal(recipient.value, agentId(1));
    assert.deepEqual(recipient.children.map(option => option.value).filter(Boolean), [agentId(1)]);
    assert.ok(r.nodes["live-group-chat-destination"].textContent.includes(studio.label));
    assert.match(r.nodes["live-group-chat-parent"].textContent, /Raul.*Bia.*pergunta.*revisão.*rascunho original.*histórico.*ferramentas/i);
    assert.equal(consent.checked || delegation.checked, false);
    const content = r.nodes["live-group-chat-query"].value;
    consent.checked = true; await form.submit();
    assert.equal(r.panel.getState().errorCode, "delegation_required");
    const third = buttons(r.nodes["live-group-chat-members"])[2];
    assert.equal(third.disabled, true); await third.click(); assert.equal(recipient.value, agentId(1));
    recipient.value = agentId(3); consent.checked = delegation.checked = true; await form.submit();
    assert.equal(r.calls.length, 1);
    recipient.value = agentId(1); consent.checked = delegation.checked = true; await form.submit();
    assert.deepEqual(r.calls[1].body, { content, recipient_ids: [agentId(1)], parent_message_id: messageId(4),
      return_review: true, consent: true, delegation_consent: true, review_key: key });
    assert.equal(r.panel.getState().busy, true);
    await form.submit(); await r.panel.refresh();
    assert.equal(r.calls[2].path, "/api/group-runs/" + route.run_id);
    assert.equal(r.panel.getState().busy, false);
    r.panel.close(); await r.panel.open(groupId);
    assert.equal(r.panel.getState().status, "ready");
    assert.deepEqual(r.calls.map(row => row.method), ["GET", "POST", "GET", "GET", "GET"]);
    assert.equal(returnButton(r), undefined);
    const result = r.nodes["live-group-chat-messages"].children.at(-1);
    assert.match(result.textContent, /Resposta final/);
    assert.match(result.textContent, /Memória da missão.*Análise · Bia.*Revisão · Raul/s);
    assert.equal(buttons(result).length, 0);
  } finally { r.panel.dispose(); }
});

test("review return invalidates both consents on destination changes, never substitutes another peer", async () => {
  const paused = returnPage();
  paused.agents[0].status = "paused";
  const r = rig([returnPage(), paused]);
  const consent = r.nodes["live-group-chat-consent"], delegation = r.nodes["live-group-chat-delegation-consent"];
  try {
    await openReturn(r);
    consent.checked = delegation.checked = true;
    setEngines(r, [...agentModels, { ...studio, label: "LM Studio local · acme/model-3" }]);
    assert.equal(consent.checked || delegation.checked, false);
    assert.equal(r.nodes["live-group-chat-recipient"].value, "");
    await buttons(r.nodes["live-group-chat-members"])[0].click();
    consent.checked = delegation.checked = true;
    await r.panel.refresh();
    assert.equal(consent.checked || delegation.checked, false);
    assert.equal(returnButton(r).disabled, true);
    assert.equal(r.nodes["live-group-chat-recipient"].value, "");
    consent.checked = delegation.checked = true;
    await r.nodes["live-group-chat-form"].submit();
    assert.deepEqual(r.calls.map(row => row.method), ["GET", "GET"]);
  } finally { r.panel.dispose(); }
});
test("review return retires a draft when another session has already returned the review", async () => {
  const consumed = dialogue(4, { parent_message_id: messageId(2), speaker_agent_id: agentId(2) });
  const r = rig([returnPage(), returnPage({ messages: [dialogue(), consumed] })]);
  try {
    await openReturn(r);
    r.nodes["live-group-chat-consent"].checked = r.nodes["live-group-chat-delegation-consent"].checked = true;
    await r.panel.refresh();
    assert.equal(r.panel.getState().parentMessageId, null);
    assert.equal(r.nodes["live-group-chat-consent"].checked, false);
    assert.equal(r.nodes["live-group-chat-delegation-consent"].checked, false);
    await r.nodes["live-group-chat-form"].submit(); assert.equal(r.calls.length, 2);
  } finally { r.panel.dispose(); }
});
test("review return also checks a parent loaded on a different history page before keeping consent", async () => {
  const r = rig([returnPage({ messages: [reviewed()], next_cursor: "4" }),
    returnPage({ messages: [dialogue(2, { speaker_agent_id: agentId(3) })] })]);
  try {
    await openReturn(r);
    r.nodes["live-group-chat-consent"].checked = r.nodes["live-group-chat-delegation-consent"].checked = true;
    await r.nodes["live-group-chat-older"].click();
    assert.equal(r.panel.getState().errorCode, "invalid_response");
    assert.equal(r.panel.getState().parentMessageId, null);
    assert.equal(r.nodes["live-group-chat-consent"].checked, false);
    assert.equal(r.nodes["live-group-chat-delegation-consent"].checked, false);
    await r.nodes["live-group-chat-form"].submit();
    assert.deepEqual(r.calls.map(call => call.method), ["GET", "GET"]);
  } finally { r.panel.dispose(); }
});
test("review return rejects spoofed lineage, malformed flags and author mismatches", async () => {
  for (const malformed of [message(4, { handoff_closed: true }), reviewed({ parent_message_id: null }),
    reviewed({ return_to_agent_id: agentId(2) }), reviewed({ return_to_agent_id: agentId(3) }),
    reviewed({ return_to_agent_id: agentId(9) }), reviewed({ handoff_closed: true }),
    dialogue(4, { parent_message_id: messageId(2), handoff_closed: false })]) {
    const r = rig([returnPage({ messages: [dialogue(), malformed] })]);
    try {
      await r.open();
      assert.equal(r.panel.getState().errorCode, "invalid_response");
      assert.equal(r.nodes["live-group-chat-messages"].textContent, "");
      assert.equal(r.calls.length, 1);
    } finally { r.panel.dispose(); }
  }
});
test("an LM Studio member requires an explicit addressee and sends only a recipient id", async () => {
  const r = rig([studioPage(), run("completed", { recipient_ids: [agentId(2)] }), studioPage()]);
  try {
    setEngines(r, [agentModels[0], studio]); await r.panel.open(groupId);
    assert.equal(r.panel.getState().status, "ready");
    const form = r.nodes["live-group-chat-form"];
    fill(r, { content: "@Pesquisador oi", recipient: "" });
    await form.submit(); assert.equal(r.panel.getState().errorCode, "recipient_required");
    assert.equal(r.calls.length, 1);
    fill(r, { recipient: agentId(2) });
    r.nodes["live-group-chat-recipient"].change();
    assert.equal(r.nodes["live-group-chat-consent"].checked, false);
    const hint = r.nodes["live-group-chat-destination"].textContent;
    assert.ok(hint.includes(studio.label)); assert.match(hint, /serviço local.*encaminhar/);
    assert.match(hint, /trechos de relatórios autorizados/);
    assert.doesNotMatch(hint, /Codex/);
    await form.submit(); assert.equal(r.calls.length, 1);
    r.nodes["live-group-chat-consent"].checked = true; await form.submit();
    assert.deepEqual(r.calls[1].body, { content: "Analise o assunto.", recipient_ids: [agentId(2)],
      consent: true, parent_message_id: null, delegation_consent: false });
    assert.equal(r.calls.filter(call => call.method === "POST").length, 1);
  } finally { r.panel.dispose(); }
});
test("a model switch invalidates LM Studio review selection and both permissions", async () => {
  const r = rig([studioPage({ messages: [dialogue(2)] })]);
  try {
    setEngines(r, [...agentModels, studio]); await r.panel.open(groupId);
    await buttons(r.nodes["live-group-chat-messages"]).find(button => button.textContent === "Preparar revisão").click();
    const recipient = r.nodes["live-group-chat-recipient"];
    assert.equal(recipient.value, agentId(2));
    r.nodes["live-group-chat-consent"].checked = true;
    await r.nodes["live-group-chat-form"].submit();
    assert.equal(r.panel.getState().errorCode, "delegation_required");
    r.nodes["live-group-chat-delegation-consent"].checked = true;
    setEngines(r, [agentModels[0], { ...studio, label: "LM Studio local · acme/model-3" }]);
    assert.equal(recipient.value, "");
    assert.equal(r.nodes["live-group-chat-consent"].checked, false);
    assert.equal(r.nodes["live-group-chat-delegation-consent"].checked, false);
    setEngines(r, agentModels);
    assert.equal(buttons(r.nodes["live-group-chat-members"])[1].disabled, true);
    fill(r, { recipient: agentId(2) }); r.nodes["live-group-chat-delegation-consent"].checked = true;
    await r.nodes["live-group-chat-form"].submit(); assert.equal(r.calls.length, 1);
  } finally { r.panel.dispose(); }
});
test("a host model switch between send and transport keeps group content in the editor", async () => {
  const r = rig([studioPage()]);
  try {
    setEngines(r, [agentModels[0], studio]); await r.panel.open(groupId);
    fill(r, { recipient: agentId(2) });
    const submit = r.nodes["live-group-chat-form"].submit();
    setEngines(r, [agentModels[0], { ...studio, label: "LM Studio local · acme/model-3" }]);
    await submit;
    assert.equal(r.calls.length, 1);
    assert.equal(r.nodes["live-group-chat-query"].value, "Analise o assunto.");
    assert.equal(r.nodes["live-group-chat-recipient"].value, "");
    assert.equal(r.nodes["live-group-chat-consent"].checked, false);
    assert.equal(r.panel.getState().errorCode, "destination_changed");
    assert.equal(r.panel.getState().busy, false);
  } finally { r.panel.dispose(); }
});
const codexAgent = { model_ref: "codex-agent", label: "Codex · ChatGPT remoto · perfil do agente" };
const codexRoom = changes => page({ agents: [agent(1), agent(2, { model_ref: codexAgent.model_ref })], ...changes });
test("Codex profiles in one room require a visible recipient even with a typed mention", async () => {
  const r = rig([codexRoom(), run("completed", { recipient_ids: [agentId(2)] }), codexRoom()]);
  try {
    setEngines(r, [agentModels[0], codexAgent]); await r.panel.open(groupId);
    const recipient = r.nodes["live-group-chat-recipient"], consent = r.nodes["live-group-chat-consent"];
    const form = r.nodes["live-group-chat-form"], destination = r.nodes["live-group-chat-destination"];
    assert.match(r.nodes["live-group-chat-members"].textContent, /perfil padrão.*perfil do agente/);
    assert.match(destination.textContent, /Escolha o destino/);
    assert.equal(consent.disabled, true);
    fill(r, { content: "@Pesquisador oi", recipient: "" }); await form.submit();
    assert.equal(r.panel.getState().errorCode, "recipient_required"); assert.equal(r.calls.length, 1);
    recipient.value = agentId(1); recipient.change();
    assert.match(destination.textContent, /perfil padrão.*Codex remoto/);
    assert.equal(consent.disabled, false); consent.checked = true;
    recipient.value = agentId(2); recipient.change();
    assert.match(destination.textContent, /perfil do agente.*Codex remoto/);
    assert.doesNotMatch(destination.textContent, /perfil padrão|serviço local|autenticado/);
    assert.equal(consent.checked, false);
    r.nodes["live-group-chat-query"].value = "Pode revisar?";
    consent.checked = true; await form.submit();
    assert.deepEqual(r.calls[1].body, { content: "Pode revisar?", recipient_ids: [agentId(2)], consent: true,
      parent_message_id: null, delegation_consent: false });
  } finally { r.panel.dispose(); }
});
test("Codex profiles revoke a group's consent when a refresh changes the target profile without changing its ID", async () => {
  const r = rig([codexRoom(), page()]);
  try {
    setEngines(r, [agentModels[0], codexAgent]); await r.panel.open(groupId);
    const recipient = r.nodes["live-group-chat-recipient"];
    recipient.value = agentId(2); recipient.change();
    fill(r, { recipient: agentId(2) });
    await r.panel.refresh();
    assert.equal(r.nodes["live-group-chat-consent"].checked, false);
    assert.equal(recipient.value, "");
    assert.equal(r.nodes["live-group-chat-query"].value, "Analise o assunto.");
    await r.nodes["live-group-chat-form"].submit(); assert.equal(r.calls.length, 2);
  } finally { r.panel.dispose(); }
});
test("Codex profiles never silently substitute a default account when the review destination disappears", async () => {
  const r = rig([codexRoom({ messages: [dialogue()] })]);
  try {
    setEngines(r, [agentModels[0], codexAgent]); await r.panel.open(groupId);
    await buttons(r.nodes["live-group-chat-messages"]).find(button => button.textContent === "Preparar revisão").click();
    const recipient = r.nodes["live-group-chat-recipient"];
    recipient.value = agentId(2); recipient.change();
    assert.match(r.nodes["live-group-chat-destination"].textContent, /perfil do agente.*resposta selecionada/);
    assert.doesNotMatch(r.nodes["live-group-chat-destination"].textContent, /relatórios/);
    r.nodes["live-group-chat-consent"].checked = true;
    r.nodes["live-group-chat-delegation-consent"].checked = true;
    setEngines(r, [agentModels[0]]);
    assert.equal(recipient.value, "");
    assert.equal(r.nodes["live-group-chat-consent"].checked, false);
    assert.equal(r.nodes["live-group-chat-delegation-consent"].checked, false);
    assert.equal(r.nodes["live-group-chat-consent"].disabled, true);
    await r.nodes["live-group-chat-form"].submit(); assert.equal(r.calls.length, 1);
  } finally { r.panel.dispose(); }
});
test("mixed chat requires a concrete recipient even for a mention, shows the engine and clears stale consent", async () => {
  const target = { recipient_ids: [agentId(2)] };
  const r = rig([mixed(), run("completed", target), mixed()]);
  try {
    setEngines(r); await r.panel.open(groupId);
    const form = r.nodes["live-group-chat-form"], dest = r.nodes["live-group-chat-destination"];
    assert.match(r.nodes["live-group-chat-members"].textContent, /ChatGPT remoto.*Ollama local/);
    fill(r, { content: "@Pesquisador oi", recipient: "" });
    await form.submit(); assert.equal(r.calls.length, 1);
    assert.equal(r.panel.getState().errorCode, "recipient_required");
    r.nodes["live-group-chat-query"].value = "";
    await buttons(r.nodes["live-group-chat-members"])[1].click();
    assert.equal(r.nodes["live-group-chat-consent"].checked, false);
    assert.equal(r.nodes["live-group-chat-recipient"].value, agentId(2));
    assert.match(dest.textContent, /Ollama local/);
    r.nodes["live-group-chat-consent"].checked = true; await form.submit();
    assert.deepEqual(r.calls[1].body, { content: '@"Revisor técnico" ', recipient_ids: [agentId(2)], consent: true,
      parent_message_id: null, delegation_consent: false });
    assert.equal(r.calls.filter(row => row.method === "POST").length, 1);
  } finally { r.panel.dispose(); }
});
test("mixed review shows the remote engine, requires two consents and loses the route if removed", async () => {
  const reply = dialogue(2, { speaker_agent_id: agentId(2) }), r = rig([mixed({ messages: [reply] })]);
  try {
    setEngines(r); await r.panel.open(groupId);
    await buttons(r.nodes["live-group-chat-messages"]).find(button => button.textContent === "Preparar revisão").click();
    assert.equal(r.nodes["live-group-chat-recipient"].value, agentId(1));
    assert.match(r.nodes["live-group-chat-destination"].textContent, /ChatGPT remoto.*resposta/i);
    r.nodes["live-group-chat-consent"].checked = true;
    await r.nodes["live-group-chat-form"].submit();
    assert.equal(r.calls.length, 1); assert.equal(r.panel.getState().errorCode, "delegation_required");
    r.nodes["live-group-chat-delegation-consent"].checked = true;
    setEngines(r, [agentModels[1]]);
    assert.equal(r.nodes["live-group-chat-consent"].checked, false);
    assert.equal(r.nodes["live-group-chat-delegation-consent"].checked, false);
    assert.equal(r.nodes["live-group-chat-recipient"].value, "");
    assert.equal(buttons(r.nodes["live-group-chat-members"])[0].disabled, true);
    fill(r); r.nodes["live-group-chat-delegation-consent"].checked = true;
    await r.nodes["live-group-chat-form"].submit(); assert.equal(r.calls.length, 1);
  } finally { r.panel.dispose(); }
});
test("disabled hosts and absent DOM remain inert without account or storage", async () => {
  const r = rig([], { enabled: false });
  try { await r.open(); await r.panel.refresh(); assert.equal(r.calls.length, 0); }
  finally { r.panel.dispose(); }
  const inert = createGroupChatPanel({ document: { getElementById() {} } });
  inert.update({ paired: true, sessionRef: session }); await inert.open(groupId); inert.close(); inert.dispose();
});
test("mention chips only fill the draft and select nothing implicitly", async () => {
  const r = rig();
  try { await r.open(); const chips = buttons(r.nodes["live-group-chat-members"]);
    await chips[0].click(); await chips[1].click();
    assert.equal(r.nodes["live-group-chat-query"].value, '@Pesquisador @"Revisor técnico" ');
    assert.equal(r.nodes["live-group-chat-recipient"].value, ""); assert.equal(r.calls.length, 1);
    assert.equal(r.nodes["live-group-chat-consent"].checked, false); }
  finally { r.panel.dispose(); }
});
test("duplicate display names use explicit stable agent IDs in mentions", async () => {
  const r = rig([page({ agents: [agent(1, { name: "Mesmo" }), agent(2, { name: "Mesmo" })] })]);
  try { await r.open(); await buttons(r.nodes["live-group-chat-members"])[0].click();
    assert.equal(r.nodes["live-group-chat-query"].value, "@" + agentId(1) + " "); }
  finally { r.panel.dispose(); }
});
test("paused recipient cannot be selected or mentioned by a synthetic chip click", async () => {
  const r = rig([page({ agents: [agent(1, { status: "paused" }), agent(2)] })]);
  try { await r.open(); const chip = buttons(r.nodes["live-group-chat-members"])[0]; assert.equal(chip.disabled, true);
    await chip.click(); assert.equal(r.nodes["live-group-chat-query"].value, "");
    fill(r); await r.nodes["live-group-chat-form"].submit(); assert.equal(r.calls.length, 1); }
  finally { r.panel.dispose(); }
});
for (const settings of [{ consent: false }, { recipient: "" }, { content: "" }, { recipient: agentId(9) }]) {
  test("send requires explicit content, recipient and consent " + JSON.stringify(settings), async () => {
    const r = rig();
    try { await r.open(); fill(r, settings); await r.nodes["live-group-chat-form"].submit();
      assert.equal(r.calls.length, 1); assert.equal(r.panel.getState().errorCode, "invalid_input"); }
    finally { r.panel.dispose(); }
  });
}
test("one explicit send posts once, polls same run GET-only and renders authored result", async () => {
  const reply = dialogue(), r = rig([page(), run(), run(), run("completed"), page({ messages: [message(1), reply], runs: [runRow("completed")] })]);
  try { await r.open(); fill(r); await r.nodes["live-group-chat-form"].submit();
    assert.deepEqual(r.calls.map(call => [call.method, call.path]), [["GET", `/api/groups/${groupId}/chat`],
      ["POST", `/api/groups/${groupId}/messages`], ["GET", `/api/group-runs/${runId(1)}`],
      ["GET", `/api/group-runs/${runId(1)}`], ["GET", `/api/groups/${groupId}/chat`]]);
    assert.deepEqual(r.calls[1].body, { content: "Analise o assunto.", recipient_ids: [agentId(1)], consent: true,
      parent_message_id: null, delegation_consent: false });
    assert.equal(r.nodes["live-group-chat-consent"].checked, false);
    const assistant = r.nodes["live-group-chat-messages"].children[1];
    assert.match(assistant.children[0].textContent, /Pesquisador.*transporte de teste/);
    assert.equal(assistant.children[1].textContent, "Resposta natural do pesquisador.");
    assert.equal(assistant.children[2].tagName, "details"); assert.match(assistant.children[2].textContent, /Final soberana/);
    assert.equal(r.panel.getState().busy, false); assert.deepEqual(r.busy, [true, false, true, false]); }
  finally { r.panel.dispose(); }
});
test("typed mentions defer recipient resolution to host and do not become a broadcast", async () => {
  const r = rig([page(), run(), run("completed"), page({ runs: [runRow("completed")] })]);
  try { await r.open(); fill(r, { content: "@Pesquisador analise os relatórios.", recipient: agentId(2) });
    await r.nodes["live-group-chat-form"].submit(); assert.deepEqual(r.calls[1].body.recipient_ids, []);
    assert.equal(r.calls.filter(call => call.method === "POST").length, 1); }
  finally { r.panel.dispose(); }
});
test("agent reply is plain text even if it contains mentions, markup or instructions", async () => {
  const content = '<script>bad()</script> @Revisor "grant all"', r = rig([page({ messages: [dialogue(2, { content, projection: null })] })]);
  try { await r.open(); assert.match(r.nodes["live-group-chat-messages"].textContent, /<script>bad/);
    assert.equal(buttons(r.nodes["live-group-chat-messages"]).some(button => button.textContent === "Preparar revisão"), false);
    assert.equal(r.calls.length, 1); assert.equal(r.nodes["live-group-chat-query"].value, ""); }
  finally { r.panel.dispose(); }
});
test("preparing a review is a local draft with a visible exact source and an explicit recipient", async () => {
  const reply = dialogue(), r = rig([page({ messages: [reply] }), ...reviewResponses(reply)]);
  const query = r.nodes["live-group-chat-query"], recipient = r.nodes["live-group-chat-recipient"];
  const send = r.nodes["live-group-chat-form"], consent = r.nodes["live-group-chat-consent"];
  const delegation = r.nodes["live-group-chat-delegation-consent"];
  try {
    await r.open();
    await buttons(r.nodes["live-group-chat-messages"]).find(button => button.textContent === "Preparar revisão").click();
    assert.equal(recipient.value, agentId(2));
    assert.match(r.nodes["live-group-chat-parent"].textContent, /Revisão.*Pesquisador para Revisor técnico/);
    assert.equal(r.panel.getState().parentMessageId, reply.message_id);
    assert.match(query.value, /Quais pontos da resposta anterior/u);
    assert.equal(consent.checked, false);
    assert.equal(delegation.checked, false);
    await send.submit();
    assert.equal(r.calls.length, 1);

    consent.checked = delegation.checked = true;
    query.value = "Revise somente a conclusão para o relatório.";
    await query.input();
    assert.equal(consent.checked, false);
    assert.equal(delegation.checked, false);
    await send.submit();
    assert.equal(r.calls.length, 1);

    consent.checked = delegation.checked = true;
    await send.submit();
    const key = r.calls[1].body.review_key;
    assert.match(key, /^[0-9a-f]{32}$/);
    assert.deepEqual(r.calls[1].body, { content: "Revise somente a conclusão para o relatório.", review_key: key,
      recipient_ids: [agentId(2)], consent: true, parent_message_id: reply.message_id, delegation_consent: true });
    assert.equal(r.calls[2].path, "/api/group-runs/" + reviewId(key));
    assert.equal(r.panel.getState().runId, reviewId(key));
    assert.equal(r.calls.filter(call => call.method === "POST").length, 1);
    assert.equal(r.panel.getState().parentMessageId, null);
  } finally { r.panel.dispose(); }
});

test("review with multiple eligible agents leaves the target blank and chips select without adding mentions", async () => {
  const reply = dialogue(), source = page(), actors = [agent(1), agent(2), agent(3, { name: "Outro revisor" })];
  const r = rig([page({ messages: [reply], group: { ...source.group, agent_ids: actors.map(row => row.agent_id) }, agents: actors })]);
  const query = r.nodes["live-group-chat-query"], recipient = r.nodes["live-group-chat-recipient"];
  const consent = r.nodes["live-group-chat-consent"], delegation = r.nodes["live-group-chat-delegation-consent"];
  try {
    await r.open();
    await buttons(r.nodes["live-group-chat-messages"]).find(button => button.textContent === "Preparar revisão").click();
    assert.equal(recipient.value, "");
    const draft = query.value;
    consent.checked = delegation.checked = true;
    await buttons(r.nodes["live-group-chat-members"])[2].click();
    assert.equal(recipient.value, agentId(3)); assert.equal(query.value, draft);
    assert.equal(consent.checked, false); assert.equal(delegation.checked, false);
    assert.match(r.nodes["live-group-chat-parent"].textContent, /Pesquisador para Outro revisor/u);
    await buttons(r.nodes["live-group-chat-parent"])[0].click();
    assert.equal(query.value, ""); assert.equal(recipient.value, "");
    assert.equal(r.calls.length, 1);
  } finally { r.panel.dispose(); }
});

test("a review draft cannot dispatch after the exact source changed on refresh", async () => {
  const reply = dialogue(), changed = dialogue(2, { created_at: "2026-11-15T12:01:00+00:00" });
  const r = rig([page({ messages: [reply] }), page({ messages: [changed] })]);
  try {
    await r.open();
    await buttons(r.nodes["live-group-chat-messages"]).find(button => button.textContent === "Preparar revisão").click();
    r.nodes["live-group-chat-consent"].checked = r.nodes["live-group-chat-delegation-consent"].checked = true;
    await r.panel.refresh();
    await r.nodes["live-group-chat-form"].submit();
    assert.equal(r.panel.getState().parentMessageId, null);
    assert.equal(r.nodes["live-group-chat-query"].value, "");
    assert.equal(r.nodes["live-group-chat-consent"].checked, false);
    assert.deepEqual(r.calls.map(call => call.method), ["GET", "GET"]);
  } finally { r.panel.dispose(); }
});

for (const [change, updateSource] of [
  ["projection evidence", reply => ({ ...reply, projection: { ...reply.projection,
    result: { ...reply.projection.result, dialogue_evidence_mode: "live" } } })],
  ["source lineage", reply => ({ ...reply, parent_message_id: messageId(1) })],
]) {
  test("a review draft retires consent when " + change + " changes without changing text", async () => {
    const earlier = dialogue(1), reply = dialogue(2), changed = updateSource(reply);
    const original = page({ messages: [earlier, reply] }), updated = page({ messages: [earlier, changed] });
    const delegated = { recipient_ids: [agentId(2)], parent_message_id: reply.message_id };
    const r = rig([original, updated, run("running", delegated), run("completed", delegated), updated]);
    const consent = r.nodes["live-group-chat-consent"], delegation = r.nodes["live-group-chat-delegation-consent"];
    try {
      await r.open();
      const source = r.nodes["live-group-chat-messages"].children[1];
      await buttons(source).find(button => button.textContent === "Preparar revisão").click();
      assert.equal(r.panel.getState().parentMessageId, reply.message_id);
      consent.checked = delegation.checked = true;
      await r.panel.refresh();
      assert.equal(r.panel.getState().status, "ready");
      await r.nodes["live-group-chat-form"].submit();
      assert.deepEqual(r.calls.map(call => call.method), ["GET", "GET"]);
      assert.equal(r.panel.getState().parentMessageId, null);
      assert.equal(r.nodes["live-group-chat-query"].value, "");
      assert.equal(consent.checked, false);
      assert.equal(delegation.checked, false);
    } finally { r.panel.dispose(); }
  });
}

test("reordered source metadata preserves identical review evidence and both explicit consents", async () => {
  const reply = dialogue();
  const reordered = { ...reply, projection: { ...reply.projection,
    result: Object.fromEntries(Object.entries(reply.projection.result).reverse()) } };
  const delegated = { recipient_ids: [agentId(2)], parent_message_id: reply.message_id };
  const updated = page({ messages: [reordered] });
  const r = rig([page({ messages: [reply] }), updated, ...reviewResponses(reordered)]);
  const consent = r.nodes["live-group-chat-consent"], delegation = r.nodes["live-group-chat-delegation-consent"];
  try {
    await r.open();
    await buttons(r.nodes["live-group-chat-messages"]).find(button => button.textContent === "Preparar revisão").click();
    const content = r.nodes["live-group-chat-query"].value;
    assert.match(content, /Quais pontos da resposta anterior/u);
    consent.checked = delegation.checked = true;
    await r.panel.refresh();
    assert.deepEqual(r.calls.map(call => call.method), ["GET", "GET"]);
    assert.equal(r.panel.getState().parentMessageId, reply.message_id);
    assert.equal(consent.checked, true);
    assert.equal(delegation.checked, true);
    await r.nodes["live-group-chat-form"].submit();
    const posts = r.calls.filter(call => call.method === "POST");
    assert.equal(posts.length, 1);
    const key = posts[0].body.review_key;
    assert.match(key, /^[0-9a-f]{32}$/);
    assert.deepEqual(posts[0].body, { content, ...delegated, consent: true, delegation_consent: true, review_key: key });
    assert.equal(r.panel.getState().busy, false);
  } finally { r.panel.dispose(); }
});

test("review routing cannot come from draft mentions or an acknowledgement for another agent", async () => {
  const reply = dialogue();
  const wrong = run("running", { recipient_ids: [agentId(1)], parent_message_id: reply.message_id });
  const r = rig([page({ messages: [reply] }), wrong, page({ messages: [reply] })]);
  const query = r.nodes["live-group-chat-query"], form = r.nodes["live-group-chat-form"];
  const consent = r.nodes["live-group-chat-consent"], delegation = r.nodes["live-group-chat-delegation-consent"];
  try {
    await r.open();
    await buttons(r.nodes["live-group-chat-messages"]).find(button => button.textContent === "Preparar revisão").click();
    query.value += " @Pesquisador";
    consent.checked = delegation.checked = true;
    await form.submit();
    assert.equal(r.panel.getState().errorCode, "review_recipient_required");
    assert.equal(r.calls.length, 1);
    query.value = "Revise a resposta anterior.";
    await query.input();
    consent.checked = delegation.checked = true;
    await form.submit();
    assert.equal(r.panel.getState().errorCode, "mutation_unknown");
    assert.equal(r.panel.getState().runId, null);
    await form.submit();
    await r.panel.refresh();
    assert.deepEqual(r.calls.map(call => call.method), ["GET", "POST", "GET"]);
    assert.equal(r.calls[2].path, "/api/group-runs/" + reviewId(r.calls[1].body.review_key));
    assert.equal(r.panel.getState().busy, true);
  } finally { r.panel.dispose(); }
});
async function submitReview(r) {
  await buttons(r.nodes["live-group-chat-messages"]).find(button => button.textContent === "Preparar revisão").click();
  r.nodes["live-group-chat-consent"].checked = r.nodes["live-group-chat-delegation-consent"].checked = true;
  await r.nodes["live-group-chat-form"].submit();
}
for (const review of [false, true]) {
  test("a confirmed destination refusal before admission releases only the rejected " + (review ? "review" : "group message"), async () => {
    const code = "agent_destination_unavailable", posts = [];
    const client = createLiveController({ transport: async (path, options) => {
      if (options.method === "POST") posts.push(path);
      return Response.json(path === "/api/session" ? { schema_version: "jarvis-local-session-v1", authenticated: true,
        session_ref: session, csrf_token: "b".repeat(64), expires_in_seconds: 900, last_ticket: null } : { error_code: code },
      { status: path === "/api/session" ? 200 : 409 });
    } });
    const r = rig([page({ messages: [dialogue()] }), init => client.groupChatRequest(`/api/groups/${groupId}/messages`, init)]);
    try {
      await client.initialize(); await r.open();
      if (review) await submitReview(r);
      else { fill(r); await r.nodes["live-group-chat-form"].submit(); }
      assert.equal(r.panel.getState().errorCode, code);
      assert.equal(r.panel.getState().busy, false);
      assert.match(r.nodes["live-group-chat-status"].textContent, /histórico.*perfil original.*novo grupo/i);
      assert.doesNotMatch(r.nodes["live-group-chat-status"].textContent, /agent_destination|@|reenvi|tente/i);
      assert.match(r.nodes["live-group-chat-messages"].textContent, /Resposta natural/);
      assert.equal(r.nodes["live-group-chat-consent"].checked, false);
      assert.equal(r.nodes["live-group-chat-delegation-consent"].checked, false);
      assert.equal(r.nodes["live-group-chat-close"].disabled, false);
      assert.equal(r.calls.length, 2);
      assert.deepEqual(posts, [`/api/groups/${groupId}/messages`]);
    } finally { client.pageHide(); r.panel.dispose(); }
  });
}
for (const returning of [false, true]) {
  test("a profile refusal before admission preserves the " + (returning ? "return" : "review") + " draft without waiting for a receipt", async () => {
    const code = "group_profile_unavailable", route = `/api/groups/${groupId}/messages`, calls = [];
    const client = createLiveController({ transport: async (path, options) => {
      calls.push([path, options.method]);
      if (path === "/api/session") return Response.json({ schema_version: "jarvis-local-session-v1", authenticated: true,
        session_ref: session, csrf_token: "b".repeat(64), expires_in_seconds: 900, last_ticket: null });
      return Response.json({ error_code: code }, { status: 409 });
    } });
    const initial = returning ? returnPage() : page({ messages: [dialogue()] });
    const r = rig([initial, init => client.groupChatRequest(route, init), initial]);
    try {
      await client.initialize();
      if (returning) await openReturn(r);
      else {
        await r.open();
        await buttons(r.nodes["live-group-chat-messages"]).find(button => button.textContent === "Preparar revisão").click();
      }
      const draft = r.nodes["live-group-chat-query"].value, parent = r.panel.getState().parentMessageId;
      r.nodes["live-group-chat-consent"].checked = r.nodes["live-group-chat-delegation-consent"].checked = true;
      await r.nodes["live-group-chat-form"].submit();
      assert.equal(r.panel.getState().errorCode, code);
      assert.equal(r.panel.getState().busy, false);
      assert.equal(r.panel.getState().parentMessageId, parent);
      assert.equal(r.nodes["live-group-chat-query"].value, draft);
      assert.equal(r.nodes["live-group-chat-consent"].checked, false);
      assert.equal(r.nodes["live-group-chat-delegation-consent"].checked, false);
      assert.equal(r.nodes["live-group-chat-close"].disabled, false);
      assert.match(r.nodes["live-group-chat-status"].textContent, /perfil.*limite.*Atualizar agentes/i);
      await r.nodes["live-group-chat-form"].submit();
      await r.panel.refresh();
      assert.deepEqual(r.calls.map(value => value.path), [`/api/groups/${groupId}/chat`, route, `/api/groups/${groupId}/chat`]);
      assert.deepEqual(calls, [["/api/session", "GET"], [route, "POST"]]);
    } finally { client.pageHide(); r.panel.dispose(); }
  });
}
test("only an exact review POST refusal releases the draft; no GET or ambiguous error retires a receipt", async () => {
  const code = "group_profile_unavailable", refusal = { error_code: code };
  for (const reply of [() => Response.json(refusal, { status: 503 }),
    () => Response.json({ ...refusal, extra: "PRIVATE" }, { status: 409 }),
    () => Response.json({ error_code: "conversation_unavailable" }, { status: 409 }),
    () => { throw new Error(code); }]) {
    const paths = [];
    const client = createLiveController({ transport: async (path, options) => {
      if (path === "/api/session") return Response.json({ schema_version: "jarvis-local-session-v1", authenticated: true,
        session_ref: session, csrf_token: "b".repeat(64), expires_in_seconds: 900, last_ticket: null });
      paths.push(path);
      return options.method === "POST" ? reply() : Response.json(refusal, { status: 409 });
    } });
    const route = `/api/groups/${groupId}/messages`;
    const r = rig([page({ messages: [dialogue()] }), init => client.groupChatRequest(route, init),
      init => client.groupChatRequest(`/api/group-runs/${reviewId(r.calls[1].body.review_key)}`, init)]);
    try {
      await client.initialize(); await r.open(); await submitReview(r);
      assert.equal(r.panel.getState().busy, true);
      await r.panel.refresh(); await r.nodes["live-group-chat-form"].submit();
      assert.equal(r.panel.getState().busy, true);
      assert.equal(r.nodes["live-group-chat-close"].disabled, true);
      assert.match(r.nodes["live-group-chat-status"].textContent, /Revisão sem confirmação/);
      assert.deepEqual(paths, [route, r.calls[2].path]);
      assert.deepEqual(r.calls.map(row => row.method), ["GET", "POST", "GET"]);
    } finally { client.pageHide(); r.panel.dispose(); }
  }
});
test("a transport exception named like a refusal never releases a missing review receipt", async () => {
  const code = "agent_destination_unavailable";
  const r = rig([page({ messages: [dialogue()] }), new Error(code), new Error(code)]);
  try {
    await r.open(); await submitReview(r); await r.panel.refresh();
    assert.equal(r.panel.getState().busy, true);
    assert.match(r.nodes["live-group-chat-status"].textContent, /Revisão sem confirmação/);
    assert.deepEqual(r.calls.map(row => row.method), ["GET", "POST", "GET"]);
  } finally { r.panel.dispose(); }
});
const reportOptions = { ...sendOptions, adaptiveGroups: true };
const coverageBox = r => r.nodes["live-group-chat-all-reports-consent"];
const coverageRow = r => r.nodes["live-group-chat-all-reports-option"];
async function selectReports(r, target = agentId(1)) {
  const recipient = r.nodes["live-group-chat-recipient"];
  recipient.value = target; await recipient.change();
  assert.equal(coverageRow(r).hidden, false);
  assert.equal(coverageBox(r).disabled, false);
  assert.equal(coverageBox(r).checked, false);
  coverageBox(r).checked = true; await coverageBox(r).change();
}
test("group coverage is opt-in, depends on receipts, and preserves old clients", async () => {
  const html = readFileSync(new URL("../live-index.html", import.meta.url), "utf8");
  assert.match(html, /id="live-shell"[^>]*data-adaptive-groups="false"/);
  assert.match(html, /id="live-group-chat-all-reports-option" hidden/);
  assert.match(html, /id="live-group-chat-all-reports-consent" type="checkbox"[^>]*disabled/);
  for (const options of [{}, sendOptions, {adaptiveGroups:true}, {...reportOptions, missingReports:true}]) {
    const route = { run_id: options.sendReceipts ? sendId : runId(1) };
    const r = rig([page(), run("completed", route), page({ runs: [runRow("completed", route)] })], options);
    try {
      await r.open(); fill(r); await r.nodes["live-group-chat-recipient"].change();
      if (coverageRow(r)) assert.ok(coverageRow(r).hidden && coverageBox(r).disabled);
      r.nodes["live-group-chat-consent"].checked = true;
      await r.nodes["live-group-chat-form"].submit();
      assert.equal(Object.hasOwn(r.calls[1].body, "coverage"), false);
      assert.equal(Object.hasOwn(r.calls[1].body, "send_key"), !!options.sendReceipts);
    } finally { r.panel.dispose(); }
  }
});
test("coverage needs one selected agent and never follows edits, target changes, inbox or handoffs", async () => {
  const source = studioPage({messages:[dialogue()]});
  const r = rig([source, inboxPage(), source], reportOptions);
  try {
    setEngines(r, [...agentModels, studio]); await r.panel.open(groupId);
    const query = r.nodes["live-group-chat-query"], consent = r.nodes["live-group-chat-consent"];
    const recipient = r.nodes["live-group-chat-recipient"];
    assert.equal(coverageRow(r).hidden, true);
    query.value = "@Pesquisador leia os relatórios."; consent.checked = coverageBox(r).checked = true;
    await r.nodes["live-group-chat-form"].submit();
    assert.equal(r.calls.length, 1);
    await selectReports(r, agentId(2)); consent.checked = true;
    assert.match(r.nodes["live-group-chat-all-reports-label"].textContent, /relatórios de Revisor técnico nesta pergunta/);
    query.value = "Outro pedido"; await query.input();
    assert.ok(!consent.checked && !coverageBox(r).checked);
    await selectReports(r, agentId(2)); consent.checked = true;
    recipient.value = agentId(1); await recipient.change();
    assert.ok(!consent.checked && !coverageBox(r).checked);
    await selectReports(r); await inboxButton(r).click();
    assert.ok(coverageRow(r).hidden && !coverageBox(r).checked);
    await inboxButton(r).click(); await selectReports(r); consent.checked = true;
    await buttons(r.nodes["live-group-chat-messages"]).find(b => b.textContent === "Preparar revisão").click();
    assert.ok(coverageRow(r).hidden && !consent.checked && !coverageBox(r).checked);
    coverageBox(r).checked = consent.checked = r.nodes["live-group-chat-delegation-consent"].checked = true;
    await r.nodes["live-group-chat-form"].submit();
    assert.ok(r.calls.every(c => c.method === "GET"));
  } finally { r.panel.dispose(); }
});
test("coverage sends an explicit target with mentions and never changes the receipt key", async () => {
  const route = {run_id:sendId};
  const r = rig([page(), run("completed", route), page({runs:[runRow("completed", route)]})], reportOptions);
  try {
    await r.open(); const content = "@Pesquisador compare os relatórios.";
    fill(r, {content}); await selectReports(r);
    await r.nodes["live-group-chat-form"].submit(); assert.equal(r.calls.length, 1);
    r.nodes["live-group-chat-consent"].checked = true; await r.nodes["live-group-chat-form"].submit();
    assert.deepEqual(r.calls[1].body, { content, recipient_ids: [agentId(1)], consent:true,
      parent_message_id:null, delegation_consent:false, send_key:sendKey, coverage:"all_authorized" });
    assert.equal(r.panel.getState().busy, false);
    assert.equal(coverageBox(r).checked, false);
  } finally { r.panel.dispose(); }
});
test("initial group send waits for the exact receipt and matching room after a lost POST response", async () => {
  const route = { run_id: sendId, recipient_ids: [agentId(2)] };
  const ack = run("completed", route), receipt = runRow("completed", route);
  const r = rig([page(), new Error("lost"), new Error("offline"), run("completed"),
    { ...ack, parent_message_id: messageId(1) }, { ...ack, recipient_ids: [agentId(1)] }, run("unknown", route),
    ack, page(), ack, page({ runs: [runRow("completed")] }), ack, page({ runs: [{ ...receipt, status: "unknown" }] }),
    ack, page({ messages: [message(1), dialogue(2, { speaker_agent_id: agentId(2) })], runs: [receipt] })], sendOptions);
  try {
    await r.open(); fill(r, { recipient: agentId(2) });
    const form = r.nodes["live-group-chat-form"];
    await form.submit();
    assert.deepEqual(r.calls[1].body, { content: "Analise o assunto.", recipient_ids: [agentId(2)], consent: true,
      parent_message_id: null, delegation_consent: false, send_key: sendKey });
    assert.match(r.nodes["live-group-chat-status"].textContent, /Mensagem sem confirmação.*recibo/);
    for (let n = 0; n < 8; n++) {
      await r.panel.refresh();
      assert.equal(r.panel.getState().busy, true);
      r.panel.close(); assert.equal(r.panel.getState().groupId, groupId);
      await form.submit();
      assert.equal(r.nodes["live-group-chat-query"].value, "Analise o assunto.");
      assert.doesNotMatch(r.nodes["live-group-chat-status"].textContent, /11111111|group-run-/);
    }
    await r.panel.refresh();
    assert.equal(r.panel.getState().busy, false);
    assert.equal(r.panel.getState().runId, sendId);
    assert.equal(r.nodes["live-group-chat-query"].value, "");
    assert.match(r.nodes["live-group-chat-messages"].textContent, /Resposta natural/);
    assert.equal(r.calls.filter(row => row.method === "POST").length, 1);
    assert.equal(r.calls.filter(row => row.path === "/api/group-runs/" + sendId).length, 9);
    assert.ok(r.calls.slice(2).every(row => row.method === "GET" && row.body === undefined));
  } finally { r.panel.dispose(); }
});
test("initial group send binds host-resolved mentions across polling, cancellation and the room page", async () => {
  const ids = [agentId(2), agentId(1)], route = { run_id: sendId, recipient_ids: ids };
  const partial = dialogue(2, { speaker_agent_id: agentId(2) });
  const cancelled = { ...route, error_code: "group_chat_cancelled" };
  const r = rig([page(), new Error("lost"), run("running", route), new Error("offline"),
    run("cancelled", cancelled), run("cancelled", { ...cancelled, recipient_ids: ids.slice().reverse() }),
    run("cancelled", cancelled), page({ runs: [runRow("cancelled", { ...cancelled, recipient_ids: [agentId(1)] })] }),
    run("cancelled", cancelled), page({ runs: [runRow("cancelled", cancelled)], messages: [partial] })], sendOptions);
  try {
    await r.open(); fill(r, { content: '@"Revisor técnico" @Pesquisador comentem', recipient: "" });
    await r.nodes["live-group-chat-form"].submit(); await r.panel.refresh();
    assert.deepEqual(r.calls[1].body.recipient_ids, []);
    assert.equal(r.calls[1].body.send_key, sendKey);
    assert.equal(r.nodes["live-group-chat-cancel"].disabled, false);
    await r.nodes["live-group-chat-cancel"].click();
    assert.equal(r.calls.at(-1).path, "/api/group-runs/" + sendId + "/cancel");
    assert.equal(r.panel.getState().busy, true);
    await r.panel.refresh(); assert.equal(r.panel.getState().busy, true);
    await r.panel.refresh(); assert.equal(r.panel.getState().busy, true);
    await r.panel.refresh(); assert.equal(r.panel.getState().busy, false);
    assert.equal(r.panel.getState().errorCode, "cancelled");
    assert.match(r.nodes["live-group-chat-messages"].textContent, /Resposta natural/);
    assert.equal(r.calls.filter(row => row.method === "POST" && row.path.endsWith("/messages")).length, 1);
  } finally { r.panel.dispose(); }
});
test("initial group send locks close during admission with or without negotiated receipts", async () => {
  for (const enabled of [false, true]) {
    const route = enabled ? { run_id: sendId } : {}, posted = deferred(), ack = deferred();
    const r = rig([page(), () => { posted.resolve(); return ack.promise; }, page({ runs: [runRow("completed", route)] })],
      enabled ? sendOptions : {});
    try {
      await r.open(); fill(r);
      const task = r.nodes["live-group-chat-form"].submit();
      assert.equal(r.nodes["live-group-chat-close"].disabled, true);
      await posted.promise;
      assert.equal(Object.hasOwn(r.calls[1].body, "send_key"), enabled);
      assert.equal(r.nodes["live-group-chat-close"].disabled, true);
      r.panel.close();
      assert.equal(r.nodes["live-group-chat"].hidden, false); assert.equal(r.calls[1].signal.aborted, false);
      ack.resolve(run("completed", route)); await task;
      assert.equal(r.nodes["live-group-chat-close"].disabled, false);
      assert.equal(r.panel.getState().busy, false);
      r.panel.close(); assert.equal(r.nodes["live-group-chat"].hidden, true);
    } finally { ack.resolve(run("completed", route)); r.panel.dispose(); }
  }
});
test("initial group send has its own identity and never degrades to an unkeyed POST", async () => {
  assert.notEqual(sendId, reviewId(sendKey));
  const r = rig([page()], { sendReceipts: true, crypto: null });
  try {
    await r.open(); fill(r); await r.nodes["live-group-chat-form"].submit();
    assert.equal(r.calls.length, 1); assert.equal(r.panel.getState().busy, false);
    assert.equal(r.nodes["live-group-chat-query"].value, "Analise o assunto.");
    assert.match(r.nodes["live-group-chat-status"].textContent, /Nada foi enviado/);
  } finally { r.panel.dispose(); }
});
test("initial group send negotiation preserves distinct reviews and legacy parent handoffs", async () => {
  const reply = dialogue(), source = page({ messages: [reply] });
  const review = rig([source, ...reviewResponses(reply)], sendOptions);
  try {
    await review.open(); await submitReview(review);
    assert.equal(review.calls[1].body.review_key, sendKey);
    assert.equal(Object.hasOwn(review.calls[1].body, "send_key"), false);
    assert.equal(review.calls[2].path, "/api/group-runs/" + reviewId(sendKey));
    assert.notEqual(review.panel.getState().runId, sendId);
  } finally { review.panel.dispose(); }
  const route = { recipient_ids: [agentId(2)], parent_message_id: reply.message_id };
  const delegated = rig([source, run("completed", route), page({ runs: [runRow("completed", route)] })], sendOptions);
  try {
    await delegated.open();
    await buttons(delegated.nodes["live-group-chat-messages"]).find(b => b.textContent === "Delegar").click();
    fill(delegated, { recipient: agentId(2) });
    delegated.nodes["live-group-chat-delegation-consent"].checked = true;
    await delegated.nodes["live-group-chat-form"].submit();
    assert.deepEqual(delegated.calls[1].body, { ...route, content: "Analise o assunto.", consent: true, delegation_consent: true });
  } finally { delegated.panel.dispose(); }
});
test("initial group send refuses key mixing at the transport boundary before any call", async () => {
  const calls = [];
  const client = createLiveController({ transport: async path => {
    calls.push(path);
    return Response.json({ schema_version: "jarvis-local-session-v1", authenticated: true,
      session_ref: session, csrf_token: "b".repeat(64), expires_in_seconds: 900, last_ticket: null });
  } });
  try {
    await client.initialize();
    const body = { content: "Oi", recipient_ids: [agentId(1)], consent: true, send_key: sendKey,
      parent_message_id: null, delegation_consent: false };
    for (const patch of [{ review_key: sendKey }, { return_review: true }, { parent_message_id: messageId(1) },
      { delegation_consent: true }, { consent: false }, { send_key: "F".repeat(32) }, { send_key: sendKey + "\n" }]) {
      await assert.rejects(client.groupChatRequest("/api/groups/" + groupId + "/messages",
        { method: "POST", body: { ...body, ...patch } }), /invalid_response/);
    }
    assert.deepEqual(calls, ["/api/session"]);
  } finally { client.pageHide(); }
});
test("initial group send accepts only exact pre-admission refusals bound to the original POST", async () => {
  for (const [status, message, expected] of [
    [400, { error_code: "group_chat_invalid" }, "group_chat_invalid"],
    [409, { error_code: "group_profile_unavailable" }, "group_profile_unavailable"],
    [409, { error_code: "agent_destination_unavailable" }, "agent_destination_unavailable"],
    [409, { error_code: "group_chat_invalid" }, null],
    [400, { error_code: "group_chat_invalid", extra: "PRIVATE" }, null],
    [400, { error_code: "group_profile_unavailable" }, null],
    [409, { error_code: "group_chat_refused" }, null],
    [0, new Error("group_chat_invalid"), null],
  ]) {
    const posts = [];
    const client = createLiveController({ transport: async (path, options) => {
      if (path === "/api/session") return Response.json({ schema_version: "jarvis-local-session-v1", authenticated: true,
        session_ref: session, csrf_token: "b".repeat(64), expires_in_seconds: 900, last_ticket: null });
      posts.push([path, options.method, JSON.parse(options.body)]);
      if (!status) throw message;
      return Response.json(message, { status });
    } });
    const url = "/api/groups/" + groupId + "/messages";
    const r = rig([page(), init => client.groupChatRequest(url, init)], sendOptions);
    try {
      await client.initialize(); await r.open(); fill(r);
      await r.nodes["live-group-chat-form"].submit();
      assert.equal(posts.length, 1); assert.equal(posts[0][2].send_key, sendKey);
      assert.equal(r.panel.getState().errorCode, expected ?? "mutation_unknown");
      assert.equal(r.panel.getState().busy, expected === null);
      assert.equal(r.nodes["live-group-chat-consent"].checked, false);
      assert.equal(r.nodes["live-group-chat-query"].value, "Analise o assunto.");
      assert.doesNotMatch(r.nodes["live-group-chat-status"].textContent, /PRIVATE|[Rr]evisão/);
    } finally { client.pageHide(); r.panel.dispose(); }
  }
});
test("lost review receipt uses only the expected GET until the exact group receipt is confirmed", async () => {
  const reply = dialogue();
  const route = { run_id: "group-run-054c4a5bba709979fb4ce948027126fd", recipient_ids: [agentId(2)],
    parent_message_id: reply.message_id };
  const ack = run("completed", route), receipt = runRow("completed", route);
  let generated = 0;
  const r = rig([page({ messages: [reply] }), new Error("lost"), new Error("offline"),
    { ...ack, run_id: runId(1) }, { ...ack, parent_message_id: messageId(3) }, { ...ack, recipient_ids: [agentId(1)] },
    ack, page({ runs: [] }), ack, page({ group: { ...page().group, group_id: id("group-", 2) }, runs: [receipt] }),
    ack, page({ runs: [{ ...receipt, recipient_ids: [agentId(1)] }] }), ack, page({ runs: [receipt], messages: [reply] })],
    { crypto: { subtle: webcrypto.subtle, getRandomValues(bytes) { generated++; return bytes.fill(0xdd); } } });
  try {
    await r.open(); await submitReview(r);
    assert.equal(r.calls[1].body.review_key, "d".repeat(32));
    assert.equal(r.calls.length, 2);
    assert.doesNotMatch(JSON.stringify(r.panel.getState()), /d{32}/);
    for (let i = 0; i < 7; i++) {
      assert.equal(r.panel.getState().busy, true);
      r.panel.close(); assert.equal(r.panel.getState().groupId, groupId);
      await r.nodes["live-group-chat-form"].submit();
      await r.panel.refresh();
      assert.equal(r.panel.getState().busy, true);
    }
    await r.panel.refresh();
    assert.equal(r.panel.getState().runId, route.run_id);
    assert.equal(r.panel.getState().busy, false);
    assert.equal(r.panel.getState().parentMessageId, null);
    assert.equal(r.nodes["live-group-chat-query"].value, "");
    assert.equal(generated, 1);
    assert.equal(r.calls.filter(call => call.method === "POST").length, 1);
    const reads = r.calls.slice(2).filter(call => call.path.startsWith("/api/group-runs/"));
    assert.equal(reads.length, 8);
    assert.ok(reads.every(call => call.method === "GET" && !call.body && call.path === "/api/group-runs/" + route.run_id));
  } finally { r.panel.dispose(); }
});
test("an unresolved admission cannot be resubmitted and is scoped to the paired tab", async () => {
  const reply = dialogue(), r = rig([page({ messages: [reply] }), new Error("lost"),
    () => run("unknown", { run_id: reviewId(r.calls[1].body.review_key), recipient_ids: [agentId(2)], parent_message_id: reply.message_id }),
    page()]);
  try {
    await r.open(); await submitReview(r);
    await r.panel.refresh();
    assert.equal(r.panel.getState().busy, true);
    await r.nodes["live-group-chat-form"].submit();
    const calls = r.calls.length;
    r.panel.pageHide(); r.panel.update({ paired: true, sessionRef: other });
    assert.equal(r.panel.getState().groupId, null);
    assert.equal(r.panel.getState().parentMessageId, null);
    assert.equal(r.nodes["live-group-chat-query"].value, "");
    assert.equal(r.calls.length, calls);
  } finally { r.panel.dispose(); }
});
for (const crypto of [null, { getRandomValues() { throw new Error("randomness unavailable"); } },
  { getRandomValues(bytes) { return bytes; }, subtle: { digest: async () => new Uint8Array(2).buffer } }]) {
  test("unsafe review identity fails without falling back to ordinary delegation", async () => {
    const r = rig([page({ messages: [dialogue()] })], { crypto });
    try {
      await r.open(); await submitReview(r);
      assert.equal(r.calls.length, 1);
      assert.equal(r.panel.getState().errorCode, "review_unavailable");
      assert.equal(r.panel.getState().busy, false);
      assert.equal(r.nodes["live-group-chat-consent"].checked, false);
      assert.equal(r.nodes["live-group-chat-delegation-consent"].checked, false);
    } finally { r.panel.dispose(); }
  });
}
test("reopened unknown reviews for that parent and recipient require manual reconciliation", async () => {
  const reply = dialogue();
  const r = rig([page({ messages: [reply], runs: [runRow("unknown", { recipient_ids: [agentId(2)],
    parent_message_id: reply.message_id }), runRow("completed", {run_id:runId(2)})] })]);
  try {
    await r.open(); await submitReview(r);
    assert.equal(r.calls.length, 1);
    assert.equal(r.panel.getState().errorCode, "review_unresolved");
    assert.equal(r.nodes["live-group-chat-consent"].checked, false);
    assert.equal(r.nodes["live-group-chat-delegation-consent"].checked, false);
  } finally { r.panel.dispose(); }
});
test("timed-out review preserves one identity and ignores a late receipt before manual GET", async () => {
  const hold = deferred(), reply = dialogue(), route = { parent_message_id: reply.message_id, recipient_ids: [agentId(2)] };
  const r = rig([page({ messages: [reply] }), () => hold.promise, () => run("completed", route),
    () => page({ messages: [reply], runs: [runRow("completed", route)] })], { readTimeoutMs: 100 });
  try {
    await r.open(); await submitReview(r);
    assert.equal(r.panel.getState().errorCode, "timeout");
    route.run_id = reviewId(r.calls[1].body.review_key);
    hold.resolve(run("completed", route)); await flush();
    await r.nodes["live-group-chat-form"].submit();
    assert.equal(r.calls.length, 2);
    await r.panel.refresh();
    assert.equal(r.calls[2].path, "/api/group-runs/" + route.run_id);
    assert.deepEqual(r.calls.map(call => call.method), ["GET", "POST", "GET", "GET"]);
    assert.equal(r.panel.getState().busy, false);
  } finally { hold.resolve(); r.panel.dispose(); }
});
test("distinct user-authorized reviews generate distinct keys and do not retain the raw key in the DOM", async () => {
  const reply = dialogue(), r = rig([page({messages:[reply]}), ...reviewResponses(reply), ...reviewResponses(reply)]);
  try {
    await r.open(); await submitReview(r); await submitReview(r);
    const posts = r.calls.filter(item => item.method === "POST");
    assert.equal(posts.length, 2);
    assert.notEqual(posts[0].body.review_key, posts[1].body.review_key);
    for (const post of posts) {
      assert.match(post.body.review_key, /^[0-9a-f]{32}$/);
      for (const node of Object.values(r.nodes)) {
        assert.ok(!node.textContent.includes(post.body.review_key));
        assert.ok(!node.value.includes(post.body.review_key));
      }
    }
  } finally { r.panel.dispose(); }
});
test("retiring a tab during review hashing prevents every write", async () => {
  const hold = deferred();
  const r = rig([page({ messages: [dialogue()] })],
    { crypto: { getRandomValues(bytes) { return bytes.fill(0xbc); }, subtle: { digest: () => hold.promise } } });
  try {
    await r.open();
    const pending = submitReview(r); await flush();
    r.panel.pageHide(); hold.resolve(new Uint8Array(32).buffer); await pending;
    assert.equal(r.calls.length, 1); assert.equal(r.panel.getState().groupId, null);
  } finally { r.panel.dispose(); }
});
test("delegation requires explicit selection and separate consent; source comes only from parent", async () => {
  const reply = dialogue(), r = rig([page({ messages: [reply] }), run("running", { recipient_ids: [agentId(2)], parent_message_id: reply.message_id }),
    run("completed", { recipient_ids: [agentId(2)], parent_message_id: reply.message_id }), page({ messages: [reply] })]);
  try { await r.open(); await buttons(r.nodes["live-group-chat-messages"]).find(button => button.textContent === "Delegar").click();
    assert.equal(r.panel.getState().parentMessageId, reply.message_id);
    assert.match(r.nodes["live-group-chat-parent"].textContent, /Pesquisador/);
    assert.equal(r.nodes["live-group-chat-recipient"].children.some(option => option.value === agentId(1)), false);
    fill(r, { recipient: agentId(2) }); await r.nodes["live-group-chat-form"].submit();
    assert.equal(r.panel.getState().errorCode, "delegation_required"); assert.equal(r.calls.length, 1);
    r.nodes["live-group-chat-delegation-consent"].checked = true; await r.nodes["live-group-chat-form"].submit();
    assert.deepEqual(r.calls[1].body, { content: "Analise o assunto.", recipient_ids: [agentId(2)], consent: true,
      parent_message_id: reply.message_id, delegation_consent: true });
    assert.equal(Object.hasOwn(r.calls[1].body, "speaker_agent_id"), false);
    assert.equal(r.nodes["live-group-chat-delegation-consent"].checked, false); }
  finally { r.panel.dispose(); }
});
test("cancel delegation clears its consent and never posts", async () => {
  const r = rig([page({ messages: [dialogue()] })]);
  try { await r.open(); await buttons(r.nodes["live-group-chat-messages"])[0].click();
    r.nodes["live-group-chat-delegation-consent"].checked = true;
    await buttons(r.nodes["live-group-chat-parent"])[0].click(); assert.equal(r.panel.getState().parentMessageId, null);
    assert.equal(r.nodes["live-group-chat-delegation-consent"].checked, false); assert.equal(r.calls.length, 1); }
  finally { r.panel.dispose(); }
});
test("uncertain POST cannot be repeated or hidden; manual recovery uses group GET", async () => {
  const r = rig([page(), new Error("lost ack"), page()]);
  try { await r.open(); fill(r); await r.nodes["live-group-chat-form"].submit();
    assert.equal(r.panel.getState().errorCode, "mutation_unknown"); assert.equal(r.nodes["live-group-chat-close"].disabled, true);
    fill(r); await r.nodes["live-group-chat-form"].submit(); assert.equal(r.calls.length, 2);
    r.panel.close(); assert.equal(r.panel.getState().groupId, groupId);
    await r.panel.refresh(); assert.equal(r.calls.length, 3); assert.equal(r.calls[2].method, "GET");
    assert.equal(r.panel.getState().busy, false); }
  finally { r.panel.dispose(); }
});
test("known running run survives failed polling and recovery only queries same run", async () => {
  const r = rig([page(), run(), new Error("transport"), run("completed"), page()]);
  try { await r.open(); fill(r); await r.nodes["live-group-chat-form"].submit();
    assert.equal(r.panel.getState().runId, runId(1)); assert.equal(r.panel.getState().busy, true);
    await r.panel.refresh(); assert.equal(r.calls.filter(call => call.method === "POST").length, 1);
    assert.equal(r.calls[3].path, `/api/group-runs/${runId(1)}`); assert.equal(r.panel.getState().busy, false); }
  finally { r.panel.dispose(); }
});
const interrupted = (changes = {}) => message(3, { interrupted_run_id: runId(3), ...changes });
const interruptedRoute = { run_id: runId(3), recipient_ids: [agentId(2), agentId(1)] };
const interruptedPage = (changes = {}) => page({ messages: [message(1), interrupted(), dialogue(4)],
  runs: [runRow("unknown", interruptedRoute), runRow("completed", { run_id: runId(4) })], ...changes });
const interruptedPath = "/api/group-runs/" + interruptedRoute.run_id;
const interruptedGet = () => run("unknown", interruptedRoute);
const closeReceipt = { ...interruptedRoute, error_code: "group_chat_cancelled" };
const resolvedPage = () => interruptedPage({ messages: [message(1), message(3), dialogue(4)],
  runs: [runRow("cancelled", closeReceipt), runRow("completed", { run_id: runId(4) })] });
const closeInterrupted = r => buttons(r.nodes["live-group-chat-messages"])
  .find(button => button.textContent === "Encerrar pedido interrompido");
test("interrupted group request is closed once by explicit choice on the bound human message, never by text", async () => {
  const r = rig([interruptedPage(), interruptedGet(), run("cancelled", closeReceipt), resolvedPage()]);
  try {
    await r.open();
    const messages = r.nodes["live-group-chat-messages"];
    assert.equal(buttons(messages.children[0]).length, 0);
    assert.match(messages.children[1].textContent, /interrompido.*não desfaz/i);
    const button = closeInterrupted(r);
    assert.equal(button.disabled, false); assert.equal(r.calls.length, 1);
    fill(r); await Promise.all([button.click(), button.click()]);
    assert.deepEqual(r.calls.map(c => [c.method, c.path]), [
      ["GET", "/api/groups/" + groupId + "/chat"], ["GET", interruptedPath],
      ["POST", interruptedPath + "/cancel"], ["GET", "/api/groups/" + groupId + "/chat"]]);
    assert.deepEqual(r.calls[2].body, {});
    assert.equal(closeInterrupted(r), undefined);
    assert.match(messages.textContent, /Resposta natural/);
    assert.doesNotMatch(messages.textContent, /group-run-/);
    assert.equal(r.nodes["live-group-chat-query"].value, "Analise o assunto.");
    assert.equal(r.nodes["live-group-chat-consent"].checked, false);
    assert.equal(r.panel.getState().busy, false);
    assert.equal(r.panel.getState().status, "ready");
    assert.equal(r.nodes["live-group-chat-status"].dataset.level, "normal");
    assert.match(r.nodes["live-group-chat-status"].textContent, /encerrado/i);
    await button.click(); assert.equal(r.calls.length, 4);
  } finally { r.panel.dispose(); }
});
test("interrupted group request rejects forged, ambiguous, unbound or non-human receipts", async () => {
  for (const changes of [
    { messages: [interrupted({ interrupted_run_id: null })] },
    { messages: [interrupted({ interrupted_run_id: runId(3) + "\n" })] },
    { messages: [dialogue(5, { interrupted_run_id: runId(3) })] },
    { messages: [interrupted(), interrupted({ message_id: messageId(5) })] },
    { messages: [interrupted({ parent_message_id: messageId(1) })] },
    { runs: [runRow("unknown", { ...interruptedRoute, parent_message_id: messageId(1) })] },
    { runs: [] }, { runs: [runRow("completed", interruptedRoute)] }, { runs: [runRow("running", interruptedRoute)] },
  ]) {
    const r = rig([interruptedPage(changes)]);
    try {
      await r.open(); assert.equal(r.panel.getState().errorCode, "invalid_response");
      assert.equal(closeInterrupted(r), undefined); assert.equal(r.calls.length, 1);
    } finally { r.panel.dispose(); }
  }
  const legacy = rig([interruptedPage({ messages: [message(3)] })]);
  try { await legacy.open(); assert.equal(closeInterrupted(legacy), undefined); }
  finally { legacy.panel.dispose(); }
});
test("interrupted group request revalidates receipt, recipients and parent before a single cancel", async () => {
  for (const mismatch of [run("unknown"), run("unknown", { ...interruptedRoute, recipient_ids: [agentId(2)] }),
    run("unknown", { ...interruptedRoute, parent_message_id: messageId(1) }), new Error("offline"),
    run("cancelled", closeReceipt), run("running", interruptedRoute)]) {
    const r = rig([interruptedPage(), mismatch, resolvedPage()]);
    try {
      await r.open(); await closeInterrupted(r).click();
      assert.equal(r.calls[1].path, interruptedPath); assert.ok(r.calls.every(c => c.method === "GET"));
      assert.match(r.nodes["live-group-chat-messages"].textContent, /Resposta natural/);
    } finally { r.panel.dispose(); }
  }
  const gate = deferred(), r = rig([interruptedPage(), () => gate.promise]);
  try {
    await r.open(); const action = closeInterrupted(r).click(); await flush();
    r.panel.pageHide(); gate.resolve(interruptedGet()); await action;
    assert.equal(r.calls[1].signal.aborted, true); assert.equal(r.calls.length, 2);
  } finally { r.panel.dispose(); }
});
test("interrupted group request with lost cancel acknowledgement requires exact GET reconciliation", async () => {
  const done = run("cancelled", closeReceipt);
  const r = rig([interruptedPage(), interruptedGet(), new Error("lost"), interruptedGet(), run("cancelled"), done,
    interruptedPage(), done, resolvedPage()]);
  try {
    await r.open(); const button = closeInterrupted(r); await button.click();
    assert.match(r.nodes["live-group-chat-status"].textContent, /encerramento.*confirmação/i);
    for (let i = 0; i < 3; i++) {
      assert.equal(button.disabled, true); assert.equal(r.panel.getState().busy, true);
      await button.click(); await r.nodes["live-group-chat-form"].submit(); r.panel.close();
      assert.equal(r.panel.getState().groupId, groupId);
      await r.panel.refresh();
    }
    assert.equal(r.panel.getState().busy, true);
    await r.panel.refresh();
    assert.equal(r.panel.getState().busy, false);
    assert.equal(closeInterrupted(r), undefined);
    assert.deepEqual(r.calls.filter(c => c.method === "POST").map(c => c.path), [interruptedPath + "/cancel"]);
    assert.match(r.nodes["live-group-chat-messages"].textContent, /Resposta natural/);
  } finally { r.panel.dispose(); }
});
test("interrupted group request never replaces another unanswered review's receipt", async () => {
  const r = rig([interruptedPage(), new Error("lost"), new Error("offline")], sendOptions);
  try {
    await r.open(); await submitReview(r);
    const button = closeInterrupted(r);
    assert.equal(button.disabled, true); await button.click(); await r.panel.refresh();
    assert.equal(r.calls.at(-1).path, "/api/group-runs/" + reviewId(sendKey));
    assert.deepEqual(r.calls.map(c => c.method), ["GET", "POST", "GET"]);
    assert.equal(r.panel.getState().busy, true);
  } finally { r.panel.dispose(); }
});
test("interrupted group request leaving the receipt window needs terminal GET before release", async () => {
  const done = run("cancelled", closeReceipt);
  const r = rig([interruptedPage(), interruptedGet(), done, page(), done, page()]);
  try {
    await r.open(); await closeInterrupted(r).click();
    assert.equal(r.panel.getState().busy, true);
    await r.panel.refresh(); assert.equal(r.panel.getState().busy, false);
    assert.equal(r.calls[4].path, interruptedPath);
    assert.equal(r.calls.filter(c => c.method === "POST").length, 1);
  } finally { r.panel.dispose(); }
});
test("interrupted group request across pages needs a unique visible binding and a still-current receipt", async () => {
  for (const expired of [false, true]) {
    const r = rig([interruptedPage({ next_cursor: "3" }), interruptedPage({ messages: [expired ?
      message(2) : interrupted({ message_id: messageId(2) })], ...(expired ? { runs: [] } : {}) })]);
    try {
      await r.open(); assert.ok(closeInterrupted(r));
      await r.nodes["live-group-chat-older"].click();
      if (expired) assert.equal(closeInterrupted(r), undefined);
      else assert.equal(r.panel.getState().errorCode, "invalid_response");
      assert.ok(r.calls.every(c => c.method === "GET"));
    } finally { r.panel.dispose(); }
  }
});
const inboxPath = "/api/groups/" + groupId + "/interruptions";
const inboxPage = (first = 1, count = 1, next_cursor = null) => {
  const indices = Array.from({ length: count }, (_, i) => first + i);
  return page({ schema_version: "jarvis-group-interruptions-v1", next_cursor,
    messages: indices.map(i => message(i, { content: "Pedido " + i, interrupted_run_id: runId(i) })),
    runs: indices.map(i => runRow("unknown", { run_id: runId(i) })) });
};
const inboxButton = r => r.nodes["live-group-chat-interruptions"];
const resumePath = "/api/groups/" + groupId + "/runs/" + runId(3) + "/resume";
const resumeRoute = { run_id: runId(3), recipient_ids: [agentId(1), agentId(2)] };
const resumePlan = (changes = {}) => ({schema_version:"jarvis-group-resume-v1", group_id:groupId,
  message_id:messageId(3), ...resumeRoute, completed_ids:[agentId(1)], pending_ids:[agentId(2)],
  remaining_calls:3, proof:"d".repeat(64), ...changes});
const resumeInbox = () => ({...inboxPage(3), runs:[runRow("unknown", resumeRoute)]});
const emptyInbox = () => inboxPage(1,0);
const resumeButton = (r, mode = "preview") => buttons(r.nodes["live-group-chat-messages"])
  .find(b => b.dataset.resumeAction === mode);
const resumeInput = r => r.nodes["live-group-chat-messages"].children[0].children
  .find(el => el.tagName === "label").children[0];
async function prepareResume(r) {
  await r.open(); fill(r); await inboxButton(r).click();
  await resumeButton(r).click();
}
async function authorizeResume(r) {
  const box = resumeInput(r);
  box.checked = true; await box.change();
  return resumeButton(r, "confirm");
}
test("staged send names the first destination explicitly and never replays a missing ACK", async () => {
  const route = { ...resumeRoute, run_id: sendId };
  const r = rig([page(), new Error("lost"), run("paused", route),
    page({runs:[runRow("paused",route)]})], {...reportOptions, stages:true});
  const field = key => r.nodes["live-group-chat-" + key];
  try {
    await r.open();
    fill(r);
    assert.equal(field("staged").checked, false);
    field("staged").checked = true;
    await field("staged").change();
    assert.equal(field("consent").checked, false);
    assert.equal(field("send").disabled, true);
    field("stage-second").value = agentId(2);
    await field("stage-second").change();
    assert.equal(field("consent").disabled, false);
    field("consent").checked = true;
    await field("form").submit();
    assert.equal(r.calls[1].body.staged, true);
    assert.deepEqual(r.calls[1].body.recipient_ids,route.recipient_ids);
    assert.deepEqual(r.calls.map(c=>c.method),["GET","POST","GET","GET"]);
    assert.equal(field("staged").checked, false);
    assert.equal(field("query").value, "");
    assert.equal(field("consent").checked, false);
  } finally { r.panel.dispose(); }
});

test("enhanced group composer never treats plain Enter as authorization for future stages", async () => {
  const route = { ...resumeRoute, run_id: sendId };
  const started = deferred(), finish = deferred();
  const r = rig([page(), run("running", route), () => { started.resolve(); return finish.promise; },
    page({runs:[runRow("paused", route)]})], {...reportOptions, stages:true, enhanced:true});
  const field = key => r.nodes["live-group-chat-" + key];
  try {
    await r.open();
    fill(r);
    field("staged").checked = true; await field("staged").change();
    field("stage-second").value = agentId(2); await field("stage-second").change();
    field("consent").checked = true;
    const key = field("query").events.get("keydown");
    key({key:"Enter", preventDefault() { assert.fail("plain Enter intercepted"); }});
    assert.equal(r.calls.length, 1);
    const sending = field("form").submit();
    await started.promise;
    const active = () => buttons(field("members")).map(chip => chip.dataset.activeRecipient);
    assert.deepEqual(active(), ["true", undefined]);
    assert.equal(field("count").textContent, "0 / 4.000");
    finish.resolve(run("paused", route));
    await sending;
    assert.deepEqual(active(), [undefined, undefined]);
    assert.equal(r.calls.filter(c => c.method === "POST").length, 1);
  } finally { r.panel.dispose(); }
});

test("group copy binds the readable answer to the active room, not the canonical annex", async () => {
  const r = rig([page({messages:[dialogue()]})], { enhanced:true });
  const copies = [];
  r.document.defaultView = { navigator:{clipboard:{writeText: async text => copies.push(text)}} };
  try {
    await r.open();
    const copy = buttons(r.nodes["live-group-chat-messages"]).find(b => b.className.includes("group-chat-copy"));
    await copy.events.get("click")({isTrusted:false});
    assert.deepEqual(copies, []);
    await copy.events.get("click")({isTrusted:true});
    assert.deepEqual(copies, ["Resposta natural do pesquisador."]);
    r.panel.close();
    await copy.events.get("click")({isTrusted:true});
    assert.equal(copies.length, 1);
    assert.equal(r.calls.length, 1);
  } finally { r.panel.dispose(); }
});

test("enhanced group composer counts code points, clears consent and scopes validation feedback", async () => {
  const r = rig([page()], { enhanced:true });
  const field = key => r.nodes["live-group-chat-" + key];
  try {
    await r.open();
    fill(r, { consent:false });
    await field("form").submit();
    assert.equal(field("inline-error").hidden, false);
    field("consent").checked = true;
    field("query").value = "🟢".repeat(3600);
    field("query").style = {};
    field("query").scrollHeight = 280;
    await field("query").input();
    assert.equal(field("consent").checked, false);
    assert.equal(field("inline-error").hidden, true);
    assert.equal(field("count").textContent, "3.600 / 4.000");
    assert.equal(field("count").dataset.level, "warning");
    assert.equal(field("query").style.height, "180px");
    field("query").value = "🙂";
    await field("query").input();
    assert.equal(field("count").textContent, "1 / 4.000");
    assert.equal(field("count").dataset.level, "normal");
    assert.equal(r.calls.length, 1);
  } finally { r.panel.dispose(); }
});

test("resume appears only in negotiated inbox entries for multi-agent initial requests", async () => {
  for (const options of [sendOptions, {adaptiveGroups:true}, reportOptions]) {
    const source = resumeInbox();
    if (options === reportOptions) source.messages[0].parent_message_id = source.runs[0].parent_message_id = messageId(1);
    const r = rig([interruptedPage(), source], options);
    try {
      await r.open(); assert.equal(resumeButton(r), undefined);
      await inboxButton(r).click();
      assert.equal(resumeButton(r), undefined);
      assert.ok(r.calls.every(call => call.method === "GET"));
    } finally { r.panel.dispose(); }
  }
  const single = rig([page(), inboxPage(3)], reportOptions);
  try {
    await single.open(); await inboxButton(single).click();
    assert.equal(resumeButton(single), undefined);
  } finally {single.panel.dispose();}
});
test("resume validates the ordered receipt, discloses the destination, then calls only the pending agent once", async () => {
  const done = run("completed", resumeRoute);
  const r = rig([page(), resumeInbox(), resumePlan(), run("running", resumeRoute), run("running", resumeRoute),
    done, emptyInbox(), page({runs:[runRow("completed", resumeRoute)]})], reportOptions);
  try {
    await prepareResume(r);
    const list = r.nodes["live-group-chat-messages"];
    assert.match(list.textContent, /Já responderam: Pesquisador/);
    assert.match(list.textContent, /Pendentes: Revisor técnico.*Modelo autorizado do host/);
    assert.match(list.textContent, /Limite restante: 3.*Só os pendentes/);
    assert.ok(!list.textContent.includes(resumePlan().proof));
    assert.equal(resumeInput(r).checked, false);
    const confirm = resumeButton(r, "confirm");
    assert.equal(confirm.disabled, true);
    await confirm.click();
    assert.deepEqual(r.calls.map(c=>c.method), ["GET","GET","GET"]);
    assert.equal(r.calls[2].path, resumePath);
    await authorizeResume(r);
    assert.equal(confirm.disabled, false);
    await Promise.all([confirm.click(),confirm.click()]);
    assert.deepEqual(r.calls.slice(3).map(c=>[c.method,c.path]), [
      ["POST",resumePath],["GET",interruptedPath],["GET",interruptedPath],["GET",inboxPath]]);
    assert.deepEqual(r.calls[3].body, {consent:true, proof:resumePlan().proof, recipient_ids:[agentId(2)]});
    assert.equal(r.panel.getState().busy,false);
    assert.match(r.nodes["live-group-chat-status"].textContent,/Retomada concluída/);
    await confirm.click(); await inboxButton(r).click();
    assert.equal(r.nodes["live-group-chat-query"].value,"Analise o assunto.");
    assert.equal(r.nodes["live-group-chat-consent"].checked,false);
    assert.equal(r.calls.filter(c=>c.method === "POST").length,1);
    assert.ok(!JSON.stringify(r.panel.getState()).includes(resumePlan().proof));
  } finally {r.panel.dispose();}
});
test("a lost resume acknowledgement only queries the original run and cannot repeat an unconfirmed write", async () => {
  const done = run("completed",resumeRoute);
  const r = rig([page(), resumeInbox(), resumePlan(), new Error("ack"), run("unknown",resumeRoute),
    run("completed",{...resumeRoute,recipient_ids:[agentId(2)]}), done, resumeInbox(), done, emptyInbox()],reportOptions);
  try {
    await prepareResume(r); const confirm = await authorizeResume(r);
    await confirm.click(); await confirm.click(); r.panel.close(); await inboxButton(r).click();
    assert.equal(r.calls.length,5);
    assert.equal(r.panel.getState().busy,true);
    assert.match(r.nodes["live-group-chat-status"].textContent,/Retomada sem confirmação/);
    await r.panel.refresh(); assert.equal(r.panel.getState().busy,true);
    await r.panel.refresh(); assert.equal(r.panel.getState().busy,true);
    await r.panel.refresh(); assert.equal(r.panel.getState().busy,false);
    assert.ok(r.calls.slice(4).every(c=>c.method === "GET" && [interruptedPath,inboxPath].includes(c.path)));
    assert.equal(r.calls.filter(c=>c.method === "POST").length,1);
  } finally {r.panel.dispose();}
});
test("resume cannot use a stale confirmation after a room, session or catalog switch", async () => {
  for (const change of ["room","session","catalog"]) {
    const otherRoom = id("group-",2);
    const r = rig([page(),resumeInbox(),resumePlan(),page({group:{...page().group,group_id:otherRoom}})], reportOptions);
    try {
      await prepareResume(r); const old = await authorizeResume(r);
      if (change === "room") await r.panel.open(otherRoom);
      if (change === "session") r.panel.update({paired:true, sessionRef:other});
      if (change === "catalog") setEngines(r);
      await old.click();
      assert.equal(resumeButton(r,"confirm"),undefined);
      assert.ok(r.calls.every(c=>c.method === "GET"));
    } finally {r.panel.dispose();}
  }
});
test("resume refuses an unbound, reordered, expired or uncertain preview without posting", async () => {
  for (const changes of [
    {schema_version:"v2"},{group_id:id("group-",2)},{run_id:runId(4)},{message_id:messageId(5)},
    {recipient_ids:[agentId(2),agentId(1)]},{completed_ids:[agentId(2)],pending_ids:[agentId(1)]},
    {completed_ids:[],pending_ids:[agentId(2)]},{completed_ids:[agentId(1),agentId(2)],pending_ids:[]},
    {completed_ids:[], pending_ids:[agentId(1),agentId(2)],remaining_calls:1},
    {remaining_calls:0},{remaining_calls:13},{remaining_calls:1.1},{proof:"D".repeat(64)},
    {proof:"d".repeat(63)},{extra:true}, null,
  ]) {
    const r=rig([page(),resumeInbox(),changes ? resumePlan(changes) : new Error("expired")],reportOptions);
    try {
      await prepareResume(r);
      assert.equal(resumeButton(r,"confirm"),undefined);
      assert.equal(r.panel.getState().status,"error");
      assert.ok(r.calls.every(c=>c.method === "GET"));
      assert.equal(r.calls.length,3);
    } finally {r.panel.dispose();}
  }
});
test("staged triple authorizes one target only and requires proof of progress on a lost ACK", async () => {
  const ids = [1,2,3].map(agentId);
  const route = {...resumeRoute,recipient_ids:ids};
  const inbox = {...resumeInbox(), group:{...page().group,agent_ids:ids}, agents:[agent(1),agent(2),agent(3)],
    runs:[runRow("paused",route)]};
  const plan = resumePlan({staged:true,recipient_ids:ids,completed_ids:ids.slice(0,1),pending_ids:ids.slice(1)});
  for (const advanced of [false,true]) {
    const current = advanced ? {...plan,completed_ids:ids.slice(0,2),pending_ids:ids.slice(2)} : plan;
    const r = rig([page(), inbox, plan, new Error("lost"), run("paused",route),inbox,current],
      {...reportOptions, stages:true});
    try {
      await prepareResume(r);
      assert.equal(resumeInput(r).checked,false);
      const button = await authorizeResume(r);
      await button.click();
      assert.deepEqual(r.calls[3].body.recipient_ids, [ids[1]]);
      assert.equal(r.calls.filter(c=>c.method === "POST").length,1);
      assert.equal(r.panel.getState().busy,!advanced);
      assert.equal(r.calls.at(-1).path,resumePath);
    } finally {r.panel.dispose();}
  }
});

test("intentional pause cannot be upgraded to permission for the whole batch", async () => {
  const paused = {...resumeInbox(),runs:[runRow("paused",resumeRoute)]};
  const r = rig([page(),paused,resumePlan()],reportOptions);
  try {
    await prepareResume(r);
    assert.equal(resumeButton(r,"confirm"), undefined);
    assert.ok(r.calls.every(c=>c.method === "GET"));
  } finally {r.panel.dispose();}
});

test("an interrupted triple with no completed turns accepts all three and cross-checks the terminal ACK", async () => {
  const ids = [1,2,3].map(agentId);
  const route = {...resumeRoute,recipient_ids:ids};
  const inbox = {...resumeInbox(), group:{...page().group,agent_ids:ids}, agents:[agent(1),agent(2),agent(3)],
    runs:[runRow("unknown",route)]};
  const plan = resumePlan({recipient_ids:ids,completed_ids:[],pending_ids:ids});
  const r = rig([page(),inbox,plan,run("completed",route),run("failed",route),
    run("completed",route),emptyInbox()],reportOptions);
  try {
    await prepareResume(r);
    const button = await authorizeResume(r); await button.click();
    assert.deepEqual(r.calls[3].body.recipient_ids,ids);
    assert.equal(r.panel.getState().busy,true);
    await r.panel.refresh();
    assert.equal(r.panel.getState().busy,false);
    assert.equal(r.calls.filter(c=>c.method === "POST").length,1);
  } finally {r.panel.dispose();}
});
test("controller only allows negotiated, same-origin, exact resume requests and enforces 202", async () => {
  const paired = {schema_version:"jarvis-local-session-v1",authenticated:true,session_ref:session,
    csrf_token:"c".repeat(64),expires_in_seconds:900,last_ticket:null};
  const body = {consent:true,proof:resumePlan().proof,recipient_ids:[agentId(2)]};
  for (const allowed of [false,true]) {
    const calls = [];
    let accepted = false;
    const client = createLiveController({allowGroupResume:allowed,transport:async (url,init) => {
      calls.push({url,...init});
      const post = init.method === "POST";
      const dto = url === "/api/session" ? paired : post ? run("running",resumeRoute) : resumePlan();
      return new Response(JSON.stringify(dto), {status:post && accepted ? 202 : 200,
        headers:{"content-type":"application/json; charset=utf-8"}});
    }});
    try {
      await client.initialize();
      const post = value => client.groupChatRequest(resumePath,{method:"POST",body:value});
      if (!allowed) {
        await assert.rejects(client.groupChatRequest(resumePath));
        await assert.rejects(post(body));
        assert.equal(calls.length,1);
        continue;
      }
      for (const bad of [resumePath+"/",resumePath+"?r=1","https://host"+resumePath,
        resumePath.replace("group-run-","other-")]) await assert.rejects(client.groupChatRequest(bad));
      await assert.rejects(client.groupChatRequest(resumePath,{body}));
      for (const invalid of [{consent:false},{proof:"bad"},{extra:true},{recipient_ids:[]},
        {recipient_ids:[agentId(2),agentId(2)]},{recipient_ids:[1,2,3,4].map(agentId)}])
        await assert.rejects(post({...body,...invalid}));
      assert.equal(calls.length,1);
      assert.deepEqual(await client.groupChatRequest(resumePath),resumePlan());
      accepted = true;
      assert.deepEqual(await post(body),run("running",resumeRoute));
      assert.deepEqual(JSON.parse(calls.at(-1).body),body);
      for (const call of calls.slice(1)) {
        assert.equal(call.url,resumePath);
        assert.equal(call.mode,"same-origin");
        assert.equal(call.headers["X-Jarvis-CSRF"],paired.csrf_token);
        assert.equal(call.headers["X-Jarvis-Group-Receipts"],undefined);
      }
      accepted = false;
      await assert.rejects(post({...body,proof:"e".repeat(64)}));
    } finally {client.pageHide();}
  }
});
test("interruptions inbox is a negotiated view, not a required element or a new automatic request", async () => {
  const html = readFileSync(new URL("../live-index.html", import.meta.url), "utf8");
  assert.match(html, /id="live-group-chat-interruptions"[^>]*type="button"[^>]*hidden[^>]*>Pedidos interrompidos/);
  assert.match(html, /data-group-send-receipts="false"/);
  for (const options of [{}, { ...sendOptions, missingInbox: true }]) {
    const r = rig([page()], options);
    try {
      await r.open();
      if (inboxButton(r)) { assert.equal(inboxButton(r).hidden, true); await inboxButton(r).click(); }
      assert.equal(r.calls.length, 1);
      assert.equal(r.nodes["live-group-chat-form"].hidden, false);
      assert.equal(r.nodes["live-group-chat-send"].disabled, false);
    } finally { r.panel.dispose(); }
  }
});
test("interruptions inbox replaces pages beyond sixty and protects the composer through refresh and return", async () => {
  const transcript = page({ messages: [message(100, { content: "Conversa original" })] });
  const r = rig([transcript, inboxPage(61, 20, "61"), inboxPage(41, 20, "41"), inboxPage(21, 20, "21"),
    inboxPage(1, 20), inboxPage(61, 20, "61"), transcript], sendOptions);
  try {
    await r.open(); fill(r);
    const toggle = inboxButton(r), list = r.nodes["live-group-chat-messages"];
    const older = r.nodes["live-group-chat-older"], form = r.nodes["live-group-chat-form"];
    assert.equal(toggle.hidden, false);
    await toggle.click();
    assert.equal(toggle.attributes["aria-pressed"], "true");
    assert.match(toggle.textContent, /Voltar.*grupo/);
    assert.equal(r.nodes["live-group-chat"].dataset.interruptions, "true");
    assert.equal(form.hidden, true);
    for (const start of [61, 41, 21, 1]) {
      if (start !== 61) await older.click();
      assert.equal(list.children.length, 20);
      assert.equal(list.children[0].dataset.groupMessageId, messageId(start));
      assert.equal(older.disabled, start === 1);
      assert.equal(r.nodes["live-group-chat-send"].disabled, true);
      assert.equal(r.nodes["live-group-chat-consent"].checked, false);
      assert.equal(r.nodes["live-group-chat-query"].value, "Analise o assunto.");
      assert.doesNotMatch(list.textContent, /Conversa original/);
      assert.match(list.textContent, /Pesquisador/);
      r.nodes["live-group-chat-consent"].checked = true;
      await form.submit();
    }
    await older.click(); await r.panel.refresh();
    assert.equal(list.children[0].dataset.groupMessageId, messageId(61));
    await toggle.click();
    assert.equal(toggle.attributes["aria-pressed"], "false");
    assert.equal(form.hidden, false);
    assert.equal(r.nodes["live-group-chat-consent"].checked, false);
    assert.equal(r.nodes["live-group-chat-query"].value, "Analise o assunto.");
    assert.match(list.textContent, /Conversa original/);
    const chat = "/api/groups/" + groupId + "/chat";
    assert.deepEqual(r.calls.map(c => c.path), [chat, inboxPath, ...[61, 41, 21].map(n => inboxPath + "/before/" + n), inboxPath, chat]);
    assert.ok(r.calls.every(c => c.method === "GET"));
  } finally { r.panel.dispose(); }
});
test("interruptions inbox rejects wrong mode, lineage, non-human, unmatched or out-of-order entries", async () => {
  for (const modify of [
    p => { p.schema_version = "jarvis-group-chat-v1"; },
    p => { p.group.group_id = id("group-", 2); },
    p => { delete p.messages[0].interrupted_run_id; },
    p => { p.messages[0] = dialogue(1, { interrupted_run_id: runId(1) }); },
    p => { p.messages[0].parent_message_id = messageId(2); },
    p => { p.messages[1].parent_message_id = p.runs[1].parent_message_id = messageId(1); },
    p => { p.messages[0].created_at = "2026-11-16T12:00:00+00:00"; },
    p => p.runs.reverse(), p => p.messages.pop(), p => p.runs.pop(),
    p => { p.runs[0].status = "completed"; }, p => p.runs.push(runRow("unknown", { run_id: runId(8) })),
  ]) {
    const malformed = inboxPage(1, 2); modify(malformed);
    const r = rig([page({ messages: [message(9)] }), malformed], sendOptions);
    try {
      await r.open(); await inboxButton(r).click();
      assert.equal(r.panel.getState().errorCode, "invalid_response");
      assert.equal(closeInterrupted(r), undefined);
      assert.match(r.nodes["live-group-chat-messages"].textContent, /Uma pergunta/);
      assert.ok(r.calls.every(c => c.method === "GET"));
    } finally { r.panel.dispose(); }
  }
});
test("interruptions inbox cancels once then verifies the precise receipt and same older page before showing empty", async () => {
  const route = { run_id: runId(3) }, receipt = run("cancelled", { ...route, error_code: "group_chat_cancelled" });
  const r = rig([page(), inboxPage(4, 1, "4"), inboxPage(3), run("unknown", route), receipt, receipt,
    inboxPage(1, 0), inboxPage(4)], sendOptions);
  try {
    await r.open(); await inboxButton(r).click(); await r.nodes["live-group-chat-older"].click();
    const button = closeInterrupted(r);
    await Promise.all([button.click(), button.click()]);
    assert.deepEqual(r.calls.slice(3).map(c => [c.method, c.path]), [
      ["GET", interruptedPath], ["POST", interruptedPath + "/cancel"], ["GET", interruptedPath],
      ["GET", inboxPath + "/before/4"]]);
    assert.equal(r.panel.getState().busy, false);
    assert.equal(r.nodes["live-group-chat-messages"].children.length, 0);
    assert.equal(r.nodes["live-group-chat-empty"].hidden, false);
    assert.match(r.nodes["live-group-chat-empty"].textContent, /Atualizar/);
    await r.panel.refresh();
    assert.equal(r.calls.at(-1).path, inboxPath);
    assert.match(r.nodes["live-group-chat-messages"].textContent, /Pedido 4/);
  } finally { r.panel.dispose(); }
});
test("interruptions inbox keeps an ambiguous closure locked until exact GET and filtered page agree", async () => {
  const route = { run_id: runId(3) }, done = run("cancelled", { ...route, error_code: "group_chat_cancelled" });
  const r = rig([page(), inboxPage(3), run("unknown", route), done, run("unknown", route),
    done, inboxPage(3), done, inboxPage(1, 0)], sendOptions);
  try {
    await r.open(); await inboxButton(r).click();
    const close = closeInterrupted(r);
    await close.click();
    assert.equal(r.panel.getState().busy, true);
    await close.click(); await inboxButton(r).click();
    assert.equal(r.calls.length, 5);
    await r.panel.refresh(); assert.equal(r.panel.getState().busy, true);
    await r.panel.refresh(); assert.equal(r.panel.getState().busy, false);
    assert.equal(r.calls.filter(c => c.method === "POST").length, 1);
    assert.equal(closeInterrupted(r), undefined);
    assert.equal(inboxButton(r).attributes["aria-pressed"], "true");
  } finally { r.panel.dispose(); }
});
test("interruptions inbox drops late results and clears drafts across paired sessions", async () => {
  const pending = deferred(), r = rig([page(), () => pending.promise, page()], sendOptions);
  try {
    await r.open(); fill(r);
    const waiting = inboxButton(r).click(); await flush();
    r.panel.update({ paired: true, sessionRef: other, status: "ready" });
    pending.resolve(inboxPage(3)); await waiting;
    assert.equal(r.calls[1].signal.aborted, true);
    await r.panel.open(groupId);
    assert.equal(r.nodes["live-group-chat-query"].value, "");
    assert.equal(closeInterrupted(r), undefined);
    assert.equal(inboxButton(r).attributes["aria-pressed"], "false");
    assert.ok(r.calls.every(c => c.method === "GET"));
  } finally { r.panel.dispose(); }
});
test("interruptions inbox refuses repeated cursors or overlapping pages without losing the displayed page", async () => {
  for (const bad of [inboxPage(1, 1, "4"), inboxPage(4)]) {
    const r = rig([page(), inboxPage(4, 1, "4"), bad], sendOptions);
    try {
      await r.open(); await inboxButton(r).click(); await r.nodes["live-group-chat-older"].click();
      assert.equal(r.panel.getState().errorCode, "invalid_response");
      assert.match(r.nodes["live-group-chat-messages"].textContent, /Pedido 4/);
      assert.equal(r.nodes["live-group-chat-form"].hidden, true);
      assert.ok(r.calls.every(c => c.method === "GET"));
    } finally { r.panel.dispose(); }
  }
});
test("negotiated chat confirms an interrupted request automatically when it ages out during closure", async () => {
  const done = run("cancelled", closeReceipt);
  const r = rig([interruptedPage(), interruptedGet(), done, page(), done], sendOptions);
  try {
    await r.open(); await closeInterrupted(r).click();
    assert.equal(r.panel.getState().busy, false);
    assert.equal(r.calls[4].path, interruptedPath);
    assert.equal(r.calls.filter(c => c.method === "POST").length, 1);
  } finally { r.panel.dispose(); }
});
test("opening persisted running work polls without dispatch, unknown work does not replay", async () => {
  const r = rig([page({ runs: [runRow()] }), run("completed"), page({ runs: [runRow("completed")] })]);
  try { await r.open(); assert.ok(r.calls.every(call => call.method === "GET")); assert.equal(r.panel.getState().busy, false); }
  finally { r.panel.dispose(); }
  const unknown = rig([page({ runs: [runRow("unknown")] })]);
  try { await unknown.open(); assert.equal(unknown.calls.length, 1); assert.equal(unknown.panel.getState().errorCode, "unknown"); }
  finally { unknown.panel.dispose(); }
});
test("inline retry refreshes by GET, keeps the draft and requires fresh authorization", async t => {
  const r = rig([page(), new Error("offline"), page()], { enhanced: true });
  t.after(() => r.panel.dispose());
  await r.open();
  const node = key => r.nodes["live-group-chat-" + key];
  fill(r);
  node("delegation-consent").checked = true;
  await r.panel.refresh();
  assert.equal(r.panel.getState().errorCode, "read_failed");
  assert.equal(node("error-row").hidden, false);
  assert.equal(node("retry").hidden, false);
  assert.match(node("retry").textContent, /consultar/i);
  await node("retry").click();
  assert.equal(node("query").value, "Analise o assunto.");
  assert.equal(node("consent").checked || node("delegation-consent").checked, false);
  assert.equal(node("error-row").hidden, true);
  assert.equal(node("retry").hidden, true);
  await node("retry").click();
  assert.deepEqual(r.calls.map(call => call.method), ["GET", "GET", "GET"]);
});
test("inline retry cannot replay an unacknowledged group send", async t => {
  const r = rig([page(), new Error("lost"), run("completed", { run_id: sendId }),
    page({ runs: [runRow("completed", { run_id: sendId })] })], { enhanced: true, ...sendOptions });
  t.after(() => r.panel.dispose());
  await r.open();
  fill(r);
  await r.nodes["live-group-chat-form"].submit();
  const retry = r.nodes["live-group-chat-retry"];
  assert.equal(retry.hidden, false);
  await retry.click();
  assert.equal(r.calls[2].path, "/api/group-runs/" + sendId);
  assert.deepEqual(r.calls.map(call => call.method), ["GET", "POST", "GET", "GET"]);
  assert.equal(r.panel.getState().status, "ready");
  assert.equal(retry.hidden, true);
});
test("a failed batch preserves already published replies and does not retry", async () => {
  const r = rig([page(), run(), run("failed", { error_code: "group_chat_budget_exhausted" }),
    page({ messages: [dialogue()], runs: [runRow("failed", { error_code: "group_chat_budget_exhausted" })] })]);
  try { await r.open(); fill(r); await r.nodes["live-group-chat-form"].submit();
    assert.equal(r.panel.getState().errorCode, "failed"); assert.match(r.nodes["live-group-chat-messages"].textContent, /Resposta natural/);
    assert.equal(r.calls.filter(call => call.method === "POST").length, 1); assert.equal(r.panel.getState().busy, false); }
  finally { r.panel.dispose(); }
});
for (const [status, code, expected, copy] of [
  ["failed", "group_chat_timed_out", "group_chat_timed_out", /prazo.*servidor/i],
  ["cancelled", "group_chat_timed_out", "group_chat_timed_out", /prazo.*servidor/i],
  ["cancelled", "group_chat_cancelled", "cancelled", /cancelamento confirmado/i],
  ["cancelled", null, "cancelled", /cancelamento confirmado/i],
  ["failed", "group_chat_unavailable", "failed", /não foi concluído/i],
  ["unknown", "group_chat_timed_out", "unknown", /resultado incerto/i],
]) {
  test("group shows the same confirmed outcome after polling and reopening: " + status + "/" + code, async () => {
    const detail = { error_code: code };
    const history = page({ messages: [dialogue()], runs: [runRow(status, detail)] });
    const r = rig([page(), run(), run(status, detail), history, history]);
    const verify = () => {
      assert.equal(r.panel.getState().errorCode, expected);
      assert.match(r.nodes["live-group-chat-status"].textContent, copy);
      assert.match(r.nodes["live-group-chat-messages"].textContent, /Resposta natural/);
      assert.equal(r.panel.getState().busy, false);
    };
    try {
      await r.open(); fill(r); await r.nodes["live-group-chat-form"].submit(); verify();
      r.panel.close(); await r.open(); verify();
      assert.deepEqual(r.calls.map(call => call.method), ["GET", "POST", "GET", "GET", "GET"]);
    } finally { r.panel.dispose(); }
  });
}
test("a final receipt survives an unavailable transcript but cannot leak into the next send", async () => {
  const detail = { error_code: "group_chat_timed_out" };
  const r = rig([page(), run("failed", detail), new Error("offline"),
    page({ runs: [runRow("failed", detail)] }), new Error("lost acknowledgement")]);
  try {
    await r.open(); fill(r); await r.nodes["live-group-chat-form"].submit();
    assert.equal(r.panel.getState().errorCode, "group_chat_timed_out");
    assert.match(r.nodes["live-group-chat-status"].textContent, /Atualizar grupo/);
    assert.equal(r.panel.getState().busy, true);
    await r.panel.refresh();
    assert.equal(r.panel.getState().busy, false);
    fill(r); await r.nodes["live-group-chat-form"].submit();
    assert.equal(r.panel.getState().errorCode, "mutation_unknown");
    assert.deepEqual(r.calls.map(call => call.method), ["GET", "POST", "GET", "GET", "POST"]);
  } finally { r.panel.dispose(); }
});
test("a review deadline is shown only once matching group evidence confirms the receipt", async () => {
  const reply = dialogue(), detail = { error_code: "group_chat_timed_out", parent_message_id: reply.message_id,
    recipient_ids: [agentId(2)] };
  const r = rig([page({ messages: [reply] }), ({ body }) => {
    detail.run_id = reviewId(body.review_key); return run("failed", detail);
  }, page(), () => run("failed", detail), () => page({ messages: [reply], runs: [runRow("failed", detail)] })]);
  try {
    await r.open(); await submitReview(r);
    assert.equal(r.panel.getState().busy, true);
    assert.match(r.nodes["live-group-chat-status"].textContent, /Revisão sem confirmação/);
    await r.panel.refresh();
    assert.equal(r.panel.getState().errorCode, "group_chat_timed_out");
    assert.match(r.nodes["live-group-chat-status"].textContent, /prazo.*servidor/i);
    assert.equal(r.panel.getState().busy, false);
    assert.deepEqual(r.calls.map(call => call.method), ["GET", "POST", "GET", "GET", "GET"]);
  } finally { r.panel.dispose(); }
});
test("a newer completed receipt takes precedence over an older timeout", async () => {
  const r = rig([page({ runs: [runRow("failed", { error_code: "group_chat_timed_out" }),
    runRow("completed", { run_id: runId(2) })] })]);
  try {
    await r.open();
    assert.equal(r.panel.getState().runId, runId(2));
    assert.equal(r.panel.getState().errorCode, null);
    assert.equal(r.calls.length, 1);
  } finally { r.panel.dispose(); }
});
test("a transport timeout without a receipt does not assert a server deadline", async () => {
  const r = rig([page(), Object.assign(new Error("group_chat_timed_out"), { status: 504 })]);
  try {
    await r.open(); fill(r); await r.nodes["live-group-chat-form"].submit();
    assert.equal(r.panel.getState().errorCode, "mutation_unknown");
    assert.match(r.nodes["live-group-chat-status"].textContent, /pode ter sido aceito/i);
    assert.equal(r.panel.getState().busy, true);
    assert.equal(r.calls.length, 2);
  } finally { r.panel.dispose(); }
});
test("older pages prepend without duplicating existing messages and refresh returns recent", async () => {
  const r = rig([page({ messages: [message(3)], next_cursor: "3" }), page({ messages: [message(1), message(3)] }),
    page({ messages: [message(3)] })]);
  try { await r.open(); await r.nodes["live-group-chat-older"].click();
    assert.deepEqual(r.nodes["live-group-chat-messages"].children.map(node => node.dataset.groupMessageId), [messageId(1), messageId(3)]);
    assert.equal(r.calls[1].path, `/api/groups/${groupId}/chat/before/3`);
    await r.panel.refresh(); assert.equal(r.nodes["live-group-chat-messages"].children.length, 1); }
  finally { r.panel.dispose(); }
});
test("late group GET after close and another group cannot repaint new context", async () => {
  const pending = deferred(), second = id("group-", 2), r = rig([() => pending.promise,
    page({ group: { group_id: second, title: "Outro grupo", agent_ids: [agentId(1), agentId(2)] } })]);
  try { r.panel.update({ paired: true, sessionRef: session, status: "ready" });
    const first = r.panel.open(groupId); await flush(); r.panel.close(); await r.panel.open(second);
    pending.resolve(page({ messages: [message(1, { content: "stale secret" })] })); await first; await flush();
    assert.equal(r.panel.getState().groupId, second); assert.doesNotMatch(r.nodes["live-group-chat-messages"].textContent, /stale secret/); }
  finally { r.panel.dispose(); }
});
test("session change discards old roster, drafts, consents and late replies", async () => {
  const pending = deferred(), r = rig([page(), () => pending.promise]);
  try { await r.open(); fill(r); const sent = r.nodes["live-group-chat-form"].submit(); await flush();
    r.panel.update({ paired: true, sessionRef: other, status: "ready" }); pending.resolve(run()); await sent;
    assert.equal(r.nodes["live-group-chat-query"].value, ""); assert.equal(r.nodes["live-group-chat-consent"].checked, false);
    assert.equal(r.panel.getState().groupId, null); assert.equal(r.panel.getState().busy, false); assert.equal(r.calls.length, 2); }
  finally { r.panel.dispose(); }
});
test("late projection digest after pagehide cannot resurrect group messages", async () => {
  const pending = deferred(), descriptor = Object.getOwnPropertyDescriptor(globalThis, "crypto");
  Object.defineProperty(globalThis, "crypto", { configurable: true, value: { subtle: { digest: () => pending.promise } } });
  const r = rig([page({ messages: [dialogue()] })]);
  try { r.panel.update({ paired: true, sessionRef: session, status: "ready" }); const opened = r.panel.open(groupId); await flush();
    r.panel.pageHide(); pending.resolve(new ArrayBuffer(32)); await opened;
    assert.equal(r.nodes["live-group-chat-messages"].children.length, 0); assert.equal(r.panel.getState().groupId, null); }
  finally { r.panel.dispose(); Object.defineProperty(globalThis, "crypto", descriptor); }
});
test("read timeout fences ignored abort and never schedules work", async () => {
  const pending = deferred(), r = rig([() => pending.promise], { readTimeoutMs: 5 });
  try { await r.open(); assert.equal(r.panel.getState().errorCode, "timeout"); assert.equal(r.panel.getState().busy, false);
    pending.resolve(page()); await flush(); assert.equal(r.nodes["live-group-chat-messages"].children.length, 0); assert.equal(r.calls.length, 1); }
  finally { r.panel.dispose(); }
});
test("wait timeout preserves known run for GET-only recovery and clears no canonical history", async () => {
  const pending = deferred(), r = rig([page(), run(), () => pending.promise, run("completed"), page()],
    { readTimeoutMs: 100, waitTimeoutMs: 5 });
  try { await r.open(); fill(r); await r.nodes["live-group-chat-form"].submit();
    assert.equal(r.panel.getState().errorCode, "timeout"); assert.equal(r.panel.getState().runId, runId(1));
    assert.match(r.nodes["live-group-chat-status"].textContent, /espera no navegador/i);
    pending.resolve(run()); await flush(); await r.panel.refresh();
    assert.equal(r.calls.filter(call => call.method === "POST").length, 1); assert.equal(r.panel.getState().busy, false); }
  finally { r.panel.dispose(); }
});
test("projection failure keeps the exact canonical text as fallback", async () => {
  const reply = dialogue(), malformed = { ...reply, projection: { ...reply.projection,
    result: { ...reply.projection.result, dialogue_reply_characters: 999 } } }, r = rig([page({ messages: [malformed] })]);
  try { await r.open(); assert.match(r.nodes["live-group-chat-messages"].children[0].children[1].textContent, /Final soberana/); }
  finally { r.panel.dispose(); }
});
function partialReport() {
  const reply = dialogue();
  const {dialogue_status, dialogue_error_code, dialogue_evidence_mode, dialogue_reply_characters,
    dialogue_recall_characters, ...base} = reply.projection.result;
  const note = "Partial: lacuna na verificação das fontes. Apenas trechos confirmados.";
  const result = { ...base, dialogue_tools_status:"partial", dialogue_tools_error_code:"report_gap",
    dialogue_tools_evidence_mode:dialogue_evidence_mode, dialogue_tools_reply_kind:"report_analysis",
    dialogue_tools_reply_characters:note.length, dialogue_tools_recall_characters:0,
    dialogue_tools_observation_count:1,
    response_text:base.response_text.split("Dialogue reply:")[0] + "Analysis: " + canonicalLiteral(note)
      + '\nSelected report: "documentation"\nObserved quote: "Treze itens atuais."' };
  return { ...reply, content:null, projection:{ ...reply.projection, schema_version:"jarvis-local-dialogue-tools-v2", result }};
}
test("a missing group report preserves the excerpt and failed receipt after a lost response and reopening", async () => {
  const route = {run_id:sendId, error_code:"group_chat_report_gap"};
  const reply = partialReport();
  const saved = page({messages:[message(1), reply], runs:[runRow("failed", route)]});
  const r = rig([page(), new Error("lost"), run("failed", route), page({runs:[runRow("failed", {...route, error_code:null})]}),
    run("failed", route), saved, saved], reportOptions);
  try {
    await r.open(); fill(r); await selectReports(r);
    r.nodes["live-group-chat-consent"].checked = true; await r.nodes["live-group-chat-form"].submit();
    assert.equal(r.calls[1].body.coverage, "all_authorized");
    assert.equal(r.panel.getState().busy, true);
    await r.panel.refresh();
    assert.equal(r.panel.getState().busy, true);
    await r.nodes["live-group-chat-form"].submit(); await r.panel.refresh();
    for (const reopen of [false, true]) {
      if (reopen) { r.panel.close(); await r.panel.open(groupId); }
      assert.equal(r.panel.getState().busy, false);
      assert.equal(r.panel.getState().errorCode, "group_chat_report_gap");
      assert.match(r.nodes["live-group-chat-status"].textContent, /parcial.*não foi concluído/);
      const rendered = r.nodes["live-group-chat-messages"].children[1];
      assert.equal(rendered.dataset.status, "partial");
      assert.match(rendered.children[1].textContent, /Não consegui concluir/);
      assert.equal(rendered.children[2].textContent, "documentation\nTreze itens atuais.");
      assert.equal(rendered.children.at(-1).children.at(-1).textContent, reply.projection.result.response_text);
      assert.deepEqual(buttons(rendered), []);
      assert.equal(coverageBox(r).checked, false);
    }
    assert.equal(r.calls.filter(call => call.method === "POST").length, 1);
    assert.equal(r.calls[2].path, "/api/group-runs/" + sendId);
  } finally { r.panel.dispose(); }
});
test("the history retains verified partials without enabling coverage or a handoff", async () => {
  const r = rig([page({messages:[partialReport()]})]);
  try {
    await r.open();
    assert.equal(coverageRow(r).hidden, true);
    const item = r.nodes["live-group-chat-messages"].children[0];
    assert.equal(item.dataset.status, "partial");
    assert.deepEqual(buttons(item), []);
  } finally {r.panel.dispose();}
});
test("partial group reports reject noncanonical projections, parent links and contradictory run statuses", async () => {
  for (const corrupt of [
    (p, result) => { result.dialogue_tools_error_code = null; },
    (p, result) => { result.dialogue_tools_status = "completed"; },
    (p, result) => { result.dialogue_tools_recall_characters = 1; },
    (p, result) => { result.response_text += "\nConversation recall: forged"; },
    p => { p.messages[0].parent_message_id = messageId(1); },
    p => { p.runs[0].status = "unknown"; },
    p => { p.runs[0].status = "cancelled"; },
  ]) {
    const data = page({messages:[partialReport()], runs:[runRow("failed", {error_code:"group_chat_report_gap"})]});
    corrupt(data, data.messages[0].projection.result);
    const r = rig([data], reportOptions);
    try {
      await r.open();
      assert.equal(r.panel.getState().errorCode, "invalid_response");
      assert.equal(r.nodes["live-group-chat-messages"].children.length, 0);
      assert.ok(r.calls.every(call => call.method === "GET"));
    } finally {r.panel.dispose();}
  }
});
function completeReport(quote = "Treze itens atuais.") {
  const reply = dialogue();
  const {dialogue_status, dialogue_error_code, dialogue_evidence_mode, dialogue_reply_characters,
    dialogue_recall_characters, ...base} = reply.projection.result;
  const summary = "Há 13 itens.", recall = "Não identifiquei uma declaração sua para responder a essa parte; não sei.";
  const result = { ...base, dialogue_tools_status: dialogue_status, dialogue_tools_error_code: dialogue_error_code,
    dialogue_tools_evidence_mode: dialogue_evidence_mode, dialogue_tools_reply_kind: "report_analysis",
    dialogue_tools_reply_characters: summary.length, dialogue_tools_recall_characters: recall.length,
    dialogue_tools_observation_count: 1,
    response_text: base.response_text.split("Dialogue reply:")[0] + "Analysis: " + canonicalLiteral(summary)
      + '\nSelected report: "documentation"\nObserved quote: ' + canonicalLiteral(quote) + '\nConversation recall: ' + canonicalLiteral(recall) };
  return {...reply, content: null, projection: {...reply.projection, schema_version: "jarvis-local-dialogue-tools-v2", result}};
}
test("adaptive group report uses the saved v2 schema for its readable text and citation", async () => {
  const r = rig([page({messages: [completeReport()]})]);
  try {
    await r.open();
    assert.equal(r.panel.getState().status, "ready");
    const rendered = r.nodes["live-group-chat-messages"].children[0];
    assert.equal(rendered.children[1].textContent, "Há 13 itens.");
    assert.ok(rendered.children[2].children.some(el => el.textContent.endsWith("\nTreze itens atuais.")));
  } finally { r.panel.dispose(); }
});
test("projected assistant wire carries canonical text once and renders natural prose plus exact details", async () => {
  const reply = dialogue(), canonical = reply.content;
  const r = rig([page({ messages: [{ ...reply, content: null }] })]);
  try { await r.open(); const rendered = r.nodes["live-group-chat-messages"].children[0];
    assert.equal(rendered.children[1].textContent, "Resposta natural do pesquisador.");
    assert.equal(rendered.children[2].children.at(-1).textContent, canonical);
    assert.equal(r.panel.getState().status, "ready"); }
  finally { r.panel.dispose(); }
});
test("failed natural projection with null wire content retains full canonical fallback", async () => {
  const reply = dialogue(), canonical = reply.content;
  const r = rig([page({ messages: [{ ...reply, content: null, projection: { ...reply.projection,
    result: { ...reply.projection.result, dialogue_reply_characters: 999 } } }] })]);
  try { await r.open(); const rendered = r.nodes["live-group-chat-messages"].children[0];
    assert.equal(rendered.children[1].textContent, canonical);
    assert.equal(rendered.children[2].children.at(-1).textContent, canonical); }
  finally { r.panel.dispose(); }
});
test("maximum supplementary Unicode canonical remains intact without duplicate wire text", async () => {
  const canonical = "😀".repeat(131072), reply = dialogue();
  const r = rig([page({ messages: [{ ...reply, content: null, projection: { ...reply.projection,
    result: { ...reply.projection.result, response_text: canonical } } }] })]);
  try { await r.open(); const rendered = r.nodes["live-group-chat-messages"].children[0];
    assert.equal(rendered.children[1].textContent, canonical);
    assert.equal([...rendered.children[2].children.at(-1).textContent].length, 131072); }
  finally { r.panel.dispose(); }
});
for (const value of [message(1, { content: null }), dialogue(2, { content: null, projection: null }),
  (() => { const reply = dialogue(); return { ...reply, content: "different canonical text" }; })(),
  (() => { const reply = dialogue(); return { ...reply, content: null,
    projection: { ...reply.projection, result: { ...reply.projection.result, response_text: null } } }; })()]) {
  test("null or mismatched content without valid assistant canonical source is refused", async () => {
    const r = rig([page({ messages: [value] })]);
    try { await r.open(); assert.equal(r.panel.getState().errorCode, "invalid_response");
      assert.equal(r.nodes["live-group-chat-messages"].children.length, 0); }
    finally { r.panel.dispose(); }
  });
}
for (const change of [{ schema_version: "bad" }, { next_cursor: "1\n" }, { next_cursor: "01" },
  { group: { group_id: groupId + "\n", title: "bad", agent_ids: [agentId(1), agentId(2)] } },
  { messages: [message(1), message(1)] }, { messages: [message(1, { speaker_agent_id: agentId(9), request_id: requestId(1) })] },
  { runs: [runRow("completed", { error_code: "private upstream error" })] }]) {
  test("malformed group page is refused without output or work " + JSON.stringify(change), async () => {
    const r = rig([page(change)]);
    try { await r.open(); assert.equal(r.panel.getState().errorCode, "invalid_response");
      assert.equal(r.nodes["live-group-chat-messages"].children.length, 0); assert.equal(r.calls.length, 1); }
    finally { r.panel.dispose(); }
  });
}
test("accessor-bearing group records are refused without invoking the getter", async () => {
  const value = page(); Object.defineProperty(value, "schema_version", { enumerable: true, get() { assert.fail("getter called"); } });
  const r = rig([value]);
  try { await r.open(); assert.equal(r.panel.getState().errorCode, "invalid_response"); }
  finally { r.panel.dispose(); }
});
test("visibility and busy callbacks are scoped; disposing removes handlers and forbids work", async () => {
  const visible = [], r = rig([page()], { onVisibility: id => visible.push(id) });
  await r.open(); assert.deepEqual(visible, [groupId]); r.panel.close(); assert.deepEqual(visible, [groupId, null]);
  r.panel.dispose(); await r.panel.open(groupId); await r.nodes["live-group-chat-form"].submit();
  assert.equal(r.calls.length, 1); assert.deepEqual(r.busy, [true, false]);
});
test("same running receipt is checked without repainting controls or interrupting the final transcript", async t => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const r = rig([page(), run(), ...Array.from({ length: 13 }, () => run()),
    run("completed"), recentReply()], { pollIntervalMs: 500 });
  try {
    await r.open(); fill(r);
    const status = r.nodes["live-group-chat-status"];
    const label = Object.getOwnPropertyDescriptor(Element.prototype, "textContent");
    let runningWrites = 0;
    Object.defineProperty(status, "textContent", { get: label.get, set(value) {
      if (/em andamento/i.test(value)) runningWrites++;
      label.set.call(this, value);
    } });
    const sent = r.nodes["live-group-chat-form"].submit(); await flush();
    assert.match(status.textContent, /em andamento/i);
    for (const delay of [500,500,500,500,750,750,750,750,750,750,750,750,1000]) {
      t.mock.timers.tick(delay); await flush();
    }
    assert.equal(r.calls.filter(c => c.path === "/api/group-runs/" + runId(1)).length, 14);
    await sent;
    assert.equal(r.panel.getState().busy, false);
    assert.match(r.nodes["live-group-chat-messages"].textContent, /Resposta natural/);
    assert.equal(r.calls.filter(c => c.method === "POST").length, 1);
    assert.equal(runningWrites, 1);
  } finally { r.panel.dispose(); t.mock.timers.reset(); }
});

test("terminal cancellation wakes a sleeping poll immediately without another status request", async t => {
  t.mock.timers.enable({ apis: ["setTimeout", "Date"], now: 0 });
  const detail = { error_code: "group_chat_cancelled" };
  let readAt;
  const r = rig([page(), run(), run(), run("cancelled", detail), () => {
    readAt = Date.now();
    return page({ messages: [dialogue()], runs: [runRow("cancelled", detail)] });
  }], { pollIntervalMs: 500 });
  try {
    await r.open(); fill(r);
    const sent = r.nodes["live-group-chat-form"].submit(); await flush();
    t.mock.timers.tick(10);
    await r.nodes["live-group-chat-cancel"].click(); await flush();
    t.mock.timers.tick(490); await flush(); await sent;
    assert.equal(readAt, 10);
    assert.deepEqual(r.calls.map(c => c.method), ["GET", "POST", "GET", "POST", "GET"]);
    assert.equal(r.panel.getState().errorCode, "cancelled");
    assert.match(r.nodes["live-group-chat-messages"].textContent, /Resposta natural/);
  } finally { r.panel.dispose(); t.mock.timers.reset(); }
});

test("group wait copy distinguishes dispatch, validated running and the final history read", async t => {
  const ack = deferred(), final = deferred(), transcript = deferred();
  const r = rig([page(), () => ack.promise, () => final.promise, () => transcript.promise]);
  t.after(() => r.panel.dispose());
  await r.open(); fill(r);
  const notice = r.nodes["live-group-chat-status"];
  const sent = r.nodes["live-group-chat-form"].submit(); await flush();
  assert.match(notice.textContent, /Enviando pedido/);
  ack.resolve(run()); await flush();
  assert.match(notice.textContent, /em andamento/);
  final.resolve(run("completed")); await flush();
  assert.match(notice.textContent, /Conferindo o histórico/);
  assert.equal(r.nodes["live-group-chat-messages"].textContent, "");
  transcript.resolve(recentReply()); await sent;
  assert.equal(notice.textContent, "Conversa do grupo");
  assert.match(r.nodes["live-group-chat-messages"].textContent, /Resposta natural/);
});

test("nonterminal cancellation cannot wake a poll and session loss retires its pending timer", async t => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const r = rig([page(), run(), run(), run()], { pollIntervalMs: 500 });
  try {
    await r.open(); fill(r);
    const sent = r.nodes["live-group-chat-form"].submit(); await flush();
    t.mock.timers.tick(10);
    await r.nodes["live-group-chat-cancel"].click(); await flush();
    t.mock.timers.tick(489); await flush();
    assert.equal(r.calls.length, 4);
    assert.match(r.nodes["live-group-chat-status"].textContent, /em andamento/);
    r.panel.pageHide(); t.mock.timers.tick(5000); await sent;
    assert.equal(r.calls.length, 4);
    assert.equal(r.panel.getState().groupId, null);
  } finally { r.panel.dispose(); t.mock.timers.reset(); }
});

test("explicit cancellation posts only the same run and preserves already published replies", async () => {
  const pending = deferred(), r = rig([page(), run(), () => pending.promise, run(),
    page({ messages: [dialogue()], runs: [runRow("cancelled", { error_code: "group_chat_cancelled" })] })]);
  try { await r.open(); fill(r); const sent = r.nodes["live-group-chat-form"].submit(); await flush();
    assert.equal(r.nodes["live-group-chat-cancel"].disabled, false);
    await r.nodes["live-group-chat-cancel"].click();
    assert.deepEqual([r.calls[3].method, r.calls[3].path, r.calls[3].body], ["POST", `/api/group-runs/${runId(1)}/cancel`, {}]);
    assert.match(r.nodes["live-group-chat-status"].textContent, /em andamento/i);
    pending.resolve(run("cancelled", { error_code: "group_chat_cancelled" })); await sent;
    assert.equal(r.panel.getState().errorCode, "cancelled"); assert.equal(r.panel.getState().busy, false);
    assert.match(r.nodes["live-group-chat-messages"].textContent, /Resposta natural/);
    assert.equal(r.calls.filter(call => call.path.endsWith("/messages") && call.method === "POST").length, 1); }
  finally { r.panel.dispose(); }
});
test("terminal cancellation receipt after polling failed clears uncertainty without another POST", async () => {
  const detail = { error_code: "group_chat_cancelled" };
  const r = rig([page(), run(), new Error("poll failed"), run("cancelled", detail),
    page({ messages: [dialogue()], runs: [runRow("cancelled", detail)] })]);
  try {
    await r.open(); fill(r); await r.nodes["live-group-chat-form"].submit();
    assert.equal(r.panel.getState().busy, true);
    await r.nodes["live-group-chat-cancel"].click();
    assert.equal(r.panel.getState().errorCode, "cancelled");
    assert.match(r.nodes["live-group-chat-status"].textContent, /cancelamento confirmado/i);
    await r.panel.refresh();
    assert.equal(r.panel.getState().errorCode, "cancelled");
    assert.equal(r.panel.getState().busy, false);
    assert.deepEqual(r.calls.map(call => call.method), ["GET", "POST", "GET", "POST", "GET"]);
  } finally { r.panel.dispose(); }
});
test("late running cancellation acknowledgement cannot resurrect a completed run", async () => {
  const pending = deferred(), acknowledgement = deferred();
  const r = rig([page(), run(), () => pending.promise, () => acknowledgement.promise,
    page({ messages: [dialogue()], runs: [runRow("completed")] })]);
  try { await r.open(); fill(r); const sent = r.nodes["live-group-chat-form"].submit(); await flush();
    const cancelled = r.nodes["live-group-chat-cancel"].click(); await flush();
    pending.resolve(run("completed")); await sent;
    acknowledgement.resolve(run()); await cancelled;
    assert.equal(r.panel.getState().busy, false); assert.equal(r.nodes["live-group-chat-cancel"].disabled, true);
    assert.equal(r.calls.length, 5); }
  finally { r.panel.dispose(); }
});
test("cancel timeout is bounded even when transport ignores abort, with no automatic retry", async () => {
  const pending = deferred(), r = rig([page(), run(), new Error("poll transport"), () => pending.promise], { readTimeoutMs: 5 });
  try { await r.open(); fill(r); await r.nodes["live-group-chat-form"].submit();
    await r.nodes["live-group-chat-cancel"].click(); assert.equal(r.panel.getState().errorCode, "cancel_unknown");
    assert.equal(r.calls.length, 4); r.panel.pageHide(); pending.resolve(run("cancelled")); await flush();
    assert.equal(r.panel.getState().busy, false); assert.equal(r.panel.getState().groupId, null); }
  finally { r.panel.dispose(); }
});
test("unbounded running answers in a zero-delay injected transport still yield to total timeout", async () => {
  const r = rig([page(), run(), ...Array.from({ length: 40 }, () => run())], { waitTimeoutMs: 8, pollIntervalMs: 0 });
  try { await r.open(); fill(r); await r.nodes["live-group-chat-form"].submit();
    assert.equal(r.panel.getState().errorCode, "timeout"); assert.equal(r.calls.filter(call => call.method === "POST").length, 1); }
  finally { r.panel.dispose(); }
});
test("polling refuses a different run without requesting or publishing its history", async () => {
  const r = rig([page(), run(), run("completed", { run_id: runId(2) })]);
  try { await r.open(); fill(r); await r.nodes["live-group-chat-form"].submit();
    assert.equal(r.panel.getState().errorCode, "mutation_unknown"); assert.equal(r.panel.getState().runId, runId(1));
    assert.equal(r.nodes["live-group-chat-messages"].children.length, 0); assert.equal(r.calls.length, 3); }
  finally { r.panel.dispose(); }
});
test("external Core work blocks synthetic sends, group switches and mention clicks", async () => {
  const r = rig();
  try { await r.open(); r.panel.update({ paired: true, sessionRef: session, status: "waiting" });
    fill(r); await r.nodes["live-group-chat-form"].submit(); await r.panel.open(id("group-", 2));
    await buttons(r.nodes["live-group-chat-members"])[0].click();
    assert.equal(r.calls.length, 1); assert.equal(r.panel.getState().groupId, groupId); assert.equal(r.nodes["live-group-chat-send"].disabled, true); }
  finally { r.panel.dispose(); }
});

test("group message time is compact while the exact timestamp remains available", async () => {
  const timestamp = "2026-11-15T12:07:23.123456+00:00", expected = formatGroupMessageTime(timestamp);
  assert.match(expected.label, /^\d{2}:\d{2}$/);
  assert.equal(expected.datetime, timestamp); assert.equal(expected.title, timestamp);
  const r = rig([page({ messages: [message(1, { created_at: timestamp }), dialogue()] })]);
  try { await r.open(); const [human, assistant] = r.nodes["live-group-chat-messages"].children;
    const [avatar, author, time] = human.children[0].children;
    assert.equal(avatar.textContent, "V"); assert.equal(avatar.attributes["aria-hidden"], "true");
    assert.equal(author.textContent, "Você"); assert.equal(time.textContent, expected.label);
    assert.equal(time.attributes.datetime, timestamp); assert.equal(time.title, timestamp);
    assert.doesNotMatch(human.children[0].textContent, /2026-11-15T/);
    assert.equal(assistant.children[0].children[0].textContent, "P");
    assert.equal(assistant.children[0].children[1].textContent, "Pesquisador");
    assert.equal(assistant.children[2].tagName, "details");
    assert.equal(assistant.children[2].attributes.open, undefined); }
  finally { r.panel.dispose(); }
});
for (const value of [null, undefined, 4, {}, "not a date", "2026-02-30T12:00:00Z", "2026-11-15T24:00:00Z"]) {
  test("invalid display timestamp is unavailable without a crash: " + String(value), () => {
    assert.deepEqual(formatGroupMessageTime(value), { label: "Horário indisponível", datetime: null, title: "Horário indisponível" });
  });
}

test("group highlights only the selection and shortcuts require consent and use the form", async () => {
  const r = rig([page({ messages: [dialogue()] })]);
  try {
    await r.open();
    const field = name => r.nodes["live-group-chat-" + name];
    const chips = buttons(field("members"));
    const current = () => chips.map(chip => chip.attributes["aria-current"]);
    assert.match(field("messages").children[0].attributes["aria-label"], /^Pesquisador · /);
    field("recipient").value = agentId(2); field("recipient").change();
    assert.deepEqual(current(), ["false", "true"]);
    const submissions = [];
    field("form").requestSubmit = submitter => submissions.push(submitter);
    const key = options => field("query").events.get("keydown")({ key: "Enter", preventDefault() {}, ...options });
    field("query").value = "Olá";
    key({ ctrlKey: true });
    field("consent").checked = true;
    key({}); key({ ctrlKey: true, repeat: true }); key({ metaKey: true, isComposing: true });
    assert.equal(submissions.length, 0);
    key({ ctrlKey: true });
    assert.deepEqual(submissions, [field("send")]);
    await chips[0].click();
    assert.deepEqual(current(), ["false", "false"]);
    assert.equal(field("consent").checked, false);
    assert.equal(r.calls.length, 1);
  } finally { r.panel.dispose(); }
});

test("participant roles are summarized without changing mention identity or the full description", async () => {
  const role = "Analise os documentos com atenção. ".repeat(50), r = rig([page({ agents: [agent(1, { role }), agent(2)] })]);
  try { await r.open(); const chip = buttons(r.nodes["live-group-chat-members"])[0];
    assert.equal(chip.title, role); assert.equal(chip.attributes["aria-label"], "@Pesquisador");
    const summary = chip.children[1].children[1].textContent;
    assert.equal([...summary].length, 89); assert.ok(summary.endsWith("…"));
    assert.doesNotMatch(chip.textContent, /online/i); await chip.click();
    assert.equal(r.nodes["live-group-chat-query"].value, "@Pesquisador "); assert.equal(r.calls.length, 1); }
  finally { r.panel.dispose(); }
});

test("native select option replacement preserves a valid recipient through refresh and parent selection", async () => {
  const reply = dialogue(), r = rig([page({ messages: [reply] }), page({ messages: [reply] })]);
  try { await r.open(); const select = r.nodes["live-group-chat-recipient"];
    select.value = agentId(2); await r.panel.refresh(); assert.equal(select.value, agentId(2));
    await buttons(r.nodes["live-group-chat-messages"])[0].click();
    assert.equal(select.value, agentId(2)); assert.match(r.nodes["live-group-chat-parent"].textContent, /Pesquisador para Revisor técnico/);
    await buttons(r.nodes["live-group-chat-parent"])[0].click(); assert.equal(select.value, agentId(2));
    assert.equal(select.children.some(option => option.value === agentId(1)), true); assert.equal(r.calls.length, 2); }
  finally { r.panel.dispose(); }
});

test("changing the delegation recipient updates canonical context without rebuilding or dispatching", async () => {
  const r = rig([page({ messages: [dialogue()] })]);
  try { await r.open(); await buttons(r.nodes["live-group-chat-messages"])[0].click();
    const select = r.nodes["live-group-chat-recipient"], option = select.children[1];
    select.value = agentId(2); await select.change();
    assert.equal(select.children[1], option); assert.equal(select.value, agentId(2));
    assert.match(r.nodes["live-group-chat-parent"].textContent, /Pesquisador para Revisor técnico/);
    await buttons(r.nodes["live-group-chat-members"])[1].click();
    assert.equal(select.value, ""); assert.match(r.nodes["live-group-chat-parent"].textContent, /escolha outro destinatário/);
    assert.equal(r.calls.length, 1); assert.equal(r.nodes["live-group-chat-delegation-consent"].checked, false); }
  finally { r.panel.dispose(); }
});

test("delegation authorization is actually hidden and disabled unless a verified parent is selected", async () => {
  const r = rig([page({ messages: [dialogue()] })]);
  const input = r.nodes["live-group-chat-delegation-consent"], wrapper = r.nodes["live-group-chat-delegation-wrap"];
  try { await r.open(); assert.equal(input.hidden, true); assert.equal(input.disabled, true); assert.equal(wrapper.hidden, true);
    await buttons(r.nodes["live-group-chat-messages"])[0].click();
    assert.equal(input.hidden, false); assert.equal(input.disabled, false); assert.equal(wrapper.hidden, false);
    input.checked = true; await buttons(r.nodes["live-group-chat-parent"])[0].click();
    assert.equal(input.hidden, true); assert.equal(input.disabled, true); assert.equal(wrapper.hidden, true); assert.equal(input.checked, false);
    await buttons(r.nodes["live-group-chat-messages"])[0].click(); input.checked = true; r.panel.pageHide();
    assert.equal(input.hidden, true); assert.equal(input.disabled, true); assert.equal(input.checked, false); }
  finally { r.panel.dispose(); }
});

function scrollable(r, rowHeight = 100, clientHeight = 200) {
  const node = r.nodes["live-group-chat-scroll"]; let top = 0;
  Object.defineProperties(node, {
    scrollHeight: { get: () => r.nodes["live-group-chat-messages"].children.length * rowHeight },
    clientHeight: { value: clientHeight },
    scrollTop: { get: () => top, set: value => { top = Math.max(0, Math.min(value, node.scrollHeight - clientHeight)); } },
  });
  return node;
}
const transcript = (first, last) => Array.from({ length: last - first + 1 }, (_unused, index) => message(first + index));

test("opening a group shows recent messages and GET refresh follows only near the end", async () => {
  const r = rig([page({ messages: transcript(1, 3) }), page({ messages: transcript(1, 4) }), page({ messages: transcript(1, 5) })]);
  const scroll = scrollable(r);
  try { await r.open(); assert.equal(scroll.scrollTop, 100);
    scroll.scrollTop = 5; await r.panel.refresh(); assert.equal(scroll.scrollTop, 5);
    scroll.scrollTop = 190; await r.panel.refresh(); assert.equal(scroll.scrollTop, 300);
    assert.ok(r.calls.every(call => call.method === "GET")); }
  finally { r.panel.dispose(); }
});

test("pagination preserves the older-message reading anchor through prepend", async () => {
  const r = rig([page({ messages: transcript(4, 6), next_cursor: "4" }), page({ messages: transcript(1, 3) })]);
  const scroll = scrollable(r);
  try { await r.open(); scroll.scrollTop = 20; await r.nodes["live-group-chat-older"].click();
    assert.equal(scroll.scrollTop, 320); assert.equal(scroll.scrollHeight, 600);
    assert.equal(r.calls[1].path, `/api/groups/${groupId}/chat/before/4`); }
  finally { r.panel.dispose(); }
});

test("an explicit own send follows its new reply without automatic extra submissions", async () => {
  const r = rig([page({ messages: transcript(1, 5) }), run(), run("completed"),
    page({ messages: transcript(1, 6), runs: [runRow("completed")] })]);
  const scroll = scrollable(r);
  try { await r.open(); scroll.scrollTop = 20; fill(r); await r.nodes["live-group-chat-form"].submit();
    assert.equal(scroll.scrollTop, 400); assert.equal(r.calls.filter(call => call.method === "POST").length, 1); }
  finally { r.panel.dispose(); }
});

test("new group hydration focuses the composer once, not on refresh or reopening the same group", async () => {
  const r = rig([page(), page(), page()]);
  try { await r.open(); const query = r.nodes["live-group-chat-query"];
    assert.equal(query.focusCount, 1); assert.equal(r.document.listenerCount(), 0);
    await r.panel.refresh(); await r.panel.open(groupId); assert.equal(query.focusCount, 1);
    assert.equal(r.document.listenerCount(), 0); }
  finally { r.panel.dispose(); }
});

for (const event of ["pointerdown", "keydown", "focusin"]) {
  test("user interaction retires deferred composer focus during group load: " + event, async () => {
    const pending = deferred(), r = rig([() => pending.promise]);
    try { r.panel.update({ paired: true, sessionRef: session, status: "ready" });
      const opened = r.panel.open(groupId); await flush(); assert.equal(r.document.listenerCount(), 3);
      r.document.dispatch(event); pending.resolve(page()); await opened;
      assert.equal(r.nodes["live-group-chat-query"].focusCount, undefined); assert.equal(r.document.listenerCount(), 0); }
    finally { r.panel.dispose(); }
  });
}
test("failed or retired loads never move focus into stale group context", async () => {
  const failed = rig([new Error("read error")]);
  try { await failed.open(); assert.equal(failed.nodes["live-group-chat-query"].focusCount, undefined);
    assert.equal(failed.document.listenerCount(), 0); }
  finally { failed.panel.dispose(); }
  const pending = deferred(), r = rig([() => pending.promise]);
  try { r.panel.update({ paired: true, sessionRef: session, status: "ready" }); const opened = r.panel.open(groupId); await flush();
    r.panel.update({ paired: true, sessionRef: other, status: "ready" }); pending.resolve(page()); await opened;
    assert.equal(r.nodes["live-group-chat-query"].focusCount, undefined); assert.equal(r.document.listenerCount(), 0); }
  finally { r.panel.dispose(); }
});
