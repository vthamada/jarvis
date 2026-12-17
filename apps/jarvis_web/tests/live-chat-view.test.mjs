import test from "node:test";
import assert from "node:assert/strict";
import { createLiveChatView, sendsOnEnter, sendsOnShortcut } from "../live-chat-view.mjs";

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
  removeAttribute(name) { delete this.attributes[name]; }
  addEventListener(name, action) { this.handlers[name] = action; }
}
const session = "session://web-live/" + "b".repeat(32);
const ticket = (n = 1) => "web-request-" + n.toString(16).padStart(32, "0");
const result = (n = 1, changes = {}) => ({ query: `Pergunta ${n}`, response_text: `Final integral ${n}`,
  intent: "analysis", governance_decision: "allow", authority: "none", generative_status: "disabled",
  evidence_mode: "core_local", memory_record_ref: "mem-record-0123abcd", timestamp: "2026-11-01T12:00:00Z", ...changes });
const state = (n = 1, changes = {}) => ({ status: "completed", sessionRef: session, ticket: ticket(n),
  result: result(n), errorCode: null, ...changes });
function setup({ clipboard, ...options } = {}) {
  const nodes = new Map(["live-shell", "live-chat", "live-chat-messages", "live-chat-empty"].map((id) => [id, new Element()]));
  nodes.get("live-chat").append(nodes.get("live-chat-messages"));
  const document = { getElementById: (id) => nodes.get(id), createElement: (tag) => new Element(tag),
    defaultView: { navigator: { clipboard } } };
  return { view: createLiveChatView({ document, ...options }), nodes, document,
    messages: () => nodes.get("live-chat-messages").children,
    text: () => nodes.get("live-chat-messages").textContent };
}
test("only real waiting responses carry the activity phase; stop and recovery clear it", () => {
  const { view, messages, text } = setup();
  view.update(state(1)); view.stage("Outra");
  const notify = status => view.update(state(2, { status, result:null }));
  notify("submitting");
  const draft = messages()[3];
  assert.equal(draft.dataset.phase, "submitting");
  notify("waiting"); notify("waiting");
  assert.equal(messages()[3], draft);
  assert.equal(draft.dataset.phase, "waiting");
  assert.equal(draft.dataset.status, "pending");
  notify("stopped");
  assert.equal(draft.dataset.status, "stopped");
  assert.doesNotMatch(text(), /em andamento|Preparando sua resposta/);
  view.update(state(2)); view.update(state(2));
  assert.equal(messages().length, 4);
  assert.equal(messages()[3].dataset.phase, undefined);
});
test("follow only a visible transcript end, never force focus or skip the start of a long answer", () => {
  for (const mode of ["bottom", "reading", "focus", "selection", "hidden", "board", "short"]) {
    const { view:live, document, nodes, messages } = setup();
    const log = nodes.get("live-chat-messages");
    const shell = nodes.get("live-shell");
    const scrolls = [];
    document.defaultView = {
      innerHeight:600, scrollBy:opts=>scrolls.push(opts), getSelection:()=>({isCollapsed:mode !== "selection"}),
    };
    document.hidden = mode === "hidden";
    shell.dataset.view = mode === "board" ? "board" : "talk";
    live.update(state(1));
    live.stage("Outra"); live.update(state(2, {status:"submitting", result:null}));
    log.contains = () => mode === "focus";
    log.getBoundingClientRect = () => ({width:410, bottom:mode === "reading" ? 900 : 530});
    document.createElement = tag => {
      const el = new Element(tag);
      el.focus = () => assert.fail("automatic scrolling must not steal focus");
      el.getBoundingClientRect = () => ({ width:410, top:430, bottom:mode === "short" ? 565 : 1700 });
      return el;
    };
    live.update(state(2)); live.update(state(2));
    assert.equal(messages().length, 4);
    assert.deepEqual(scrolls, mode === "bottom" ? [{top:344, behavior:"instant"}] : [], mode);
  }
});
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
  const sources = assistant.children.find(x => x.tagName === "section");
  assert.match(sources.textContent, /Fontes da resposta/);
  assert.equal(sources.children.at(-1).textContent, "documentation\n13 reviewed items");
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

const copyBox = (message) => message.children.find(item => item.className === "chat-copy-controls");
test("shortcuts do not repeat a submission or override another input handler", () => {
  for (const guard of [{ repeat:true }, { defaultPrevented:true }, { keyCode:229 }, { isComposing:true }]) {
    assert.equal(sendsOnEnter({ key:"Enter", ...guard }), false);
    assert.equal(sendsOnShortcut({ key:"Enter", ctrlKey:true, ...guard }), false);
  }
});
test("validated formatting preserves the time node, exact numbering, recall and clipboard source", async () => {
  const copied = [], { view, messages } = setup({ clipboard:{ writeText:text=>copied.push(text) } });
  const current = state(1, { result: result(1, { dialogue_status:"completed" }) });
  const analysis = "## **Plano**\n\n3. `<link>`\n5. Texto\n\n```js\nconst x = 1;\n```";
  view.update(current);
  const reply = messages()[1], timestamp = reply.children[0].children[1];
  view.project(current, { analysis, recall:"Lembrança", citations:[{sourceRef:"doc", quote:"Não copiar"}] });
  assert.equal(reply.children[0].children[1], timestamp);
  assert.equal(timestamp.attributes.datetime, current.result.timestamp);
  const body = reply.children[1];
  assert.deepEqual(body.children.map(node => node.tagName), ["h4","ol","pre"]);
  assert.deepEqual(body.children[1].children.map(item => item.attributes.value), ["3","5"]);
  assert.equal(body.children[1].children[0].textContent,"<link>");
  await copyBox(reply).children[0].handlers.click({ isTrusted:true });
  assert.deepEqual(copied, [analysis + "\n\nLembrança"]);
});
test("only a trusted click copies the readable analysis and recall, not source, ticket, metadata or query", async () => {
  const writes = [];
  const { view, messages } = setup({ clipboard: { writeText: value => writes.push(value) } });
  const current = state(1, { result: result(1, { dialogue_status: "completed" }) });
  view.update(current);
  assert.equal(copyBox(messages()[0]), undefined);
  assert.equal(copyBox(messages()[1]), undefined);
  view.project(current, { analysis: "Olá!", recall: "Você disse safira.",
    citations: [{ sourceRef: "x", quote: "hidden quote" }] });
  const [button, status] = copyBox(messages()[1]).children;
  assert.equal(button.type, "button");
  assert.equal(status.attributes.role, "status");
  await button.handlers.click({ isTrusted: false });
  assert.deepEqual(writes, []);
  await button.handlers.click({ isTrusted: true });
  assert.deepEqual(writes, ["Olá!\n\nVocê disse safira."]);
  assert.equal(status.textContent, "Copiado");
  assert.equal(button.attributes["aria-disabled"], undefined);
  view.clear();
  await button.handlers.click({ isTrusted: true });
  assert.equal(writes.length, 1);
});
test("blocked, incomplete and refused projections have no copy action", () => {
  for (const change of [{ governance_decision: "block" }, { dialogue_tools_status: "partial" },
    { conversation_status: "completed" }]) {
    const { view, messages } = setup(), current = state(1, { result: result(1, change) });
    view.update(current); view.project(current, null);
    assert.equal(copyBox(messages()[1]), undefined);
  }
});
test("clipboard unavailable or refused shows manual fallback without exposing exceptions", async () => {
  for (const clipboard of [undefined, { writeText: async () => { throw Error("private"); } }]) {
    const { view, messages } = setup({ clipboard });
    view.update(state());
    const [button, status] = copyBox(messages()[1]).children;
    await button.handlers.click({ isTrusted: true });
    assert.match(status.textContent, /manualmente/);
    assert.doesNotMatch(status.textContent, /private/);
  }
});
test("jump targets the latest loaded assistant message without changing history or hijacking focus", () => {
  const { view, messages, nodes } = setup();
  const jump = nodes.get("live-chat").children[0];
  view.update(state(1)); view.update(state(2)); assert.equal(jump.hidden, true);
  view.update(state(3)); assert.equal(jump.hidden, false);
  const latest = messages()[5], actions = [];
  latest.focus = () => actions.push("focus");
  latest.scrollIntoView = () => actions.push("scroll");
  view.update(state(3)); assert.deepEqual(actions, []);
  jump.handlers.click(); assert.deepEqual(actions, ["focus", "scroll"]);
  assert.equal(messages().length, 6);
  view.clear(); assert.equal(jump.hidden, true);
});

test("only admitted full prose formats fenced code as inert text and copies the exact original", async () => {
  const writes = [], { view, messages } = setup({ clipboard: { writeText: text => writes.push(text) } });
  const analysis = 'Exemplo:\r\n```html\r\n<a href="test">olá</a>\r\n```\r\nDepois:\r\n```\r\n  texto\r\n```';
  const current = state(1, { result: result(1, { dialogue_status: "completed", query: analysis }) });
  view.update(current);
  const [user, assistant] = messages(), body = assistant.children[1];
  const details = assistant.children.find(item => item.tagName === "details");
  details.open = true;
  view.project(current, { analysis, recall: "Lembrança literal." });
  assert.equal(user.children[1].textContent, analysis);
  assert.equal(user.children[1].children.length, 0);
  assert.equal(messages()[1].children[1], body);
  assert.equal(details.open, true);
  assert.equal(details.children.at(-1).textContent, current.result.response_text);
  const blocks = body.children.filter(item => item.tagName === "pre");
  assert.equal(blocks.length, 2);
  assert.equal(blocks[0].children[0].tagName, "code");
  assert.equal(blocks[0].children[0].textContent, '<a href="test">olá</a>');
  assert.equal(blocks[0].children[0].children.length, 0);
  assert.equal(blocks[1].textContent, "  texto");
  assert.match(body.textContent, /Exemplo:[\s\S]*Depois:/);
  await copyBox(assistant).children[0].handlers.click({ isTrusted: true });
  assert.deepEqual(writes, [analysis + "\n\nLembrança literal."]);
});
test("partial, unprojected and ambiguous fences stay wholly literal, including earlier valid blocks", () => {
  const valid = "```js\nx\n```";
  for (const suffix of ["\n```unfinished", "\n```html bad\nx\n```", "\n````\nx\n````",
    "\n```\n```", "\n  ```js\nx\n  ```", "\n```js\n```sh\ny\n```\n```"]) {
    const { view, messages } = setup();
    view.update(state());
    view.project(state(), { analysis: valid + suffix });
    assert.equal(messages()[1].children[1].textContent, valid + suffix);
    assert.equal(messages()[1].children[1].children.length, 0);
  }
  const { view, messages } = setup();
  view.update(state(1, { result: result(1, { response_text: valid }) }));
  assert.equal(messages()[1].children[1].children.length, 0);
  const partial = state(2, { result: result(2, { dialogue_tools_status: "partial" }) });
  view.update(partial); view.project(partial, { analysis: valid, partial: true });
  assert.equal(messages()[3].children[1].textContent, valid);
  assert.equal(messages()[3].children[1].children.length, 0);
  assert.equal(copyBox(messages()[3]), undefined);
});
test("archived projections format independently of the live ticket and never change the transcript", () => {
  const { view, messages } = setup();
  const projection = Object.freeze({ analysis: "```python\nprint(42)\n```" });
  view.hydrate([{ request_ref: ticket(1), result: result(1), projection }], session);
  assert.equal(messages()[1].children[1].children[0].tagName, "pre");
  assert.equal(messages()[1].children[1].children[0].textContent, "print(42)");
  assert.equal(projection.analysis, "```python\nprint(42)\n```");
});
