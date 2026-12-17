import test from "node:test";
import assert from "node:assert/strict";
import { createLiveChatView, sendsOnEnter } from "../live-chat-view.mjs";

class Element {
  constructor(tag = "div") { this.tagName = tag; this.children = []; this.dataset = {}; this.attributes = {};
    this.hidden = false; this._text = ""; this.handlers = {}; this.open = false; }
  set textContent(value) { this._text = String(value); this.children = []; }
  get textContent() { return this._text + this.children.map((child) => child.textContent).join(""); }
  set innerHTML(_value) { assert.fail("HTML sink forbidden"); }
  append(...children) { this.children.push(...children); }
  insertBefore(child, reference) { const old = this.children.indexOf(child); if (old >= 0) this.children.splice(old, 1);
    this.children.splice(reference ? this.children.indexOf(reference) : this.children.length, 0, child); }
  removeChild(child) { this.children.splice(this.children.indexOf(child), 1); }
  replaceChildren(...children) { this._text = ""; this.children = children; }
  setAttribute(name, value) { this.attributes[name] = value; }
  addEventListener(name, action) { this.handlers[name] = action; }
}
const session = "session://web-live/" + "b".repeat(32);
const ticket = (n = 1) => "web-request-" + n.toString(16).padStart(32, "0");
const result = (n = 1, changes = {}) => ({ query: `Pergunta ${n}`, response_text: `Final integral ${n}`,
  intent: "analysis", governance_decision: "allow", authority: "none", generative_status: "disabled",
  evidence_mode: "core_local", memory_record_ref: "mem-record-0123abcd", timestamp: "2026-11-01T12:00:00Z", ...changes });
const state = (n = 1, changes = {}) => ({ status: "completed", sessionRef: session, ticket: ticket(n),
  result: result(n), errorCode: null, ...changes });
function setup(options = {}) {
  const nodes = new Map(["live-shell", "live-chat", "live-chat-messages", "live-chat-empty"].map((id) => [id, new Element()]));
  const document = { getElementById: (id) => nodes.get(id), createElement: (tag) => new Element(tag) };
  return { view: createLiveChatView({ document, ...options }), nodes,
    messages: () => nodes.get("live-chat-messages").children,
    text: () => nodes.get("live-chat-messages").textContent };
}
test("empty view does not invent messages or persist to browser storage", () => {
  const { view, messages, nodes } = setup(); view.update({ status: "ready", sessionRef: session, result: null });
  assert.equal(messages().length, 0); assert.equal(nodes.get("live-chat-empty").hidden, false);
  assert.equal(nodes.get("live-shell").dataset.chat, "idle");
});
test("completed turns form a readable ordered thread and canonical remains exact in details", () => {
  const { view, messages, text, nodes } = setup();
  view.update(state(1)); view.update(state(2));
  assert.equal(messages().length, 4); assert.deepEqual(messages().map((m) => m.dataset.role), ["user", "assistant", "user", "assistant"]);
  assert.ok(text().indexOf("Pergunta 1") < text().indexOf("Pergunta 2"));
  assert.equal(nodes.get("live-shell").dataset.chat, "active");
  assert.equal(messages()[1].children.find((x) => x.tagName === "details").open, false);
  assert.ok(text().includes("Final integral 1"));
});
test("validated projection only replaces visible prose, keeps recall and exact canonical accessible", () => {
  const { view, messages } = setup(); const current = state(1); view.update(current);
  view.project(current, { analysis: "Treze itens revisados.", recall: "Você declarou anteriormente: “cobalto”",
    citations: [{ sourceRef: "documentation", quote: "13 reviewed items" }], evidenceMode: "live" });
  const assistant = messages()[1];
  assert.match(assistant.children.find((x) => x.className === "chat-message-body").textContent, /Treze itens revisados/);
  assert.match(assistant.textContent, /cobalto/); assert.match(assistant.textContent, /13 reviewed items/);
  assert.match(assistant.children.find((x) => x.tagName === "details").textContent, /Final integral 1/);
});
test("literal untrusted HTML/markdown never becomes executable markup", () => {
  const { view, messages } = setup(); const current = state(1, { result: result(1, { response_text: '<img src=x onerror="bad()"> **data**' }) });
  view.update(current); view.project(current, { analysis: '<script>bad()</script>', recall: "Não sei.", citations: [] });
  assert.equal(messages()[1].children.find((x) => x.className === "chat-message-body").textContent, '<script>bad()</script>');
  assert.match(messages()[1].textContent, /onerror/);
});
test("candidate technical text never flashes in the reading body while the parser is pending or refuses", () => {
  const { view, messages } = setup(); const current = state(1, { result: result(1, {
    conversation_status: "completed", response_text: "TECHNICAL_NATIVE_PRELUDE" }) });
  view.update(current);
  assert.equal(messages()[1].children[1].textContent, "Preparando a leitura da resposta…");
  assert.match(messages()[1].children.find((x) => x.tagName === "details").textContent, /TECHNICAL_NATIVE_PRELUDE/);
  view.project(current, null);
  assert.doesNotMatch(messages()[1].children[1].textContent, /TECHNICAL_NATIVE_PRELUDE/);
  assert.match(messages()[1].children[1].textContent, /resposta completa/);
});
test("same-ticket recovery is idempotent and unrelated old projection cannot touch latest message", () => {
  const { view, messages, text } = setup(); view.update(state(1)); view.update(state(1));
  assert.equal(messages().length, 2); view.update(state(2));
  view.project(state(1), { analysis: "STALE", recall: "STALE", citations: [] });
  assert.doesNotMatch(text(), /STALE/); assert.equal(messages().length, 4);
});
test("changed snapshot refuses late projection and does not silently rewrite a known ticket", () => {
  const { view, text } = setup(); view.update(state(1));
  view.project(state(1, { result: result(1, { response_text: "tampered" }) }), { analysis: "STALE", citations: [] });
  assert.doesNotMatch(text(), /STALE|tampered/);
});
test("governance refusal/conditions remain visible and cannot be masked by a projection", () => {
  for (const decision of ["block", "defer_for_validation", "allow_with_conditions"]) {
    const { view, messages } = setup(); const current = state(1, { result: result(1, { governance_decision: decision }) });
    view.update(current); view.project(current, { analysis: "FALSE_SUCCESS", citations: [] });
    assert.doesNotMatch(messages()[1].textContent, /FALSE_SUCCESS/); assert.match(messages()[1].textContent, /Final integral/);
    assert.match(messages()[1].textContent, /Bloqueado|validação|condições/);
  }
});
test("pending request is distinct from completed Core output, stopped wait does not claim cancellation", () => {
  const { view, text, messages } = setup(); view.update(state(1)); view.stage("Segunda pergunta");
  view.update(state(2, { status: "submitting", ticket: null, result: null }));
  assert.equal(messages().length, 4); assert.match(text(), /Segunda pergunta/); assert.match(text(), /Enviando/);
  view.update(state(2, { status: "stopped", result: null, errorCode: "wait_stopped" }));
  assert.match(text(), /Core pode continuar/); assert.doesNotMatch(text(), /cancelada|concluída/);
  view.update(state(2)); assert.equal(messages().length, 4);
});
test("a new explicit submission replaces stopped pending text, repeated notifications keep its nodes", () => {
  const { view, messages, text } = setup(); view.update({ status: "ready", sessionRef: session, result: null });
  view.stage("Pergunta interrompida"); view.update(state(1, { status: "submitting", result: null }));
  view.update(state(1, { status: "stopped", result: null, errorCode: "wait_stopped" }));
  view.stage("Outra pergunta enviada"); view.update(state(2, { status: "submitting", ticket: null, result: null }));
  assert.match(text(), /Outra pergunta enviada/); assert.doesNotMatch(text(), /Pergunta interrompida/);
  const user = messages()[0]; view.update(state(2, { status: "submitting", result: null }));
  assert.equal(messages()[0], user); assert.equal(messages().length, 2);
});
test("foreign session/disconnect/invalid-response/page cleanup remove all ephemeral content", () => {
  for (const change of [{ sessionRef: null }, { sessionRef: "session://web-live/" + "c".repeat(32) }, { errorCode: "invalid_response" }]) {
    const { view, text } = setup(); view.update(state(1)); view.update({ status: "ready", result: null, sessionRef: session, ...change });
    assert.equal(text(), "");
  }
  const { view, text } = setup(); view.update(state(1)); view.clear(); assert.equal(text(), "");
});
test("bounded transcript drops old rendered pairs without deleting Core memory", () => {
  const { view, messages, text } = setup({ maxTurns: 2 });
  for (let i = 1; i <= 4; i++) view.update(state(i));
  assert.equal(messages().length, 4); assert.doesNotMatch(text(), /Pergunta 1|Pergunta 2/); assert.match(text(), /Pergunta 4/);
});
test("updates and projection preserve old message nodes and open source disclosures", () => {
  const { view, messages } = setup(); view.update(state(1));
  const first = messages()[1], details = first.children.find((x) => x.tagName === "details"); details.open = true;
  view.update(state(1)); view.update(state(2));
  assert.equal(messages()[1], first); assert.equal(details.open, true);
  view.project(state(2), { analysis: "Readable", recall: "Memory", citations: [] });
  assert.equal(messages()[1], first); assert.equal(details.open, true);
  const second = messages()[3], currentDetails = second.children.find((x) => x.tagName === "details"); currentDetails.open = true;
  view.update(state(2)); view.project(state(2), { analysis: "Readable", recall: "Memory", citations: [] });
  assert.equal(messages()[3], second); assert.equal(currentDetails.open, true);
});
test("Enter sends, Shift+Enter/IME/modifiers do not submit accidentally", () => {
  assert.equal(sendsOnEnter({ key: "Enter" }), true);
  for (const event of [{ key: "a" }, { key: "Enter", shiftKey: true }, { key: "Enter", isComposing: true },
    { key: "Enter", keyCode: 229 }, { key: "Enter", ctrlKey: true }, { key: "Enter", altKey: true }, { key: "Enter", metaKey: true }]) {
    assert.equal(sendsOnEnter(event), false);
  }
});
test("view-only module is inert for absent DOM rather than becoming a second transport", () => {
  const view = createLiveChatView({ document: {} }); view.stage("test"); view.update(state()); view.project(state(), {}); view.clear();
});
