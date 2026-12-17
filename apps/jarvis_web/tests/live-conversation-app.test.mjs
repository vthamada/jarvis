// Imports the actual app text/parser/controller. Untouched presentation/voice
// modules come from the repository when run against ART candidates.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { webcrypto } from "node:crypto";

const markup = readFileSync(new URL("../live-index.html", import.meta.url), "utf8");
const ids = [...markup.matchAll(/\bid="([^"]+)"/g)].map((match) => match[1]);
const appUrl = new URL("../live-app.mjs", import.meta.url);
const appSource = readFileSync(appUrl, "utf8").replace(/from "(\.\/[^"\n]+)"/g, (_all, relative) => {
  const local = new URL(relative, appUrl);
  return `from ${JSON.stringify(local.href)}`;
});
const ticket = "web-request-" + "a".repeat(32), sessionRef = "session://web-live/" + "b".repeat(32);
const query = "Compare os relatórios de documentação e observabilidade.";
const marker = "Model-generated analysis (unverified; not facts, grants or action confirmations):";
const analysis = '<img src=x onerror="bad()"> Café 😀 · treze itens.';
const ascii = (value) => JSON.stringify(value).replace(/[\u007f-\uffff]/g,
  (char) => "\\u" + char.charCodeAt(0).toString(16).padStart(4, "0"));
const literal = (value) => ascii(value).replace(/[\[\]()!*_~#:/<>&`]/g,
  (char) => "\\u" + char.charCodeAt(0).toString(16).padStart(4, "0"));
const quote = "Minha preferência é café.", recall = "Você declarou anteriormente: " + ascii(quote);
const canonical = () => 'Final soberana intacta 😀\r\nALLOW · prefixo preservado.\n\n' + [marker,
  "Analysis: " + literal(analysis), 'Selected report: "documentation"',
  "Observed quote: " + literal("Treze itens atuais."), "Conversation recall: " + literal(recall)].join("\n");
const final = (changes = {}) => ({ query, response_text: canonical(), intent: "analysis", governance_decision: "allow",
  memory_record_ref: "mem-record-0123abcd", timestamp: "2026-10-30T12:00:00Z", evidence_mode: "core_local",
  generative_status: "disabled", authority: "none", conversation_status: "completed", conversation_error_code: null,
  conversation_evidence_mode: "injected_transport", conversation_observation_count: 1,
  conversation_analysis_characters: Array.from(analysis).length, conversation_recall_characters: Array.from(recall).length,
  ...changes });
const session = (changes = {}) => ({ schema_version: "jarvis-local-session-v1", authenticated: true,
  session_ref: sessionRef, csrf_token: "c".repeat(64), expires_in_seconds: 900, last_ticket: null, ...changes });
const envelope = (status = "completed", changes = {}) => ({ schema_version: "jarvis-local-conversation-v1", status,
  ticket, error_code: null, result: status === "completed" ? final() : null, ...changes });
const response = (value, status = 200) => new Response(JSON.stringify(value), { status,
  headers: { "content-type": "application/json; charset=utf-8" } });
const flow = (value = final()) => [response(session()), response(envelope("issued"), 201),
  response(envelope("running"), 202), response(envelope("completed", { result: value }))];
const deferred = () => { let resolve; const promise = new Promise((yes) => { resolve = yes; }); return { promise, resolve }; };
const flush = () => new Promise((yes) => setImmediate(yes));
async function settle() { for (let n = 0; n < 12; n++) await flush(); }
async function waitFor(predicate) {
  const deadline = Date.now() + 2000;
  while (!predicate() && Date.now() < deadline) await flush();
  assert.ok(predicate(), "expected owned app boundary");
}
let sequence = 0;
class Element {
  constructor(id) { this.id = id; this.handlers = new Map(); this.disabled = false; this.hidden = false;
    this.value = ""; this.checked = false; this.open = false; this.dataset = {}; this.attributes = new Map(); this._text = ""; this.children = []; this.tagName = "DIV"; }
  set textContent(value) { this._text = String(value); this.children = []; }
  get textContent() { return this._text + this.children.map((child) => child.textContent).join(""); }
  append(...children) { this.children.push(...children); }
  insertBefore(child, reference) { const old = this.children.indexOf(child); if (old >= 0) this.children.splice(old, 1);
    this.children.splice(reference ? this.children.indexOf(reference) : this.children.length, 0, child); }
  removeChild(child) { this.children.splice(this.children.indexOf(child), 1); }
  set innerHTML(_value) { assert.fail("HTML sink forbidden"); }
  setAttribute(name, value) { this.attributes.set(name, value); }
  addEventListener(name, callback) { const handlers = this.handlers.get(name) ?? []; handlers.push(callback); this.handlers.set(name, handlers); }
  removeEventListener(name, callback) { this.handlers.set(name, (this.handlers.get(name) ?? []).filter(item => item !== callback)); }
  async dispatch(name, changes = {}) { await Promise.all((this.handlers.get(name) ?? []).map((fn) => fn({ target: this, preventDefault() {}, ...changes }))); }
  focus() { globalThis.document.activeElement = this; }
}
const projectionIds = ["live-conversation-origin", "live-conversation-analysis", "live-conversation-recall", "live-conversation-citations"];
async function withApp(responses, callback, digest = (...args) => webcrypto.subtle.digest(...args), shell = {}) {
  const keys = ["document", "window", "fetch", "crypto", "localStorage", "sessionStorage", "Audio", "AudioContext", "navigator"];
  const saved = new Map(keys.map((key) => [key, Object.getOwnPropertyDescriptor(globalThis, key)]));
  const elements = new Map(ids.map((id) => [id, new Element(id)]));
  const node = (id) => { assert.ok(elements.has(id), `missing actual HTML ID ${id}`); return elements.get(id); };
  Object.assign(node("live-shell").dataset, shell);
  const page = new Element("window"), calls = [], hashes = [], pendingHashes = [];
  const forbidden = () => assert.fail("storage/audio/microphone IO forbidden");
  const values = {
    document: { getElementById: node, createElement(tag) { const item = new Element(""); item.tagName = tag.toUpperCase(); return item; },
      querySelectorAll(selector) { assert.equal(selector, "[data-prompt]"); return []; } },
    window: { addEventListener: page.addEventListener.bind(page) },
    fetch: async (url, init) => {
      if (shell.agentProfilesEnabled === "true" && init.method === "GET" &&
        /^\/api\/(?:agents|agent-context|groups\/group-[a-f0-9]{32}\/chat|conversations(?:\/conversation-[a-f0-9]{32}\/turns)?)$/.test(url)) {
        calls.push({ url, ...init });
        return response(shell.agentFixture[url]);
      }
      assert.match(url, /^\/api\/(?:session|pair|tickets|analysis|generative-tickets|generative-analysis|conversation-tickets|conversation|dialogue-tickets|dialogue|native-account|disconnect|results\/web-request-[a-f0-9]{32})$/);
      calls.push({ url, ...init }); const next = responses.shift(); assert.ok(next, `unexpected fetch ${url}`);
      if (typeof next === "function") return next(url, init); if (next instanceof Error) throw next; return next;
    },
    crypto: { subtle: { digest: async (...args) => { hashes.push(args); const pending = Promise.resolve().then(() => digest(...args)); pendingHashes.push(pending); return pending; } } },
    localStorage: { getItem: forbidden, setItem: forbidden, removeItem: forbidden },
    sessionStorage: { getItem: forbidden, setItem: forbidden, removeItem: forbidden },
    Audio: class { constructor() { forbidden(); } }, AudioContext: class { constructor() { forbidden(); } },
    navigator: { mediaDevices: { getUserMedia: forbidden } },
  };
  for (const [name, value] of Object.entries(values)) Object.defineProperty(globalThis, name, { configurable: true, value });
  try {
    // Keep the module cache distinct from the history fixture in shared Node processes.
    await import("data:text/javascript;base64," + Buffer.from(appSource + `\n// conversation app instance ${++sequence}\n`).toString("base64"));
    await settle();
    await callback({ node, calls, hashes,
      submit: async () => { node("live-query").value = query; node("live-conversation-consent").checked = true; await node("live-form").dispatch("submit"); },
      click: (id) => node(id).dispatch("click"),
      page: (name, persisted = false) => page.dispatch(name, { persisted }),
      finishHashes: async () => {
        // A history refresh can schedule a new projection after the first digest.
        // Drain each batch, including work enqueued while the previous one settled.
        for (let batch = 0; batch < 10; batch++) {
          await settle();
          if (!pendingHashes.length) return;
          await Promise.allSettled(pendingHashes.splice(0));
        }
        assert.fail("projection digests did not settle");
      },
    });
  } finally {
    await page.dispatch("pagehide");
    for (const [key, descriptor] of saved) { if (descriptor) Object.defineProperty(globalThis, key, descriptor); else delete globalThis[key]; }
  }
}
function assertCleared(node) {
  assert.equal(node("live-conversation-projection").hidden, true);
  for (const id of projectionIds) assert.equal(node(id).textContent, "");
}
test("markup adds only opt-in conversation and human projection, keeps cinematic assets and canonical", () => {
  assert.equal(new Set(ids).size, ids.length);
  assert.match(markup, /href="\/live-style.css"/); assert.match(markup, /href="\/cinematic.css"/);
  assert.match(markup, /id="live-particle-sphere"/);
  assert.match(markup, /id="live-conversation-consent"[^>]*disabled/);
  assert.doesNotMatch(markup.match(/<input id="live-conversation-consent"[^>]*>/)[0], /checked/);
  assert.match(markup, /histórico selecionados pelo Core podem sair/);
  assert.match(markup, /turno não é limite de inferências/);
  assert.match(markup, /Não habilita conversa irrestrita nem ações/);
  assert.ok(markup.indexOf('id="live-final"') > markup.indexOf('id="live-conversation-projection"'));
});
test("default boot is unchecked, empty, no hash/discovery/model/voice IO", async () => {
  await withApp([response(session())], async ({ node, calls, hashes }) => {
    assertCleared(node); assert.equal(node("live-conversation-consent").checked, false);
    assert.equal(hashes.length, 0); assert.deepEqual(calls.map((call) => call.url), ["/api/session"]);
  });
});

function toolDialogueFinal(kind = "report_analysis", changes = {}) {
  const value = final();
  const { conversation_status: _status, conversation_error_code: _error, conversation_evidence_mode: _mode,
    conversation_observation_count: _observations, conversation_analysis_characters: _analysis,
    conversation_recall_characters: _recall, ...core } = value;
  return { ...core, intent: kind === "dialogue" ? "general_assistance" : "analysis",
    response_text: kind === "dialogue" ? "Final soberana intacta.\n\n" + [marker,
      "Dialogue reply: " + literal(analysis), "Conversation recall: " + literal(recall),
      "Scope: conversation_only; no tools or external actions."].join("\n") : value.response_text,
    dialogue_tools_status: "completed", dialogue_tools_error_code: null,
    dialogue_tools_evidence_mode: "injected_transport", dialogue_tools_reply_kind: kind,
    dialogue_tools_observation_count: kind === "dialogue" ? 0 : 1,
    dialogue_tools_reply_characters: Array.from(analysis).length, dialogue_tools_recall_characters: Array.from(recall).length,
    ...changes };
}
const toolEnvelope = (status, value = toolDialogueFinal()) => ({ schema_version: "jarvis-local-dialogue-tools-v1",
  status, ticket, error_code: null, result: status === "completed" ? value : null });
const toolFlow = (value) => [response(session()), response(toolEnvelope("issued"), 201),
  response(toolEnvelope("running"), 202), response(toolEnvelope("completed", value))];

const localProfile = { localDialogue: "true", adaptiveDialogue: "true" };
const studioProfile = { ...localProfile, studioDialogue: "true" };
const adaptiveEnvelope = (status, kind, mode = "live") => ({
  ...toolEnvelope(status, toolDialogueFinal(kind, { intent: "general_assistance", dialogue_tools_evidence_mode: mode })),
  schema_version: "jarvis-local-dialogue-tools-v2",
});
const originFields = ["live-context-model", "live-metadata", "live-conversation-origin"];

function mixedHost({ unavailable = false } = {}) {
  const id = "conversation-" + "4".repeat(32), agent = { agent_id: "agent-" + "7".repeat(32),
    name: "Analista", role: "Revise documentos", status: "active", model_ref: "ollama-qwen" };
  const models = [{ model_ref: "default", label: "Codex · ChatGPT remoto" }];
  if (!unavailable) models.push({ model_ref: "ollama-qwen", label: "Qwen 4B · Ollama local" });
  return { historyEnabled: "true", agentProfilesEnabled: "true", adaptiveDialogue: "true",
    agentFixture: { "/api/agents": { schema_version: "jarvis-agent-profiles-v1", agents: [agent], groups: [], models },
      "/api/conversations": { schema_version: "jarvis-local-conversation-list-v1", selected_conversation_id: id,
        conversations: [{ conversation_id: id, created_at: "2026-11-15T12:00:00Z" }], next_cursor: null },
      ["/api/conversations/" + id + "/turns"]: { schema_version: "jarvis-local-conversation-turns-v1", conversation_id: id, turns: [], next_cursor: null },
      "/api/agent-context": { schema_version: "jarvis-agent-context-v1", conversation_id: id, agent } } };
}
function withStudio() {
  const host = mixedHost(), roster = host.agentFixture["/api/agents"];
  roster.agents[0].model_ref = "lmstudio";
  roster.models.push({ model_ref: "lmstudio", label: "LM Studio local · acme/model-2" });
  return host;
}
function reportHost() {
  const host = withStudio();
  host.adaptiveAgents = "true";
  const roster = host.agentFixture["/api/agents"];
  roster.destinations = roster.models.map(({ model_ref }, index) => ({ model_ref,
    kind: ["codex_native", "ollama", "lmstudio"][index], state: "configured", remaining: 4, test_transport: true }));
  return host;
}
for (const match of [true, false]) test("first personal ticket binds the new history only on exact readback: " + match, async () => {
  const host = { ...reportHost(), ...studioProfile }, api = host.agentFixture;
  const id = api["/api/agent-context"].conversation_id;
  const list = api["/api/conversations"];
  api["/api/conversations"] = { ...list, selected_conversation_id: null, conversations: [] };
  api["/api/agent-context"].agent = null;
  const completed = adaptiveEnvelope("completed", "dialogue");
  api["/api/conversations/" + id + "/turns"].turns = [{request_ref: match ? ticket : ticket.replace(/a{32}/, "9".repeat(32)),
    schema_version: completed.schema_version, result: completed.result}];
  await withApp([response(session()), response(adaptiveEnvelope("issued", "dialogue"), 201),
    response(adaptiveEnvelope("running", "dialogue"), 202), () => {
      api["/api/conversations"] = list; return response(completed);
    }], async ({node, calls, finishHashes}) => {
    const option = node("live-all-reports-consent");
    await waitFor(() => !option.disabled && !node("live-send").disabled);
    node("live-query").value = query;
    node("live-dialogue-consent").checked = true;
    await node("live-form").dispatch("submit");
    node("live-query").value = "Minha próxima pergunta";
    await finishHashes();
    assert.equal(calls.filter(call => call.url.endsWith("/turns")).length, 1);
    assert.equal(option.disabled, !match);
    assert.equal(option.checked, false);
    assert.equal(node("live-query").value, "Minha próxima pergunta");
    assert.equal(calls.filter(call => call.method === "POST").length, 2);
    assert.ok(node("live-dialogue-help").textContent.includes("acme/model-2"));
  }, undefined, host);
});
test("private agent reports require one explicit question and send only coverage on both posts", async () => {
  const host = reportHost(), id = host.agentFixture["/api/agent-context"].conversation_id;
  await withApp([response(session()), response(adaptiveEnvelope("issued", "report_analysis"), 201),
    response(adaptiveEnvelope("running", "report_analysis"), 202), response(adaptiveEnvelope("completed", "report_analysis"))],
  async ({ node, calls, finishHashes }) => {
    const option = node("live-all-reports-consent");
    await waitFor(() => !option.disabled && !node("live-send").disabled);
    assert.equal(node("live-all-reports-option").hidden, false);
    assert.equal(option.disabled, false); assert.equal(option.checked, false);
    const label = node("live-all-reports-label").textContent;
    assert.match(label, /LM Studio local · acme\/model-2.*relatórios.*Analista.*nesta pergunta/i);
    assert.doesNotMatch(label, /Codex|Qwen/);
    node("live-query").value = query;
    await node("live-form").dispatch("submit");
    assert.equal(calls.some(call => call.method === "POST"), false);
    node("live-dialogue-consent").checked = true;
    option.checked = true; await option.dispatch("change");
    assert.equal(node("live-dialogue-consent").checked, false);
    await node("live-form").dispatch("submit"); await finishHashes();
    const posts = calls.filter(call => call.method === "POST");
    const consent = { consent: true, coverage: "all_authorized" };
    assert.deepEqual(posts.map(call => [call.url, JSON.parse(call.body)]),
      [["/api/dialogue-tickets", consent], ["/api/dialogue", { ticket, query, ...consent }]]);
    // Only ticket issuance carries the confirmed conversation; the second POST is bound by the ticket.
    assert.equal(posts[0].headers["X-Jarvis-Conversation"], id);
    assert.equal(posts[1].headers["X-Jarvis-Conversation"], undefined);
    assert.equal(option.checked, false);
    assert.equal(node("live-conversation-analysis").textContent, analysis);
    node("live-query").value = "E agora?";
    await node("live-form").dispatch("submit");
    assert.equal(calls.filter(call => call.method === "POST").length, 2);
  }, undefined, host);
});
test("private agent reports keep a partial answer distinct and never reuse consent for an edited question", async () => {
  const partial = adaptiveEnvelope("completed", "report_analysis", "injected_transport");
  const note = "Partial: lacuna na verificação das fontes. Apenas trechos confirmados.";
  Object.assign(partial.result, { dialogue_tools_status: "partial", dialogue_tools_error_code: "report_gap",
    dialogue_tools_recall_characters: 0, dialogue_tools_reply_characters: Array.from(note).length,
    response_text: canonical().split("\nConversation recall:")[0].replace(literal(analysis), literal(note)) });
  await withApp([response(session()), response(adaptiveEnvelope("issued", "report_analysis"), 201),
    response(adaptiveEnvelope("running", "report_analysis"), 202), response(partial)], async ({ node, calls, finishHashes }) => {
    const option = node("live-all-reports-consent");
    await waitFor(() => !option.disabled);
    node("live-query").value = "Pergunta anterior"; option.checked = true; await option.dispatch("change");
    await node("live-briefing-review").dispatch("click");
    assert.equal(option.checked, false);
    option.checked = true; await option.dispatch("change");
    node("live-voice-transcript").value = "Pergunta ditada";
    await node("live-voice-apply").dispatch("click");
    assert.equal(node("live-query").value, "Pergunta ditada");
    assert.equal(option.checked, false);
    option.checked = true; await option.dispatch("change");
    node("live-query").value = query; await node("live-query").dispatch("input");
    assert.equal(option.checked, false);
    await node("live-form").dispatch("submit"); assert.ok(calls.every(call => call.method === "GET"));
    option.checked = true; await option.dispatch("change");
    await node("live-form").dispatch("submit"); await finishHashes();
    assert.equal(node("live-title").textContent, "Resultado parcial");
    assert.equal(node("live-final").textContent, partial.result.response_text);
    assert.equal(node("live-chat-messages").children.at(-1).dataset.status, "partial");
    assert.equal(node("live-auto-speak").checked, false); assert.equal(option.checked, false);
    assert.equal(calls.filter(call => call.method === "POST").length, 2);
  }, undefined, reportHost());
});
test("private agent reports reject disabled rollout, unresolved context and unconfigured destinations", async () => {
  assert.match(markup, /id="live-shell"[^>]*data-adaptive-agents="false"/);
  for (const modify of [
    host => delete host.adaptiveAgents,
    host => { host.adaptiveDialogue = "false"; },
    host => { host.agentFixture["/api/agent-context"].agent.status = "paused"; },
    host => { host.agentFixture["/api/agent-context"].conversation_id = "conversation-" + "2".repeat(32); },
    host => { host.agentFixture["/api/agents"].destinations[2].state = "stopped"; },
    host => { const roster = host.agentFixture["/api/agents"]; roster.destinations.pop(); roster.models.pop(); },
  ]) {
    const host = reportHost(); modify(host);
    await withApp([response(session())], async ({ node, calls }) => {
      await waitFor(() => calls.some(call => call.url === "/api/agents")); await settle();
      const option = node("live-all-reports-consent");
      assert.equal(node("live-all-reports-option").hidden, true);
      assert.equal(option.disabled, true);
      option.checked = true; option.disabled = false; node("live-query").value = query;
      await node("live-form").dispatch("submit");
      assert.ok(calls.every(call => call.method === "GET"));
      assert.equal(option.checked, false);
    }, undefined, host);
  }
});
test("private agent reports wait for explicit host info but legacy dialogue still sends without coverage", async () => {
  const host = reportHost(); delete host.agentFixture["/api/agents"].destinations;
  await withApp([response(session()), response(adaptiveEnvelope("issued", "dialogue"), 201),
    response(adaptiveEnvelope("running", "dialogue"), 202), response(adaptiveEnvelope("completed", "dialogue"))],
  async ({ node, calls }) => {
    await waitFor(() => !node("live-send").disabled && calls.some(call => call.url === "/api/agents"));
    assert.match(node("live-dialogue-help").textContent, /Atualizar agentes/);
    assert.equal(node("live-all-reports-option").hidden, true);
    node("live-query").value = query; node("live-dialogue-consent").checked = true;
    await node("live-form").dispatch("submit");
    assert.deepEqual(calls.filter(call => call.method === "POST").map(call => JSON.parse(call.body)),
      [{ consent: true }, { ticket, query, consent: true }]);
  }, undefined, host);
});
test("private agent reports never transfer permission to a group or another restored agent", async () => {
  const host = reportHost(), data = host.agentFixture, roster = data["/api/agents"];
  const other = { ...roster.agents[0], name: "Revisora", agent_id: "agent-" + "e".repeat(32), model_ref: "default" };
  roster.agents.push(other);
  const group = { group_id: "group-" + "e".repeat(32), title: "Equipe", agent_ids: roster.agents.map(row => row.agent_id) };
  roster.groups.push(group);
  data["/api/groups/" + group.group_id + "/chat"] = { schema_version: "jarvis-group-chat-v1",
    group, agents: roster.agents, messages: [], runs: [], next_cursor: null };
  await withApp([response(session())], async ({ node, calls, click }) => {
    const option = node("live-all-reports-consent");
    await waitFor(() => !option.disabled);
    option.checked = true; await option.dispatch("change");
    await node("live-groups-list").children[0].children.at(-1).dispatch("click");
    assert.equal(node("live-all-reports-option").hidden, true); assert.equal(option.checked, false);
    await click("live-group-chat-close"); await waitFor(() => !option.disabled);
    option.checked = true; await option.dispatch("change");
    const conversation = "conversation-" + "2".repeat(32);
    data["/api/conversations"].selected_conversation_id = conversation;
    data["/api/conversations"].conversations[0].conversation_id = conversation;
    data["/api/agent-context"] = { ...data["/api/agent-context"], agent: other, conversation_id: conversation };
    data["/api/conversations/" + conversation + "/turns"] = { schema_version: "jarvis-local-conversation-turns-v1",
      conversation_id: conversation, turns: [], next_cursor: null };
    await click("live-history-refresh"); await waitFor(() => !option.disabled);
    assert.match(node("live-all-reports-label").textContent, /Codex nativo.*Revisora/);
    assert.equal(option.checked, false);
    node("live-query").value = query; await node("live-form").dispatch("submit");
    assert.ok(calls.every(call => call.method === "GET"));
  }, undefined, host);
});
function codexHost() {
  const host = reportHost(), roster = host.agentFixture["/api/agents"];
  host.localDialogue = "true";
  roster.models.push({ model_ref: "codex-agent", label: "Codex · ChatGPT remoto · perfil do agente" });
  roster.destinations.push({ ...roster.destinations[0], model_ref: "codex-agent" });
  roster.agents[0].model_ref = "codex-agent";
  return host;
}
test("native account actions are opt-in, separate from creation, and use only the negotiated profile", async () => {
  assert.match(markup, /id="live-shell"[^>]*data-native-accounts="false"/);
  assert.match(markup, /id="live-agent-account"[^>]*hidden/);
  assert.match(markup, /id="live-agent-account-check" type="button"/);
  assert.match(markup, /id="live-agent-account-login" type="button"/);
  assert.match(markup, /consulta.*externa.*não inicia.*login/i);
  const host = codexHost(), challenge = "4".repeat(32);
  host.nativeAccounts = "true";
  host.agentFixture["/api/agents"].destinations.at(-1).test_transport = false;
  await withApp([response(session()), response({ status: "login_required", challenge }), response({ status: "authenticated" })],
  async ({ node, calls, click }) => {
    await waitFor(() => !node("live-agent-model").disabled && calls.some(call => call.url === "/api/agents"));
    const select = node("live-agent-model");
    select.value = "codex-agent"; await select.dispatch("change");
    assert.equal(node("live-agent-account").hidden, false);
    assert.equal(calls.filter(row => row.method === "POST").length, 0);
    await click("live-agent-account-check");
    const consent = node("live-agent-account-consent");
    assert.equal(consent.disabled, false); assert.equal(consent.checked, false);
    consent.checked = true; await consent.dispatch("change"); await click("live-agent-account-login");
    assert.deepEqual(calls.filter(row => row.method === "POST").map(row => [row.url, JSON.parse(row.body)]), [
      ["/api/native-account", { action: "status", model_ref: "codex-agent", consent: true }],
      ["/api/native-account", { action: "login", model_ref: "codex-agent", consent: true, challenge }],
    ]);
    assert.match(node("live-agent-account-status").textContent, /login confirmado/i);
    assert.equal(node("live-dialogue-consent").checked, false);
    assert.equal(node("live-all-reports-consent").checked, false);
  }, undefined, host);
});
test("Codex profiles identify the private destination before consent and on the ticket despite a Qwen personal chat", async () => {
  const host = codexHost();
  await withApp([response(session()), response(adaptiveEnvelope("issued", "dialogue"), 201),
    response(adaptiveEnvelope("running", "dialogue"), 202), response(adaptiveEnvelope("completed", "dialogue"))],
  async ({ node, calls, finishHashes }) => {
    await waitFor(() => calls.some(call => call.url === "/api/agents")); await settle();
    for (const field of ["live-agent-target", "live-dialogue-label", "live-all-reports-label"]) {
      assert.match(node(field).textContent, /Codex · ChatGPT remoto · perfil do agente/);
      assert.doesNotMatch(node(field).textContent, /Qwen|perfil padrão|autenticado/);
    }
    assert.doesNotMatch(node("live-dialogue-help").textContent, /loopback|Qwen/);
    assert.equal(node("live-dialogue-consent").checked, false);
    node("live-query").value = query; node("live-dialogue-consent").checked = true;
    await node("live-form").dispatch("submit"); await finishHashes();
    const posts = calls.filter(call => call.method === "POST");
    assert.equal(posts[0].headers["X-Jarvis-Conversation"], host.agentFixture["/api/agent-context"].conversation_id);
    assert.deepEqual(posts.map(call => JSON.parse(call.body)), [{ consent: true }, { ticket, query, consent: true }]);
    for (const field of originFields) assert.match(node(field).textContent, /Codex · ChatGPT remoto · perfil do agente/);
  }, undefined, host);
});
test("Codex profiles keep unavailable private history readable with no switch to the default account or Qwen", async () => {
  const host = codexHost(), roster = host.agentFixture["/api/agents"];
  roster.models.pop(); roster.destinations.pop();
  await withApp([response(session())], async ({ node, calls }) => {
    await waitFor(() => calls.some(call => call.url === "/api/agents")); await settle();
    assert.match(node("live-agent-target").textContent, /Analista.*indisponível/);
    assert.equal(node("live-send").disabled, true);
    assert.equal(node("live-all-reports-option").hidden, true);
    node("live-query").value = query; node("live-dialogue-consent").checked = true;
    await node("live-form").dispatch("submit"); assert.ok(calls.every(call => call.method === "GET"));
  }, undefined, host);
});
test("LM Studio private ticket retains the actual local model label without disclosing a route in the request", async () => {
  await withApp([response(session()), response(adaptiveEnvelope("issued", "dialogue"), 201),
    response(adaptiveEnvelope("running", "dialogue"), 202), response(adaptiveEnvelope("completed", "dialogue"))],
  async ({ node, calls, finishHashes }) => {
    await waitFor(() => !node("live-send").disabled && calls.some(call => call.url === "/api/agents"));
    for (const field of ["live-agent-target", "live-dialogue-label"])
      assert.ok(node(field).textContent.includes("LM Studio local · acme/model-2"));
    assert.match(node("live-dialogue-help").textContent, /loopback.*encaminhar/);
    assert.equal(node("live-dialogue-consent").checked, false);
    node("live-query").value = query;
    await node("live-form").dispatch("submit"); assert.ok(calls.every(call => call.method === "GET"));
    node("live-dialogue-consent").checked = true;
    await node("live-form").dispatch("submit"); await finishHashes();
    assert.deepEqual(calls.filter(call => call.method === "POST").map(call => [call.url, JSON.parse(call.body)]),
      [["/api/dialogue-tickets", { consent: true }], ["/api/dialogue", { ticket, query, consent: true }]]);
    for (const field of originFields) assert.ok(node(field).textContent.includes("LM Studio local · acme/model-2"));
  }, undefined, withStudio());
});
test("a historical LM Studio agent cannot fall back to Qwen or the native account", async () => {
  const host = withStudio();
  host.agentFixture["/api/agents"].models.pop();
  await withApp([response(session())], async ({ node, calls }) => {
    await waitFor(() => calls.some(call => call.url === "/api/agents"));
    await settle();
    assert.match(node("live-dialogue-label").textContent, /indisponível/);
    assert.match(node("live-agent-target").textContent, /Analista.*indisponível/);
    assert.equal(node("live-send").disabled, true);
    node("live-query").value = query; node("live-dialogue-consent").checked = true;
    await node("live-form").dispatch("submit");
    assert.ok(calls.every(call => call.method === "GET"));
  }, undefined, host);
});
test("restored local agent on a remote primary host uses agent consent and never posts routing fields", async () => {
  await withApp([response(session()), response(adaptiveEnvelope("issued", "dialogue"), 201),
    response(adaptiveEnvelope("running", "dialogue"), 202), response(adaptiveEnvelope("completed", "dialogue"))],
  async ({ node, calls, finishHashes }) => {
    await waitFor(() => !node("live-send").disabled && calls.some(call => call.url === "/api/agents"));
    assert.match(node("live-agent-target").textContent, /Analista.*Ollama local/);
    assert.match(node("live-dialogue-label").textContent, /Qwen local/);
    assert.doesNotMatch(node("live-dialogue-help").textContent, /Codex/);
    assert.equal(node("live-conversation-consent").disabled, true);
    assert.equal(node("live-dialogue-consent").checked, false);
    node("live-query").value = query;
    await node("live-form").dispatch("submit");
    assert.ok(calls.every(call => call.method === "GET"));
    node("live-dialogue-consent").checked = true;
    await node("live-form").dispatch("submit"); await finishHashes();
    assert.deepEqual(calls.filter(call => call.method === "POST").map(call => [call.url, JSON.parse(call.body)]),
      [["/api/dialogue-tickets", { consent: true }], ["/api/dialogue", { ticket, query, consent: true }]]);
    for (const field of originFields) assert.match(node(field).textContent, /Qwen local/);
  }, undefined, mixedHost());
});
test("a confirmed ticket destination conflict preserves the agent and explains the profile without sending the query", async () => {
  await withApp([response(session()), response({ error_code: "agent_destination_unavailable" }, 409)], async ({ node, calls }) => {
    await waitFor(() => !node("live-send").disabled && calls.some(call => call.url === "/api/agents"));
    node("live-query").value = query; node("live-dialogue-consent").checked = true;
    await node("live-form").dispatch("submit");
    assert.match(node("live-notice").textContent, /histórico.*perfil original.*novo agente/i);
    assert.doesNotMatch(node("live-notice").textContent, /agent_destination|@|reenvi|tente/i);
    assert.match(node("live-agent-target").textContent, /Analista/);
    assert.equal(node("live-dialogue-consent").checked, false);
    assert.deepEqual(calls.filter(call => call.method === "POST").map(call => [call.url, JSON.parse(call.body)]),
      [["/api/dialogue-tickets", { consent: true }]]);
  }, undefined, mixedHost());
});
test("missing agent model keeps the archive readable but even a synthetic submit cannot reroute", async () => {
  await withApp([response(session())], async ({ node, calls }) => {
    await waitFor(() => calls.some(call => call.url === "/api/agents"));
    await settle();
    assert.match(node("live-agent-target").textContent, /Analista.*indisponível/);
    assert.equal(node("live-send").disabled, true);
    node("live-query").value = query; node("live-dialogue-consent").checked = true;
    await node("live-form").dispatch("submit");
    assert.ok(calls.every(call => call.method === "GET"));
  }, undefined, mixedHost({ unavailable: true }));
});

test("LM Studio personal consent requires both host flags and never authorizes a model implicitly", async () => {
  assert.equal(markup.match(/data-studio-dialogue="false"/g)?.length, 1);
  assert.match(markup, /id="live-shell"[^>]*data-studio-dialogue="false"/);
  await withApp([response(session())], async ({ node, calls }) => {
    assert.equal(node("live-dialogue-label").textContent, "Conversar com LM Studio local, somente nesta pergunta");
    assert.match(node("live-all-reports-label").textContent, /^Autorizar o LM Studio local a consultar todos os relatórios do perfil nesta pergunta\./);
    assert.match(node("live-dialogue-help").textContent, /loopback.*encaminhar.*somente leitura/);
    assert.equal(node("live-dialogue-consent").checked, false);
    assert.equal(node("live-all-reports-consent").checked, false);
    assert.deepEqual(calls.map(item => item.url), ["/api/session"]);
  }, undefined, studioProfile);
  await withApp([response(session())], async ({ node }) => {
    assert.doesNotMatch(node("live-dialogue-label").textContent, /LM Studio|Qwen/);
    assert.doesNotMatch(node("live-dialogue-help").textContent, /loopback/);
  }, undefined, { studioDialogue: "true" });
});
for (const [models, target, label] of [
  [["lmstudio"], "lmstudio", "LM Studio local · acme/model-2"],
  [["ollama-qwen", "lmstudio"], "ollama-qwen", "Qwen local"],
  [["lmstudio", "codex-agent"], "codex-agent", "Codex · ChatGPT remoto · perfil do agente"],
  [["ollama-qwen", "lmstudio", "codex-agent"], "ollama-qwen", "Qwen local"],
]) test("personal LM Studio does not override the private destination: " + models.join(", "), async () => {
  const host = { ...codexHost(), ...studioProfile }, roster = host.agentFixture["/api/agents"];
  roster.models = roster.models.filter(row => models.includes(row.model_ref));
  roster.destinations = roster.destinations.filter(row => models.includes(row.model_ref));
  roster.agents[0].model_ref = target;
  await withApp([response(session())], async ({ node, calls }) => {
    await waitFor(() => !node("live-all-reports-consent").disabled && !node("live-send").disabled);
    assert.deepEqual(node("live-agent-model").children.map(item => item.value).filter(Boolean), models);
    assert.equal(node("live-dialogue-label").textContent, "Conversar com " + label + ", somente nesta pergunta");
    assert.ok(node("live-all-reports-label").textContent.includes(label + " a consultar todos os relatórios do perfil de Analista"));
    assert.equal(node("live-dialogue-help").textContent.includes("loopback"), target !== "codex-agent");
    assert.equal(node("live-all-reports-consent").checked, false);
    assert.ok(calls.every(call => call.method === "GET"));
  }, undefined, host);
});
test("host opts into local dialogue presentation; no default consent or browser provider selection", async () => {
  assert.equal(markup.match(/data-local-dialogue="false"/g)?.length, 1);
  assert.match(markup, /id="live-shell"[^>]*data-local-dialogue="false"/);
  assert.match(markup, /id="live-dialogue-label">Conversar com Codex nativo/);
  await withApp([response(session())], async ({ node, calls }) => {
    assert.match(node("live-dialogue-label").textContent, /Qwen local.*nesta pergunta/);
    assert.match(node("live-all-reports-label").textContent, /Qwen local.*relatórios.*nesta pergunta/);
    const help = node("live-dialogue-help").textContent;
    assert.match(help, /loopback/);
    assert.match(help, /histórico/);
    assert.match(help, /encaminhar/);
    assert.match(help, /somente leitura/);
    assert.doesNotMatch(help, /Codex|localhost|127\.0|https?:|11434/);
    assert.equal(node("live-dialogue-consent").checked, false);
    assert.equal(node("live-all-reports-consent").checked, false);
    assert.deepEqual(calls.map(item => item.url), ["/api/session"]);
  }, undefined, localProfile);
});

for (const [kind, mode, shell, label] of [
  ["dialogue", "live", localProfile, "Qwen local"],
  ["report_analysis", "live", localProfile, "Qwen local"],
  ["dialogue", "injected_transport", localProfile, "teste"],
  ["dialogue", "live", studioProfile, "LM Studio local"],
  ["report_analysis", "live", studioProfile, "LM Studio local"],
  ["dialogue", "injected_transport", studioProfile, "teste"],
  ["dialogue", "live", { adaptiveDialogue: "true" }, "Codex nativo"],
]) test(`current ${kind} labels ${label} without changing the request protocol` + (shell === studioProfile ? " (Studio)" : ""), async () => {
  const all = kind === "report_analysis";
  await withApp([response(session()), response(adaptiveEnvelope("issued", kind, mode), 201),
    response(adaptiveEnvelope("running", kind, mode), 202), response(adaptiveEnvelope("completed", kind, mode))],
  async ({ node, calls, finishHashes }) => {
    const choice = node(all ? "live-all-reports-consent" : "live-dialogue-consent");
    node("live-query").value = query; choice.checked = true;
    await node("live-form").dispatch("submit"); await finishHashes();
    await waitFor(() => node("live-conversation-projection").hidden === false);
    assert.equal(choice.checked, false);
    const consent = { consent: true, ...(all ? { coverage: "all_authorized" } : {}) };
    assert.deepEqual(calls.map(call => call.url),
      ["/api/session", "/api/dialogue-tickets", "/api/dialogue", "/api/results/" + ticket]);
    assert.deepEqual(JSON.parse(calls[1].body), consent);
    assert.deepEqual(JSON.parse(calls[2].body), { ticket, query, ...consent });
    for (const id of originFields) {
      assert.ok(node(id).textContent.includes(label), id);
      if (label !== "Codex nativo") assert.doesNotMatch(node(id).textContent, /Codex/);
      if (label !== "Qwen local") assert.doesNotMatch(node(id).textContent, /Qwen/);
      if (label !== "LM Studio local") assert.doesNotMatch(node(id).textContent, /LM Studio/);
    }
    assert.equal(node("live-conversation-analysis").textContent, analysis);
  }, undefined, shell);
});

test("restored adaptive tickets cannot inherit the currently configured provider", async () => {
  for (const shell of [localProfile, studioProfile, {}]) {
    await withApp([response(session({ last_ticket: ticket })), response(adaptiveEnvelope("completed", "dialogue"))],
      async ({ node, calls, finishHashes }) => {
        await finishHashes();
        await waitFor(() => node("live-conversation-projection").hidden === false);
        for (const id of originFields) assert.doesNotMatch(node(id).textContent, /Codex|Qwen|LM Studio/);
        assert.equal(node("live-conversation-analysis").textContent, analysis);
        assert.ok(calls.every(call => call.method === "GET"));
      }, undefined, shell);
  }
});

test("separate report analysis still identifies its native transport on a local dialogue host", async () => {
  await withApp(flow(final({ conversation_evidence_mode: "live" })), async ({ node, submit, finishHashes }) => {
    await submit(); await finishHashes();
    await waitFor(() => node("live-conversation-projection").hidden === false);
    for (const id of originFields) assert.match(node(id).textContent, /Codex nativo/);
  }, undefined, localProfile);
});

for (const kind of ["dialogue", "report_analysis"]) test(`boot restores ${kind} naturally with GET only and no audio/storage IO`, async () => {
  const value = toolDialogueFinal(kind);
  await withApp([response(session({ last_ticket: ticket })), response(toolEnvelope("completed", value))],
    async ({ node, calls, finishHashes }) => {
      await finishHashes();
      assert.equal(node("live-chat-messages").children.length, 2);
      assert.equal(node("live-chat-messages").children[1].children[1].textContent, analysis);
      assert.equal(node("live-final").textContent, value.response_text);
      assert.equal(node("live-conversation-projection").hidden, false);
      assert.equal(node("live-canonical-details").open, false);
      assert.equal(node("live-query").value, "");
      assert.equal(node("live-auto-speak").checked, false);
      assert.equal(node("live-dialogue-consent").checked, false);
      assert.deepEqual(calls.map(({ method, url }) => [method, url]),
        [["GET", "/api/session"], ["GET", "/api/results/" + ticket]]);
    });
});
test("BFCache restores only the last valid ticket, without duplicating messages or replaying consent/audio", async () => {
  await withApp([...toolFlow(toolDialogueFinal("report_analysis")), response(session({ last_ticket: ticket })),
    response(toolEnvelope("completed"))], async ({ node, calls, page, finishHashes }) => {
    node("live-query").value = query; node("live-dialogue-consent").checked = true;
    await node("live-form").dispatch("submit"); await finishHashes();
    assert.equal(node("live-chat-messages").children.length, 2);
    await page("pagehide", true); assert.equal(node("live-chat-messages").children.length, 0);
    await page("pageshow", true); await finishHashes();
    await waitFor(() => node("live-conversation-projection").hidden === false);
    assert.equal(node("live-chat-messages").children.length, 2);
    assert.equal(node("live-conversation-analysis").textContent, analysis);
    assert.equal(node("live-dialogue-consent").checked, false);
    assert.equal(node("live-auto-speak").checked, false);
    assert.deepEqual(calls.slice(4).map(({ method }) => method), ["GET", "GET"]);
  });
});
test("restored projection finishing after pagehide cannot republish retired content", async () => {
  const gate = deferred();
  await withApp([response(session({ last_ticket: ticket })), response(toolEnvelope("completed"))],
    async ({ node, hashes, page, finishHashes }) => {
      await waitFor(() => hashes.length === 1); await page("pagehide", true);
      gate.resolve(new ArrayBuffer(32)); await finishHashes(); assertCleared(node);
      assert.equal(node("live-chat-messages").children.length, 0);
    }, async () => gate.promise);
});

for (const kind of ["dialogue", "report_analysis"]) test(`app keeps unified ${kind} in same natural chat with exact sources/recall and canonical collapsed`, async () => {
  const value = toolDialogueFinal(kind);
  await withApp(toolFlow(value), async ({ node, calls, finishHashes }) => {
    node("live-query").value = query; node("live-dialogue-consent").checked = true;
    await node("live-form").dispatch("submit"); await finishHashes();
    assert.deepEqual(calls.map((call) => call.url), ["/api/session", "/api/dialogue-tickets", "/api/dialogue", "/api/results/" + ticket]);
    assert.deepEqual(JSON.parse(calls[1].body), { consent: true });
    assert.deepEqual(JSON.parse(calls[2].body), { ticket, query, consent: true });
    assert.equal(node("live-conversation-analysis").textContent, analysis);
    assert.equal(node("live-conversation-recall").textContent, "Você declarou anteriormente: “" + quote + "”");
    assert.equal(node("live-conversation-citations").textContent, kind === "dialogue" ? "" : "documentation\nTreze itens atuais.");
    const assistant = node("live-chat-messages").children[1];
    assert.equal(assistant.children[1].textContent, analysis);
    assert.equal(assistant.children.find((item) => item.tagName === "DETAILS").open, false);
    assert.equal(node("live-final").textContent, value.response_text);
    assert.equal(node("live-canonical-details").open, false);
    assert.equal(node("live-dialogue-consent").checked, false);
    assert.equal(node("live-conversation-consent").checked, false);
    assert.match(node("live-metadata").textContent, kind === "dialogue" ? /conversa ·/ : /conversa com fontes locais/);
  });
});

test("unified invalid annex stays out of chat prose while canonical remains accessible", async () => {
  const value = toolDialogueFinal("report_analysis", { response_text: "TECHNICAL_NATIVE_PRELUDE_WITH_NO_ANNEX" });
  await withApp(toolFlow(value), async ({ node, finishHashes }) => {
    node("live-query").value = query; node("live-dialogue-consent").checked = true;
    await node("live-form").dispatch("submit"); await finishHashes();
    const assistant = node("live-chat-messages").children[1];
    assert.doesNotMatch(assistant.children[1].textContent, /TECHNICAL_NATIVE_PRELUDE/);
    assert.match(assistant.children[1].textContent, /resposta completa/);
    assert.equal(node("live-final").textContent, value.response_text);
    assert.equal(node("live-canonical-details").open, true);
  });
});
for (const mode of ["live", "injected_transport"]) {
  test(`app presents accepted ${mode} analysis/USER recall/report quotes without rewriting final`, async () => {
    const value = final({ conversation_evidence_mode: mode });
    await withApp(flow(value), async ({ node, calls, hashes, submit }) => {
      await submit(); await waitFor(() => node("live-conversation-projection").hidden === false);
      assert.equal(node("live-conversation-analysis").textContent, analysis);
      assert.equal(node("live-conversation-recall").textContent, "Você declarou anteriormente: “" + quote + "”");
      assert.equal(node("live-conversation-citations").textContent, "documentation\nTreze itens atuais.");
      assert.equal(node("live-final").textContent, value.response_text);
      assert.equal(node("live-chat-messages").children.length, 2);
      assert.equal(node("live-chat-messages").children[1].children[1].textContent, analysis);
      assert.match(node("live-chat-messages").textContent, /Minha preferência é café/);
      assert.equal(node("live-response-details").open, false);
      assert.equal(node("live-query").value, "");
      assert.equal(node("live-result-query").textContent, query); assert.equal(node("live-projection").hidden, true);
      assert.equal(node("live-conversation-consent").checked, false); assert.equal(calls.length, 4);
      assert.equal(hashes.length, 1); assert.equal(new TextDecoder().decode(hashes[0][1]), value.response_text);
      assert.equal(node("live-canonical-details").open, false);
      assert.match(node("live-conversation-origin").textContent, mode === "live" ? /Codex nativo declarado/ : /injetado de teste/);
    });
  });
}
test("legacy/new consent mutually exclusive and forged double selection sends nothing", async () => {
  await withApp([response(session())], async ({ node, calls }) => {
    node("live-generative-consent").checked = true;
    node("live-conversation-consent").checked = true; await node("live-conversation-consent").dispatch("change");
    assert.equal(node("live-generative-consent").checked, false);
    node("live-generative-consent").checked = true; await node("live-generative-consent").dispatch("change");
    assert.equal(node("live-conversation-consent").checked, false);
    node("live-conversation-consent").checked = true; node("live-query").value = query;
    await node("live-form").dispatch("submit");
    assert.equal(calls.length, 1); assert.match(node("live-notice").textContent, /Nada foi enviado/);
    assert.equal(node("live-conversation-consent").checked, false); assert.equal(node("live-generative-consent").checked, false);
  });
});
test("not-completed result exposes only canonical fallback, never labels Codex success", async () => {
  const value = final({ conversation_status: "not_completed", conversation_error_code: "conversation_not_completed",
    conversation_evidence_mode: null, conversation_observation_count: 0, conversation_analysis_characters: 0,
    conversation_recall_characters: 0, response_text: "Final nativa íntegra." });
  await withApp(flow(value), async ({ node, submit, hashes }) => {
    await submit(); await settle(); assertCleared(node); assert.equal(hashes.length, 0);
    assert.equal(node("live-final").textContent, value.response_text); assert.equal(node("live-canonical-details").open, true);
    assert.match(node("live-context-model").textContent, /não concluída/);
  });
});
for (const changed of [
  (text) => text + "\ntrailing", (text) => text.replace("Observed quote:", "Other quote:"),
  (text) => text.replace("Conversation recall:", "Recall:"),
]) {
  test("invalid projection preserves full native prelude and canonical final", async () => {
    const value = final({ response_text: changed(canonical()) });
    await withApp(flow(value), async ({ node, submit }) => {
      await submit(); await settle(); assertCleared(node);
      assert.equal(node("live-final").textContent, value.response_text); assert.equal(node("live-canonical-details").open, true);
    });
  });
}
test("manual canonical disclosure is restored only after same-result projection validates", async () => {
  await withApp([...flow(), response(session({ last_ticket: ticket })), response(envelope())], async ({ node, submit, click }) => {
    await submit(); await waitFor(() => node("live-conversation-projection").hidden === false);
    await click("live-canonical-summary"); node("live-canonical-details").open = true;
    await click("live-recover"); await waitFor(() => node("live-conversation-projection").hidden === false);
    assert.equal(node("live-canonical-details").open, true); assert.equal(node("live-final").textContent, canonical());
  });
});
for (const action of ["disconnect", "pagehide", "recover-foreign-session"]) {
  test(`late async final projection after ${action} cannot restore old content`, async () => {
    const gate = deferred();
    const tail = action === "disconnect" ? [response({ status: "disconnected" })] : action === "recover-foreign-session" ?
      [response(session({ session_ref: "session://web-live/" + "d".repeat(32) }))] : [];
    await withApp([...flow(), ...tail], async ({ node, submit, click, page, hashes, finishHashes }) => {
      await submit(); await waitFor(() => hashes.length === 1);
      if (action === "disconnect") await click("live-disconnect");
      else if (action === "pagehide") await page("pagehide", true);
      else await click("live-recover");
      gate.resolve(new ArrayBuffer(32)); await finishHashes(); assertCleared(node);
      assert.equal(node("live-final").textContent, "");
    }, async () => gate.promise);
  });
}
test("new submission clears old projection before IO, late digest cannot republish", async () => {
  const hash = deferred(), issued = deferred();
  await withApp([...flow(), () => issued.promise], async ({ node, submit, hashes, calls, page, finishHashes }) => {
    await submit(); await waitFor(() => hashes.length === 1);
    node("live-query").value = query;
    const pending = node("live-form").dispatch("submit"); await waitFor(() => calls.length === 5);
    assertCleared(node); hash.resolve(new ArrayBuffer(32)); await finishHashes(); assertCleared(node);
    await page("pagehide", true); await pending;
    issued.resolve(response({ schema_version: "jarvis-local-analysis-v1", status: "issued", ticket, error_code: null, result: null }, 201));
  }, async () => hash.promise);
});
test("unavailable host does not enable plain or generative fallback", async () => {
  await withApp([response(session()), response({ error_code: "conversation_unavailable" }, 409)], async ({ node, submit, calls }) => {
    await submit(); assert.equal(calls.length, 2); assertCleared(node);
    assert.match(node("live-notice").textContent, /desativada ou sem orçamento/);
  });
});

test("a forged duplicate busy submission clears both consents without staging or sending again", async () => {
  const gate = deferred();
  await withApp([response(session()), response(envelope("issued"), 201), () => gate.promise],
    async ({ node, calls, submit, click }) => {
      const pending = submit(); await waitFor(() => calls.length === 3);
      node("live-generative-consent").checked = true;
      node("live-conversation-consent").checked = true;
      await node("live-form").dispatch("submit");
      assert.equal(calls.length, 3);
      assert.equal(node("live-generative-consent").checked, false);
      assert.equal(node("live-conversation-consent").checked, false);
      await click("live-stop"); await pending;
      gate.resolve(response(envelope("running"), 202));
    });
});

test("a response does not steal focus deliberately moved to source details during waiting", async () => {
  const done = deferred();
  await withApp([...flow().slice(0, 3), () => done.promise], async ({ node, calls, submit }) => {
    node("live-query").focus();
    const pending = submit(); await waitFor(() => calls.length === 4);
    node("live-response-summary").focus(); done.resolve(response(envelope()));
    await pending; await settle();
    assert.equal(document.activeElement, node("live-response-summary"));
    assert.equal(node("live-query").value, "");
  });
});

for (const keepDraft of [false, true]) {
  test(`same-ticket recovery clears only the original submitted composer, new draft=${keepDraft}`, async () => {
    const done = deferred();
    await withApp([...flow().slice(0, 3), () => done.promise, response(session({ last_ticket: ticket })), response(envelope())],
      async ({ node, calls, submit, click }) => {
        const pending = submit(); await waitFor(() => calls.length === 4);
        await click("live-stop"); await pending;
        if (keepDraft) node("live-query").value = "Outro rascunho ainda não enviado";
        await click("live-recover"); await settle();
        assert.equal(node("live-query").value, keepDraft ? "Outro rascunho ainda não enviado" : "");
        assert.equal(node("live-chat-messages").children.length, 2);
        assert.equal(calls.filter((call) => call.method === "POST").length, 2);
        done.resolve(response(envelope()));
      });
  });
}

