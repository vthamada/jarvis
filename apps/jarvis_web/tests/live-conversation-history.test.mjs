import test from "node:test";
import assert from "node:assert/strict";
import { createConversationHistoryPanel } from "../live-conversation-history.mjs";

const session = "session://web-live/" + "a".repeat(32), other = "session://web-live/" + "b".repeat(32);
const id = (number = 1) => "conversation-" + number.toString(16).padStart(32, "0");
const row = (number = 1) => ({ conversation_id: id(number), created_at: "2026-11-15T12:00:00Z" });
const list = (changes = {}) => ({ schema_version: "jarvis-local-conversation-list-v1",
  selected_conversation_id: id(), conversations: [row()], next_cursor: null, ...changes });
const selection = (number = 1) => ({ schema_version: "jarvis-local-conversation-selection-v1", conversation_id: id(number) });
const flush = () => new Promise((resolve) => setImmediate(resolve));
const deferred = () => { let resolve; const promise = new Promise((yes) => { resolve = yes; }); return { resolve, promise }; };
class Element {
  constructor(tag = "div") { this.tagName = tag; this.children = []; this.dataset = {}; this.attributes = {};
    this.disabled = false; this.hidden = false; this._text = ""; this.events = new Map(); }
  set textContent(value) { this._text = String(value); this.children = []; }
  get textContent() { return this._text + this.children.map((child) => child.textContent).join(""); }
  set innerHTML(_value) { assert.fail("HTML sink forbidden"); }
  append(...children) { this.children.push(...children); }
  prepend(...children) { this.children.unshift(...children); }
  setAttribute(name, value) { this.attributes[name] = value; }
  addEventListener(name, action) { this.events.set(name, action); }
  removeEventListener(name, action) { if (this.events.get(name) === action) this.events.delete(name); }
  click() { return this.events.get("click")?.({ preventDefault() {} }); }
}
function rig(values = [list()], options = {}) {
  const nodes = Object.fromEntries(["live-history", "live-history-status", "live-history-list", "live-history-refresh",
    "live-history-new", "live-history-more", "live-history-older"].map((name) => [name, new Element()]));
  const calls = [], opened = [], cleared = [], older = [];
  const panel = createConversationHistoryPanel({ document: { getElementById: (name) => nodes[name],
    createElement: (tag) => new Element(tag) },
    readList: async (args) => { calls.push(["list", args]); const value = values.shift();
      assert.ok(value, "unexpected list read"); return typeof value === "function" ? value(args) : value; },
    createConversation: async (args) => { calls.push(["create", args]); return selection(2); },
    selectConversation: async (value, args) => { calls.push(["select", value, args]); return selection(Number.parseInt(value.slice(-1), 16)); },
    onSelect: async (value, args) => { opened.push([value, args]); },
    onOlder: async (value, args) => { older.push([value, args]); },
    onClear: () => cleared.push(true), ...options });
  return { nodes, panel, calls, opened, cleared, older };
}

test("titles appear as plain text without replacing rows, blocking hydration or losing local dates", async () => {
  const titles = deferred();
  const r = rig([list({ conversations: [row(), row(2)] })], { readPreviews: () => titles.promise });
  try {
    r.panel.setSession(session, { enabled: true }); await flush();
    assert.equal(r.panel.getState().status, "ready");
    assert.equal(r.opened.length, 1);
    const button = r.nodes["live-history-list"].children[0].children[0];
    titles.resolve({ [id()]: "Revisão do piloto <script>", [id(2)]: "secret\u202e", [id(3)]: "foreign row" });
    await flush();
    assert.equal(button, r.nodes["live-history-list"].children[0].children[0]);
    assert.match(button.textContent, /Revisão do piloto <script>/);
    assert.match(button.attributes["aria-label"], /Revisão do piloto <script> .*Horário local.*UTC/);
    assert.doesNotMatch(r.nodes["live-history-list"].textContent, /foreign row|secret/);
    r.panel.pageHide();
    assert.equal(r.nodes["live-history-list"].textContent, "");
  } finally { r.panel.dispose(); }
});
test("stale titles cannot land after session replacement even with same conversation id", async () => {
  const titles = deferred(), requests = [];
  const r = rig([list(), list()], { readPreviews: ({ signal }) => {
    requests.push(signal); return requests.length === 1 ? titles.promise : { [id()]: "Novo" };
  } });
  try {
    r.panel.setSession(session, { enabled: true }); await flush();
    r.panel.setSession(other, { enabled: true }); await flush();
    assert.equal(requests[0].aborted, true);
    titles.resolve({ [id()]: "Antigo" }); await flush();
    assert.match(r.nodes["live-history-list"].textContent, /Novo/);
    assert.doesNotMatch(r.nodes["live-history-list"].textContent, /Antigo/);
  } finally { r.panel.dispose(); }
});

test("disabled legacy mode and unpaired mode are inert, no model/storage/audio IO", async () => {
  const r = rig();
  try {
    assert.equal(r.nodes["live-history"].hidden, true);
    r.panel.setSession(session); await r.panel.refresh(); await r.nodes["live-history-new"].click();
    r.panel.setSession(null, { enabled: true }); await r.panel.refresh();
    assert.equal(r.calls.length, 0); assert.equal(r.opened.length, 0);
  } finally { r.panel.dispose(); }
});
test("first enabled paired session loads its list and hydrates selected conversation without POST", async () => {
  const r = rig();
  try {
    r.panel.setSession(session, { enabled: true }); await flush();
    assert.equal(r.nodes["live-history"].hidden, false);
    assert.deepEqual(r.calls.map((entry) => entry[0]), ["list"]);
    assert.equal(r.calls[0][1].before, null); assert.ok(r.calls[0][1].signal instanceof AbortSignal);
    assert.equal(r.opened[0][0], id());
    assert.match(r.nodes["live-history-list"].textContent, /2026-11-15/);
    r.panel.setSession(session, { enabled: true }); await flush(); assert.equal(r.calls.length, 1);
  } finally { r.panel.dispose(); }
});
test("empty workspace has no invented selected conversation and no select callback", async () => {
  const r = rig([list({ selected_conversation_id: null, conversations: [] })]);
  try { r.panel.setSession(session, { enabled: true }); await flush();
    assert.equal(r.opened.length, 0); assert.match(r.nodes["live-history-list"].textContent, /Nenhuma conversa/);
  } finally { r.panel.dispose(); }
});
test("conversations created at the same time have distinct stable labels with seconds", async () => {
  const r = rig([list({ conversations: [row(), row(2)] })]);
  try {
    r.panel.setSession(session, { enabled: true }); await flush();
    const labels = r.nodes["live-history-list"].children.map((entry) => entry.children[0].textContent);
    assert.notEqual(labels[0], labels[1]);
    for (const label of labels) assert.match(label, /2026-11-15 · 12:00:00 UTC/);
    assert.match(labels[0], /000001$/); assert.match(labels[1], /000002$/);
  } finally { r.panel.dispose(); }
});
test("history shows a local calendar date and 24-hour clock, retaining UTC and the short reference", async () => {
  const localMidnight = new Date(2026, 10, 15, 0, 5, 7);
  const created_at = localMidnight.toISOString();
  const r = rig([list({ conversations: [{ ...row(), created_at }] })]);
  try {
    r.panel.setSession(session, { enabled: true }); await flush();
    const button = r.nodes["live-history-list"].children[0].children[0];
    const [clock, meta] = button.children;
    assert.equal(clock.className, "history-conv-title");
    assert.equal(meta.className, "history-conv-meta");
    const [utc, code] = meta.children;
    assert.equal(utc.className, "history-utc");
    assert.equal(code.className, "history-code");
    assert.equal(clock.tagName, "time");
    assert.equal(clock.attributes.datetime, created_at);
    assert.match(clock.textContent, /^15 nov\.? 2026 · 00:05$/);
    const stamp = created_at.slice(0, 10) + " · " + created_at.slice(11, 19) + " UTC";
    assert.ok(utc.textContent.includes(stamp));
    assert.ok(button.title.includes(stamp));
    assert.ok(button.attributes["aria-label"].includes("Horário local"));
    assert.ok(button.attributes["aria-label"].includes(clock.textContent));
    assert.ok(button.attributes["aria-label"].includes(stamp));
    assert.equal(code.textContent, "000001");
    assert.ok(!button.attributes["aria-label"].includes(id()));
    assert.deepEqual(r.calls.map(([action]) => action), ["list"]);
  } finally { r.panel.dispose(); }
});
test("coincident minute and short code remain visually distinguishable without longer identifiers", async () => {
  const r = rig([list({ conversations: [row(), row(0x1000001)] })]);
  try {
    r.panel.setSession(session, { enabled: true }); await flush();
    const buttons = r.nodes["live-history-list"].children.map(entry => entry.children[0]);
    const codes = buttons.map(button => button.children[1].children[1].textContent);
    assert.notEqual(codes[0], codes[1]);
    assert.notEqual(buttons[0].attributes["aria-label"], buttons[1].attributes["aria-label"]);
    for (const button of buttons) {
      assert.match(button.textContent, /000001$/);
      assert.ok(!button.textContent.includes("1000001"));
    }
  } finally { r.panel.dispose(); }
});
for (const selected of [id(), id(2), null]) test(`metadata-only refresh never hydrates or clears chat for selected=${selected}`, async () => {
  const r = rig([list(), list({ selected_conversation_id: selected, conversations: selected ? [row(2)] : [] })]);
  try {
    r.panel.setSession(session, { enabled: true }); await flush();
    const clears = r.cleared.length;
    await r.panel.refreshMetadata();
    assert.deepEqual(r.calls.map((entry) => entry[0]), ["list", "list"]);
    assert.equal(r.opened.length, 1); assert.equal(r.cleared.length, clears);
    assert.equal(r.panel.getState().selectedConversationId, selected);
  } finally { r.panel.dispose(); }
});
test("cursor above Number precision is preserved exactly up to SQLite signed-int64 maximum", async () => {
  const cursor = "9223372036854775807", r = rig([list({ next_cursor: cursor }), list()]);
  try {
    r.panel.setSession(session, { enabled: true }); await flush();
    assert.equal(r.panel.getState().status, "ready");
    await r.nodes["live-history-more"].click(); assert.equal(r.calls[1][1].before, cursor);
  } finally { r.panel.dispose(); }
});
test("list pagination replaces a bounded page without creating/selecting or replaying messages", async () => {
  const r = rig([list({ next_cursor: "20" }), list({ conversations: [row(2)] })]);
  try {
    r.panel.setSession(session, { enabled: true }); await flush();
    await r.nodes["live-history-more"].click();
    assert.equal(r.calls[1][1].before, "20"); assert.equal(r.opened.length, 1);
    assert.equal(r.nodes["live-history-list"].children.length, 1);
    assert.equal(r.nodes["live-history-more"].disabled, true);
    await r.nodes["live-history-list"].children[0].children[0].click();
    assert.equal(r.calls.at(-1)[0], "select"); assert.equal(r.opened.at(-1)[0], id(2));
  } finally { r.panel.dispose(); }
});
test("new conversation is explicit and loading older messages only uses the injected current-conversation reader", async () => {
  const r = rig([list(), list({ selected_conversation_id: id(2), conversations: [row(2), row()] })]);
  try {
    r.panel.setSession(session, { enabled: true }); await flush();
    r.panel.setOlderAvailable(true); await r.nodes["live-history-older"].click();
    assert.equal(r.older[0][0], id());
    await r.nodes["live-history-new"].click();
    assert.deepEqual(r.calls.slice(-2).map((entry) => entry[0]), ["create", "list"]);
    assert.equal(r.opened.at(-1)[0], id(2));
    assert.equal(r.nodes["live-history-older"].disabled, true);
  } finally { r.panel.dispose(); }
});
test("Core busy state blocks manual create/select/pagination and older requests", async () => {
  const r = rig([list({ next_cursor: "20" })]);
  try {
    r.panel.setSession(session, { enabled: true }); await flush(); r.panel.setOlderAvailable(true);
    r.panel.setSession(session, { enabled: true, busy: true });
    for (const name of ["live-history-new", "live-history-refresh", "live-history-more", "live-history-older"])
      await r.nodes[name].click();
    await r.nodes["live-history-list"].children[0].children[0].click();
    assert.equal(r.calls.length, 1); assert.equal(r.opened.length, 1); assert.equal(r.older.length, 0);
  } finally { r.panel.dispose(); }
});
test("initial paired history read waits for Core idle and runs only once", async () => {
  const r = rig();
  try {
    r.panel.setSession(session, { enabled: true, busy: true }); await flush(); assert.equal(r.calls.length, 0);
    r.panel.setSession(session, { enabled: true, busy: false }); await flush(); assert.equal(r.calls.length, 1);
    r.panel.setSession(session, { enabled: true, busy: false }); await flush(); assert.equal(r.calls.length, 1);
  } finally { r.panel.dispose(); }
});
test("GET resolving after Core becomes busy cannot select or hydrate a different context", async () => {
  const gate = deferred(), r = rig([() => gate.promise]);
  try {
    r.panel.setSession(session, { enabled: true }); await flush();
    r.panel.setSession(session, { enabled: true, busy: true }); gate.resolve(list()); await flush();
    assert.equal(r.opened.length, 0); assert.equal(r.panel.getState().errorCode, "busy");
  } finally { r.panel.dispose(); }
});
test("late select response after retirement cannot hydrate another conversation", async () => {
  const gate = deferred(), r = rig([list({ conversations: [row(), row(2)] })], {
    selectConversation: async () => gate.promise,
  });
  try {
    r.panel.setSession(session, { enabled: true }); await flush();
    const pending = r.nodes["live-history-list"].children[1].children[0].click(); await flush();
    r.panel.pageHide(); gate.resolve(selection(2)); await pending; await flush();
    assert.deepEqual(r.opened.map(([value]) => value), [id()]);
    assert.equal(r.nodes["live-history-list"].children.length, 0);
  } finally { r.panel.dispose(); }
});
test("selection of an existing conversation requires the exact requested id", async () => {
  const r = rig([list({ conversations: [row(), row(2)] })], { selectConversation: async () => selection(3) });
  try {
    r.panel.setSession(session, { enabled: true }); await flush();
    await r.nodes["live-history-list"].children[1].children[0].click();
    assert.equal(r.panel.getState().errorCode, "invalid_response");
    assert.deepEqual(r.opened.map(([value]) => value), [id()]);
  } finally { r.panel.dispose(); }
});
test("post-create refresh cannot silently switch back to an unrelated selected conversation", async () => {
  const r = rig([list(), list()]);
  try {
    r.panel.setSession(session, { enabled: true }); await flush(); await r.nodes["live-history-new"].click();
    assert.equal(r.panel.getState().errorCode, "invalid_response");
    assert.deepEqual(r.opened.map(([value]) => value), [id(), id(2)]);
  } finally { r.panel.dispose(); }
});
test("timeout aborts an uncooperative read and never hydrates its later reply", async () => {
  const gate = deferred(), r = rig([() => gate.promise], { timeoutMs: 10 });
  try {
    r.panel.setSession(session, { enabled: true });
    await new Promise((resolve) => setTimeout(resolve, 30));
    assert.equal(r.panel.getState().errorCode, "timeout"); assert.equal(r.calls[0][1].signal.aborted, true);
    gate.resolve(list()); await flush(); assert.equal(r.opened.length, 0);
  } finally { r.panel.dispose(); }
});
test("an arbitrary callback failure never leaks exception text or retries create", async () => {
  const r = rig([list()], { createConversation: async () => { throw new Error("PRIVATE C:/secret"); } });
  try {
    r.panel.setSession(session, { enabled: true }); await flush(); await r.nodes["live-history-new"].click();
    assert.equal(r.panel.getState().errorCode, "read_failed");
    assert.doesNotMatch(r.nodes["live-history-status"].textContent, /PRIVATE|secret/);
    assert.equal(r.opened.length, 1);
  } finally { r.panel.dispose(); }
});
for (const action of ["pagehide", "session", "disable", "dispose", "clear"]) {
  test(`${action} fences stale list/hydration and aborts pending read`, async () => {
    const gate = deferred(), r = rig([() => gate.promise, list({ selected_conversation_id: null, conversations: [] })]);
    r.panel.setSession(session, { enabled: true }); await flush(); const signal = r.calls[0][1].signal;
    if (action === "pagehide") r.panel.pageHide(); else if (action === "session") r.panel.setSession(other, { enabled: true });
    else if (action === "disable") r.panel.setSession(session); else if (action === "clear") r.panel.clear(); else r.panel.dispose();
    assert.equal(signal.aborted, true); gate.resolve(list()); await flush();
    assert.equal(r.opened.length, 0); assert.doesNotMatch(r.nodes["live-history-list"].textContent, /2026-11-15/);
    r.panel.dispose();
  });
}
for (const [label, mutate] of [
  ["schema", (value) => { value.schema_version = "wrong"; }],
  ["extra", (value) => { value.private = "PRIVATE"; }],
  ["bad id", (value) => { value.conversations[0].conversation_id = "../PRIVATE"; }],
  ["bad date", (value) => { value.conversations[0].created_at = "2026-02-30T12:00:00Z"; }],
  ["offset date", (value) => { value.conversations[0].created_at = "2026-11-15T12:00:00-03:00"; }],
  ["duplicate", (value) => { value.conversations.push(row()); }],
  ["too many", (value) => { value.conversations = Array.from({ length: 21 }, (_, n) => row(n + 1)); }],
  ["cursor zero", (value) => { value.next_cursor = "0"; }],
  ["cursor number", (value) => { value.next_cursor = 20; }],
  ["int64 cursor overflow", (value) => { value.next_cursor = "9223372036854775808"; }],
  ["cursor too long", (value) => { value.next_cursor = "1".repeat(21); }],
  ["accessor", (value) => { Object.defineProperty(value, "selected_conversation_id", { enumerable: true,
    get() { assert.fail("accessors must not be consulted"); } }); }],
]) test(`malformed history ${label} is refused without reflecting private content`, async () => {
  const value = list(); mutate(value); const r = rig([value]);
  try { r.panel.setSession(session, { enabled: true }); await flush();
    assert.equal(r.panel.getState().errorCode, "invalid_response"); assert.equal(r.opened.length, 0);
    assert.doesNotMatch(r.nodes["live-history-status"].textContent + r.nodes["live-history-list"].textContent, /PRIVATE|\.\./);
  } finally { r.panel.dispose(); }
});
test("missing DOM is inert for legacy test consumers", () => {
  const panel = createConversationHistoryPanel({ document: { getElementById: () => null } });
  panel.setSession(session, { enabled: true }); panel.refresh(); panel.refreshMetadata(); panel.pageHide(); panel.dispose();
});
