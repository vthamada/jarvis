import { exactRecord, boundedArray, boundedText } from "./live-schema.mjs";

// Host-owned configuration only. The paired controller owns transport and Core
// remains the sole transcript/model authority; this panel never starts inference.
const SESSION = /^session:\/\/web-live\/[a-f0-9]{32}$/;
const AGENT = /^agent-[a-f0-9]{32}$/, GROUP = /^group-[a-f0-9]{32}$/;
const CONVERSATION = /^conversation-[a-f0-9]{32}$/;
const BUSY = new Set(["connecting", "submitting", "waiting", "issued", "running"]);
const notices = {
  disconnected: "Pareie esta sessão para configurar seus agentes.",
  idle: "Seus agentes usam apenas o modelo e os limites autorizados neste servidor.",
  loading: "Consultando a configuração local dos agentes…",
  ready: "Agentes disponíveis. Criar um perfil ou grupo não inicia trabalho automático.",
  disposed: "Configuração de agentes encerrada.",
  invalid_response: "A configuração recebida não pôde ser validada. Atualize para consultar novamente.",
  invalid_input: "Revise nome, papel e modelo. Grupos precisam de 2 a 8 agentes ativos distintos.",
  unavailable: "A configuração de agentes não está disponível neste servidor.",
  busy: "Aguarde o pedido atual terminar antes de configurar ou trocar de agente.",
  read_failed: "Não foi possível consultar os agentes. Nenhum pedido foi repetido.",
  timeout: "A consulta excedeu o prazo. Atualize para consultar novamente.",
  mutation_unknown: "A alteração pode ter sido salva. Atualize os agentes e o histórico antes de continuar; não repetimos o pedido.",
};
class ProfileFailure extends Error {}
const refuse = () => { throw new ProfileFailure("invalid_response"); };
const record = (value, keys) => exactRecord(value, keys, refuse);
const array = (value, maximum) => boundedArray(value, maximum, refuse);
const text = boundedText;
function validateSnapshot(value) {
  const item = record(value, ["schema_version", "agents", "groups", "models"]);
  if (item.schema_version !== "jarvis-agent-profiles-v1") refuse();
  const agents = array(item.agents, 32).map(raw => {
    const row = record(raw, ["agent_id", "name", "role", "model_ref", "status"]);
    if (typeof row.agent_id !== "string" || row.agent_id.length !== 38 || !AGENT.test(row.agent_id) || !text(row.name, 80) || !text(row.role, 2000) ||
        row.model_ref !== "default" || !["active", "paused"].includes(row.status)) refuse();
    return Object.freeze(row);
  });
  const ids = new Set(agents.map(row => row.agent_id));
  if (ids.size !== agents.length) refuse();
  const groups = array(item.groups, 32).map(raw => {
    const row = record(raw, ["group_id", "title", "agent_ids"]), members = array(row.agent_ids, 8);
    if (typeof row.group_id !== "string" || row.group_id.length !== 38 || !GROUP.test(row.group_id) || !text(row.title, 120) || members.length < 2 ||
        members.some(id => !ids.has(id)) || new Set(members).size !== members.length) refuse();
    return Object.freeze({ ...row, agent_ids: Object.freeze(members) });
  });
  if (new Set(groups.map(row => row.group_id)).size !== groups.length) refuse();
  const models = array(item.models, 1).map(raw => {
    const row = record(raw, ["model_ref", "label"]);
    if (row.model_ref !== "default" || !text(row.label, 160)) refuse();
    return Object.freeze(row);
  });
  if (models.length !== 1) refuse();
  return Object.freeze({ ...item, agents: Object.freeze(agents), groups: Object.freeze(groups), models: Object.freeze(models) });
}
function validateSelection(value) {
  const row = record(value, ["schema_version", "conversation_id"]);
  if (row.schema_version !== "jarvis-local-conversation-selection-v1" || typeof row.conversation_id !== "string" || row.conversation_id.length !== 45 ||
      !CONVERSATION.test(row.conversation_id)) refuse();
  return Object.freeze(row);
}
function errorCode(error) {
  if (error instanceof ProfileFailure && Object.hasOwn(notices, error.message)) return error.message;
  try {
    if (["analysis_busy", "request_busy"].includes(error?.message)) return "busy";
    if (["agent_profiles_disabled", "agent_profiles_unavailable"].includes(error?.message)) return "unavailable";
  } catch { /* Unknown source errors are never rendered. */ }
  return "read_failed";
}

export function createAgentProfilesPanel({ document, request, onConversation, onGroup = null, enabled = false, timeoutMs = 10000 } = {}) {
  const node = id => document?.getElementById?.(id);
  const section = node("live-agents-panel"), statusNode = node("live-agents-status"), refreshButton = node("live-agents-refresh");
  const agentForm = node("live-agent-create-form"), nameInput = node("live-agent-name"), roleInput = node("live-agent-role"),
    modelInput = node("live-agent-model"), agentButton = node("live-agent-create"), agentsNode = node("live-agents-list");
  const groupForm = node("live-group-create-form"), titleInput = node("live-group-title"), membersNode = node("live-group-members"),
    groupButton = node("live-group-create"), groupsNode = node("live-groups-list");
  const inert = Object.freeze({ update() {}, refresh() {}, pageHide() {}, dispose() {},
    getState: () => Object.freeze({ status: "disconnected", sessionRef: null, errorCode: null }) });
  if (![section, statusNode, refreshButton, agentForm, nameInput, roleInput, modelInput, agentButton, agentsNode,
    groupForm, titleInput, membersNode, groupButton, groupsNode].every(Boolean) || typeof document?.createElement !== "function") return inert;
  if (typeof request !== "function" || typeof onConversation !== "function" || typeof enabled !== "boolean" ||
      (onGroup !== null && typeof onGroup !== "function") ||
      !Number.isSafeInteger(timeoutMs) || timeoutMs < 1 || timeoutMs > 60000) throw new TypeError("invalid_agent_profiles_options");
  let sessionRef = null, externalBusy = false, disposed = false, generation = 0, current = null, autoLoadPending = false;
  let busyRevision = 0, autoAttemptRevision = -1;
  let snapshot = null, status = "disconnected", error = null, uncertain = false;
  const listeners = [], rowListeners = [], buttons = [], memberInputs = [];
  const available = () => enabled && !disposed && sessionRef !== null;
  const canRead = () => available() && !externalBusy && current === null;
  const canWrite = () => canRead() && snapshot !== null && !uncertain;
  const getState = () => Object.freeze({ status, sessionRef, errorCode: error });
  function render() {
    section.hidden = !available(); section.setAttribute("aria-busy", String(current !== null));
    statusNode.textContent = notices[error ?? status]; refreshButton.disabled = !canRead();
    for (const input of [nameInput, roleInput, modelInput, titleInput, ...memberInputs]) input.disabled = !canWrite();
    agentButton.disabled = !canWrite() || snapshot.agents.length >= 32;
    groupButton.disabled = !canWrite() || snapshot.groups.length >= 32 || memberInputs.length < 2;
    for (const { button, active } of buttons) button.disabled = !canWrite() || !active;
  }
  function listen(element, name, action, collection = listeners) {
    const listener = event => { event.preventDefault(); return action(); };
    element.addEventListener(name, listener); collection.push(() => element.removeEventListener(name, listener));
  }
  function paint() {
    for (const remove of rowListeners.splice(0)) remove(); buttons.splice(0); memberInputs.splice(0);
    agentsNode.textContent = ""; groupsNode.textContent = ""; membersNode.textContent = ""; modelInput.textContent = "";
    if (snapshot !== null) {
      for (const model of snapshot.models) {
        const option = document.createElement("option"); option.value = model.model_ref; option.textContent = model.label; modelInput.append(option);
      }
      modelInput.value = "default";
      for (const agent of snapshot.agents) {
        const row = document.createElement("li"), header = document.createElement("div"),
          name = document.createElement("strong"), badge = document.createElement("span"),
          role = document.createElement("p"), meta = document.createElement("span"),
          actions = document.createElement("div"), chat = document.createElement("button"),
          toggle = document.createElement("button");
        row.className = "agent-profile-card"; row.dataset.agentId = agent.agent_id; row.dataset.status = agent.status;
        header.className = "agent-card-header";
        name.textContent = agent.name;
        badge.className = "agent-status-badge";
        badge.dataset.status = agent.status;
        badge.textContent = agent.status === "active" ? "Ativo" : "Pausado";
        header.append(name, badge);
        role.className = "agent-card-role"; role.textContent = agent.role;
        meta.className = "agent-card-meta";
        meta.textContent = agent.status === "active" ? "Ativo · modelo autorizado do host" : "Pausado · histórico preservado";
        actions.className = "agent-card-actions";
        chat.type = "button"; chat.className = "agent-action-primary"; chat.textContent = "Conversar";
        toggle.type = "button"; toggle.className = "secondary";
        toggle.textContent = agent.status === "active" ? "Pausar" : "Ativar";
        buttons.push({ button: chat, active: agent.status === "active" }, { button: toggle, active: true });
        listen(chat, "click", () => converse(agent.agent_id), rowListeners);
        listen(toggle, "click", () => mutate("/api/agents/" + agent.agent_id + "/status",
          { status: agent.status === "active" ? "paused" : "active" }), rowListeners);
        actions.append(chat, toggle);
        row.append(header, role, meta, actions); agentsNode.append(row);
        if (agent.status === "active") {
          const label = document.createElement("label"), box = document.createElement("input"), caption = document.createElement("span");
          box.type = "checkbox"; box.value = agent.agent_id; box.setAttribute("aria-label", "Adicionar " + agent.name + " ao grupo");
          caption.textContent = agent.name; memberInputs.push(box); label.append(box, caption); membersNode.append(label);
        }
      }
      if (!snapshot.agents.length) agentsNode.textContent = "Nenhum agente criado. Configure seu primeiro agente acima.";
      for (const group of snapshot.groups) {
        const row = document.createElement("li"), header = document.createElement("div"),
          name = document.createElement("strong"), badge = document.createElement("span"),
          members = document.createElement("p"), note = document.createElement("span"),
          actions = document.createElement("div");
        row.className = "agent-group-card";
        header.className = "agent-card-header";
        name.textContent = group.title;
        badge.className = "agent-status-badge";
        badge.dataset.status = "group";
        badge.textContent = `${group.agent_ids.length} agentes`;
        header.append(name, badge);
        members.className = "agent-card-role";
        members.textContent = group.agent_ids.map(id => snapshot.agents.find(agent => agent.agent_id === id).name).join(" · ");
        note.className = "agent-card-meta";
        note.textContent = "Grupo configurado · sem execução automática";
        row.append(header, members, note); groupsNode.append(row);
        if (onGroup !== null) {
          const open = document.createElement("button"); open.type = "button";
          open.className = "agent-action-primary"; open.textContent = "Abrir chat";
          buttons.push({ button: open, active: true });
          listen(open, "click", () => {
            if (canWrite()) return onGroup(group.group_id);
          }, rowListeners);
          actions.className = "agent-card-actions"; actions.append(open); row.append(actions);
        }
      }
      if (!snapshot.groups.length) groupsNode.textContent = "Nenhum grupo configurado.";
    }
    render();
  }
  function invalidate() {
    generation++; const previous = current; current = null;
    if (previous) { clearTimeout(previous.timer); previous.controller.abort(); previous.reject(new ProfileFailure("cancelled")); }
  }
  function clear() {
    invalidate(); snapshot = null; uncertain = false; error = null; autoLoadPending = false; autoAttemptRevision = -1;
    for (const input of [nameInput, roleInput, titleInput]) input.value = "";
    status = available() ? "idle" : "disconnected"; paint();
  }
  function resumeAutoLoad() {
    if (autoLoadPending && canRead() && busyRevision !== autoAttemptRevision) {
      autoLoadPending = false; autoAttemptRevision = busyRevision; void readProfiles(true);
    }
  }
  async function operation(action, { write = false, automatic = false } = {}) {
    if (!(write ? canWrite() : canRead())) return getState();
    const binding = sessionRef, version = ++generation, controller = new AbortController();
    let reject; const retired = new Promise((_yes, no) => { reject = no; });
    const context = { controller, reject, timer: null }; current = context; status = "loading"; error = null; render();
    context.timer = setTimeout(() => { controller.abort(); reject(new ProfileFailure("timeout")); }, timeoutMs);
    const check = () => {
      if (!available() || current !== context || version !== generation || binding !== sessionRef || controller.signal.aborted)
        throw new ProfileFailure("cancelled");
      if (externalBusy) throw new ProfileFailure("busy");
    };
    try {
      await Promise.race([Promise.resolve().then(() => { check(); return action(controller.signal, check); }), retired]);
      check(); status = "ready"; error = null;
    } catch (failure) {
      if (version !== generation || current !== context) return getState();
      status = "error"; error = write ? "mutation_unknown" : errorCode(failure);
      // A navigation can briefly become busy between two awaited history reads.
      // Keep only this initial GET pending; never retry a mutation or IO failure.
      if (automatic && !write && error === "busy") autoLoadPending = true;
      if (write) uncertain = true;
      else if (error === "invalid_response") { snapshot = null; paint(); }
    } finally {
      clearTimeout(context.timer); if (current === context) current = null; render();
      // The host may already have published idle while our request was settling.
      if (automatic && autoLoadPending && canRead()) queueMicrotask(resumeAutoLoad);
    }
    return getState();
  }
  function readProfiles(automatic) {
    return operation(async (signal, check) => {
      const value = await request("/api/agents", { method: "GET", signal }); check();
      snapshot = validateSnapshot(value); uncertain = false; paint();
    }, { automatic });
  }
  const refresh = () => { if (canRead()) autoLoadPending = false; return readProfiles(false); };
  function mutate(path, body, after = () => {}) {
    return operation(async (signal, check) => {
      const value = await request(path, { method: "POST", body, signal }); check();
      snapshot = validateSnapshot(value); uncertain = false; after(); paint();
    }, { write: true });
  }
  function invalidInput() { error = "invalid_input"; status = "error"; render(); return getState(); }
  function createAgent() {
    if (!canWrite()) return getState();
    const name = nameInput.value, role = roleInput.value, model = modelInput.value;
    if (!text(name, 80) || !text(role, 2000) || model !== "default") return invalidInput();
    return mutate("/api/agents", { name, role, model_ref: model }, () => { nameInput.value = ""; roleInput.value = ""; });
  }
  function createGroup() {
    if (!canWrite()) return getState();
    const title = titleInput.value, selected = memberInputs.filter(input => input.checked).map(input => input.value);
    if (!text(title, 120) || selected.length < 2 || selected.length > 8 || new Set(selected).size !== selected.length) return invalidInput();
    return mutate("/api/groups", { title, agent_ids: selected }, () => { titleInput.value = ""; });
  }
  function converse(id) {
    if (!canWrite() || !snapshot.agents.some(agent => agent.agent_id === id && agent.status === "active")) return getState();
    return operation(async (signal, check) => {
      const value = await request("/api/agents/" + id + "/conversations", { method: "POST", body: {}, signal }); check();
      const choice = validateSelection(value); await onConversation(choice, { signal }); check();
    }, { write: true });
  }
  function update(state) {
    if (disposed) return getState();
    const next = state?.paired === true && typeof state.sessionRef === "string" && state.sessionRef.length === 51 &&
      SESSION.test(state.sessionRef) ? state.sessionRef : null;
    const nextBusy = state?.busy === true || BUSY.has(state?.status);
    if (nextBusy !== externalBusy) busyRevision++;
    externalBusy = nextBusy;
    if (next !== sessionRef) { sessionRef = next; clear(); autoLoadPending = available(); }
    else render();
    resumeAutoLoad();
    return getState();
  }
  listen(refreshButton, "click", refresh); listen(agentForm, "submit", createAgent); listen(groupForm, "submit", createGroup);
  render();
  return Object.freeze({ update, refresh, getState,
    pageHide() { if (!disposed) { sessionRef = null; clear(); } },
    dispose() {
      if (disposed) return; disposed = true; sessionRef = null; clear();
      for (const remove of listeners.splice(0)) remove(); status = "disposed"; render();
    } });
}
