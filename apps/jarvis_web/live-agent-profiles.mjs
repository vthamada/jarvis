// Host-owned configuration only. The paired controller owns transport and Core
// remains the sole transcript/model authority; this panel never starts inference.
const SESSION = /^session:\/\/web-live\/[a-f0-9]{32}$/;
const AGENT = /^agent-[a-f0-9]{32}$/, GROUP = /^group-[a-f0-9]{32}$/;
const CONVERSATION = /^conversation-[a-f0-9]{32}$/;
const BUSY = new Set(["connecting", "submitting", "waiting", "issued", "running"]);
export const isLocalAgentModelRef = ref => ref === "ollama-qwen" || ref === "lmstudio";
export const isAgentModelRef = ref => ref === "default" || ref === "codex-agent" || isLocalAgentModelRef(ref);
export const agentModel = (models, agent) => models?.find(model => model.model_ref === agent.model_ref);
const remoteLabel = "Codex · ChatGPT remoto";
// A disclosure is local only: opening it must never start a chat or query an account.
function rosterDetail(document, row, title, subtitle, secondary, memberCount = null) {
  const group = memberCount !== null;
  const detail = document.createElement("details"), summary = document.createElement("summary");
  const avatar = document.createElement("span"), name = document.createElement("strong");
  const caption = document.createElement("span"), badge = document.createElement("span");
  avatar.className = "roster-avatar";
  avatar.setAttribute("aria-hidden", "true");
  const words = title.normalize("NFC").match(/[\p{L}\p{N}]+/gu) ?? [];
  const initials = words.slice(0, 2).map(word => Array.from(word)[0]).join("").toUpperCase();
  avatar.dataset.initials = group ? "#" : Array.from(initials).slice(0, 2).join("") || "·";
  name.textContent = title;
  badge.className = "agent-status-badge";
  badge.dataset.status = group ? "group" : row.dataset.status;
  badge.textContent = group ? memberCount + " agentes" : row.dataset.status === "active" ? "Ativo" : "Pausado";
  caption.className = "roster-caption agent-card-role";
  caption.textContent = subtitle;
  summary.className = "agent-card-header";
  summary.title = group ? "Detalhes do grupo" : "Motor e opções do agente";
  summary.append(avatar, name, badge, caption);
  detail.append(summary, ...secondary);
  row.append(detail);
}
function rosterChat(button, label, title) {
  button.type = "button";
  button.className = "roster-chat";
  button.textContent = label;
  button.title = title;
  button.setAttribute("aria-label", title);
}
// Distinguish two profiles without inferring an identity or modifying the host's catalog.
export function agentModelLabel(models, model, info = null) {
  const label = model?.model_ref === "default" && info?.kind === "codex_native" ? remoteLabel : model?.label;
  if (model?.model_ref === "default" && models?.some(row => row.model_ref === "codex-agent"))
    return label + " · perfil padrão";
  return label;
}
function validModelLabel(ref, label) {
  if (ref === "default") return label === "Modelo autorizado do host" || label === remoteLabel;
  if (ref === "codex-agent") return label === remoteLabel + " · perfil do agente";
  if (ref === "ollama-qwen") return label === "Qwen 4B · Ollama local";
  const prefix = "LM Studio local · ";
  if (ref !== "lmstudio" || typeof label !== "string" || !label.startsWith(prefix)) return false;
  const id = label.slice(prefix.length);
  return id.length <= 60 && !id.includes("..") && /^[A-Za-z0-9][A-Za-z0-9._-]*(?:\/[A-Za-z0-9][A-Za-z0-9._-]*)?$/.test(id);
}
export class AgentDestinationUnavailable extends Error {
  constructor() { super("agent_destination_unavailable"); }
}
export const agentDestinationNotice = "Este agente não está disponível com o modelo configurado ou com a conta atual. O histórico continua salvo. Use o perfil original ou crie um novo agente.";
const notices = {
  agent_destination_unavailable: agentDestinationNotice,
  disconnected: "Pareie esta sessão para configurar seus agentes.",
  idle: "Seus agentes usam apenas o modelo e os limites autorizados neste servidor.",
  loading: "Consultando a configuração local dos agentes…",
  ready: "Nenhum envio automático.",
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
function record(value, keys) {
  if (value === null || typeof value !== "object" || Array.isArray(value) ||
      ![Object.prototype, null].includes(Object.getPrototypeOf(value)) || Reflect.ownKeys(value).length !== keys.length) refuse();
  const descriptors = Object.getOwnPropertyDescriptors(value);
  if (keys.some(key => !Object.hasOwn(descriptors, key) || !descriptors[key].enumerable ||
      !Object.hasOwn(descriptors[key], "value"))) refuse();
  return Object.fromEntries(keys.map(key => [key, descriptors[key].value]));
}
function array(value, maximum) {
  if (!Array.isArray(value) || Object.getPrototypeOf(value) !== Array.prototype || value.length > maximum ||
      Reflect.ownKeys(value).length !== value.length + 1) refuse();
  const descriptors = Object.getOwnPropertyDescriptors(value);
  return Array.from({ length: value.length }, (_, index) => {
    const item = descriptors[index];
    if (!item || !item.enumerable || !Object.hasOwn(item, "value")) refuse();
    return item.value;
  });
}
function text(value, maximum) {
  return typeof value === "string" && value.trim().length > 0 && Array.from(value).length <= maximum &&
    !/[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u.test(value.replace(/[\r\n\t]/g, ""));
}
function validateDestinations(value, models) {
  const rows = array(value, 4);
  if (rows.length !== models.length) refuse();
  const kinds = { default: ["codex_native", "unconfigured"], "codex-agent": ["codex_native"],
    "ollama-qwen": ["ollama"], lmstudio: ["lmstudio"] };
  return Object.freeze(rows.map((raw, index) => {
    const row = record(raw, ["model_ref", "kind", "state", "remaining", "test_transport"]);
    if (row.model_ref !== models[index].model_ref || !kinds[row.model_ref].includes(row.kind) ||
      typeof row.test_transport !== "boolean" ||
      (row.kind === "unconfigured" && (row.state !== "unavailable" || row.test_transport))) refuse();
    const n = row.remaining;
    if (row.state === "configured" || row.state === "stopped") {
      if (!Number.isSafeInteger(n) || n < (row.state === "configured" ? 1 : 0) || n > 64) refuse();
    } else if (row.state === "exhausted" ? n !== 0 :
      !["not_dialogue", "unavailable"].includes(row.state) || n !== null) refuse();
    return Object.freeze(row);
  }));
}
function destinationSummary(info) {
  if (info.kind === "unconfigured") return "Sem perfil de conversa configurado";
  const n = info.remaining;
  const count = n === 1 ? "1 proposta" : n + " propostas";
  const label = {
    configured: count + (n === 1 ? " restante" : " restantes"),
    exhausted: "Limite de propostas esgotado",
    stopped: "Perfil interrompido · " + count + (n === 1 ? " não utilizada" : " não utilizadas"),
    not_dialogue: "Perfil sem conversa",
    unavailable: "Perfil indisponível",
  }[info.state];
  return (info.test_transport ? "Transporte de teste · " : "") + label;
}
function validateSnapshot(value) {
  const keys = ["schema_version", "agents", "groups", "models"];
  if (Object.hasOwn(value ?? {}, "destinations")) keys.push("destinations");
  const item = record(value, keys);
  if (item.schema_version !== "jarvis-agent-profiles-v1") refuse();
  const agents = array(item.agents, 32).map(raw => {
    const row = record(raw, ["agent_id", "name", "role", "model_ref", "status"]);
    if (typeof row.agent_id !== "string" || row.agent_id.length !== 38 || !AGENT.test(row.agent_id) || !text(row.name, 80) || !text(row.role, 2000) ||
        !isAgentModelRef(row.model_ref) || !["active", "paused"].includes(row.status)) refuse();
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
  const models = array(item.models, 4).map(raw => {
    const row = record(raw, ["model_ref", "label"]);
    if (!validModelLabel(row.model_ref, row.label)) refuse();
    return Object.freeze(row);
  });
  if (!models.length || new Set(models.map(row => row.model_ref)).size !== models.length) refuse();
  if (Object.hasOwn(item, "destinations")) item.destinations = validateDestinations(item.destinations, models);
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

const accountMessages = {
  status: "Consultando o login no Codex…",
  login: "Conclua a entrada no navegador oficial do servidor. Não informe códigos ou senhas aqui.",
  authenticated: "Login confirmado para a conta vinculada. Isso não confirma saldo ou permissão de uso.",
  login_required: "É necessário entrar na conta vinculada. Confirme abaixo para abrir o login no servidor.",
  refused: "Acesso recusado. Confira o perfil no servidor. Se já entrou no navegador, consulte o login antes de tentar novamente.",
  status_unknown: "Não foi possível confirmar o login. Nenhuma entrada foi iniciada.",
  login_unknown: "Não foi possível confirmar a entrada. Ela pode ter ocorrido no servidor. Consulte o login antes de tentar novamente.",
};
function accountResult(value, action) {
  const keys = ["status"];
  if (action === "status" && Object.hasOwn(value ?? {}, "challenge")) keys.push("challenge");
  const row = record(value, keys);
  if (keys.length === 2) {
    if (row.status !== "login_required" || typeof row.challenge !== "string" ||
      row.challenge.length !== 32 || !/^[a-f0-9]+$/.test(row.challenge)) refuse();
  } else if (!["authenticated", "refused"].includes(row.status)) refuse();
  return row;
}

export function createAgentProfilesPanel({ document, request, onConversation, onGroup = null, onModels = () => {},
  enabled = false, refreshDestinations = false, timeoutMs = 10000, nativeAccounts = false,
  accountRequest = null, accountTimeoutMs = 240000 } = {}) {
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
  if (typeof request !== "function" || typeof onConversation !== "function" || typeof enabled !== "boolean" || typeof onModels !== "function" ||
      typeof refreshDestinations !== "boolean" || (onGroup !== null && typeof onGroup !== "function") ||
      typeof nativeAccounts !== "boolean" || !Number.isSafeInteger(accountTimeoutMs) || accountTimeoutMs < 1 || accountTimeoutMs > 240000 ||
      !Number.isSafeInteger(timeoutMs) || timeoutMs < 1 || timeoutMs > 60000) throw new TypeError("invalid_agent_profiles_options");
  let sessionRef = null, externalBusy = false, disposed = false, generation = 0, current = null, autoLoadPending = false;
  let busyRevision = 0, autoAttemptRevision = -1;
  let snapshot = null, status = "disconnected", error = null, uncertain = false;
  let renderedModels = null;
  const picker = node("live-engine-picker"), choice = node("live-engine-agent"),
    startChat = node("live-engine-open"), hint = node("live-engine-help"), draftQuery = node("live-query");
  const quick = [picker, choice, startChat, hint, draftQuery].every(Boolean);
  const routes = new Map();
  function renderPicker() {
    if (!quick) return;
    picker.hidden = !available() || !routes.size;
    const route = routes.get(choice.value);
    choice.disabled = !canWrite() || picker.hidden || !negotiatedAccounts;
    startChat.disabled = choice.disabled || !route || !!draftQuery.value;
    hint.textContent = draftQuery.value ? "Conclua ou guarde seu rascunho antes de abrir outra conversa." :
      route ? route + " · Nova conversa, sem copiar este histórico ou enviar uma mensagem." :
      "Escolha um agente configurado. O motor da conversa atual não será alterado.";
  }
  const account = node("live-agent-account"), accountProfile = node("live-agent-account-profile"),
    accountStatus = node("live-agent-account-status"), accountCheck = node("live-agent-account-check"),
    confirmation = node("live-agent-account-confirmation"), confirmLogin = node("live-agent-account-consent"),
    login = node("live-agent-account-login");
  const accountEnabled = nativeAccounts && typeof accountRequest === "function" &&
    [account, accountProfile, accountStatus, accountCheck, confirmation, confirmLogin, login].every(Boolean);
  // Only a negotiated roster GET, never a mutation response, can offer access.
  let negotiatedAccounts = false, accountTarget = null, accountReply = null;
  function resetAccount() {
    accountReply = null; accountTarget = null;
    if (confirmLogin) confirmLogin.checked = false;
    if (!accountEnabled || !negotiatedAccounts) return;
    accountTarget = snapshot?.destinations?.find(row => row.model_ref === modelInput.value &&
      row.kind === "codex_native" && row.state === "configured" && !row.test_transport) ?? null;
  }
  function renderAccount() {
    if (!accountEnabled) {
      if (account) account.hidden = true;
      return;
    }
    const visible = accountTarget && accountTarget.model_ref === modelInput.value && available();
    account.hidden = !visible;
    const target = visible && agentModel(renderedModels, accountTarget);
    accountProfile.textContent = target ? target.model_ref === "default" ?
      remoteLabel + " · perfil padrão" : target.label : "";
    const message = current?.accountAction ?? accountReply?.status;
    accountStatus.textContent = visible && message ? accountMessages[message] : "";
    const required = visible && accountReply?.status === "login_required";
    confirmation.hidden = !required;
    accountCheck.disabled = !visible || !canWrite();
    confirmLogin.disabled = !required || !canWrite();
    login.disabled = confirmLogin.disabled || !confirmLogin.checked;
  }
  const modelHelp = node("live-agent-model-help"), originalHelp = modelHelp?.textContent;
  function explainModel() {
    if (!modelHelp) return;
    const selected = renderedModels?.find(row => row.model_ref === modelInput.value);
    const info = snapshot?.destinations?.find(row => row.model_ref === selected?.model_ref);
    if (info) {
      const where = info === accountTarget ? "" :
        info.kind === "codex_native" ? agentModelLabel(renderedModels, selected, info) + " · login não consultado. " :
        info.kind === "unconfigured" ? "" : selected.label + ". O serviço local pode encaminhar dados. ";
      const limit = info.remaining === null ? "" : " O limite do perfil não mede mensagens.";
      modelHelp.textContent = where + "Última atualização do host: " + destinationSummary(info) +
        "." + limit + " Consulta local, sem verificar o serviço nem autorizar envios. " + originalHelp;
      return;
    }
    modelHelp.textContent = selected?.model_ref === "lmstudio" || selected?.model_ref === "codex-agent" ?
      selected.label + ". " + originalHelp : originalHelp;
  }
  const listeners = [], rowListeners = [], buttons = [], memberInputs = [];
  const available = () => enabled && !disposed && sessionRef !== null;
  const canRead = () => available() && !externalBusy && current === null;
  const canWrite = () => canRead() && snapshot !== null && !uncertain;
  const getState = () => Object.freeze({ status, sessionRef, errorCode: error });
  function render() {
    renderPicker();
    section.hidden = !available(); section.setAttribute("aria-busy", String(current !== null));
    statusNode.textContent = current?.accountAction ? "Verificação de acesso ao Codex em andamento." : notices[error ?? status];
    refreshButton.disabled = !canRead();
    renderAccount();
    for (const input of [nameInput, roleInput, modelInput, titleInput, ...memberInputs]) input.disabled = !canWrite();
    agentButton.disabled = !canWrite() || snapshot.agents.length >= 32;
    groupButton.disabled = !canWrite() || snapshot.groups.length >= 32 || memberInputs.length < 2;
    for (const { button, active } of buttons) button.disabled = !canWrite() || !active;
  }
  function listen(element, name, action, collection = listeners) {
    const listener = event => { event.preventDefault(); return action(); };
    element.addEventListener(name, listener); collection.push(() => element.removeEventListener(name, listener));
  }
  function paint(negotiated = false) {
    const draft = !!(nameInput.value || roleInput.value), previousModel = modelInput.value;
    const previousLabel = renderedModels?.find(row => row.model_ref === previousModel)?.label;
    renderedModels = snapshot?.models ?? null;
    for (const remove of rowListeners.splice(0)) remove(); buttons.splice(0); memberInputs.splice(0);
    agentsNode.textContent = ""; groupsNode.textContent = ""; membersNode.textContent = ""; modelInput.textContent = "";
    modelInput.value = "";
    routes.clear();
    if (quick) {
      choice.textContent = "";
      const placeholder = document.createElement("option");
      placeholder.value = ""; placeholder.textContent = "Escolher agente e motor…";
      choice.append(placeholder); choice.value = "";
    }
    onModels(renderedModels, snapshot?.destinations ?? null);
    if (snapshot !== null) {
      const unchanged = snapshot.models.some(row => row.model_ref === previousModel && row.label === previousLabel);
      const choose = snapshot.models.length > 1 || draft && !unchanged;
      if (choose) {
        const option = document.createElement("option"); option.value = ""; option.textContent = "Escolha onde processar"; modelInput.append(option);
      }
      for (const model of snapshot.models) {
        const option = document.createElement("option"); option.value = model.model_ref;
        option.textContent = agentModelLabel(renderedModels, model); modelInput.append(option);
      }
      modelInput.value = !choose ? snapshot.models[0].model_ref : draft && unchanged ? previousModel : "";
      for (const agent of snapshot.agents) {
        const row = document.createElement("li"),
          meta = document.createElement("span"), chat = document.createElement("button"), toggle = document.createElement("button");
        row.className = "agent-profile-card"; row.dataset.agentId = agent.agent_id;
        row.dataset.status = agent.status;
        const engine = agentModel(snapshot.models, agent), ready = agent.status === "active" && !!engine;
        const info = snapshot.destinations?.find(item => item.model_ref === agent.model_ref);
        const labelText = agentModelLabel(renderedModels, engine, info);
        const engineLabel = info?.kind === "codex_native" ? labelText + " · login não consultado" : labelText;
        if (quick && negotiated && ready && info?.state === "configured" && info.remaining > 0) {
          const option = document.createElement("option");
          option.value = agent.agent_id; option.textContent = agent.name + " · " + engineLabel;
          choice.append(option); routes.set(agent.agent_id, destinationSummary(info));
        }
        meta.className = "agent-card-meta";
        meta.textContent = (agent.status === "active" ? "Ativo" : "Pausado") + " · " +
          (engineLabel ?? "Modelo indisponível · histórico preservado");
        if (info) meta.textContent += " · Última atualização do host: " + destinationSummary(info);
        rosterChat(chat, "Conversar", "Conversar com " + agent.name);
        toggle.type = "button";
        toggle.textContent = agent.status === "active" ? "Pausar" : "Ativar";
        toggle.setAttribute("aria-label", toggle.textContent + " " + agent.name);
        buttons.push({ button: chat, active: ready }, { button: toggle, active: true });
        listen(chat, "click", () => converse(agent.agent_id), rowListeners);
        listen(toggle, "click", () => mutate("/api/agents/" + agent.agent_id + "/status",
          { status: agent.status === "active" ? "paused" : "active" }), rowListeners);
        const stateLabel = !engine ? "Sem modelo · " : "";
        rosterDetail(document, row, agent.name, stateLabel + agent.role, [meta, toggle]);
        row.append(chat); agentsNode.append(row);
        if (ready) {
          const label = document.createElement("label"), box = document.createElement("input"), caption = document.createElement("span");
          box.type = "checkbox"; box.value = agent.agent_id; box.setAttribute("aria-label", "Adicionar " + agent.name + " ao grupo");
          caption.textContent = agent.name + " · " + labelText; memberInputs.push(box); label.append(box, caption); membersNode.append(label);
        }
      }
      if (!snapshot.agents.length) agentsNode.textContent = "Nenhum agente criado. Configure seu primeiro agente acima.";
      for (const group of snapshot.groups) {
        const row = document.createElement("li"), note = document.createElement("span");
        row.className = "agent-group-card";
        const members = group.agent_ids.map(id => snapshot.agents.find(agent => agent.agent_id === id).name).join(" · ");
        note.className = "agent-card-meta";
        note.textContent = "Grupo configurado · sem execução automática";
        rosterDetail(document, row, group.title, members, [note], group.agent_ids.length);
        groupsNode.append(row);
        if (onGroup !== null) {
          const open = document.createElement("button");
          rosterChat(open, "Abrir chat", "Abrir chat de " + group.title);
          buttons.push({ button: open, active: true });
          listen(open, "click", () => {
            if (canWrite()) return onGroup(group.group_id);
          }, rowListeners); row.append(open);
        }
      }
      if (!snapshot.groups.length) groupsNode.textContent = "Nenhum grupo configurado.";
    }
    negotiatedAccounts = negotiated;
    resetAccount(); explainModel();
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
  async function operation(action, { write = false, automatic = false, accountAction = null } = {}) {
    if (!(write ? canWrite() : canRead())) return getState();
    if (!accountAction) {
      // Keep an old roster readable on failed refresh, never usable for login.
      if (!write) negotiatedAccounts = false;
      resetAccount();
    }
    const binding = sessionRef, version = ++generation, controller = new AbortController();
    let reject; const retired = new Promise((_yes, no) => { reject = no; });
    const context = { controller, reject, accountAction, timer: null }; current = context; status = "loading"; error = null; render();
    const deadline = accountAction ? accountTimeoutMs : timeoutMs;
    context.timer = setTimeout(() => { controller.abort(); reject(new ProfileFailure("timeout")); }, deadline);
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
      if (accountAction) {
        accountReply = { status: accountAction + "_unknown" };
        status = "ready";
        return getState();
      }
      status = "error";
      const refused = write && failure instanceof AgentDestinationUnavailable;
      error = refused ? "agent_destination_unavailable" : write ? "mutation_unknown" : errorCode(failure);
      // A navigation can briefly become busy between two awaited history reads.
      // Keep only this initial GET pending; never retry a mutation or IO failure.
      if (automatic && !write && error === "busy") autoLoadPending = true;
      if (write) uncertain = !refused;
      else if (error === "invalid_response") { snapshot = null; paint(); }
    } finally {
      clearTimeout(context.timer); if (current === context) current = null; render();
      // The host may already have published idle while our request was settling.
      if (automatic && autoLoadPending && canRead()) queueMicrotask(resumeAutoLoad);
    }
    return getState();
  }
  function requestAccount(action) {
    const target = accountTarget;
    if (!target || !canWrite() || target.model_ref !== modelInput.value) return;
    const requestBody = { action, model_ref: target.model_ref, consent: true };
    if (action === "login") {
      if (accountReply?.status !== "login_required" || confirmLogin.checked !== true || login.disabled) return;
      requestBody.challenge = accountReply.challenge;
    }
    // Consume once, before IO. Even an uncertain login needs a fresh lookup.
    accountReply = null; confirmLogin.checked = false;
    return operation(async (signal, check) => {
      if (target.model_ref !== modelInput.value) refuse();
      const reply = await accountRequest(requestBody, { signal }); check();
      if (target.model_ref !== modelInput.value) refuse();
      accountReply = accountResult(reply, action);
    }, { accountAction: action });
  }
  function readProfiles(automatic) {
    return operation(async (signal, check) => {
      const value = await request("/api/agents", { method: "GET", signal }); check();
      snapshot = validateSnapshot(value); uncertain = false; paint(true);
    }, { automatic });
  }
  const refresh = () => { if (canRead()) autoLoadPending = false; return readProfiles(false); };
  async function mutate(path, body, after = () => {}) {
    const binding = sessionRef, negotiated = refreshDestinations && !!snapshot?.destinations;
    let confirmed = null;
    const result = await operation(async (signal, check) => {
      const value = await request(path, { method: "POST", body, signal }); check();
      snapshot = validateSnapshot(value); uncertain = false; after(); paint();
      confirmed = snapshot;
    }, { write: true });
    // Only GET may negotiate destination hints. A failed read is not a failed
    // write; never replay the POST, carry forward old metadata or grant access.
    if (negotiated && confirmed && snapshot === confirmed && !confirmed.destinations &&
        binding === sessionRef && result.status === "ready" && canRead()) return readProfiles(false);
    return result;
  }
  function invalidInput() { error = "invalid_input"; status = "error"; render(); return getState(); }
  function createAgent() {
    if (!canWrite()) return getState();
    const name = nameInput.value, role = roleInput.value, model = modelInput.value;
    if (!text(name, 80) || !text(role, 2000) || !snapshot.models.some(row => row.model_ref === model)) return invalidInput();
    return mutate("/api/agents", { name, role, model_ref: model }, () => { nameInput.value = ""; roleInput.value = ""; });
  }
  function createGroup() {
    if (!canWrite()) return getState();
    const title = titleInput.value, selected = memberInputs.filter(input => input.checked).map(input => input.value);
    if (!text(title, 120) || selected.length < 2 || selected.length > 8 || new Set(selected).size !== selected.length) return invalidInput();
    return mutate("/api/groups", { title, agent_ids: selected }, () => { titleInput.value = ""; });
  }
  function converse(id) {
    if (!canWrite() || !snapshot.agents.some(agent => agent.agent_id === id && agent.status === "active" && agentModel(snapshot.models, agent))) return getState();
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
  if (quick) {
    listen(choice, "change", renderPicker);
    listen(draftQuery, "input", renderPicker);
    listen(startChat, "click", () => {
      renderPicker();
      if (startChat.disabled) return;
      const id = choice.value;
      choice.value = ""; renderPicker();
      return converse(id);
    });
  }
  listen(modelInput, "change", () => {
    if (current?.accountAction) { invalidate(); status = "ready"; }
    resetAccount(); explainModel(); render();
  });
  if (accountEnabled) {
    listen(accountCheck, "click", () => requestAccount("status"));
    listen(confirmLogin, "change", renderAccount);
    listen(login, "click", () => requestAccount("login"));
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
