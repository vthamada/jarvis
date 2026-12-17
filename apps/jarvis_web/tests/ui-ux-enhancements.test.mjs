import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createParticleSphere } from "../particle-sphere.mjs";
import {
  createLiveChatView, renderStructuredText, sendsOnShortcut, formatLocalTime, createCopyButton,
} from "../live-chat-view.mjs";
import { createGroupChatPanel } from "../live-group-chat.mjs";
import { createAgentProfilesPanel } from "../live-agent-profiles.mjs";
import { createConversationHistoryPanel } from "../live-conversation-history.mjs";
import { exactRecord, boundedArray, boundedText, isUtcTimestamp, adaptivePollDelay } from "../live-schema.mjs";
import { createLiveController } from "../live-controller.mjs";

const html = readFileSync(new URL("../live-index.html", import.meta.url), "utf8");
const css = readFileSync(new URL("../cinematic.css", import.meta.url), "utf8");
const shellCss = readFileSync(new URL("../app-shell.css", import.meta.url), "utf8");

class MockElement {
  constructor(tag = "div") {
    this.tagName = tag; this.children = []; this.dataset = {}; this.attributes = {};
    this.disabled = false; this.hidden = false; this.checked = false; this.value = "";
    this._text = ""; this.events = new Map(); this.className = ""; this.style = {};
    this.scrollHeight = 72;
  }
  set textContent(value) { this._text = String(value); this.children = []; if (this.tagName === "select") this.value = ""; }
  get textContent() { return this._text + this.children.map((c) => c.textContent).join(""); }
  get firstElementChild() { return this.children[0] ?? null; }
  set innerHTML(_value) { assert.fail("HTML sink forbidden"); }
  append(...children) { this.children.push(...children); }
  insertBefore(child, ref) {
    const old = this.children.indexOf(child); if (old >= 0) this.children.splice(old, 1);
    this.children.splice(ref ? this.children.indexOf(ref) : this.children.length, 0, child);
  }
  removeChild(child) { this.children.splice(this.children.indexOf(child), 1); }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  addEventListener(name, fn) { const list = this.events.get(name) ?? []; list.push(fn); this.events.set(name, list); }
  removeEventListener(name, fn) { this.events.set(name, (this.events.get(name) ?? []).filter((f) => f !== fn)); }
  async dispatch(name, extra = {}) {
    for (const fn of this.events.get(name) ?? []) await fn({ target: this, preventDefault() {}, ...extra });
  }
  focus() { this.focused = true; }
}

const mockDoc = () => ({
  createElement: (tag) => new MockElement(tag),
  createTextNode: (text) => ({ textContent: String(text) }),
});

test("thinking sphere mode renders distinct cyan energy and pulse while keeping level zero and reduced-motion static", () => {
  function runMode(mode, reduced = false) {
    const strokes = [], gradients = [], frames = new Map(), attrs = new Map(); let id = 0;
    const context = {
      setTransform() {}, clearRect() { strokes.length = 0; gradients.length = 0; },
      createRadialGradient() { const stops = []; gradients.push(stops); return { addColorStop(at, c) { stops.push({ at, c }); } }; },
      fillRect() {}, beginPath() {}, moveTo() {}, lineTo() {},
      stroke() { strokes.push(this.strokeStyle); },
    };
    const host = {
      document: { hidden: false, addEventListener() {}, removeEventListener() {} },
      devicePixelRatio: 1,
      matchMedia: () => ({ matches: reduced, addEventListener() {}, removeEventListener() {} }),
    };
    const canvas = { clientWidth: 320, getContext: () => context, setAttribute: (k, v) => attrs.set(k, v) };
    const sphere = createParticleSphere(canvas, {
      host, getLevel: () => assert.fail("thinking must never read local audio"),
      requestFrame: (fn) => { frames.set(++id, fn); return id; },
      cancelFrame: (k) => frames.delete(k),
    });
    sphere.setMode(mode);
    if (!reduced) { const [[k, fn]] = [...frames]; frames.delete(k); fn(100); }
    sphere.dispose();
    return { strokes, gradients, attrs, frames };
  }
  const idle = runMode("idle"), thinking = runMode("thinking");
  assert.equal(thinking.attrs.get("data-visual-mode"), "thinking");
  assert.equal(thinking.attrs.get("data-visual-level"), "0");
  assert.ok(thinking.strokes.some((c) => c.includes("58,224,255")), "thinking uses brighter cyan tint");
  assert.ok(!idle.strokes.some((c) => c.includes("58,224,255")), "idle retains base tint");
  const reduced = runMode("thinking", true);
  assert.equal(reduced.frames.size, 0);
});

test("renderStructuredText formats headings, lists, code blocks, bold and inline code via DOM nodes without HTML execution", () => {
  const doc = mockDoc(), host = new MockElement("div");
  renderStructuredText(doc, host, "### Resumo\n\nTexto com **destaque** e `codigo`.\n\n- Item 1\n- <script>evil()</script>\n\n1. Passo um\n\n```\nconst x = 1;\n```");
  assert.deepEqual(host.children.map((n) => n.tagName), ["h4", "p", "ul", "ol", "pre"]);
  assert.equal(host.children[0].textContent, "Resumo");
  assert.ok(host.children[1].children.some((n) => n.tagName === "strong" && n.textContent === "destaque"));
  assert.ok(host.children[1].children.some((n) => n.tagName === "code" && n.textContent === "codigo"));
  assert.equal(host.children[2].children[1].textContent, "<script>evil()</script>");
  assert.equal(host.children[4].children[0].tagName, "code");
  assert.equal(host.children[4].children[0].textContent, "const x = 1;");

  const plain = new MockElement("div");
  renderStructuredText(doc, plain, "Resposta simples sem markdown.");
  assert.equal(plain.children.length, 0);
  assert.equal(plain.textContent, "Resposta simples sem markdown.");
});

test("sendsOnShortcut, formatLocalTime and createCopyButton behave safely", async () => {
  assert.equal(sendsOnShortcut({ key: "Enter", ctrlKey: true }), true);
  assert.equal(sendsOnShortcut({ key: "Enter", metaKey: true }), true);
  assert.equal(sendsOnShortcut({ key: "Enter", ctrlKey: true, shiftKey: true }), false);
  assert.equal(sendsOnShortcut({ key: "Enter", ctrlKey: true, isComposing: true }), false);

  const stamp = formatLocalTime("2026-11-15T12:00:00Z");
  assert.match(stamp.label, /^\d{2}:\d{2}$/);
  assert.equal(formatLocalTime("not-a-date"), null);

  const copied = [];
  const savedNav = Object.getOwnPropertyDescriptor(globalThis, "navigator");
  Object.defineProperty(globalThis, "navigator", {
    configurable: true, value: { clipboard: { writeText: async (v) => copied.push(v) } },
  });
  try {
    const btn = createCopyButton(mockDoc(), () => "Texto copiado");
    await btn.dispatch("click");
    assert.deepEqual(copied, ["Texto copiado"]);
    assert.equal(btn.textContent, "Copiado");
    assert.equal(btn.dataset.copied, "true");
  } finally {
    if (savedNav) Object.defineProperty(globalThis, "navigator", savedNav);
    else delete globalThis.navigator;
  }
});

test("individual chat view renders local time and copy action without displacing core message slots", () => {
  const nodes = new Map(["live-shell", "live-chat", "live-chat-messages", "live-chat-empty"].map((id) => [id, new MockElement()]));
  const view = createLiveChatView({ document: { getElementById: (id) => nodes.get(id), ...mockDoc() } });
  const session = "session://web-live/" + "b".repeat(32);
  const state = {
    status: "completed", sessionRef: session, ticket: "web-request-" + "1".repeat(32), errorCode: null,
    result: {
      query: "Pergunta", response_text: "Final literal", intent: "analysis", governance_decision: "allow",
      memory_record_ref: "mem-record-0123abcd", timestamp: "2026-11-15T12:00:00Z", evidence_mode: "core_local",
      generative_status: "disabled", authority: "none",
    },
  };
  view.update(state);
  const assistant = nodes.get("live-chat-messages").children[1];
  assert.ok(assistant.children[0].children.some((n) => n.tagName === "time"));
  assert.equal(assistant.children[1].className, "chat-message-body");
  assert.ok(assistant.children.some((n) => n.tagName === "button" && n.textContent === "Copiar"));
});

test("group chat supports Enter/Ctrl+Enter submit, inline error clearing, character counter, and active recipient highlight", async () => {
  const session = "session://web-live/" + "a".repeat(32);
  const groupId = "group-" + "1".repeat(32), a1 = "agent-" + "1".repeat(32), a2 = "agent-" + "2".repeat(32);
  const runId = "group-run-" + "1".repeat(32);
  const keys = [
    "live-group-chat", "live-group-chat-title", "live-group-chat-status", "live-group-chat-refresh",
    "live-group-chat-older", "live-group-chat-members", "live-group-chat-messages", "live-group-chat-form",
    "live-group-chat-query", "live-group-chat-recipient", "live-group-chat-consent", "live-group-chat-send",
    "live-group-chat-cancel", "live-group-chat-close", "live-group-chat-parent", "live-group-chat-delegation-consent",
    "live-group-chat-scroll", "live-group-chat-empty", "live-group-chat-delegation-wrap",
    "live-group-chat-count", "live-group-chat-inline-error",
  ];
  const nodes = Object.fromEntries(keys.map((k) => [k, new MockElement(k === "live-group-chat-recipient" ? "select" : "div")]));
  const pagePayload = {
    schema_version: "jarvis-group-chat-v1",
    group: { group_id: groupId, title: "Equipe", agent_ids: [a1, a2] },
    agents: [
      { agent_id: a1, name: "Pesquisador", role: "Pesquisa", model_ref: "default", status: "active" },
      { agent_id: a2, name: "Revisor", role: "Revisão", model_ref: "default", status: "active" },
    ],
    messages: [], next_cursor: null, runs: [],
  };
  let releasePoll;
  const pollGate = new Promise((res) => { releasePoll = res; });
  const queue = [
    pagePayload,
    { schema_version: "jarvis-group-run-v1", run_id: runId, status: "running", recipient_ids: [a1], parent_message_id: null, error_code: null },
    () => pollGate,
    pagePayload,
  ];
  const calls = [];
  const panel = createGroupChatPanel({
    document: { getElementById: (k) => nodes[k], ...mockDoc(), body: new MockElement("body"), addEventListener() {}, removeEventListener() {} },
    enabled: true, pollIntervalMs: 0,
    request: async (path, init) => {
      calls.push({ path, method: init.method });
      const next = queue.shift();
      return typeof next === "function" ? next() : next;
    },
  });
  try {
    panel.update({ paired: true, sessionRef: session, status: "ready" });
    await panel.open(groupId);

    // Inline error appears on missing consent and clears on input.
    nodes["live-group-chat-query"].value = "Olá";
    await nodes["live-group-chat-query"].dispatch("input");
    assert.equal(nodes["live-group-chat-count"].textContent, "3 / 4.000");
    await nodes["live-group-chat-form"].dispatch("submit");
    assert.equal(nodes["live-group-chat-inline-error"].hidden, false);
    assert.match(nodes["live-group-chat-inline-error"].textContent, /autorize/);
    await nodes["live-group-chat-query"].dispatch("input");
    assert.equal(nodes["live-group-chat-inline-error"].hidden, true);

    // Enter shortcut triggers submission and highlights active recipient while running.
    nodes["live-group-chat-recipient"].value = a1;
    nodes["live-group-chat-consent"].checked = true;
    await nodes["live-group-chat-query"].dispatch("keydown", { key: "Enter" });
    await new Promise((r) => setImmediate(r));
    assert.equal(nodes["live-group-chat"].dataset.running, "true");
    assert.equal(nodes["live-group-chat-members"].children[0].dataset.activeRecipient, "true");
    assert.equal(nodes["live-group-chat-members"].children[1].dataset.activeRecipient, undefined);

    releasePoll({ schema_version: "jarvis-group-run-v1", run_id: runId, status: "completed", recipient_ids: [a1], parent_message_id: null, error_code: null });
    for (let i = 0; i < 6; i++) await new Promise((r) => setImmediate(r));
    assert.equal(nodes["live-group-chat"].dataset.running, "false");
    assert.equal(nodes["live-group-chat-members"].children[0].dataset.activeRecipient, undefined);
    assert.equal(calls.filter((c) => c.method === "POST").length, 1);
  } finally { panel.dispose(); }
});

test("agent cards and history entries render structured status badges and local timestamps", async () => {
  const session = "session://web-live/" + "a".repeat(32);
  const a1 = "agent-" + "1".repeat(32), a2 = "agent-" + "2".repeat(32), g1 = "group-" + "1".repeat(32);
  const agentKeys = ["live-agents-panel", "live-agents-status", "live-agents-refresh", "live-agent-create-form",
    "live-agent-name", "live-agent-role", "live-agent-model", "live-agent-create", "live-agents-list",
    "live-group-create-form", "live-group-title", "live-group-members", "live-group-create", "live-groups-list"];
  const aNodes = Object.fromEntries(agentKeys.map((k) => [k, new MockElement()]));
  const aPanel = createAgentProfilesPanel({
    document: { getElementById: (k) => aNodes[k], ...mockDoc() }, enabled: true,
    onConversation: async () => {}, onGroup: () => {},
    request: async () => ({
      schema_version: "jarvis-agent-profiles-v1",
      agents: [
        { agent_id: a1, name: "Pesquisador", role: "Investiga", model_ref: "default", status: "active" },
        { agent_id: a2, name: "Revisor", role: "Revisa", model_ref: "default", status: "paused" },
      ],
      groups: [{ group_id: g1, title: "Time", agent_ids: [a1, a2] }],
      models: [{ model_ref: "default", label: "Modelo do host" }],
    }),
  });
  try {
    aPanel.update({ paired: true, sessionRef: session, status: "ready" });
    await new Promise((r) => setImmediate(r));
    const cards = aNodes["live-agents-list"].children;
    assert.equal(cards[0].dataset.status, "active");
    assert.equal(cards[1].dataset.status, "paused");
    assert.match(cards[0].children[0].textContent, /PesquisadorAtivo/);
    assert.match(cards[1].children[0].textContent, /RevisorPausado/);
    assert.match(aNodes["live-groups-list"].children[0].children[0].textContent, /Time2 agentes/);
  } finally { aPanel.dispose(); }

  const hKeys = ["live-history", "live-history-status", "live-history-list", "live-history-refresh",
    "live-history-new", "live-history-more", "live-history-older"];
  const hNodes = Object.fromEntries(hKeys.map((k) => [k, new MockElement()]));
  const c1 = "conversation-" + "1".repeat(32);
  const hPanel = createConversationHistoryPanel({
    document: { getElementById: (k) => hNodes[k], ...mockDoc() },
    readList: async () => ({
      schema_version: "jarvis-local-conversation-list-v1",
      selected_conversation_id: c1,
      conversations: [{ conversation_id: c1, created_at: "2026-11-15T12:00:00Z" }],
      next_cursor: null,
    }),
    createConversation: async () => ({}), selectConversation: async () => ({}), onSelect: async () => {},
  });
  try {
    hPanel.setSession(session, { enabled: true });
    await new Promise((r) => setImmediate(r));
    const btn = hNodes["live-history-list"].children[0].children[0];
    assert.equal(btn.children.length, 2);
    assert.equal(btn.children[0].className, "history-conv-title");
    assert.equal(btn.children[1].className, "history-conv-meta");
    assert.match(btn.textContent, /2026-11-15 · 12:00:00 UTC · 111111$/);
  } finally { hPanel.dispose(); }
});

test("live-app preserves checked consent across idle agent refresh, updates mode badge and counter, and clears on session re-check", async () => {
  const ids = [...html.matchAll(/\bid="([^"]+)"/g)].map((m) => m[1]);
  const savedKeys = ["document", "window", "fetch", "localStorage", "sessionStorage", "Audio", "AudioContext", "navigator"];
  const saved = new Map(savedKeys.map((k) => [k, Object.getOwnPropertyDescriptor(globalThis, k)]));
  const elements = new Map(ids.map((id) => [id, new MockElement(id)]));
  const node = (id) => { assert.ok(elements.has(id), `missing id ${id}`); return elements.get(id); };
  node("live-shell").dataset.agentProfilesEnabled = "true";
  const win = new MockElement("window");
  const sessionRef = "session://web-live/" + "c".repeat(32);
  const session = {
    schema_version: "jarvis-local-session-v1", authenticated: true, session_ref: sessionRef,
    csrf_token: "b".repeat(64), expires_in_seconds: 900, last_ticket: null,
  };
  const agentSnapshot = {
    schema_version: "jarvis-agent-profiles-v1", agents: [], groups: [],
    models: [{ model_ref: "default", label: "Modelo do host" }],
  };
  const json = (v) => new Response(JSON.stringify(v), { status: 200, headers: { "content-type": "application/json" } });
  const queue = [json(session), json(agentSnapshot), json(agentSnapshot), json(session)];
  const forbidden = () => assert.fail("forbidden IO");
  const globals = {
    document: { getElementById: node, ...mockDoc(), querySelectorAll: () => [] },
    window: { addEventListener: win.addEventListener.bind(win) },
    fetch: async () => queue.shift(),
    localStorage: { getItem: forbidden, setItem: forbidden, removeItem: forbidden },
    sessionStorage: { getItem: forbidden, setItem: forbidden, removeItem: forbidden },
    Audio: class { constructor() { forbidden(); } }, AudioContext: class { constructor() { forbidden(); } },
    navigator: { mediaDevices: { getUserMedia: forbidden } },
  };
  for (const [k, v] of Object.entries(globals)) Object.defineProperty(globalThis, k, { configurable: true, value: v });
  try {
    await import(`../live-app.mjs?ux-test=${Date.now()}`);
    for (let i = 0; i < 6; i++) await new Promise((r) => setImmediate(r));
    node("live-query").value = "Olá JARVIS";
    await node("live-query").dispatch("input");
    assert.equal(node("live-query-count").textContent, "10 / 4.000");

    node("live-dialogue-consent").checked = true;
    await node("live-dialogue-consent").dispatch("change");
    assert.equal(node("live-mode-badge").textContent, "Modo: Codex · conversa");
    assert.equal(node("live-mode-badge").dataset.mode, "dialogue");

    // Idle agent list refresh triggers render() while paired & ready: must NOT silently uncheck consent.
    await node("live-agents-refresh").dispatch("click");
    for (let i = 0; i < 6; i++) await new Promise((r) => setImmediate(r));
    assert.equal(node("live-dialogue-consent").checked, true);
    assert.equal(node("live-mode-badge").textContent, "Modo: Codex · conversa");

    // Explicit session re-check enters connecting state and safely clears consent.
    await node("live-refresh").dispatch("click");
    for (let i = 0; i < 6; i++) await new Promise((r) => setImmediate(r));
    assert.equal(node("live-dialogue-consent").checked, false);
    assert.equal(node("live-mode-badge").textContent, "Modo: Core local (padrão)");
  } finally {
    await win.dispatch("pagehide");
    for (const [k, d] of saved) { if (d) Object.defineProperty(globalThis, k, d); else delete globalThis[k]; }
  }
});

test("consolidated design system enforces >= 44px targets, unpaired pairing elevation, 2-column desktop workspace, and agent card styling", () => {
  assert.doesNotMatch(css, /\.composer-controls button\s*\{[^}]*min-height:\s*(?:[1-3]\d|[0-9])px/);
  assert.doesNotMatch(css, /\.settings-link\s*\{[^}]*min-height:\s*(?:[1-3]\d|[0-9])px/);
  assert.match(css, /#live-shell\[data-paired="false"\] > #live-settings/);
  assert.match(css, /@media \(min-width: 1120px\)/);
  assert.match(css, /\.agent-profile-card,\s*\n?\.cinematic-interface \.agent-group-card/);
  assert.match(css, /\.consent-cards\s*\{/);
  assert.match(html, /id="live-mode-badge"/);
  assert.match(html, /id="live-query-count"/);
  assert.match(html, /id="live-group-chat-inline-error"/);
  assert.match(html, /id="live-group-chat-count"/);
  assert.match(html, /class="dock-voice-icon"/);
  assert.match(html, /id="live-stage-toggle"/);
  assert.match(html, /id="live-session-expiry"/);
  assert.match(html, /id="live-history-filter"/);
  assert.match(html, /id="live-chat-jump"/);
  assert.match(html, /id="live-group-chat-mention-menu"/);
  assert.match(css, /#live-shell\[data-stage-collapsed="true"\]/);
  assert.match(css, /\.conversation-voice\[data-voice-state="idle"\] \.toolbar button:disabled/);
  assert.match(css, /#live-composer-safety\[data-expanded="false"\]/);
  assert.match(css, /\.composer-controls :is\(#live-stop, #live-recover\):disabled/);
  assert.match(css, /#live-group-chat:not\(\[data-running="true"\]\) #live-group-chat-cancel:disabled/);
  assert.match(css, /\.conversation-voice\[data-voice-state="idle"\]:not\(:has\(#live-voice-options\[open\]\)\)/);
  assert.match(css, /#live-shell\[data-chat="active"\] \.suggestions/);
  assert.match(html, /id="live-composer-safety"/);
  assert.match(html, /id="live-safety-toggle"/);
  assert.match(html, /class="group-recipient-field"/);
  assert.match(html, /href="\/app-shell\.css"/);
  assert.match(html, /id="live-tab-chat"/);
  assert.match(html, /id="live-tab-panel"/);
  assert.match(html, /id="live-sidebar"/);
  assert.match(html, /id="live-mode-toggle"/);
  assert.match(html, /id="live-cancel-core"/);
  assert.match(html, /id="live-group-chat-retry"/);
  assert.doesNotMatch(shellCss, /@import|@font-face|\burl\s*\(/i);
  assert.match(shellCss, /forced-colors:\s*active/);
  assert.match(shellCss, /data-capabilities-known="true"/);
});

test("live-schema shared validators and adaptive polling backoff behave strictly", () => {
  const err = () => { throw new Error("bad"); };
  assert.deepEqual(exactRecord({ a: 1, b: "x" }, ["a", "b"], err), { a: 1, b: "x" });
  assert.throws(() => exactRecord({ a: 1 }, ["a", "b"], err), /bad/);
  assert.deepEqual(boundedArray([1, 2], 3, err), [1, 2]);
  assert.throws(() => boundedArray([1, 2, 3, 4], 3, err), /bad/);
  assert.equal(boundedText("Olá", 10), true);
  assert.equal(boundedText("   ", 10), false);
  assert.equal(isUtcTimestamp("2026-11-15T12:00:00Z"), true);
  assert.equal(isUtcTimestamp("2026-02-30T12:00:00Z"), false);
  assert.equal(adaptivePollDelay(0, 5), 0);
  assert.equal(adaptivePollDelay(500, 0), 500);
  assert.equal(adaptivePollDelay(500, 5), 750);
  assert.equal(adaptivePollDelay(500, 15), 1000);
  assert.equal(adaptivePollDelay(900, 20, 1500), 1500);
});

test("group chat @mention autocomplete filters active members and inserts on Enter/Escape without dispatching", async () => {
  const session = "session://web-live/" + "a".repeat(32);
  const groupId = "group-" + "1".repeat(32), a1 = "agent-" + "1".repeat(32), a2 = "agent-" + "2".repeat(32);
  const keys = [
    "live-group-chat", "live-group-chat-title", "live-group-chat-status", "live-group-chat-refresh",
    "live-group-chat-older", "live-group-chat-members", "live-group-chat-messages", "live-group-chat-form",
    "live-group-chat-query", "live-group-chat-recipient", "live-group-chat-consent", "live-group-chat-send",
    "live-group-chat-cancel", "live-group-chat-close", "live-group-chat-parent", "live-group-chat-delegation-consent",
    "live-group-chat-scroll", "live-group-chat-empty", "live-group-chat-delegation-wrap",
    "live-group-chat-count", "live-group-chat-inline-error", "live-group-chat-mention-menu",
  ];
  const nodes = Object.fromEntries(keys.map((k) => [k, new MockElement(k === "live-group-chat-recipient" ? "select" : "div")]));
  const pagePayload = {
    schema_version: "jarvis-group-chat-v1",
    group: { group_id: groupId, title: "Equipe", agent_ids: [a1, a2] },
    agents: [
      { agent_id: a1, name: "Pesquisador", role: "Pesquisa", model_ref: "default", status: "active" },
      { agent_id: a2, name: "Revisor técnico", role: "Revisão", model_ref: "default", status: "active" },
    ],
    messages: [], next_cursor: null, runs: [],
  };
  let posts = 0;
  const panel = createGroupChatPanel({
    document: { getElementById: (k) => nodes[k], ...mockDoc(), body: new MockElement("body"), addEventListener() {}, removeEventListener() {} },
    enabled: true, pollIntervalMs: 0,
    request: async (_path, init) => { if (init.method === "POST") posts++; return pagePayload; },
  });
  try {
    panel.update({ paired: true, sessionRef: session, status: "ready" });
    await panel.open(groupId);
    const q = nodes["live-group-chat-query"], menu = nodes["live-group-chat-mention-menu"];
    q.value = "Oi @rev"; q.selectionStart = q.value.length;
    await q.dispatch("input");
    assert.equal(menu.hidden, false);
    assert.equal(menu.children.length, 1);
    assert.match(menu.children[0].textContent, /Revisor técnico/);
    await q.dispatch("keydown", { key: "Enter" });
    assert.equal(q.value, 'Oi @"Revisor técnico" ');
    assert.equal(menu.hidden, true);
    assert.equal(posts, 0, "accepting autocomplete mention must never submit");

    q.value = "@"; q.selectionStart = 1;
    await q.dispatch("input");
    assert.equal(menu.hidden, false);
    assert.equal(menu.children.length, 2);
    await q.dispatch("keydown", { key: "Escape" });
    assert.equal(menu.hidden, true);
  } finally { panel.dispose(); }
});

test("history filter narrows local list without network IO and jump button appears on multi-turn chat", async () => {
  const session = "session://web-live/" + "a".repeat(32);
  const c1 = "conversation-" + "1".repeat(32), c2 = "conversation-" + "2".repeat(32);
  const hKeys = ["live-history", "live-history-status", "live-history-list", "live-history-refresh",
    "live-history-new", "live-history-more", "live-history-older", "live-history-filter"];
  const hNodes = Object.fromEntries(hKeys.map((k) => [k, new MockElement()]));
  let reads = 0;
  const hPanel = createConversationHistoryPanel({
    document: { getElementById: (k) => hNodes[k], ...mockDoc() },
    readList: async () => {
      reads++;
      return {
        schema_version: "jarvis-local-conversation-list-v1", selected_conversation_id: c1, next_cursor: null,
        conversations: [
          { conversation_id: c1, created_at: "2026-11-15T12:00:00Z" },
          { conversation_id: c2, created_at: "2026-11-16T14:00:00Z" },
        ],
      };
    },
    createConversation: async () => ({}), selectConversation: async () => ({}), onSelect: async () => {},
  });
  try {
    hPanel.setSession(session, { enabled: true });
    await new Promise((r) => setImmediate(r));
    assert.equal(hNodes["live-history-list"].children.length, 2);
    hNodes["live-history-filter"].value = "222222";
    await hNodes["live-history-filter"].dispatch("input");
    assert.equal(hNodes["live-history-list"].children.length, 1);
    assert.equal(reads, 1);
    hNodes["live-history-filter"].value = "inexistente";
    await hNodes["live-history-filter"].dispatch("input");
    assert.match(hNodes["live-history-list"].textContent, /Nenhuma conversa corresponde/);
  } finally { hPanel.dispose(); }

  const chatNodes = new Map(["live-shell", "live-chat", "live-chat-messages", "live-chat-empty", "live-chat-jump"]
    .map((id) => [id, new MockElement()]));
  const view = createLiveChatView({ document: { getElementById: (id) => chatNodes.get(id), ...mockDoc() } });
  const makeState = (n) => ({
    status: "completed", sessionRef: session, ticket: "web-request-" + String(n).padStart(32, "0"), errorCode: null,
    result: {
      query: `Q${n}`, response_text: `R${n}`, intent: "analysis", governance_decision: "allow",
      memory_record_ref: "mem-record-0123abcd", timestamp: "2026-11-15T12:00:00Z", evidence_mode: "core_local",
      generative_status: "disabled", authority: "none",
    },
  });
  view.update(makeState(1));
  assert.equal(chatNodes.get("live-chat-jump").hidden, true);
  view.update(makeState(2));
  assert.equal(chatNodes.get("live-chat-jump").hidden, false);
  view.clear();
  assert.equal(chatNodes.get("live-chat-jump").hidden, true);
});

test("live-app stage toggle collapses panels and session expiry badge warns under 120s", async () => {
  const ids = [...html.matchAll(/\bid="([^"]+)"/g)].map((m) => m[1]);
  const savedKeys = ["document", "window", "fetch", "localStorage", "sessionStorage", "Audio", "AudioContext", "navigator"];
  const saved = new Map(savedKeys.map((k) => [k, Object.getOwnPropertyDescriptor(globalThis, k)]));
  const elements = new Map(ids.map((id) => [id, new MockElement(id)]));
  const node = (id) => { assert.ok(elements.has(id), `missing id ${id}`); return elements.get(id); };
  const win = new MockElement("window");
  const session = {
    schema_version: "jarvis-local-session-v1", authenticated: true,
    session_ref: "session://web-live/" + "c".repeat(32), csrf_token: "b".repeat(64),
    expires_in_seconds: 90, last_ticket: null,
  };
  const forbidden = () => assert.fail("forbidden IO");
  const globals = {
    document: { getElementById: node, ...mockDoc(), querySelectorAll: () => [] },
    window: { addEventListener: win.addEventListener.bind(win), matchMedia: () => ({ matches: true }) },
    fetch: async () => new Response(JSON.stringify(session), { status: 200, headers: { "content-type": "application/json" } }),
    localStorage: { getItem: forbidden, setItem: forbidden, removeItem: forbidden },
    sessionStorage: { getItem: forbidden, setItem: forbidden, removeItem: forbidden },
    Audio: class { constructor() { forbidden(); } }, AudioContext: class { constructor() { forbidden(); } },
    navigator: { mediaDevices: { getUserMedia: forbidden } },
  };
  for (const [k, v] of Object.entries(globals)) Object.defineProperty(globalThis, k, { configurable: true, value: v });
  try {
    await import(`../live-app.mjs?ux-stage-test=${Date.now()}`);
    for (let i = 0; i < 6; i++) await new Promise((r) => setImmediate(r));
    assert.equal(node("live-shell").dataset.stageCollapsed, "true");
    assert.equal(node("live-stage-toggle").textContent, "Mostrar painéis");
    assert.equal(node("live-session-expiry").hidden, false);
    assert.match(node("live-session-expiry").textContent, /Sessão expira/);

    await node("live-stage-toggle").dispatch("click");
    assert.equal(node("live-shell").dataset.stageCollapsed, "false");
    assert.equal(node("live-stage-toggle").textContent, "Recolher painéis");

    // Footer data-use details start collapsed and toggle cleanly on demand; idle shell has no active ticket.
    assert.equal(node("live-shell").dataset.hasTicket, "false");
    assert.equal(node("live-composer-safety").dataset.expanded, "false");
    assert.equal(node("live-safety-toggle").attributes["aria-expanded"], "false");
    assert.equal(node("live-safety-toggle").textContent, "Uso dos dados");

    await node("live-safety-toggle").dispatch("click");
    assert.equal(node("live-composer-safety").dataset.expanded, "true");
    assert.equal(node("live-safety-toggle").attributes["aria-expanded"], "true");
    assert.equal(node("live-safety-toggle").textContent, "Ocultar detalhes");

    await node("live-safety-toggle").dispatch("click");
    assert.equal(node("live-composer-safety").dataset.expanded, "false");
    assert.equal(node("live-safety-toggle").attributes["aria-expanded"], "false");
    assert.equal(node("live-safety-toggle").textContent, "Uso dos dados");

    // App Shell view switching, mode tray, sidebar toggle, and settings drawer.
    assert.equal(node("live-shell").dataset.view, "chat");
    await node("live-tab-panel").dispatch("click");
    assert.equal(node("live-shell").dataset.view, "panel");
    assert.equal(node("live-tab-panel").attributes["aria-selected"], "true");
    await node("live-tab-chat").dispatch("click");
    assert.equal(node("live-shell").dataset.view, "chat");

    await node("live-mode-toggle").dispatch("click");
    assert.equal(node("live-composer-safety").dataset.panelOpen, "true");
    await node("live-mode-toggle").dispatch("click");
    assert.equal(node("live-composer-safety").dataset.panelOpen, "false");

    await node("live-settings-open").dispatch("click");
    assert.equal(node("live-shell").dataset.settingsOpen, "true");
    assert.equal(node("live-settings-backdrop").hidden, false);
    await node("live-settings-close").dispatch("click");
    assert.equal(node("live-shell").dataset.settingsOpen, "false");
    assert.equal(node("live-settings-backdrop").hidden, true);
  } finally {
    await win.dispatch("pagehide");
    for (const [k, d] of saved) { if (d) Object.defineProperty(globalThis, k, d); else delete globalThis[k]; }
  }
});

test("conversation history renders title previews and filters by title text", async () => {
  const session = "session://web-live/" + "a".repeat(32);
  const c1 = "conversation-" + "1".repeat(32), c2 = "conversation-" + "2".repeat(32);
  const hKeys = ["live-history", "live-history-status", "live-history-list", "live-history-refresh",
    "live-history-new", "live-history-more", "live-history-older", "live-history-filter"];
  const hNodes = Object.fromEntries(hKeys.map((k) => [k, new MockElement()]));
  const hPanel = createConversationHistoryPanel({
    document: { getElementById: (k) => hNodes[k], ...mockDoc() },
    readList: async () => ({
      schema_version: "jarvis-local-conversation-list-v1", selected_conversation_id: c1, next_cursor: null,
      conversations: [
        { conversation_id: c1, created_at: "2026-11-15T12:00:00Z" },
        { conversation_id: c2, created_at: "2026-11-16T14:00:00Z" },
      ],
    }),
    readPreviews: async () => ({ [c1]: "Revisão de latência do piloto", [c2]: "Checklist de segurança" }),
    createConversation: async () => ({}), selectConversation: async () => ({}), onSelect: async () => {},
  });
  try {
    hPanel.setSession(session, { enabled: true });
    for (let i = 0; i < 6; i++) await new Promise((r) => setImmediate(r));
    assert.match(hNodes["live-history-list"].children[0].textContent, /Revisão de latência do piloto/);
    hNodes["live-history-filter"].value = "segurança";
    await hNodes["live-history-filter"].dispatch("input");
    assert.equal(hNodes["live-history-list"].children.length, 1);
    assert.match(hNodes["live-history-list"].children[0].textContent, /Checklist de segurança/);
  } finally { hPanel.dispose(); }
});

test("live-controller consumes SSE phases and done envelope, and supports cooperative cancelTicket", async () => {
  const ticket = "web-request-" + "f".repeat(32);
  const sessionRef = "session://web-live/" + "e".repeat(32);
  const csrf = "a".repeat(64);
  const finalEnvelope = {
    schema_version: "jarvis-local-analysis-v1", status: "completed", ticket, error_code: null,
    result: {
      query: "Teste SSE", response_text: "Resposta via SSE", intent: "analysis",
      governance_decision: "allow", memory_record_ref: "mem-record-0123abcd",
      timestamp: "2026-11-15T12:00:00Z", evidence_mode: "core_local",
      generative_status: "disabled", authority: "none",
    },
  };
  const sseText =
    `event: status\ndata: ${JSON.stringify({ ticket, status: "running", phase: "governance_and_core" })}\n\n` +
    `event: done\ndata: ${JSON.stringify(finalEnvelope)}\n\n`;
  const phases = [], urls = [];
  const sseStream = new ReadableStream({
    start(controller) {
      controller.enqueue(new TextEncoder().encode(sseText));
      controller.close();
    },
  });
  const jsonRes = (v, status = 200) => new Response(JSON.stringify(v), {
    status, headers: { "content-type": "application/json" },
  });
  const queue = [
    jsonRes({ schema_version: "jarvis-local-session-v1", authenticated: true, session_ref: sessionRef, csrf_token: csrf, expires_in_seconds: 900, last_ticket: null }),
    jsonRes({ schema_version: "jarvis-local-analysis-v1", status: "issued", ticket, error_code: null, result: null }, 201),
    jsonRes({ schema_version: "jarvis-local-analysis-v1", status: "running", ticket, error_code: null, result: null }, 202),
    new Response(sseStream, { status: 200, headers: { "content-type": "text/event-stream; charset=utf-8" } }),
    jsonRes({ schema_version: "jarvis-local-cancel-v1", ticket, status: "completed", cancel_signalled: true }),
  ];
  const ctrl = createLiveController({
    useEventStream: true, pollIntervalMs: 0,
    onPhase: (p) => { if (p) phases.push(p); },
    transport: async (url) => { urls.push(url); return queue.shift(); },
  });
  await ctrl.initialize();
  const done = await ctrl.submit("Teste SSE");
  assert.equal(done.status, "completed");
  assert.equal(done.result.response_text, "Resposta via SSE");
  assert.deepEqual(phases, ["governance_and_core"]);
  assert.ok(urls.includes(`/api/results/${ticket}/events`));

  await ctrl.cancelTicket();
  assert.ok(urls.includes(`/api/results/${ticket}/cancel`));
  ctrl.pageHide();
});
