import test from "node:test";
import assert from "node:assert/strict";
import { createGroupChatPanel } from "../live-group-chat.mjs";

class Element {
  constructor(tag) {
    this.tagName = tag; this.value = ""; this.children = []; this.dataset = {}; this.attrs = {}; this.events = new Map();
  }
  set textContent(value) { this.text = value; this.children = []; }
  get textContent() { return (this.text ?? "") + this.children.map(child => child.textContent).join(""); }
  append(...children) { this.children.push(...children); }
  setAttribute(key, value) { this.attrs[key] = value; }
  removeAttribute(key) { delete this.attrs[key]; }
  addEventListener(type, callback) { this.events.set(type, callback); }
  removeEventListener(type) { this.events.delete(type); }
  setSelectionRange(start, end) { this.selectionStart = start; this.selectionEnd = end; }
  emit(type, data = {}) { return this.events.get(type)?.({ preventDefault() {}, ...data }); }
}

async function fixture() {
  const fields = new Map();
  const getElementById = id => {
    if (!fields.has(id)) fields.set(id, new Element("div"));
    return fields.get(id);
  };
  const node = key => getElementById("live-group-chat-" + key);
  const agents = ["Ana", "Bruno", "Revisor técnico", "Inativo"].map((name, i) => ({
    agent_id: "agent-" + String(i+1).repeat(32), role: "Assistente", name,
    model_ref: "default", status: i === 3 ? "paused" : "active",
  }));
  const group = { group_id: "group-" + "a".repeat(32), title: "Equipe", agent_ids: agents.map(a => a.agent_id) };
  const query = node("query"), menu = node("mention-menu"), calls = [];
  const panel = createGroupChatPanel({
    document: { getElementById, createElement: tag => new Element(tag), body: new Element("body") },
    enabled: true, request: async (_, init) => {
      calls.push(init.method);
      return { schema_version:"jarvis-group-chat-v1", agents, group, messages:[], runs:[], next_cursor:null };
    },
  });
  node("form").requestSubmit = () => calls.push("submit");
  panel.update({ paired:true, sessionRef:"session://web-live/" + "a".repeat(32), status:"ready" });
  await panel.open(group.group_id);
  assert.equal(panel.getState().status, "ready");
  const type = (text, pos = text.length) => {
    query.value = text; query.setSelectionRange(pos, pos); query.emit("input");
  };
  const key = (key, flags) => query.emit("keydown", { key, ...flags });
  return { panel, node, agents, query, menu, calls, type, key };
}

test("changing a group mention preserves suffix and caret and revokes all previous consents", async t => {
  const { panel, node, agents, query, menu, calls, type, key } = await fixture();
  t.after(() => panel.dispose());
  const consents = ["consent", "delegation-consent", "all-reports-consent"].map(node);
  node("recipient").value = agents[0].agent_id;
  consents.forEach(el => el.checked = true);
  type("Oi @bru confira o prazo", 7);
  assert.ok(consents.every(el => !el.checked));
  assert.equal(menu.children.length, 1);
  consents.forEach(el => el.checked = true);
  key("Enter");
  assert.equal(query.value, "Oi @Bruno confira o prazo");
  assert.equal(query.selectionStart, "Oi @Bruno ".length);
  assert.equal(menu.hidden, true);
  assert.equal(node("recipient").value, "");
  assert.ok(consents.every(el => !el.checked));
  key("Enter");
  assert.deepEqual(calls, ["GET"]);
});

test("switching recipients on a new draft invalidates every prior group authorization", async t => {
  const { panel, node, agents, query, calls, type, key } = await fixture();
  t.after(() => panel.dispose());
  type("Confira o prazo");
  const recipient = node("recipient");
  recipient.value = agents[0].agent_id;
  const consents = ["consent", "delegation-consent", "all-reports-consent"].map(node);
  consents.forEach(el => el.checked = true);
  recipient.value = agents[1].agent_id;
  recipient.emit("change");
  assert.ok(consents.every(el => !el.checked));
  assert.equal(query.value, "Confira o prazo");
  key("Enter");
  assert.deepEqual(calls, ["GET"]);
});

test("mention navigation filters paused agents, respects IME, and never submits on acceptance", async t => {
  const { panel, query, menu, calls, type, key, node } = await fixture();
  t.after(() => panel.dispose());
  type("@");
  assert.equal(menu.children.length, 3);
  key("ArrowUp");
  assert.equal(menu.children[2].dataset.selected, "true");
  key("Enter", { isComposing:true });
  assert.equal(query.value, "@");
  key("Tab");
  assert.equal(query.value, '@"Revisor técnico" ');
  type("Teste @an");
  key("Escape");
  assert.equal(menu.hidden, true);
  type("@bru");
  query.setSelectionRange(0, 0);
  key("Enter");
  assert.equal(query.value, "@bru");
  type("@bru");
  node("consent").checked = true;
  menu.children[0].emit("click");
  assert.equal(query.value, "@Bruno ");
  assert.equal(node("consent").checked, false);
  type("@a");
  node("recipient").emit("change");
  assert.equal(menu.hidden, true);
  assert.deepEqual(calls, ["GET"]);
});
