import test from "node:test";
import assert from "node:assert/strict";
import { createAgentProfilesPanel } from "../live-agent-profiles.mjs";
import { createLiveController } from "../live-controller.mjs";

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
  "live-engine-picker", "live-engine-agent", "live-engine-open", "live-engine-help", "live-query",
  "live-agent-name", "live-agent-role", "live-agent-model", "live-agent-model-help", "live-agent-create", "live-agents-list",
  "live-group-create-form", "live-group-title", "live-group-members", "live-group-create", "live-groups-list",
  "live-agent-account", "live-agent-account-profile", "live-agent-account-status", "live-agent-account-check",
  "live-agent-account-confirmation", "live-agent-account-consent", "live-agent-account-login"];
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

test("compact rows keep names, roles, group membership and controls separately accessible", async () => {
  const title = "Revisão técnica";
  const groups = [{ group_id: "group-" + "e".repeat(32), title, agent_ids: [agentId(), agentId(2)] }];
  const agents = [agent(1, { name: "Érica Duarte" }), agent(2, { name: "Mário", status: "paused" })];
  const r = rig([snapshot({ agents, groups })], { onGroup: () => assert.fail("unexpected navigation") });
  try {
    await r.pair();
    const [first, second] = r.nodes["live-agents-list"].children;
    const [detail, chat] = first.children;
    const [summary, meta, pause] = detail.children;
    assert.equal(detail.tagName, "details");
    assert.equal(summary.tagName, "summary");
    assert.equal(summary.children[0].dataset.initials, "ÉD");
    assert.equal(summary.children[0].attributes["aria-hidden"], "true");
    assert.equal(summary.children[2].className, "agent-status-badge");
    assert.equal(summary.children[2].dataset.status, "active");
    assert.equal(summary.children[2].textContent, "Ativo");
    assert.equal(summary.children[3].textContent, agents[0].role);
    assert.equal(chat.attributes["aria-label"], "Conversar com Érica Duarte");
    assert.equal(pause.attributes["aria-label"], "Pausar Érica Duarte");
    assert.match(meta.textContent, /Ativo.*Modelo autorizado/);
    assert.match(second.children[0].children[0].textContent, /Pausado/);
    assert.equal(second.children[0].children[0].children[2].dataset.status, "paused");
    assert.equal(second.children[1].disabled, true);
    const [group, open] = r.nodes["live-groups-list"].children[0].children;
    assert.equal(group.children[0].children[0].dataset.initials, "#");
    assert.equal(group.children[0].children[2].dataset.status, "group");
    assert.equal(group.children[0].children[2].textContent, "2 agentes");
    assert.match(group.children[0].textContent, /Érica Duarte · Mário/);
    assert.equal(open.attributes["aria-label"], "Abrir chat de " + title);
    assert.deepEqual(r.calls.map(call => call.method), ["GET"]);
  } finally { r.panel.dispose(); }
});

test("compact avatars only use short text initials and never interpret arbitrary profile text", async () => {
  const names = ["🌊", "  Luísa\nAlves da Costa  ", "ßeta Água", "<script>"];
  const agents = names.map((name, i) => agent(i + 1, { name }));
  const r = rig([snapshot({ agents })]);
  try {
    await r.pair();
    const rows = r.nodes["live-agents-list"].children;
    assert.deepEqual(rows.map(row => row.children[0].children[0].children[0].dataset.initials), ["·", "LA", "SS", "S"]);
    for (const [i, row] of rows.entries()) assert.equal(row.children[0].children[0].children[1].textContent, names[i]);
    r.panel.pageHide();
    assert.equal(r.nodes["live-agents-list"].textContent, "");
  } finally { r.panel.dispose(); }
});

test("a refused conversation preserves the roster and offers a new agent, not a replay", async () => {
  const code = "agent_destination_unavailable", posts = [];
  const client = createLiveController({ transport: async (path, options) => {
    if (options.method === "POST") posts.push(path);
    return Response.json(path === "/api/session" ? { schema_version: "jarvis-local-session-v1", authenticated: true,
      session_ref: session, csrf_token: "b".repeat(64), expires_in_seconds: 900, last_ticket: null } : { error_code: code },
    { status: path === "/api/session" ? 200 : 409 });
  } });
  const r = rig([snapshot(), init => client.agentProfilesRequest(`/api/agents/${agentId()}/conversations`, init)]);
  try {
    await client.initialize(); await r.pair();
    const cards = r.nodes["live-agents-list"];
    await findButtons(cards).find(button => button.textContent === "Conversar").click();
    assert.equal(r.panel.getState().errorCode, code);
    assert.match(r.nodes["live-agents-status"].textContent, /histórico.*perfil original.*novo agente/i);
    assert.doesNotMatch(r.nodes["live-agents-status"].textContent, /agent_destination|@|reenvi|tente/i);
    assert.match(cards.textContent, /Pesquisador 1/);
    assert.equal(r.nodes["live-agent-create"].disabled, false);
    assert.equal(r.opened.length, 0);
    assert.deepEqual(posts, [`/api/agents/${agentId()}/conversations`]);
  } finally { client.pageHide(); r.panel.dispose(); }
});
test("legacy hosts, unpaired sessions and absent DOM perform no request", async () => {
  const r = rig([], { enabled: false });
  try { await r.pair(); await r.panel.refresh(); assert.equal(r.calls.length, 0);
    assert.equal(r.nodes["live-agents-panel"].hidden, true); }
  finally { r.panel.dispose(); }
  const inert = createAgentProfilesPanel({ document: { getElementById() {} }, enabled: true });
  inert.update({ paired: true, sessionRef: session }); await inert.refresh(); inert.dispose();
});
test("chat picker only opens a fresh authorized thread; no prompt, draft loss or fallback", async () => {
  const r = rig([snapshot({ agents: [agent(), agent(2, { status: "paused" })],
    destinations: [destination()] }), selection()]);
  const selector = r.nodes["live-engine-agent"], button = r.nodes["live-engine-open"];
  try {
    await r.pair();
    assert.equal(r.nodes["live-engine-picker"].hidden, false);
    assert.equal(selector.children.length, 2);
    assert.match(selector.textContent, /Pesquisador 1 · Codex/);
    assert.equal(button.disabled, true);
    selector.value = agentId(2); await button.click();
    selector.value = agentId(); r.nodes["live-query"].value = "Privado"; await button.click();
    assert.equal(r.calls.length, 1);
    r.nodes["live-query"].value = "";
    selector.events.get("change")({ preventDefault() {} });
    assert.equal(button.disabled, false);
    await button.click(); await button.click();
    assert.equal(r.calls.length, 2);
    assert.equal(r.calls[1].path, "/api/agents/" + agentId() + "/conversations");
    assert.deepEqual(r.calls[1].body, {});
    assert.deepEqual(r.opened, [selection()]);
    r.panel.pageHide(); assert.equal(r.nodes["live-engine-picker"].hidden, true);
    assert.doesNotMatch(selector.textContent, /Pesquisador/);
  } finally { r.panel.dispose(); }
});

test("no engine shortcut for an exhausted or unnegotiated profile", async () => {
  for (const changes of [{}, { destinations: [destination({ state: "exhausted", remaining: 0 })] }]) {
    const r = rig([snapshot(changes)]);
    try {
      await r.pair(); assert.equal(r.nodes["live-engine-picker"].hidden, true);
      assert.equal(r.panel.getState().status, "ready");
    } finally { r.panel.dispose(); }
  }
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
const remote = { model_ref: "default", label: "Codex · ChatGPT remoto" };
for (const mode of ["legacy", "confirmed", "failed-get", "failed-post"]) {
  test(`adaptive profile metadata after write: ${mode}`, async () => {
    const known = { destinations: [destination()] };
    const failure = () => { throw new Error("network_error"); };
    const changed = { agents: [agent()] };
    const views = [];
    const r = rig([snapshot({ agents: [], ...known }),
      mode === "failed-post" ? failure : snapshot(changed),
      mode === "failed-get" ? failure : snapshot({ ...known, ...changed })],
    { refreshDestinations: mode !== "legacy", onModels: (_, rows) => views.push(rows) });
    try {
      await r.pair();
      r.nodes["live-agent-name"].value = "Pesquisador 1";
      r.nodes["live-agent-role"].value = "Pesquise fontes públicas";
      r.nodes["live-agent-model"].value = "default";
      await r.nodes["live-agent-create-form"].submit();
      const reread = ["confirmed", "failed-get"].includes(mode);
      assert.deepEqual(r.calls.map(c => c.method), reread ? ["GET","POST","GET"] : ["GET","POST"]);
      if (mode === "confirmed") assert.equal(views.at(-1)[0].model_ref, "default");
      if (mode === "failed-get") {
        assert.ok(!views.at(-1));
        assert.notEqual(r.panel.getState().errorCode, "mutation_unknown");
        assert.match(r.nodes["live-agents-list"].textContent, /Pesquisador 1/);
      }
    } finally { r.panel.dispose(); }
  });
}
const local = { model_ref: "ollama-qwen", label: "Qwen 4B · Ollama local" };
const studio = { model_ref: "lmstudio", label: "LM Studio local · tiny/team-v1" };
const destination = (changes = {}) => ({ model_ref: "default", kind: "codex_native", state: "configured",
  remaining: 5, test_transport: false, ...changes });
const localInfo = destination({ model_ref: "ollama-qwen", kind: "ollama", remaining: 1 });
const codexAgent = { model_ref: "codex-agent", label: "Codex · ChatGPT remoto · perfil do agente" };
const challenge = "e7".repeat(16);
const needsLogin = { status: "login_required", challenge };
function accountRig(replies, options = {}, records = {}, refresh = null) {
  const models = [remote, codexAgent, local];
  const destinations = [destination(), destination({ model_ref: "codex-agent" }), localInfo];
  const actions = [], data = snapshot({ models, destinations, ...records });
  if (records.destinations === null) delete data.destinations;
  const r = rig([data, refresh ?? data], { nativeAccounts: true, accountRequest: async (body, { signal }) => {
    actions.push({ body, signal }); const value = replies.shift();
    if (value instanceof Error) throw value;
    return value;
  }, ...options });
  const field = name => r.nodes["live-agent-account" + (name ? "-" + name : "")];
  const select = r.nodes["live-agent-model"];
  const change = input => input.events.get("change")?.({ preventDefault() {} });
  const choose = ref => { select.value = ref; change(select); };
  const confirm = () => { field("consent").checked = true; change(field("consent")); };
  return { ...r, field, actions, choose, confirm };
}
test("native account requires fresh clicks for lookup and login, never creates a profile or reveals challenge", async () => {
  const r = accountRig([needsLogin, { status: "authenticated" }]);
  const { field, actions } = r;
  try {
    await r.pair(); r.choose("codex-agent");
    assert.equal(field().hidden, false); assert.match(field("profile").textContent, /perfil do agente/);
    assert.equal(field("confirmation").hidden, true);
    r.confirm(); await field("login").click(); assert.equal(actions.length, 0);
    await field("check").click();
    assert.equal(field("confirmation").hidden, false);
    assert.equal(field("consent").checked, false); assert.equal(field("login").disabled, true);
    await field("login").click(); assert.equal(actions.length, 1);
    r.confirm(); assert.equal(field("login").disabled, false);
    await Promise.all([field("login").click(), field("login").click()]);
    assert.deepEqual(actions.map(item => item.body), [
      { action: "status", model_ref: "codex-agent", consent: true },
      { action: "login", model_ref: "codex-agent", consent: true, challenge }]);
    assert.ok(actions.every(item => item.signal instanceof AbortSignal));
    assert.match(field("status").textContent, /vínculo confirmado|login confirmado/i);
    assert.equal(field("confirmation").hidden, true); assert.equal(field("consent").checked, false);
    r.confirm(); await field("login").click();
    assert.equal(actions.length, 2);
    assert.equal(r.calls.length, 1); assert.equal(r.calls[0].method, "GET");
    assert.ok(!JSON.stringify(r.panel.getState()).includes(challenge));
    assert.ok(!Object.values(r.nodes).some(node => node.textContent.includes(challenge)));
  } finally { r.panel.dispose(); }
});
test("native account remains inert on legacy, local, paused, missing metadata and test profiles", async () => {
  for (const [options, records, ref] of [
    [{ nativeAccounts: false }, {}, "default"], [{ accountRequest: null }, {}, "default"],
    [{}, { destinations: null }, "default"],
    [{}, {}, "ollama-qwen"], [{}, { models: [remote], destinations: [destination({ test_transport: true })] }, "default"],
    [{}, { models: [remote], destinations: [destination({ state: "stopped" })] }, "default"],
    [{}, { models: [remote], destinations: [destination({ kind: "unconfigured", state: "unavailable", remaining: null })] }, "default"],
    [{}, { models: [remote], destinations: [destination({ state: "exhausted", remaining: 0 })] }, "default"],
  ]) {
    const r = accountRig([], options, records);
    try {
      await r.pair(); r.choose(ref);
      assert.equal(r.field().hidden, true);
      await r.field("check").click(); r.confirm(); await r.field("login").click();
      assert.equal(r.actions.length, 0); assert.equal(r.calls.length, 1);
    } finally { r.panel.dispose(); }
  }
});
test("native account discards challenges on selection, session or catalog change and ignores late replies", async () => {
  const pending = deferred();
  const r = accountRig([needsLogin, needsLogin, pending.promise, needsLogin]);
  try {
    await r.pair(); r.choose("default"); await r.field("check").click();
    assert.match(r.field("profile").textContent, /perfil padrão/);
    r.confirm(); r.choose("codex-agent"); r.confirm(); await r.field("login").click();
    assert.equal(r.actions.length, 1);
    await r.field("check").click(); r.confirm(); await r.panel.refresh();
    r.choose("codex-agent"); r.confirm(); await r.field("login").click();
    assert.equal(r.actions.length, 2);
    const wait = r.field("check").click(); await flush();
    r.choose("default"); pending.resolve(needsLogin); await wait;
    assert.equal(r.actions.at(-1).signal.aborted, true);
    assert.equal(r.field("confirmation").hidden, true);
    await r.field("check").click(); r.confirm(); r.panel.pageHide();
    await r.field("login").click();
    assert.equal(r.field().hidden, true); assert.equal(r.field("consent").checked, false);
    assert.equal(r.field("profile").textContent, ""); assert.equal(r.field("status").textContent, "");
    assert.ok(r.actions.every(item => item.body.action === "status"));
  } finally { r.panel.dispose(); }
});
test("native account cannot reuse a stale roster after a failed refresh", async () => {
  const r = accountRig([needsLogin], {}, {}, () => { throw new Error("PRIVATE"); });
  try {
    await r.pair(); r.choose("default"); await r.field("check").click(); r.confirm();
    await r.panel.refresh(); r.choose("default");
    assert.equal(r.field().hidden, true);
    r.confirm(); await r.field("login").click(); await r.field("check").click();
    assert.equal(r.actions.length, 1);
    assert.match(r.nodes["live-agents-list"].textContent, /Pesquisador 1/);
  } finally { r.panel.dispose(); }
});
test("native account refuses ambiguous or malformed replies without displaying private data", async () => {
  for (const value of [
    { status: "refused" }, { status: "authenticated", account: "PRIVATE" }, { status: "authenticated", challenge },
    { status: "login_required" }, { status: "login_required", challenge: "F".repeat(32) },
    { status: "login_required", challenge: challenge + "\n" }, new Error("PRIVATE"),
  ]) {
    const r = accountRig([value]);
    try {
      await r.pair(); r.choose("default"); await r.field("check").click();
      assert.equal(r.field("confirmation").hidden, true);
      assert.doesNotMatch(r.field("status").textContent, /PRIVATE|login confirmado/i);
      assert.match(r.field("status").textContent, /recusad|não foi possível/i);
      r.confirm(); await r.field("login").click();
      assert.equal(r.actions.length, 1);
    } finally { r.panel.dispose(); }
  }
});
test("native account interrupted login needs a new status request, never a retry or a stale success", async () => {
  const pending = deferred();
  const r = accountRig([needsLogin, pending.promise, { status: "authenticated" }], { accountTimeoutMs: 20 });
  try {
    await r.pair(); r.choose("default"); await r.field("check").click(); r.confirm();
    await r.field("login").click();
    assert.equal(r.actions[1].signal.aborted, true);
    pending.resolve({ status: "authenticated" }); await flush();
    assert.match(r.field("status").textContent, /consulte.*login/i);
    assert.equal(r.field("confirmation").hidden, true);
    r.confirm(); await r.field("login").click(); assert.equal(r.actions.length, 2);
    await r.field("check").click(); assert.equal(r.actions[2].body.action, "status");
    assert.match(r.field("status").textContent, /login confirmado/i);
  } finally { r.panel.dispose(); }
});
test("Codex profiles require an explicit choice among four destinations with independent local limits", async () => {
  const models = [remote, local, studio, codexAgent];
  const destinations = [destination(), localInfo, destination({ model_ref: studio.model_ref, kind: "lmstudio" }),
    destination({ model_ref: codexAgent.model_ref, remaining: 2 })];
  const agents = [agent(), agent(2, { model_ref: codexAgent.model_ref })];
  const r = rig([snapshot({ models, agents, destinations }), snapshot({ models, agents })]);
  const select = r.nodes["live-agent-model"], help = r.nodes["live-agent-model-help"];
  const choose = ref => { select.value = ref; select.events.get("change")({ preventDefault() {} }); };
  try {
    await r.pair();
    assert.equal(r.panel.getState().status, "ready");
    assert.deepEqual(select.children.map(el => el.value), ["", "default", "ollama-qwen", "lmstudio", "codex-agent"]);
    assert.equal(select.value, "");
    for (const el of [select, r.nodes["live-group-members"], r.nodes["live-agents-list"]])
      assert.match(el.textContent, /perfil padrão.*perfil do agente/);
    choose("default");
    assert.match(help.textContent, /perfil padrão.*login não consultado.*5 propostas/);
    choose("codex-agent");
    assert.match(help.textContent, /perfil do agente.*login não consultado.*2 propostas/);
    assert.doesNotMatch(help.textContent, /perfil padrão|assinatura|autenticado|conectado|serviço local/);
    r.nodes["live-agent-name"].value = "Revisor"; r.nodes["live-agent-role"].value = "Revisar";
    await r.nodes["live-agent-create-form"].submit();
    assert.deepEqual(r.calls[1].body, { name: "Revisor", role: "Revisar", model_ref: "codex-agent" });
    choose("codex-agent");
    assert.match(help.textContent, /perfil do agente/);
    assert.doesNotMatch(help.textContent, /propostas/);
    assert.equal(r.calls.length, 2);
  } finally { r.panel.dispose(); }
});
test("Codex profiles reject a swapped label, forged provider, private identity and duplicate entry", async () => {
  const info = destination({ model_ref: codexAgent.model_ref });
  for (const changes of [
    { models: [{ ...codexAgent, label: remote.label }] },
    { models: [{ ...remote, label: codexAgent.label }] },
    { models: [{ ...codexAgent, label: codexAgent.label + " PRIVATE" }] },
    { destinations: [{ ...info, kind: "ollama" }] },
    { destinations: [{ ...info, kind: "unconfigured", state: "unavailable", remaining: null }] },
    { destinations: [{ ...info, account: "PRIVATE" }] },
    { models: [remote, local, studio, codexAgent, codexAgent] },
  ]) {
    const r = rig([snapshot({ models: [codexAgent], ...changes })]);
    try {
      await r.pair();
      assert.equal(r.panel.getState().errorCode, "invalid_response");
      assert.doesNotMatch(r.nodes["live-agent-model"].textContent + r.nodes["live-agents-status"].textContent, /PRIVATE/);
    } finally { r.panel.dispose(); }
  }
});
test("agent info separates remote host limits, test data and local forwarding without any new request", async () => {
  const models = [remote, local, studio], shown = [];
  const destinations = [destination(), localInfo, destination({ model_ref: "lmstudio", kind: "lmstudio",
    state: "stopped", remaining: 64, test_transport: true })];
  const r = rig([snapshot({ models, destinations }), snapshot({ models })], { onModels: rows => shown.push(rows) });
  const select = r.nodes["live-agent-model"], help = r.nodes["live-agent-model-help"];
  const choose = ref => { select.value = ref; select.events.get("change")({ preventDefault() {} }); };
  try {
    await r.pair();
    assert.equal(r.panel.getState().status, "ready");
    assert.deepEqual(shown.at(-1), models);
    choose("default");
    assert.match(help.textContent, /última atualização.*5 propostas restantes/i);
    assert.match(help.textContent, /Codex.*remoto.*login não consultado/i);
    assert.doesNotMatch(help.textContent, /autenticado|conectado|assinatura/i);
    choose("ollama-qwen");
    assert.match(help.textContent, /1 proposta restante\b/);
    assert.match(help.textContent, /serviço local.*encaminhar/i);
    assert.doesNotMatch(help.textContent, /Codex|5 propostas/i);
    choose("lmstudio");
    assert.ok(help.textContent.includes(studio.label));
    assert.match(help.textContent, /transporte de teste/i);
    assert.match(help.textContent, /interrompido.*64 propostas não utilizadas/i);
    assert.equal(r.calls.length, 1);
    r.nodes["live-agent-name"].value = "Bia"; r.nodes["live-agent-role"].value = "Revisora";
    await r.nodes["live-agent-create-form"].submit();
    assert.deepEqual(r.calls[1].body, { name: "Bia", role: "Revisora", model_ref: "lmstudio" });
    choose("lmstudio");
    assert.doesNotMatch(help.textContent, /transporte de teste|64 propostas/i);
    assert.equal(r.calls.length, 2);
  } finally { r.panel.dispose(); }
});
test("agent info is discarded on a legacy refresh and session retirement, including existing agents", async () => {
  const data = snapshot({ destinations: [destination()] });
  const r = rig([data, snapshot(), data]);
  const copy = () => r.nodes["live-agent-model-help"].textContent + r.nodes["live-agents-list"].textContent;
  try {
    await r.pair();
    assert.match(r.nodes["live-agents-list"].textContent, /Codex · ChatGPT remoto · login não consultado.*5 propostas restantes/);
    assert.match(r.nodes["live-agent-model-help"].textContent, /login não consultado/);
    await r.panel.refresh();
    assert.doesNotMatch(copy(), /propostas|login|Codex/);
    await r.panel.refresh();
    assert.match(copy(), /5 propostas restantes/);
    r.panel.pageHide();
    assert.doesNotMatch(copy(), /propostas|login|Codex/);
    assert.deepEqual(r.calls.map(row => row.method), ["GET", "GET", "GET"]);
  } finally { r.panel.dispose(); }
});
test("agent info shows local limits without inferring a subscription or working login", async () => {
  for (const [changes, note] of [
    [{ state: "exhausted", remaining: 0 }, /limite de propostas esgotado/i],
    [{ state: "not_dialogue", remaining: null }, /perfil sem conversa/i],
    [{ state: "unavailable", remaining: null }, /perfil indisponível/i],
    [{ state: "stopped", remaining: 0 }, /perfil interrompido/i],
    [{ state: "unavailable", kind: "unconfigured", remaining: null }, /sem perfil de conversa configurado/i],
  ]) {
    const r = rig([snapshot({ destinations: [destination(changes)] })]);
    try {
      await r.pair();
      const help = r.nodes["live-agent-model-help"].textContent;
      assert.match(help, note); assert.doesNotMatch(help, /assinatura|autenticado|null|undefined|propostas restantes/i);
      if (changes.kind === "unconfigured") assert.doesNotMatch(help, /Codex|login/);
      assert.equal(r.calls.length, 1);
    } finally { r.panel.dispose(); }
  }
});
test("agent info rejects mismatched models, extra private data and incoherent limits without evaluating accessors", async () => {
  let read = false;
  const getter = Object.defineProperty(destination(), "remaining", { enumerable: true, get() { read = true; return 1; } });
  for (const destinations of [null, [], [getter], [destination(), localInfo], [localInfo, destination()],
    ...[{ remaining: 0 }, { remaining: 65 }, { remaining: true }, { remaining: "1" }, { remaining: 0.5 },
      { state: "stopped", remaining: -1 }, { state: "stopped", remaining: null }, { state: "exhausted" },
      { state: "not_dialogue" }, { state: "unavailable" }, { state: "connected", remaining: null },
      { kind: "unconfigured" }, { kind: "unconfigured", state: "unavailable", remaining: null, test_transport: true },
      { kind: "ollama" }, { kind: "lmstudio" }, { kind: "other" }, { test_transport: 1 }, { account: "PRIVATE" },
    ].map(change => [destination(change)])]) {
    const models = destinations?.[0] === localInfo ? [remote, local] : [remote];
    const r = rig([snapshot({ models, destinations })]);
    try {
      await r.pair();
      assert.equal(r.panel.getState().errorCode, "invalid_response");
      assert.equal(r.nodes["live-agent-model"].disabled, true);
      assert.equal(r.nodes["live-agents-list"].textContent, "");
      assert.doesNotMatch(r.nodes["live-agent-model-help"].textContent, /PRIVATE|propostas/);
      assert.equal(r.calls.length, 1);
    } finally { r.panel.dispose(); }
  }
  assert.equal(read, false);
});
test("LM Studio is selectable beside both engines; no model ID or routing data leaves the selector", async () => {
  const models = [remote, local, studio], created = agent(1, { model_ref: studio.model_ref });
  const r = rig([snapshot({ models, agents: [] }), snapshot({ models, agents: [created] })]);
  try {
    await r.pair();
    const select = r.nodes["live-agent-model"];
    assert.deepEqual(select.children.map(el => el.value), ["", "default", "ollama-qwen", "lmstudio"]);
    assert.equal(select.value, "");
    assert.equal(select.children.at(-1).textContent, studio.label);
    r.nodes["live-agent-name"].value = created.name; r.nodes["live-agent-role"].value = created.role;
    select.value = "lmstudio";
    select.events.get("change")?.({ preventDefault() {} });
    assert.ok(r.nodes["live-agent-model-help"].textContent.includes(studio.label));
    await r.nodes["live-agent-create-form"].submit();
    assert.deepEqual(r.calls[1].body, { name: created.name, role: created.role, model_ref: "lmstudio" });
    assert.ok(r.nodes["live-agents-list"].textContent.includes(studio.label));
    assert.ok(!r.nodes["live-agent-model-help"].textContent.includes(studio.label));
  } finally { r.panel.dispose(); }
});
test("LM Studio draft requires a fresh choice if the host keeps the alias but changes the model", async () => {
  const newModel = { ...studio, label: "LM Studio local · " + "a".repeat(60) };
  const r = rig([snapshot({ models: [local, studio] }), snapshot({ models: [newModel] })]);
  try {
    await r.pair();
    const select = r.nodes["live-agent-model"];
    select.value = "lmstudio";
    r.nodes["live-agent-name"].value = "A"; r.nodes["live-agent-role"].value = "B";
    await r.panel.refresh();
    assert.equal(r.panel.getState().status, "ready");
    assert.equal(select.value, "");
    assert.equal(select.children.at(-1).textContent, newModel.label);
    await r.nodes["live-agent-create-form"].submit();
    assert.ok(r.calls.every(call => call.method === "GET"));
  } finally { r.panel.dispose(); }
});
for (const label of [remote.label, local.label, ...["", "a/b/c", "a//b", "bad/..", "a..b", "a/.b", "x\n", "a b",
    "https://host", "_x", "a".repeat(61)].map(id => "LM Studio local · " + id)]) {
  test("invalid LM Studio catalog entry is not rendered: " + JSON.stringify(label), async () => {
    const r = rig([snapshot({ models: [remote, { ...studio, label }] })]);
    try {
      await r.pair();
      assert.equal(r.panel.getState().errorCode, "invalid_response");
      assert.equal(r.nodes["live-agent-model"].disabled, true);
      assert.equal(r.calls.length, 1);
    } finally { r.panel.dispose(); }
  });
}
test("an explicit engine selection is required on mixed hosts and only a catalog reference is posted", async () => {
  const models = [remote, local], created = agent(1, { model_ref: local.model_ref });
  const r = rig([snapshot({ models, agents: [] }), snapshot({ models, agents: [created] })]);
  try {
    await r.pair();
    const form = r.nodes["live-agent-create-form"], select = r.nodes["live-agent-model"];
    assert.deepEqual(select.children.map(el => el.value), ["", "default", "ollama-qwen"]);
    assert.equal(select.value, "");
    assert.match(select.textContent, /ChatGPT remoto.*Ollama local/);
    r.nodes["live-agent-name"].value = created.name; r.nodes["live-agent-role"].value = created.role;
    for (const forged of ["", "unknown", "http://example.invalid", "ollama-qwen\n"]) {
      select.value = forged; await form.submit(); assert.equal(r.calls.length, 1);
    }
    select.value = local.model_ref; await form.submit();
    assert.deepEqual(r.calls[1].body, { name: created.name, role: created.role, model_ref: "ollama-qwen" });
    assert.match(r.nodes["live-agents-list"].textContent, /Qwen 4B · Ollama local/);
    assert.equal(r.calls.length, 2);
  } finally { r.panel.dispose(); }
});
test("refresh removing the chosen engine cannot silently bind a draft to the remaining engine", async () => {
  const r = rig([snapshot({ models: [local, remote] }), snapshot({ models: [remote] })]);
  try {
    await r.pair();
    r.nodes["live-agent-name"].value = "Privado"; r.nodes["live-agent-role"].value = "Notas locais";
    const select = r.nodes["live-agent-model"]; select.value = local.model_ref;
    await r.panel.refresh();
    assert.equal(select.value, "");
    await r.nodes["live-agent-create-form"].submit(); assert.equal(r.calls.length, 2);
    assert.ok(r.calls.every(call => call.method === "GET"));
  } finally { r.panel.dispose(); }
});
for (const [enabled, absent] of [[local, remote], [remote, local], [local, studio]]) {
  test("missing " + absent.model_ref + " profiles are visible and pausable but never silently rebound", async () => {
    const data = snapshot({ models: [enabled], agents: [agent(1, { model_ref: absent.model_ref })] });
    const r = rig([data, data]);
    try {
      await r.pair();
      const select = r.nodes["live-agent-model"], card = r.nodes["live-agents-list"];
      assert.equal(select.value, enabled.model_ref);
      assert.match(card.textContent, /Pesquisador 1.*indisponível/);
      const chat = findButtons(card).find(button => button.textContent === "Conversar");
      assert.equal(chat.disabled, true); await chat.click();
      assert.equal(findInputs(r.nodes["live-group-members"]).length, 0);
      select.value = absent.model_ref; r.nodes["live-agent-name"].value = "A"; r.nodes["live-agent-role"].value = "B";
      await r.nodes["live-agent-create-form"].submit(); assert.equal(r.calls.length, 1);
      await findButtons(card).find(button => button.textContent === "Pausar").click();
      assert.deepEqual(r.calls[1].body, { status: "paused" });
    } finally { r.panel.dispose(); }
  });
}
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
  v => { v.models = []; }, v => { v.models = [local, local]; }, v => { v.models = [remote, local, remote]; },
  v => { v.models = [{ ...remote, label: studio.label }]; }, v => { v.models = [{ ...local, label: studio.label }]; },
  v => { v.models = [{ ...local, model_ref: "user-alias" }]; }, v => { v.models = [{ ...local, credential: "secret" }]; },
  v => { v.models = [{ ...local, model_ref: "ollama-qwen\n" }]; }, v => { v.agents[0].model_ref = "arbitrary"; },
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
