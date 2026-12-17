import test from "node:test";
import assert from "node:assert/strict";
import { createAgentProfilesPanel } from "../live-agent-profiles.mjs";

const session = "session://web-live/" + "a".repeat(32), other = "session://web-live/" + "b".repeat(32);
const agentId = (n = 1) => "agent-" + n.toString(16).padStart(32, "0");
const agent = (n = 1, changes = {}) => ({ agent_id: agentId(n), name: "Pesquisador " + n,
  role: "Pesquise fontes públicas", model_ref: "default", status: "active", ...changes });
const snapshot = (changes = {}) => ({ schema_version: "jarvis-agent-profiles-v1", agents: [agent(), agent(2)],
  groups: [], models: [{ model_ref: "default", label: "Modelo autorizado do host" }], ...changes });
const selection = () => ({ schema_version: "jarvis-local-conversation-selection-v1",
  conversation_id: "conversation-" + "f".repeat(32) });
const flush = () => new Promise(resolve => setImmediate(resolve));
const deferred = () => { let resolve; const promise = new Promise(yes => { resolve = yes; }); return { resolve, promise }; };
const ids = ["live-agents-panel", "live-agents-status", "live-agents-refresh", "live-agent-create-form",
  "live-agent-name", "live-agent-role", "live-agent-model", "live-agent-create", "live-agents-list",
  "live-group-create-form", "live-group-title", "live-group-members", "live-group-create", "live-groups-list"];
class Element {
  constructor(tag = "div") { this.tagName = tag; this.children = []; this.dataset = {}; this.attributes = {};
    this.disabled = false; this.hidden = false; this.checked = false; this.value = ""; this._text = ""; this.events = new Map(); }
  set textContent(value) { this._text = String(value); this.children = []; }
  get textContent() { return this._text + this.children.map(child => child.textContent).join(""); }
  set innerHTML(_value) { assert.fail("HTML sink forbidden"); }
  append(...children) { this.children.push(...children); }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  addEventListener(name, action) { this.events.set(name, action); }
  removeEventListener(name, action) { if (this.events.get(name) === action) this.events.delete(name); }
  click() { return this.events.get("click")?.({ preventDefault() {} }); }
  submit() { return this.events.get("submit")?.({ preventDefault() {} }); }
}
function rig(values = [snapshot()], options = {}) {
  const nodes = Object.fromEntries(ids.map(id => [id, new Element()])), calls = [], opened = [];
  const panel = createAgentProfilesPanel({ document: { getElementById: id => nodes[id], createElement: tag => new Element(tag) },
    enabled: true, request: async (path, init) => { calls.push({ path, ...init }); const value = values.shift();
      assert.ok(value, "unexpected request " + path); return typeof value === "function" ? value(init) : value; },
    onConversation: async value => opened.push(value), ...options });
  const pair = async (state = {}) => { panel.update({ paired: true, sessionRef: session, status: "ready", ...state }); await flush(); };
  return { nodes, panel, calls, opened, pair };
}
const findButtons = node => node.children.flatMap(child => child.tagName === "button" ? [child] : findButtons(child));
const findInputs = node => node.children.flatMap(child => child.tagName === "input" ? [child] : findInputs(child));

test("legacy hosts, unpaired sessions and absent DOM perform no request", async () => {
  const r = rig([], { enabled: false });
  try { await r.pair(); await r.panel.refresh(); assert.equal(r.calls.length, 0);
    assert.equal(r.nodes["live-agents-panel"].hidden, true); }
  finally { r.panel.dispose(); }
  const inert = createAgentProfilesPanel({ document: { getElementById() {} }, enabled: true });
  inert.update({ paired: true, sessionRef: session }); await inert.refresh(); inert.dispose();
});
test("paired session loads authored profiles and model labels once with GET only", async () => {
  const r = rig();
  try { await r.pair(); await r.pair(); assert.deepEqual(r.calls.map(call => [call.path, call.method]), [["/api/agents", "GET"]]);
    assert.ok(r.calls[0].signal instanceof AbortSignal); assert.equal(r.nodes["live-agents-panel"].hidden, false);
    assert.match(r.nodes["live-agents-list"].textContent, /Pesquisador 1/); assert.equal(r.panel.getState().status, "ready"); }
  finally { r.panel.dispose(); }
});
test("create agent sends only user configuration and updates from canonical snapshot", async () => {
  const r = rig([snapshot({ agents: [] }), snapshot({ agents: [agent()] })]);
  try { await r.pair(); r.nodes["live-agent-name"].value = "Pesquisador 1";
    r.nodes["live-agent-role"].value = "Pesquise fontes públicas"; r.nodes["live-agent-model"].value = "default";
    await r.nodes["live-agent-create-form"].submit();
    assert.deepEqual([r.calls[1].path, r.calls[1].method, r.calls[1].body], ["/api/agents", "POST",
      { name: "Pesquisador 1", role: "Pesquise fontes públicas", model_ref: "default" }]);
    assert.match(r.nodes["live-agents-list"].textContent, /Pesquisador 1/); assert.equal(r.nodes["live-agent-role"].value, ""); }
  finally { r.panel.dispose(); }
});
test("agent conversation creates no model request, validates selection, then hands off", async () => {
  const r = rig([snapshot(), selection()]);
  try { await r.pair(); const button = findButtons(r.nodes["live-agents-list"]).find(button => button.textContent === "Conversar");
    await button.click(); assert.deepEqual([r.calls[1].path, r.calls[1].method, r.calls[1].body],
      ["/api/agents/" + agentId() + "/conversations", "POST", {}]);
    assert.deepEqual(r.opened, [selection()]); assert.equal(r.calls.length, 2); }
  finally { r.panel.dispose(); }
});
test("pause and resume submit only fixed status values", async () => {
  const r = rig([snapshot(), snapshot({ agents: [agent(1, { status: "paused" })] }), snapshot({ agents: [agent()] })]);
  try { await r.pair(); await findButtons(r.nodes["live-agents-list"]).find(button => button.textContent === "Pausar").click();
    assert.deepEqual(r.calls[1].body, { status: "paused" });
    const buttons = findButtons(r.nodes["live-agents-list"]); assert.equal(buttons.find(button => button.textContent === "Conversar").disabled, true);
    await buttons.find(button => button.textContent === "Ativar").click(); assert.deepEqual(r.calls[2].body, { status: "active" }); }
  finally { r.panel.dispose(); }
});
test("group creation uses explicitly selected agents and does not dispatch work", async () => {
  const group = { group_id: "group-" + "c".repeat(32), title: "Projeto", agent_ids: [agentId(), agentId(2)] };
  const r = rig([snapshot(), snapshot({ groups: [group] })]);
  try { await r.pair(); r.nodes["live-group-title"].value = "Projeto";
    for (const box of findInputs(r.nodes["live-group-members"])) box.checked = true;
    await r.nodes["live-group-create-form"].submit(); assert.deepEqual([r.calls[1].path, r.calls[1].body],
      ["/api/groups", { title: "Projeto", agent_ids: [agentId(), agentId(2)] }]);
    assert.match(r.nodes["live-groups-list"].textContent, /Projeto/); assert.match(r.nodes["live-groups-list"].textContent, /automátic/);
    assert.equal(r.opened.length, 0); assert.equal(r.calls.length, 2); }
  finally { r.panel.dispose(); }
});
test("optional group opening hands off only the validated group ID without inference or POST", async () => {
  const opened = [], group = { group_id: "group-" + "c".repeat(32), title: "Projeto", agent_ids: [agentId(), agentId(2)] };
  const r = rig([snapshot({ groups: [group] })], { onGroup: id => opened.push(id) });
  try { await r.pair(); const open = findButtons(r.nodes["live-groups-list"]).find(button => button.textContent === "Abrir chat");
    await open.click(); assert.deepEqual(opened, [group.group_id]); assert.equal(r.calls.length, 1);
    r.panel.update({ paired: true, sessionRef: session, status: "waiting" }); await open.click();
    assert.deepEqual(opened, [group.group_id]); assert.equal(open.disabled, true); }
  finally { r.panel.dispose(); }
});
test("group requires 2..8 distinct selected active agents", async () => {
  const r = rig();
  try { await r.pair(); r.nodes["live-group-title"].value = "Projeto";
    findInputs(r.nodes["live-group-members"])[0].checked = true; await r.nodes["live-group-create-form"].submit();
    assert.equal(r.calls.length, 1); assert.equal(r.panel.getState().errorCode, "invalid_input"); }
  finally { r.panel.dispose(); }
});
test("busy model or local request blocks direct synthetic form and row actions", async () => {
  const r = rig();
  try { await r.pair(); r.panel.update({ paired: true, sessionRef: session, status: "waiting" });
    await r.panel.refresh(); await r.nodes["live-agent-create-form"].submit();
    for (const button of findButtons(r.nodes["live-agents-list"])) await button.click();
    assert.equal(r.calls.length, 1); assert.equal(r.nodes["live-agents-refresh"].disabled, true); }
  finally { r.panel.dispose(); }
});
test("initial automatic load waits for Core idle", async () => {
  const r = rig();
  try { await r.pair({ status: "running" }); assert.equal(r.calls.length, 0); await r.pair(); assert.equal(r.calls.length, 1); }
  finally { r.panel.dispose(); }
});
test("initial GET interrupted before dispatch by transient history busy resumes on idle", async () => {
  const r = rig(), state = { paired: true, sessionRef: session, status: "ready" };
  try {
    r.panel.update({ ...state, busy: true }); r.panel.update({ ...state, busy: false });
    r.panel.update({ ...state, busy: true }); await flush(); assert.equal(r.calls.length, 0);
    assert.equal(r.panel.getState().errorCode, "busy");
    r.panel.update({ ...state, busy: false }); await flush();
    assert.equal(r.calls.length, 1); assert.equal(r.panel.getState().status, "ready");
  } finally { r.panel.dispose(); }
});
test("initial busy GET resumes even if host publishes idle before panel finally clears its request", async () => {
  let r;
  r = rig([() => {
    r.panel.update({ paired: true, sessionRef: session, status: "ready", busy: true });
    r.panel.update({ paired: true, sessionRef: session, status: "ready", busy: false });
    throw new Error("request_busy");
  }, snapshot()]);
  try { await r.pair(); await flush(); assert.equal(r.calls.length, 2);
    assert.deepEqual(r.calls.map(call => call.method), ["GET", "GET"]); assert.equal(r.panel.getState().status, "ready"); }
  finally { r.panel.dispose(); }
});
test("persistent busy refusal cannot become an idle automatic polling loop", async () => {
  const refuseBusy = () => { throw new Error("request_busy"); }, r = rig([refuseBusy, refuseBusy]);
  try {
    await r.pair(); await flush(); await r.pair(); await flush(); assert.equal(r.calls.length, 1);
    r.panel.update({ paired: true, sessionRef: session, status: "ready", busy: true });
    await r.pair(); await flush(); assert.equal(r.calls.length, 2);
    await r.pair(); await flush(); assert.equal(r.calls.length, 2);
  } finally { r.panel.dispose(); }
});
test("initial network failure and manual busy refresh are not automatically retried", async () => {
  const r = rig([() => { throw new Error("network_error"); }, snapshot(), () => { throw new Error("request_busy"); }]);
  try { await r.pair(); await flush(); assert.equal(r.calls.length, 1); assert.equal(r.panel.getState().errorCode, "read_failed");
    await r.panel.refresh(); assert.equal(r.calls.length, 2);
    await r.panel.refresh(); await flush(); assert.equal(r.calls.length, 3); assert.equal(r.panel.getState().errorCode, "busy"); }
  finally { r.panel.dispose(); }
});
test("drafts and roster disappear on re-pair; a late GET cannot repaint", async () => {
  const gate = deferred(), r = rig([() => gate.promise, snapshot({ agents: [] })]);
  try { await r.pair(); r.nodes["live-agent-role"].value = "private draft";
    r.panel.update({ paired: true, sessionRef: other, status: "ready" }); gate.resolve(snapshot()); await flush();
    assert.equal(r.nodes["live-agent-role"].value, ""); assert.equal(r.panel.getState().sessionRef, other);
    assert.doesNotMatch(r.nodes["live-agents-list"].textContent, /Pesquisador/); }
  finally { r.panel.dispose(); }
});
test("late successful mutation after pagehide is neither replayed nor published", async () => {
  const gate = deferred(), r = rig([snapshot(), () => gate.promise]);
  try { await r.pair(); const pending = findButtons(r.nodes["live-agents-list"]).find(button => button.textContent === "Conversar").click();
    await flush(); r.panel.pageHide(); gate.resolve(selection()); await pending; await flush();
    assert.equal(r.opened.length, 0); assert.equal(r.calls.length, 2); assert.equal(r.nodes["live-agents-panel"].hidden, true); }
  finally { r.panel.dispose(); }
});
test("failed POST remains ambiguous and never retries; GET refresh reconciles profile state", async () => {
  const r = rig([snapshot(), () => { throw new Error("secret upstream endpoint"); }, snapshot({ agents: [agent(1, { status: "paused" })] })]);
  try { await r.pair(); await findButtons(r.nodes["live-agents-list"]).find(button => button.textContent === "Pausar").click();
    assert.equal(r.panel.getState().errorCode, "mutation_unknown"); assert.match(r.nodes["live-agents-status"].textContent, /Atualiz/);
    assert.doesNotMatch(r.nodes["live-agents-status"].textContent, /secret/);
    await findButtons(r.nodes["live-agents-list"]).find(button => button.textContent === "Pausar").click(); assert.equal(r.calls.length, 2);
    await r.panel.refresh(); assert.deepEqual(r.calls.map(call => call.method), ["GET", "POST", "GET"]);
    assert.equal(r.panel.getState().status, "ready"); }
  finally { r.panel.dispose(); }
});
test("timeout aborts outstanding request and fences its eventual response", async () => {
  const gate = deferred(), r = rig([() => gate.promise], { timeoutMs: 10 });
  try { r.panel.update({ paired: true, sessionRef: session, status: "ready" }); await new Promise(resolve => setTimeout(resolve, 25));
    assert.equal(r.panel.getState().errorCode, "timeout"); assert.equal(r.calls[0].signal.aborted, true);
    gate.resolve(snapshot()); await flush(); assert.doesNotMatch(r.nodes["live-agents-list"].textContent, /Pesquisador/); }
  finally { r.panel.dispose(); }
});
test("user HTML is always literal text, never markup", async () => {
  const r = rig([snapshot({ agents: [agent(1, { name: "<img src=x>", role: "<script>alert(1)</script>" })] })]);
  try { await r.pair(); assert.match(r.nodes["live-agents-list"].textContent, /<script>/); assert.equal(r.panel.getState().status, "ready"); }
  finally { r.panel.dispose(); }
});
for (const mutate of [v => { v.agents.push(v.agents[0]); }, v => { v.extra = true; },
  v => { v.agents[0].status = "admin"; }, v => { v.agents[0].model_ref = "http://remote"; },
  v => { v.groups = [{ group_id: "group-" + "c".repeat(32), title: "Bad", agent_ids: [agentId(), agentId(3)] }]; },
  v => { v.agents[0].agent_id = "../../keys"; }, v => { v.models[0].endpoint = "private"; },
  v => { v.agents[0].agent_id += "\n"; },
  v => { v.groups = [{ group_id: "group-" + "c".repeat(32), title: "Bad", agent_ids: [agentId(), agentId()] }]; }]) {
  test("malformed snapshot is refused without rendering or action dispatch", async () => {
    const value = snapshot(); mutate(value); const r = rig([value]);
    try { await r.pair(); assert.equal(r.panel.getState().errorCode, "invalid_response");
      assert.doesNotMatch(r.nodes["live-agents-list"].textContent, /Pesquisador/); assert.equal(r.calls.length, 1); }
    finally { r.panel.dispose(); }
  });
}
test("accessors are rejected without invocation", async () => {
  const value = snapshot(); let accessed = false; Object.defineProperty(value.agents[0], "name", { enumerable: true,
    get() { accessed = true; throw new Error("getter"); } }); const r = rig([value]);
  try { await r.pair(); assert.equal(accessed, false); assert.equal(r.panel.getState().errorCode, "invalid_response"); }
  finally { r.panel.dispose(); }
});
test("invalid conversation response never triggers hydration", async () => {
  const r = rig([snapshot(), { ...selection(), authority: "admin" }]);
  try { await r.pair(); await findButtons(r.nodes["live-agents-list"]).find(button => button.textContent === "Conversar").click();
    assert.equal(r.opened.length, 0); assert.equal(r.panel.getState().errorCode, "mutation_unknown"); }
  finally { r.panel.dispose(); }
});
test("newline-suffixed session and conversation identifiers are rejected exactly", async () => {
  const r = rig([snapshot(), { ...selection(), conversation_id: selection().conversation_id + "\n" }]);
  try {
    await r.pair({ sessionRef: session + "\n" }); assert.equal(r.calls.length, 0);
    await r.pair(); await findButtons(r.nodes["live-agents-list"]).find(button => button.textContent === "Conversar").click();
    assert.equal(r.opened.length, 0); assert.equal(r.panel.getState().errorCode, "mutation_unknown");
  } finally { r.panel.dispose(); }
});
test("dispose detaches handlers and blocks all future work", async () => {
  const r = rig(); await r.pair(); r.panel.dispose(); await r.panel.refresh(); await r.nodes["live-agents-refresh"].click();
  r.panel.update({ paired: true, sessionRef: session, status: "ready" }); await flush(); assert.equal(r.calls.length, 1);
  assert.equal(r.panel.getState().status, "disposed");
});
