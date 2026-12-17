import test from "node:test";
import assert from "node:assert/strict";
import { createGroupChatPanel, formatGroupMessageTime } from "../live-group-chat.mjs";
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
function rig(values = [page()], options = {}) {
  const keys = [...ids, "live-group-chat-scroll", "live-group-chat-empty", "live-group-chat-delegation-wrap"];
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
function dialogue(n = 2, changes = {}) {
  const reply = "Resposta natural do pesquisador.", recall = "Não identifiquei uma declaração sua para responder a essa parte; não sei.";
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
  const reply = dialogue(), delegated = { recipient_ids: [agentId(2)], parent_message_id: reply.message_id };
  const r = rig([page({ messages: [reply] }), run("running", delegated), run("completed", delegated), page({ messages: [reply] })]);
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
    assert.deepEqual(r.calls[1].body, { content: "Revise somente a conclusão para o relatório.",
      recipient_ids: [agentId(2)], consent: true, parent_message_id: reply.message_id, delegation_consent: true });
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
  const r = rig([page({ messages: [reply] }), updated, run("running", delegated), run("completed", delegated), updated]);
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
    assert.deepEqual(posts[0].body, { content, ...delegated, consent: true, delegation_consent: true });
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
    assert.equal(r.calls[2].path, `/api/groups/${groupId}/chat`);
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
test("opening persisted running work polls without dispatch, unknown work does not replay", async () => {
  const r = rig([page({ runs: [runRow()] }), run("completed"), page({ runs: [runRow("completed")] })]);
  try { await r.open(); assert.ok(r.calls.every(call => call.method === "GET")); assert.equal(r.panel.getState().busy, false); }
  finally { r.panel.dispose(); }
  const unknown = rig([page({ runs: [runRow("unknown")] })]);
  try { await unknown.open(); assert.equal(unknown.calls.length, 1); assert.equal(unknown.panel.getState().errorCode, "unknown"); }
  finally { unknown.panel.dispose(); }
});
test("a failed batch preserves already published replies and does not retry", async () => {
  const r = rig([page(), run(), run("failed", { error_code: "group_chat_budget_exhausted" }),
    page({ messages: [dialogue()], runs: [runRow("failed", { error_code: "group_chat_budget_exhausted" })] })]);
  try { await r.open(); fill(r); await r.nodes["live-group-chat-form"].submit();
    assert.equal(r.panel.getState().errorCode, "failed"); assert.match(r.nodes["live-group-chat-messages"].textContent, /Resposta natural/);
    assert.equal(r.calls.filter(call => call.method === "POST").length, 1); assert.equal(r.panel.getState().busy, false); }
  finally { r.panel.dispose(); }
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
test("explicit cancellation posts only the same run and preserves already published replies", async () => {
  const pending = deferred(), r = rig([page(), run(), () => pending.promise, run(),
    page({ messages: [dialogue()], runs: [runRow("cancelled", { error_code: "group_chat_cancelled" })] })]);
  try { await r.open(); fill(r); const sent = r.nodes["live-group-chat-form"].submit(); await flush();
    assert.equal(r.nodes["live-group-chat-cancel"].disabled, false);
    await r.nodes["live-group-chat-cancel"].click();
    assert.deepEqual([r.calls[3].method, r.calls[3].path, r.calls[3].body], ["POST", `/api/group-runs/${runId(1)}/cancel`, {}]);
    pending.resolve(run("cancelled", { error_code: "group_chat_cancelled" })); await sent;
    assert.equal(r.panel.getState().errorCode, "cancelled"); assert.equal(r.panel.getState().busy, false);
    assert.match(r.nodes["live-group-chat-messages"].textContent, /Resposta natural/);
    assert.equal(r.calls.filter(call => call.path.endsWith("/messages") && call.method === "POST").length, 1); }
  finally { r.panel.dispose(); }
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
