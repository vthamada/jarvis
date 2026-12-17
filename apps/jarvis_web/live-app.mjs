import { createLiveController, LIVE_SESSION_LABEL } from "./live-controller.mjs";
import { projectGenerativeResult } from "./live-generative-projection.mjs";
import { projectConversationResult } from "./live-conversation-projection.mjs";
import { projectDialogueResult } from "./live-dialogue-projection.mjs";
import { projectDialogueToolsResult } from "./live-dialogue-tools-projection.mjs";
import { createJobActivityPanel } from "./live-job-activity.mjs";
import { createBrowserMissionsPanel } from "./live-browser-missions.mjs";
import { createLivePresence } from "./live-presence.mjs";
import { createLiveVoiceControls } from "./live-voice-controls.mjs";
import { createWindowReview } from "./live-window-review.mjs";
import { createWindowFocus } from "./live-window-focus.mjs";
import { createLiveWindowVoice } from "./live-window-voice.mjs";
import { createLiveChatView, sendsOnEnter, sendsOnShortcut } from "./live-chat-view.mjs";
import { createChatPresence } from "./live-chat-presence.mjs";
import { createConversationHistoryPanel } from "./live-conversation-history.mjs";
import { agentDestinationNotice, agentModel, agentModelLabel, createAgentProfilesPanel, isLocalAgentModelRef } from "./live-agent-profiles.mjs";
import { createGroupChatPanel } from "./live-group-chat.mjs";

const node = (id) => document.getElementById(id);
// Presentation only. The server chooses the profile; no browser-supplied
// provider, model or endpoint enters either consent request.
const localDialogue = node("live-shell").dataset.localDialogue === "true";
const personalEngine = !localDialogue ? "Codex nativo" :
  node("live-shell").dataset.studioDialogue === "true" ? "LM Studio local" : "Qwen local";
const nativeHelp = node("live-dialogue-help").textContent;
const localHelp = "O Core envia a pergunta, o histórico autorizado e os trechos consultados ao serviço local deste computador (loopback). " +
    "Esse serviço pode encaminhar dados a terceiros, conforme a configuração. Ferramentas: somente leitura, sem ações externas. " +
    "Exige orçamento disponível no servidor. Escolha uma opção. O consentimento vale só para esta pergunta e é desmarcado após o envio.";
const personalReportsLabel = localDialogue ?
  "Autorizar o " + personalEngine + " a consultar todos os relatórios do perfil nesta pergunta. Se faltar uma fonte, a resposta não será completa." :
  node("live-all-reports-label")?.textContent;
const usesLocalEngine = () => selectedAgent ? isLocalAgentModelRef(selectedAgent.model_ref) : localDialogue;
function currentEngine() {
  if (!selectedAgent) return personalEngine;
  const model = agentModel(agentModels, selectedAgent);
  if (!model) return null;
  if (model.model_ref === "ollama-qwen") return "Qwen local";
  if (model.model_ref === "default" && !agentModels.some(row => row.model_ref === "codex-agent")) return "Codex nativo";
  return agentModelLabel(agentModels, model);
}
const studioLabel = models => personalEngine === "LM Studio local" ?
  models?.find(model => model.model_ref === "lmstudio")?.label : null;
function showDestination() {
  const unavailable = selectedAgent && !agentModel(agentModels, selectedAgent);
  node("live-dialogue-label").textContent = unavailable ? "Modelo do agente indisponível" :
    "Conversar com " + currentEngine() + ", somente nesta pergunta";
  node("live-dialogue-help").textContent = unavailable ? "O histórico continua disponível. Nenhum outro modelo foi selecionado." :
    usesLocalEngine() ? localHelp : nativeHelp;
  if (!selectedAgent && studioLabel(agentModels)) {
    node("live-dialogue-help").textContent += " Modelo configurado nesta sessão: " + studioLabel(agentModels) + ".";
  }
  if (node("live-all-reports-label")) {
    node("live-all-reports-label").textContent = selectedAgent && canRequireReports() ?
      "Autorizar " + currentEngine() + " a consultar todos os relatórios do perfil de " + selectedAgent.name +
      " nesta pergunta. Se faltar uma fonte, a resposta não será completa." : selectedAgent ? "" : personalReportsLabel;
  }
  if (selectedAgent && agentReportsEnabled() && agentContextReady && !groupOpen && !agentBlocked() && !canRequireReports()) {
    node("live-dialogue-help").textContent += " Para exigir relatórios do agente, confirme o perfil em Atualizar agentes.";
  }
}
let issuedTicket = null, issuedEngine = null;
// A recovered ticket does not identify its provider. Never infer one from
// today's server profile or from the wording of an archived answer.
const dialogueOrigin = state => issuedTicket && state.ticket === issuedTicket ? issuedEngine : null;
const dialogueEvidence = state => dialogueOrigin(state) ?
  dialogueOrigin(state) + " declarado" : "Provedor não informado no registro";
const consentIds = ["live-generative-consent", "live-conversation-consent", "live-dialogue-consent",
  "live-all-reports-consent"];
function updateModeBadge() {
  const badge = node("live-mode-badge");
  if (!badge) return;
  const selected = consentIds.find(id => node(id)?.checked === true);
  const mode = selected?.slice(5, -8) ?? "native";
  const engine = currentEngine();
  const label = engine === "Codex nativo" ? "Codex" : engine ?? "Motor indisponível";
  const labels = {
    dialogue: label + " · conversa", "all-reports": label + " · todas as fontes",
    conversation: "Codex · relatórios", generative: "Complemento generativo",
    native: selectedAgent ? "Agente · autorização pendente" : "Core local (padrão)",
  };
  badge.dataset.mode = mode;
  badge.textContent = "Modo: " + labels[mode];
}
function updateQueryMetrics() {
  const counter = node("live-query-count");
  if (!counter) return;
  const length = Array.from(node("live-query")?.value ?? "").length;
  counter.textContent = `${length.toLocaleString("pt-BR")} / 4.000`;
  counter.dataset.level = length > 4000 ? "error" : length >= 3600 ? "warning" : "normal";
}
const clearConsents = () => {
  for (const id of consentIds) if (node(id)) node(id).checked = false;
  updateModeBadge();
};
let projectionEpoch = 0, projectionContext = null;
let lastPaired = false, lastSessionRef = null, canonicalChoice = null, pairingFocusIntent = null;
let waitStartedAt = null, waitTimer = null;
function syncWaitTimer(active) {
  const badge = node("live-wait-timer");
  if (!active || pageRetiring) {
    if (waitTimer !== null) { clearInterval(waitTimer); waitTimer = null; }
    waitStartedAt = null;
    if (badge) { badge.hidden = true; badge.textContent = ""; }
    return;
  }
  if (waitStartedAt === null) waitStartedAt = Date.now();
  if (waitTimer === null && badge) {
    waitTimer = setInterval(() => {
      if (waitStartedAt === null || pageRetiring) { syncWaitTimer(false); return; }
      const elapsed = Math.floor((Date.now() - waitStartedAt) / 1000);
      if (elapsed >= 2) { badge.hidden = false; badge.textContent = `Aguardando há ${elapsed}s…`; }
    }, 1000);
    waitTimer.unref?.();
  }
}
let submissionChoice = null, submissionFocusIntent = false;
let jobActivityPanel = null, livePresence = null, voiceControls = null;
let browserMissions = null;
let windowReview = null;
let historyPanel = null, historyLoads = 0, archiveEpoch = 0, activeArchive = null, historyCursor = null;
let archiveHasRows = false;
let refreshedHistoryTicket = null;
let agentPanel = null, agentLoads = 0;
let agentContextReady = true, selectedAgent = null, agentModels = null, agentDestinations = null;
const agentBlocked = () => node("live-shell").dataset.agentProfilesEnabled === "true" &&
  (!agentContextReady || !!selectedAgent && (selectedAgent.status === "paused" || !agentModel(agentModels, selectedAgent)));
let groupPanel = null, groupBusy = false, groupOpen = false, pageRetiring = false;
let capabilityKey = null, capabilityRequest = null, hostModes = null, expiryTimer = null;
function showExpiry(paired) {
  const badge = node("live-session-expiry");
  if (!badge) return;
  if (expiryTimer !== null) clearTimeout(expiryTimer);
  expiryTimer = null;
  const seconds = paired && !pageRetiring ? Math.ceil((controller.getExpiresAt() - Date.now()) / 1000) : 0;
  badge.hidden = seconds <= 0 || seconds > 120;
  badge.textContent = badge.hidden ? "" : "Sessão · " + Math.ceil(seconds / 60) + " min";
  if (seconds > 0) {
    expiryTimer = setTimeout(() => showExpiry(!!controller.getState().sessionRef), Math.min(15000, seconds * 1000));
    expiryTimer.unref?.();
  }
}
const modeFields = ["generative", "conversation", "dialogue", "dialogue"];
function syncModes(state, busy) {
  const note = node("live-mode-availability");
  if (note?.dataset?.discovery !== "enabled") return;
  const key = !state.sessionRef || pageRetiring || groupOpen || !agentContextReady ? null :
    JSON.stringify([state.sessionRef, activeArchive, selectedAgent?.agent_id, selectedAgent?.model_ref]);
  if (key !== capabilityKey) {
    capabilityRequest?.abort();
    capabilityRequest = null;
    capabilityKey = key;
    hostModes = null;
    clearConsents();
  }
  if (key && !busy && !capabilityRequest && hostModes === null) {
    const request = capabilityRequest = new AbortController();
    const deadline = setTimeout(() => request.abort(), 10000);
    controller.readCapabilities({ signal: request.signal }).then(
      value => { if (request === capabilityRequest) hostModes = value; },
      () => { if (request === capabilityRequest) hostModes = false; }
    ).then(() => {
      clearTimeout(deadline);
      if (request !== capabilityRequest || pageRetiring) return;
      capabilityRequest = null;
      render(controller.getState());
    });
  }
  note.hidden = !key || hostModes !== false;
  note.textContent = note.hidden ? "" : "Não foi possível conferir os modos. Atualize a sessão antes de usar um modelo.";
  consentIds.forEach((id, index) => {
    const input = node(id);
    if (!input) return;
    const unavailable = !!key && hostModes?.[modeFields[index]] !== true;
    input.disabled ||= unavailable;
    const label = input.closest?.("label");
    if (label) {
      label.dataset.unavailable = String(unavailable);
      if (unavailable) label.title = hostModes === null ? "Verificando perfil…" : "Indisponível neste perfil";
      else label.removeAttribute("title");
    }
  });
}
const agentReportsEnabled = () => node("live-shell").dataset.adaptiveDialogue === "true" &&
  node("live-shell").dataset.adaptiveAgents === "true" && node("live-shell").dataset.agentProfilesEnabled === "true";
function canRequireReports() {
  if (!agentContextReady || groupOpen || node("live-shell").dataset.adaptiveDialogue !== "true") return false;
  if (agentReportsEnabled()) {
    const history = historyPanel?.getState();
    if (history?.status !== "ready" || history.selectedConversationId !== activeArchive) return false;
  }
  if (!selectedAgent) return true;
  // Eligibility only: the Core rechecks the bound conversation and chooses sources.
  return agentReportsEnabled() && activeArchive !== null && !agentBlocked() &&
    agentDestinations?.some(row => row.model_ref === selectedAgent.model_ref && row.state === "configured") === true;
}
const chatView = createLiveChatView({ document });
const chatPresence = createChatPresence({ document });
const sameResult = (left, right) => left && right && Object.keys(left).length === Object.keys(right).length &&
  Object.keys(left).every((field) => left[field] === right[field]);
function setDisclosure(id, summaryId, open, preferredFocusId = summaryId) {
  const details = node(id), summary = node(summaryId), active = document.activeElement;
  if (!open && details.open && active && active !== summary && details.contains?.(active)) {
    const preferred = node(preferredFocusId);
    const target = preferred.disabled ? summary : preferred;
    if (id === "live-pairing-details") target.focus();
    else target.focus({ preventScroll: true });
  }
  details.open = open;
}
function choiceMatches(state) {
  return canonicalChoice && canonicalChoice.session === state.sessionRef && canonicalChoice.ticket === state.ticket &&
    sameResult(canonicalChoice.result, state.result);
}
function bindCanonicalChoice(state) {
  if (!state.result) {
    if (!state.sessionRef || (canonicalChoice && canonicalChoice.session !== state.sessionRef)) canonicalChoice = null;
    return;
  }
  if (!choiceMatches(state)) canonicalChoice = { session: state.sessionRef, ticket: state.ticket,
    result: Object.freeze({ ...state.result }), manualOpen: null };
  // Accepted alone is insufficient: a prior manual closure is restored only after the current parser validates.
  if (state.result.generative_status !== "accepted" && state.result.conversation_status !== "completed" &&
    !["completed", "partial"].includes(state.result.dialogue_tools_status) &&
    state.result.dialogue_status !== "completed" &&
    canonicalChoice.manualOpen !== null) {
    setDisclosure("live-canonical-details", "live-canonical-summary", canonicalChoice.manualOpen);
  }
}
function clearProjection() {
  projectionEpoch++; projectionContext = null;
  node("live-projection").hidden = true;
  node("live-conversation-projection").hidden = true;
  for (const id of ["live-projection-origin", "live-projection-analysis", "live-projection-assumptions",
    "live-projection-limitations", "live-projection-citations"]) node(id).textContent = "";
  for (const id of ["live-conversation-origin", "live-conversation-analysis", "live-conversation-recall",
    "live-conversation-citations"]) node(id).textContent = "";
  node("live-canonical-details").open = true; // Full canonical fallback while any optional projection is pending/refused.
}
function scheduleProjection(state) {
  const conversation = state.result?.conversation_status === "completed";
  const dialogue = state.result?.dialogue_status === "completed";
  const dialogueTools = ["completed", "partial"].includes(state.result?.dialogue_tools_status);
  if (state.status !== "completed" || !state.sessionRef || !state.ticket ||
    (!dialogueTools && !dialogue && !conversation && state.result?.generative_status !== "accepted") || state.result.governance_decision !== "allow") return;
  const snapshot = Object.freeze({ ...state.result });
  const context = { epoch: projectionEpoch, session: state.sessionRef, ticket: state.ticket,
    query: snapshot.query, final: snapshot.response_text, result: snapshot };
  projectionContext = context;
  const current = () => {
    if (projectionContext !== context || projectionEpoch !== context.epoch) return false;
    const latest = controller.getState();
    return latest.status === "completed" && latest.sessionRef === context.session && latest.ticket === context.ticket &&
      latest.resultSchema === state.resultSchema &&
      latest.result?.query === context.query && latest.result.response_text === context.final &&
      Object.keys(snapshot).length === Object.keys(latest.result).length &&
      Object.keys(snapshot).every((field) => latest.result[field] === snapshot[field]);
  };
  void Promise.resolve().then(() => current() ? (dialogueTools ? projectDialogueToolsResult(snapshot, state.resultSchema) : dialogue ? projectDialogueResult(snapshot) : conversation ?
    projectConversationResult(snapshot) : projectGenerativeResult(snapshot)) : null).then((projection) => {
    if (!current()) return;
    if (!projection) {
      chatView.project(controller.getState(), null);
      node("live-canonical-details").open = true; return;
    }
    chatView.project(controller.getState(), projection);
    if (conversation || dialogue || dialogueTools) {
      node("live-conversation-origin").textContent = projection.evidenceMode === "injected_transport" ?
        "Transporte injetado de teste; não comprova modelo real, qualidade ou verdade." :
        projection.partial ? "Resultado parcial · apenas trechos das fontes consultadas." :
        dialogue || dialogueTools ? `${dialogueEvidence(state)} · resposta não verificada; não comprova verdade ou qualidade geral.` :
        "Análise com transporte Codex nativo declarado; não comprova verdade ou qualidade geral.";
      node("live-conversation-analysis").textContent = projection.analysis;
      node("live-conversation-recall").textContent = projection.recall;
      node("live-conversation-citations").textContent = projection.citations.map((citation) =>
        `${citation.sourceRef}\n${citation.quote}`).join("\n\n");
      node("live-conversation-projection").hidden = false;
    } else {
    node("live-projection-origin").textContent = projection.evidenceMode === "injected_transport" ?
      "Transporte injetado de teste; não comprova modelo real, qualidade ou verdade." :
      "Transporte live declarado; não comprova qualidade, verdade ou origem autenticada.";
    node("live-projection-analysis").textContent = projection.analysis;
    node("live-projection-assumptions").textContent = projection.assumptions.length ?
      projection.assumptions.map((value) => "• " + value).join("\n\n") : "Nenhuma premissa declarada pelo complemento.";
    node("live-projection-limitations").textContent = projection.limitations.length ?
      projection.limitations.map((value) => "• " + value).join("\n\n") : "Nenhuma limitação declarada pelo complemento; isso não comprova ausência de limites.";
    node("live-projection-citations").textContent = projection.citations.length ? projection.citations.map((citation) =>
      `${citation.sourceRef} · caracteres ${citation.start} a ${citation.end} (fim exclusivo)\n${citation.quote}`).join("\n\n") :
      "Nenhuma citação declarada. Citações são trechos exatos da pergunta, não fatos verificados.";
    node("live-projection").hidden = false;
    }
    if (choiceMatches(controller.getState())) {
      setDisclosure("live-canonical-details", "live-canonical-summary", canonicalChoice.manualOpen ?? false);
    }
  }).catch(() => { if (current()) {
    chatView.project(controller.getState(), null); clearProjection();
  } }); // Optional view failure must not erase the canonical final.
}
const newSession = "Reinicie o servidor com o mesmo espaço de trabalho e use o novo segredo. Confira o histórico antes de reenviar.";
const messages = {
  agent_destination_unavailable: agentDestinationNotice,
  invalid_response: "Resposta incompatível recusada. O conteúdo anterior foi removido.",
  network_error: "A conexão falhou. Não houve reenvio automático. Consulte o mesmo ticket, se disponível.",
  session_expired: "A sessão local expirou. " + newSession,
  foreign_session: "A sessão mudou. Conteúdo e contexto anteriores foram descartados.",
  invalid_query: "Revise o pedido: entre 1 e 4.000 caracteres, sem caracteres de controle.",
  invalid_secret: "O segredo deve conter exatamente 64 caracteres hexadecimais minúsculos.",
  not_paired: "Pareie uma sessão local antes de enviar o pedido.",
  wait_stopped: "A espera foi interrompida somente no browser. O Core pode continuar; consulte o mesmo ticket.",
  wait_timeout: "O limite de espera foi atingido. O Core pode continuar; consulte o mesmo ticket.",
  analysis_invalid: "Pedido inválido recusado pelo servidor.",
  analysis_busy: "O Core está ocupado. Nenhum pedido foi reenviado automaticamente.",
  analysis_ticket_refused: "O servidor recusou este ticket.",
  analysis_closed: "A análise local está indisponível.",
  analysis_outcome_unknown: "O resultado não pôde ser confirmado. Pode haver registro canônico. Não reenvie automaticamente.",
  analysis_expired: "Este ticket expirou no servidor. Nenhum pedido foi reenviado.",
  session_refused: "No primeiro acesso, use o segredo do terminal. Se a sessão expirou: " + newSession,
  csrf_refused: "A sessão não pôde ser validada. Atualize a página e confira o histórico antes de reenviar.",
  pairing_refused: "Segredo recusado. Confira o código no terminal deste servidor.",
  pairing_rate_limited: "Limite de tentativas atingido. " + newSession,
  pairing_unavailable: "Segredo expirado ou já usado. " + newSession,
  auth_unavailable: "Autenticação local indisponível.",
  consent_required: "Autorize explicitamente o complemento para esta pergunta antes do envio.",
  generative_unavailable: "O complemento generativo não está habilitado neste host. Nenhum pedido foi reenviado.",
  conversation_unavailable: "A opção solicitada está desativada ou sem orçamento neste servidor. Nenhum pedido foi reenviado.",
  conversation_history_refused: "A conversa selecionada mudou ou foi recusada. Atualize o histórico antes de enviar novamente. Nada foi reenviado.",
};
function render(state) {
  clearProjection();
  const paired = state.sessionRef !== null;
  if (!paired || state.status === "connecting" || issuedTicket !== state.ticket) issuedTicket = null;
  if (paired && state.status === "submitting" && state.ticket && issuedTicket !== state.ticket) {
    issuedTicket = state.ticket; issuedEngine = currentEngine();
  }
  const coreBusy = ["connecting", "submitting", "waiting"].includes(state.status);
  const busy = coreBusy || historyLoads > 0 || agentLoads > 0 || groupBusy || groupOpen || agentBlocked();
  showDestination();
  if (!paired && node("live-agent-target")) {
    node("live-agent-target").textContent = ""; node("live-agent-target").hidden = true;
  }
  if (!paired || (submissionChoice && submissionChoice.session !== state.sessionRef)) {
    submissionChoice = null; submissionFocusIntent = false;
  }
  if (submissionChoice && state.ticket && state.status === "submitting") submissionChoice.ticket = state.ticket;
  if (submissionChoice && state.status === "completed" && state.ticket === submissionChoice.ticket &&
    state.result?.query === submissionChoice.query) {
    if (node("live-query").value === submissionChoice.query) node("live-query").value = "";
    submissionChoice = null;
  }
  if (["foreign_session", "session_expired", "session_refused", "csrf_refused"].includes(state.errorCode)) {
    node("live-query").value = ""; node("live-secret").value = "";
    livePresence?.clear();
  }
  node("live-session").textContent = paired ? LIVE_SESSION_LABEL : "Não pareado · sessão local";
  const partial = state.result?.dialogue_tools_status === "partial";
  node("live-title").textContent = state.errorCode ? "Um ajuste antes de continuar" : partial ? "Resultado parcial" :
    ({ disconnected: "Vamos começar?", connecting: "Conectando ao seu Core…", ready: node("live-shell").dataset.view === "talk" && !selectedAgent ? "Como posso ajudar?" : "Pronto para conversar",
      submitting: "Seu pedido está a caminho", waiting: "Preparando sua resposta…", completed: "Aqui está sua resposta",
      failed: "Um ajuste antes de continuar", stopped: "Espera interrompida" }[state.status] ?? "À sua disposição");
  node("live-context-session").textContent = state.status === "connecting" ? "Verificando…" :
    paired ? "Sessão local pareada" : "Não pareada";
  const showingArchive = activeArchive !== null && archiveHasRows && state.status === "ready" && !state.ticket;
  const dialogueLabel = dialogueOrigin(state) ?? "Provedor não informado";
  node("live-context-memory").textContent = partial ? "Resultado parcial registrado" : state.result ? "Final canônica recebida" :
    showingArchive ? "Histórico canônico carregado" : "Sem registro nesta tela";
  node("live-context-model").textContent = !state.result ?
    (showingArchive ? "Arquivo · sem nova inferência" : "Não informado pelo host") :
    partial ? (state.result.dialogue_tools_evidence_mode === "injected_transport" ? "Resultado parcial de teste" : "Consulta parcial") :
    state.result.dialogue_tools_status === "completed" ?
      (state.result.dialogue_tools_evidence_mode === "injected_transport" ? "Conversa de teste" : dialogueLabel + " · conversa") :
    state.result.dialogue_tools_status === "not_completed" ? "Conversa não concluída" :
    state.result.dialogue_status === "completed" ?
      (state.result.dialogue_evidence_mode === "injected_transport" ? "Conversa de teste" : dialogueLabel + " · conversa") :
    state.result.dialogue_status === "not_completed" ? "Conversa não concluída" :
    state.result.conversation_status === "completed" ?
      (state.result.conversation_evidence_mode === "injected_transport" ? "Análise de teste" : "Codex nativo · análise com fontes") :
    state.result.conversation_status === "not_completed" ? "Análise com fontes não concluída" :
    ({ disabled: "Resposta nativa", accepted: state.result.generative_evidence_mode === "injected_transport" ?
      "Complemento de teste" : "Complemento não verificado", rejected: "Complemento recusado", withheld: "Complemento retido" }
      [state.result.generative_status] ?? "Não informado pelo host");
  for (const id of ["live-briefing-compare", "live-briefing-review"]) node(id).disabled = !paired || busy;
  node("live-secret").disabled = paired || busy;
  node("live-pair").disabled = paired || busy;
  node("live-refresh").disabled = busy;
  node("live-disconnect").disabled = !paired;
  node("live-query").disabled = !paired || busy;
  node("live-generative-consent").disabled = !paired || busy || !!selectedAgent;
  node("live-conversation-consent").disabled = !paired || busy || !!selectedAgent;
  if (node("live-dialogue-consent")) node("live-dialogue-consent").disabled = !paired || busy;
  if (node("live-all-reports-option") && node("live-all-reports-consent")) {
    const available = canRequireReports();
    node("live-all-reports-option").hidden = !available;
    node("live-all-reports-consent").disabled = !available || !paired || busy;
  }
  // Refreshes of an unchanged roster are not new grants or submissions.
  const changedSession = state.sessionRef !== lastSessionRef;
  lastSessionRef = state.sessionRef;
  showExpiry(paired);
  syncModes(state, busy);
  if (!paired || changedSession || coreBusy || groupOpen || agentBlocked() || state.errorCode ||
      state.status === "completed" || (node("live-all-reports-consent")?.checked && !canRequireReports())) {
    clearConsents();
  } else updateModeBadge();
  updateQueryMetrics();
  node("live-shell").dataset.status = state.status;
  syncWaitTimer(state.status === "submitting" || state.status === "waiting");
  node("live-send").disabled = !paired || busy;
  // A roster/history refresh may block editing, but it is not an inference to stop.
  node("live-stop").disabled = !coreBusy;
  const cancel = node("live-cancel-core");
  if (cancel) {
    cancel.hidden = !paired || !state.ticket || !["submitting", "waiting"].includes(state.status);
    cancel.disabled = cancel.hidden;
  }
  node("live-recover").disabled = !paired || !state.ticket || busy;
  node("live-form").setAttribute("aria-busy", String(busy));
  node("live-notice").textContent = state.errorCode ? (messages[state.errorCode] ?? "Solicitação recusada. Nenhum reenvio automático.") :
    partial ? "Resultado parcial. Não foi possível verificar todas as fontes." :
    ({ disconnected: "Pareie a sessão local para começar.", connecting: "Verificando sessão local…",
      ready: state.ticket ? "Sessão recuperada. Consulte explicitamente o resultado do último ticket." : "Core local conectado. Pronto para um pedido.",
      submitting: "Enviando um pedido ao Core…", waiting: "Aguardando a síntese final canônica…",
      completed: "Resposta final recebida da memória canônica do Core.", failed: "A análise não retornou um resultado confirmado.",
      stopped: "A espera foi interrompida. Consulte o mesmo ticket." }[state.status] ?? "Sessão indisponível.");
  node("live-ticket").textContent = state.ticket ? "Ticket: " + state.ticket : "";
  const active = document.activeElement;
  if (!state.result && active && node("live-result").contains?.(active)) {
    node(coreBusy ? "live-stop" : !paired ? "live-pairing-summary" : busy ? "live-motion" : "live-query").focus({ preventScroll: true });
  }
  node("live-result").hidden = !state.result;
  node("live-result-query").textContent = state.result?.query ?? "";
  node("live-final").textContent = state.result?.response_text ?? "";
  node("live-governance").textContent = state.result ?
    ({ allow: "ALLOW · resposta permitida", allow_with_conditions: "ALLOW WITH CONDITIONS · permitido com condições",
      block: "BLOCK · bloqueado", defer_for_validation: "DEFER · requer validação" }[state.result.governance_decision]) : "";
  let generativeLabel = "modelo generativo desativado";
  if (partial) {
    generativeLabel = "resultado parcial · apenas trechos confirmados" +
      (state.result.dialogue_tools_evidence_mode === "injected_transport" ? " · transporte injetado de teste" : "");
  } else if (state.result?.dialogue_tools_status === "completed") {
    generativeLabel = (state.result.dialogue_tools_reply_kind === "report_analysis" ? "conversa com fontes locais · " : "conversa · ") +
      (state.result.dialogue_tools_evidence_mode === "injected_transport" ? "transporte injetado de teste; não comprova modelo real" :
        dialogueEvidence(state) + "; sem garantia de verdade ou qualidade geral");
  } else if (state.result?.dialogue_tools_status === "not_completed") {
    generativeLabel = "conversa não concluída · final canônica preservada";
  } else if (state.result?.dialogue_status === "completed") {
    generativeLabel = "conversa sem relatórios · " + (state.result.dialogue_evidence_mode === "injected_transport" ?
      "transporte injetado de teste; não comprova modelo real" : dialogueEvidence(state) + "; sem garantia de verdade ou qualidade geral");
  } else if (state.result?.dialogue_status === "not_completed") {
    generativeLabel = "conversa não concluída · final canônica preservada";
  } else if (state.result?.conversation_status === "completed") {
    generativeLabel = "análise com fontes · " + (state.result.conversation_evidence_mode === "injected_transport" ?
      "transporte injetado de teste; não comprova modelo real" : "Codex nativo declarado; sem garantia de verdade ou qualidade geral");
  } else if (state.result?.conversation_status === "not_completed") {
    generativeLabel = "análise com fontes não concluída · final canônica preservada";
  } else if (state.result?.generative_status === "accepted") {
    generativeLabel = "complemento não verificado · " + (state.result.generative_evidence_mode === "injected_transport" ?
      "transporte injetado de teste; não comprova modelo real" : "transporte live; não comprova qualidade ou verdade");
  } else if (["rejected", "withheld"].includes(state.result?.generative_status)) {
    generativeLabel = (state.result.generative_status === "withheld" ? "complemento retido" : "complemento recusado") +
      ` · ${state.result.generative_error_code} · final nativa preservada`;
  }
  node("live-metadata").textContent = state.result ?
    `Core local · ${generativeLabel} · ${state.result.memory_record_ref} · ${state.result.timestamp} · nenhuma autoridade para ações` : "";
  node("live-shell").dataset.paired = String(paired);
  windowReview?.setSession(paired && !groupOpen && !pageRetiring ? state.sessionRef : null);
  jobActivityPanel?.setSession(paired ? state.sessionRef : null);
  if (paired && hostModes?.browser_missions === true && !pageRetiring) {
    browserMissions ??= createBrowserMissionsPanel({ document,
      read: controller.readBrowserMissions, cancel: controller.cancelBrowserMission });
    browserMissions.setSession(state.sessionRef);
  } else browserMissions?.setSession(null);
  livePresence?.update({ status: state.status, paired, errorCode: state.errorCode });
  voiceControls?.updateCore({ ...state, paired,
    ...(groupOpen ? { status: "waiting", result: null } : {}) });
  chatView.update(state);
  historyPanel?.setSession(paired ? state.sessionRef : null,
    { enabled: node("live-shell").dataset.historyEnabled === "true", busy: coreBusy || agentLoads > 0 || groupBusy });
  agentPanel?.update({ ...state, paired, busy: coreBusy || historyLoads > 0 ||
    historyPanel?.getState().status === "loading" || groupBusy });
  groupPanel?.update({ ...state, paired, agentModels, busy: coreBusy || historyLoads > 0 || agentLoads > 0 });
  if (historyPanel && state.status === "completed" && state.ticket !== refreshedHistoryTicket) {
    refreshedHistoryTicket = state.ticket;
    queueMicrotask(() => { if (controller.getState().status === "completed" &&
      controller.getState().ticket === state.ticket) void historyPanel.refreshMetadata(
        agentReportsEnabled() ? (id, options) => bindNewConversation(id, state, options) : undefined,
      ); });
  }
  chatPresence.update(node("live-shell").dataset.chat === "active");
  if (paired !== lastPaired) {
    setDisclosure("live-pairing-details", "live-pairing-summary", !paired, "live-query");
    if (paired && pairingFocusIntent && (!document.activeElement || document.activeElement === document.body ||
      document.activeElement === pairingFocusIntent)) node("live-query").focus();
    lastPaired = paired;
  }
  if (state.status !== "connecting") pairingFocusIntent = null;
  bindCanonicalChoice(state);
  scheduleProjection(state);
}
const sendReceipts = node("live-shell").dataset.groupSendReceipts === "true";
const adaptiveGroups = node("live-shell").dataset.adaptiveGroups === "true";
const liveEvents = node("live-request-controls")?.dataset.events === "enabled";
const phaseLabels = new Map([
  ["queued", "Na fila…"], ["governance_and_core", "Analisando pedido…"],
  ["verifying_readback", "Verificando resposta…"],
]);
const controller = createLiveController({
  onState: render, allowGroupResume: sendReceipts && adaptiveGroups, useEventStream: liveEvents,
  onPhase(phase) {
    const badge = node("live-phase-badge");
    if (!badge) return;
    badge.textContent = phaseLabels.get(phase) ?? "";
    badge.hidden = !badge.textContent;
  },
});
jobActivityPanel = createJobActivityPanel({ document,
  read: (options) => controller.readJobActivity(options) });
livePresence = createLivePresence({ document, getVoiceLevel: () => voiceControls?.getLevel() ?? 0,
  beforeManualPlayback: () => voiceControls?.cancel() });
voiceControls = createLiveVoiceControls({ document, request: controller.voiceRequest,
  beforeVoice: () => livePresence.clear(), onVoiceState(state) {
    if (["recording", "synthesizing", "starting_audio", "playing"].includes(state.status)) livePresence.clear();
    livePresence.setConversationState(state.status);
  } });
function clearArchive() {
  archiveEpoch++; activeArchive = historyCursor = null;
  archiveHasRows = false;
  agentContextReady = true; selectedAgent = null;
  clearProjection(); chatView.clear(); historyPanel?.setOlderAvailable(false);
  if (node("live-agent-target")) {
    node("live-agent-target").hidden = true; node("live-agent-target").textContent = "";
  }
}
function displayAgent(agent) {
  selectedAgent = agent; agentContextReady = true;
  const target = node("live-agent-target");
  target.hidden = agent === null;
  const label = agent && agentModelLabel(agentModels, agentModel(agentModels, agent));
  target.textContent = agent ? `${agent.name}${agent.status === "paused" ? " · agente pausado" : ""} · ${label ?? "Modelo indisponível"}` : "";
}
async function historyUi(action) {
  historyLoads++; render(controller.getState());
  try { return await action(); }
  finally {
    historyLoads--; render(controller.getState());
    // A history operation also validates/hydrates between its HTTP reads.
    // Defer profile auto-load until that complete operation relinquishes UI.
    if (node("live-shell").dataset.agentProfilesEnabled === "true")
      setTimeout(() => { if (!pageRetiring) render(controller.getState()); }, 0);
  }
}
// The first successful POST can create the workspace's selection. Bind it
// without rehydrating the live answer or erasing a draft typed while waiting.
async function bindNewConversation(id, completed, { signal }) {
  const epoch = archiveEpoch;
  agentContextReady = false;
  clearConsents();
  await historyUi(async () => {
    if (!id || activeArchive !== null || selectedAgent) throw new Error("invalid_response");
    const context = await controller.readAgentContext({ signal });
    if (context.agent !== null || context.conversation_id !== id) throw new Error("invalid_response");
    const page = await controller.readConversationTurns(id, { signal });
    const current = controller.getState();
    if (signal.aborted || pageRetiring || archiveEpoch !== epoch || current.status !== "completed" ||
        current.sessionRef !== completed.sessionRef || current.ticket !== completed.ticket ||
        !page.turns.some(row => row.request_ref === completed.ticket &&
          row.schema_version === completed.resultSchema && sameResult(row.result, completed.result))) {
      throw new Error("invalid_response");
    }
    activeArchive = id;
    agentContextReady = true;
  });
}
async function loadArchive(id, { signal }, prepend = false) {
  const binding = controller.getState().sessionRef;
  if (!binding || ["connecting", "submitting", "waiting"].includes(controller.getState().status)) throw new Error("request_busy");
  if (!prepend) {
    clearArchive(); activeArchive = id; submissionChoice = null; submissionFocusIntent = false;
    if (node("live-shell").dataset.agentProfilesEnabled === "true") agentContextReady = false;
    node("live-query").value = ""; clearConsents(); voiceControls.clear(); livePresence.clear();
  } else if (activeArchive !== id || !historyCursor) throw new Error("invalid_response");
  const epoch = archiveEpoch, before = prepend ? historyCursor : null;
  const current = () => !signal?.aborted && epoch === archiveEpoch && activeArchive === id &&
    controller.getState().sessionRef === binding;
  return historyUi(async () => {
    const page = await controller.readConversationTurns(id, { before, signal });
    if (!current()) throw new Error("wait_stopped");
    if (node("live-shell").dataset.agentProfilesEnabled === "true") {
      const context = await controller.readAgentContext({ signal });
      if (!current() || context.conversation_id !== id) throw new Error("wait_stopped");
      displayAgent(context.agent);
    }
    const rows = await Promise.all(page.turns.map(async row => {
      const value = row.result;
      const projector = ["completed", "partial"].includes(value.dialogue_tools_status) ?
        (result) => projectDialogueToolsResult(result, row.schema_version) :
        value.dialogue_status === "completed" ? projectDialogueResult :
        value.conversation_status === "completed" ? projectConversationResult :
        value.generative_status === "accepted" ? projectGenerativeResult : null;
      let projection = null;
      try { if (projector) projection = await projector(value); } catch { /* Keep canonical fallback. */ }
      return { ...row, projection };
    }));
    if (!current()) throw new Error("wait_stopped");
    chatView.hydrate(rows, binding, { prepend });
    archiveHasRows = archiveHasRows || rows.length > 0;
    historyCursor = page.next_cursor; historyPanel.setOlderAvailable(historyCursor !== null);
    chatPresence.update(node("live-shell").dataset.chat === "active");
  });
}
if (node("live-shell").dataset.historyEnabled === "true") historyPanel = createConversationHistoryPanel({ document,
  readPreviews: liveEvents ? options => controller.readConversationPreviews(options) : null,
  readList: options => historyUi(() => controller.readConversationList(options)),
  createConversation: options => historyUi(async () => {
    groupPanel?.close();
    const selected = await controller.createConversation(options);
    controller.clearConversationView(); return selected;
  }),
  selectConversation: (id, options) => historyUi(async () => {
    groupPanel?.close();
    const selected = await controller.selectConversation(id, options);
    controller.clearConversationView(); return selected;
  }),
  onSelect: (id, options) => loadArchive(id, options),
  onOlder: (id, options) => loadArchive(id, options, true), onClear: clearArchive,
});
if (node("live-shell").dataset.agentProfilesEnabled === "true") agentPanel = createAgentProfilesPanel({ document,
  enabled: true, refreshDestinations: agentReportsEnabled(),
  nativeAccounts: node("live-shell").dataset.nativeAccounts === "true",
  accountRequest: controller.nativeAccountRequest,
  onModels(models, destinations) {
    if (!selectedAgent && studioLabel(models) !== studioLabel(agentModels)) clearConsents();
    agentModels = models;
    agentDestinations = destinations;
    if (selectedAgent && agentContextReady) displayAgent(selectedAgent);
    queueMicrotask(() => { if (!pageRetiring) render(controller.getState()); });
  },
  request: async (path, options) => {
    agentLoads++; render(controller.getState());
    try {
      const value = await controller.agentProfilesRequest(path, options);
      if (options.method === "POST" && path.endsWith("/status") && selectedAgent) {
        // Never consume the unvalidated roster before the panel validates it.
        // Reconcile selected affinity through the separately typed controller.
        agentContextReady = false;
        const context = await controller.readAgentContext({ signal: options.signal });
        displayAgent(context.agent);
      }
      return value;
    }
    finally { agentLoads--; render(controller.getState()); }
  },
  onConversation: async (_selection, { signal }) => {
    if (signal.aborted) throw new Error("wait_stopped");
    groupPanel?.close();
    clearArchive(); agentContextReady = false;
    node("live-query").value = "";
    controller.clearConversationView(); clearConsents(); voiceControls.clear(); livePresence.clear();
    const restored = await historyPanel.refresh();
    render(controller.getState());
    if (restored.status !== "ready" || !agentContextReady) throw new Error("invalid_response");
    if (signal.aborted) throw new Error("wait_stopped");
    node("live-query").focus?.({ preventScroll: true });
  },
  onGroup: id => groupPanel?.open(id),
});
if (node("live-shell").dataset.agentProfilesEnabled === "true") groupPanel = createGroupChatPanel({ document,
  enabled: true, request: controller.groupChatRequest,
  sendReceipts, adaptiveGroups,
  onBusy(value) {
    groupBusy = value;
    if (!pageRetiring) render(controller.getState());
  },
  onVisibility(id) {
    groupOpen = id !== null;
    node("live-shell").dataset.groupChat = groupOpen ? "active" : "inactive";
    node("live-skip")?.setAttribute("href", groupOpen ? "#live-group-chat-query" : "#live-query");
    if (groupOpen && !pageRetiring) window.scrollTo?.({ top: 0, behavior: "auto" });
    clearConsents(); voiceControls.clear(); livePresence.clear();
    if (groupOpen) node("live-query").value = "";
    if (!pageRetiring) render(controller.getState());
  },
});
render(controller.getState());
function rememberCanonicalIntent(event) {
  if (event.type === "keydown" && !["Enter", " ", "Spacebar"].includes(event.key)) return;
  if (choiceMatches(controller.getState())) canonicalChoice.manualOpen = !node("live-canonical-details").open;
}
node("live-canonical-summary").addEventListener("click", rememberCanonicalIntent);
node("live-canonical-summary").addEventListener("keydown", rememberCanonicalIntent);
document.addEventListener?.("focusin", (event) => {
  if (pairingFocusIntent && event.target !== pairingFocusIntent && event.target !== document.body) pairingFocusIntent = null;
  if (![node("live-query"), node("live-send"), document.body].includes(event.target)) submissionFocusIntent = false;
});
document.addEventListener?.("pointerdown", (event) => {
  if (pairingFocusIntent && !node("live-pairing-details").contains?.(event.target)) pairingFocusIntent = null;
  if (![node("live-query"), node("live-send")].includes(event.target)) submissionFocusIntent = false;
});
node("live-pair-form").addEventListener("submit", async (event) => {
  event.preventDefault(); const secret = node("live-secret").value;
  const active = document.activeElement;
  pairingFocusIntent = active && active !== node("live-pairing-summary") &&
    node("live-pairing-details").contains?.(active) ? active : null;
  node("live-secret").value = ""; await controller.pair(secret); pairingFocusIntent = null;
});
node("live-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (historyLoads > 0 || agentLoads > 0 || groupBusy || groupOpen || agentBlocked() || ["connecting", "submitting", "waiting"].includes(controller.getState().status)) {
    clearConsents();
    return;
  }
  canonicalChoice = null; clearProjection(); const consent = node("live-generative-consent").checked === true;
  const conversation = node("live-conversation-consent").checked === true;
  const dialogue = node("live-dialogue-consent")?.checked === true;
  const allReports = node("live-all-reports-consent")?.checked === true;
  if (consentIds.some(id => node(id)?.checked && node(id).disabled)) {
    clearConsents();
    node("live-notice").textContent = "Modo indisponível. Confira a seleção. Nada foi enviado.";
    return;
  }
  clearConsents();
  if (selectedAgent && !dialogue && !allReports) {
    node("live-notice").textContent = "Autorize a conversa com o modelo deste agente para enviar a pergunta. Nada foi enviado.";
    return;
  }
  if ([consent, conversation, dialogue, allReports].filter(Boolean).length > 1 ||
    (allReports && (!canRequireReports() || node("live-all-reports-consent").disabled))) {
    node("live-notice").textContent = "Escolha somente uma opção de análise ou conversa para esta pergunta. Nada foi enviado.";
    return;
  }
  const query = node("live-query").value;
  if (!node("live-send").disabled) {
    submissionChoice = { query, session: controller.getState().sessionRef, ticket: null };
    submissionFocusIntent = [node("live-query"), node("live-send")].includes(document.activeElement);
  }
  chatView.stage(query);
  const previousSession = controller.getState().sessionRef;
  if (allReports) await controller.submitDialogue(query, { consent: true, coverage: "all_authorized" });
  else if (dialogue) await controller.submitDialogue(query, { consent: true });
  else if (conversation) await controller.submitConversation(query, { consent: true });
  else if (consent) await controller.submitGenerative(query, { consent: true });
  else await controller.submit(query);
  const next = controller.getState();
  if (next.status === "completed" && next.sessionRef === previousSession && next.result?.query === query &&
    submissionFocusIntent && [node("live-query"), node("live-send"), document.body].includes(document.activeElement)) {
    node("live-query").focus?.({ preventScroll: true });
  }
  submissionFocusIntent = false;
});
function clearAgentCoverage() {
  const option = node("live-all-reports-consent");
  if (selectedAgent && option) option.checked = false;
}
node("live-query").addEventListener("input", () => {
  clearAgentCoverage();
  updateQueryMetrics();
  updateModeBadge();
});
// Copying a transcript or a prepared prompt does not emit a native input event.
node("live-voice-apply")?.addEventListener("click", clearAgentCoverage);
node("live-query").addEventListener("keydown", (event) => {
  if (!node("live-query").disabled && (sendsOnEnter(event) || sendsOnShortcut(event))) {
    event.preventDefault(); node("live-form").requestSubmit?.();
  }
});
for (const selected of consentIds) {
  node(selected)?.addEventListener("change", () => {
    if (node(selected).checked) for (const other of consentIds) {
      if (other !== selected && node(other)) node(other).checked = false;
    }
    updateModeBadge();
  });
}
node("live-refresh").addEventListener("click", () => controller.initialize());
node("live-recover").addEventListener("click", () => controller.recover());
node("live-stop").addEventListener("click", () => { voiceControls.cancel(); return controller.stopWaiting(); });
node("live-cancel-core")?.addEventListener("click", async () => {
  const { ticket, sessionRef } = controller.getState();
  if (!ticket || !sessionRef) return;
  voiceControls.cancel();
  const after = await controller.cancelTicket();
  if (after.ticket === ticket && after.sessionRef === sessionRef && after.status === "stopped") {
    node("live-notice").textContent = "A espera parou. Cancelamento não confirmado. Consulte o resultado antes de reenviar.";
  }
});
node("live-disconnect").addEventListener("click", () => {
  windowReview?.setSession(null);
  livePresence.clear();
  voiceControls.clear();
  chatView.clear();
  chatPresence.clear();
  submissionChoice = null; submissionFocusIntent = false;
  pairingFocusIntent = null; canonicalChoice = null; clearProjection();
  node("live-secret").value = ""; node("live-query").value = ""; node("live-generative-consent").checked = false;
  node("live-conversation-consent").checked = false;
  clearConsents();
  return controller.disconnect();
});
for (const button of document.querySelectorAll("[data-prompt]")) {
  button.addEventListener("click", () => {
    if (node("live-query").disabled) return;
    const field = node("live-query");
    if (field.value && !Array.from(document.querySelectorAll("[data-prompt]")).some(item => item.dataset.prompt === field.value)) {
      field.focus(); return;
    }
    clearConsents();
    field.value = button.dataset.prompt;
    field.dispatchEvent?.(new Event("input", { bubbles:true }));
    field.focus();
  });
}
// Briefing is a preparation shortcut only. It never dispatches or grants consent.
for (const [id, prompt] of [
  ["live-briefing-compare", "Compare os relatórios de documentação e observabilidade do piloto."],
  ["live-briefing-review", "Revise a documentação, o painel de telemetria e o relatório de baseline do piloto."],
]) {
  node(id).addEventListener("click", () => {
    if (node("live-query").disabled) return;
    clearAgentCoverage();
    const field = node("live-query");
    if (!field.value) {
      clearConsents();
      field.value = prompt;
      field.dispatchEvent?.(new Event("input", { bubbles:true }));
    }
    field.focus();
  });
}
node("live-briefing-settings").addEventListener("click", () => {
  node("live-pairing-details").open = true;
  node("live-pairing-summary").focus();
});
window.addEventListener("pagehide", (event) => {
  windowReview?.setSession(null);
  if (event.persisted !== true) windowReview?.dispose();
  pageRetiring = true; syncWaitTimer(false); showExpiry(false); groupPanel?.pageHide();
  capabilityRequest?.abort(); capabilityRequest = null; capabilityKey = null; hostModes = null;
  if (event.persisted !== true) groupPanel?.dispose();
  agentPanel?.pageHide();
  if (event.persisted !== true) agentPanel?.dispose();
  historyPanel?.pageHide(); clearArchive();
  if (event.persisted !== true) historyPanel?.dispose();
  chatView.clear();
  chatPresence.clear();
  submissionChoice = null; submissionFocusIntent = false;
  voiceControls.pageHide();
  if (event.persisted !== true) voiceControls.dispose();
  livePresence.pageHide();
  if (event.persisted !== true) livePresence.dispose();
  pairingFocusIntent = null; canonicalChoice = null; clearProjection();
  node("live-secret").value = ""; node("live-query").value = ""; node("live-generative-consent").checked = false;
  clearConsents(); controller.pageHide();
});
window.addEventListener("pageshow", (event) => {
  if (event.persisted === true) { pageRetiring = false; livePresence.refresh(); voiceControls.refresh(); controller.restoreSession(); }
});
// Local view only: keep the actual controls, session and particle canvas.
function installWorkspace() {
  const rail = node("studio-rail"), filter = node("studio-filter"), shell = node("live-shell");
  if (!rail || !filter || !shell || !window.matchMedia || !window.MutationObserver) return;
  const small = window.matchMedia("(max-width: 860px)");
  const toggle = node("studio-toggle"), board = node("studio-board"), talk = node("studio-talk");
  const session = node("live-session");
  windowReview = createWindowReview({
    document, host: window, createWindowFocus, createLiveWindowVoice, request: controller.voiceRequest,
    interruptVoice() { voiceControls.cancel(); livePresence.clear(); },
    conversationCapturing: () => ["requesting_microphone", "recording", "capture_ready", "transcribing"]
      .includes(node("live-voice-status").dataset.phase),
  });
  node("studio-state").replaceWith(session);
  const body = document.createElement("div");
  body.className = "orbit-main";
  for (const item of [...shell.children]) if (item !== rail) body.append(item);
  shell.append(body);
  const motion = node("live-motion");
  const motionLabel = () => { motion.title = motion.textContent; };
  new MutationObserver(motionLabel).observe(motion, { childList:true });
  motionLabel();
  node("studio-toggle").after(motion);
  const historySection = node("live-history");
  const agentStatus = node("live-agents-status"), historyStatus = node("live-history-status");
  for (const status of [agentStatus,historyStatus]) {
    const quiet = () => { status.classList.toggle("orbit-quiet", ["Nenhum envio automático.", "Histórico local disponível."].includes(status.textContent)); };
    new MutationObserver(quiet).observe(status,{childList:true});
    quiet();
  }
  historySection.querySelector(".history-heading").after(node("live-history-title"));
  node("live-history-title").textContent = "Histórico";
  node("live-history-details").querySelector("summary").textContent = "Conversas recentes";
  const more = node("studio-options");
  const form = node("live-form");
  const metrics = form.querySelector(".composer-status-pills");
  if (metrics) form.querySelector(".composer-dock").prepend(metrics);
  const picker = node("live-engine-picker");
  const engines = document.createElement("details");
  const title = document.createElement("summary");
  title.textContent = "Agente e motor";
  engines.id = "studio-engines";
  engines.append(title, picker);
  const tools = document.createElement("div");
  tools.className = "studio-tools";
  const voice = node("studio-voice");
  const activity = node("live-voice-status");
  const voiceActions = node("live-mic-finish").parentElement;
  const actionHome = document.createComment("voice actions");
  voiceActions.before(actionHome);
  const syncVoiceActions = () => {
    const recording = ["requesting_microphone", "recording", "capture_ready", "transcribing"].includes(activity.dataset.phase);
    if (recording && voice.contains(voiceActions)) {
      activity.after(voiceActions);
    } else if (!recording && !voice.contains(voiceActions)) {
      actionHome.after(voiceActions);
    }
  };
  new MutationObserver(syncVoiceActions).observe(activity, { attributes:true, attributeFilter:["data-phase"] });
  syncVoiceActions();
  voice.querySelector("summary").after(node("live-voice-enable"));
  tools.append(engines, more, voice);
  // Preserve form ownership and explicit consent for every mode.
  form.append(tools);
  const permissions = form.querySelector(".composer-safety");
  const modes = document.createElement("div");
  modes.className = "orbit-modes consent-cards";
  modes.setAttribute("role", "group");
  modes.setAttribute("aria-label", "Autorização só para esta mensagem. Marque uma opção ou desmarque para cancelar.");
  permissions.prepend(modes);
  for (const id of ["dialogue", "conversation", "generative"]) {
    modes.append(node("live-" + id + "-consent").closest("label"));
  }
  const inputRow = form.querySelector(".command-input-row");
  const routeLabel = document.createElement("span");
  routeLabel.className = "lumen-route";
  const fullLabel = node("live-dialogue-label");
  fullLabel.after(routeLabel);
  const updateRoute = () => {
    const name = currentEngine();
    routeLabel.textContent = name ? "Chat · " + name : "Motor indisponível";
    routeLabel.title = fullLabel.textContent;
    routeLabel.setAttribute("aria-hidden", "true");
  };
  new MutationObserver(updateRoute).observe(fullLabel, {childList:true});
  updateRoute();
  const permissionTitle = document.createElement("span");
  permissionTitle.className = "lumen-permission-title";
  permissionTitle.textContent = "Autorizar nesta mensagem";
  modes.prepend(permissionTitle);
  inputRow.insertBefore(tools, node("live-send"));
  const icon = (parent, path) => {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    const glyph = document.createElementNS(svg.namespaceURI, "path");
    svg.setAttribute("viewBox","0 0 24 24");
    svg.setAttribute("aria-hidden","true");
    glyph.setAttribute("d",path);
    svg.append(glyph); parent.prepend(svg);
  };
  icon(title,"M4 20v-1a6 6 0 0 1 12 0v1M14 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0M19 5v6m-3-3h6");
  icon(more.querySelector("summary"),"M3 6h7l2 2h9v12H3zM3 10h18");
  icon(voice.querySelector("summary"),"M3 10v4m4-8v12m5-15v18m5-14v10m4-7v4");
  icon(permissionTitle,"M12 3l8 3v6c0 4-3 7-8 10-5-3-8-6-8-10V6zM9 12l2 2 4-4");
  const prompts = body.querySelectorAll(".suggestions button");
  if (prompts.length === 2) {
    icon(prompts[0],"M3 5h7v14H3zM14 5h7v14h-7zM6 9h1M17 9h1M6 13h1M17 13h1");
    icon(prompts[1],"M5 3h10l4 4v13H5zM14 3v5h5M8 12h8M8 16h6");
  }
  const scope = document.createElement("button");
  scope.type = "button";
  scope.className = "orbit-scope";
  scope.textContent = "Uso dos dados";
  scope.setAttribute("aria-controls","live-generative-help live-conversation-help");
  scope.setAttribute("aria-expanded","false");
  scope.addEventListener("click", () => {
    const open = permissions.classList.toggle("explain-all");
    scope.setAttribute("aria-expanded", String(open));
  });
  node("live-query-help").append(" ",scope);
  const query = node("live-query");
  query.placeholder = "O que você tem em mente?";
  const groupQuery = node("live-group-chat-query");
  const draftWarning = document.createElement("p");
  draftWarning.id = "lumen-draft-warning";
  draftWarning.setAttribute("role", "alert");
  draftWarning.hidden = true;
  const clearWarning = () => { draftWarning.hidden = true; };
  for (const field of [query, groupQuery]) field.addEventListener("input", clearWarning);
  // A selection silently clears the editor after the host confirms it.
  // Intercept only navigation, before either the POST or the local switch.
  const transitions = [
    "#live-history-new", ".history-conversation", "#live-agents-list > li > button",
    "#live-groups-list > li > button", "#live-group-chat-close", "#live-engine-open",
  ].join(",");
  shell.addEventListener("click", event => {
    if (!event.target.closest(transitions)) return;
    const field = groupOpen ? groupQuery : query;
    if (!field.value) { clearWarning(); return; }
    event.preventDefault();
    event.stopImmediatePropagation();
    if (small.matches) setRail(false);
    if (field === query) form.before(draftWarning);
    else groupQuery.before(draftWarning);
    draftWarning.textContent = "Rascunho preservado. Antes de trocar de conversa, envie o texto ou copie e limpe o campo.";
    draftWarning.hidden = false;
    field.focus();
    draftWarning.scrollIntoView({ block:"center" });
  }, true);
  form.addEventListener("submit", clearWarning);
  window.addEventListener("pagehide", clearWarning);
  function markCurrentAgent() {
    if (groupOpen && shell.dataset.view === "board") view(false);
    for (const item of rail.querySelectorAll(".agent-profile-card")) {
      if (!groupOpen && selectedAgent && item.dataset.agentId === selectedAgent.agent_id)
        item.setAttribute("aria-current", "true");
      else item.removeAttribute("aria-current");
    }
  }
  const selection = new MutationObserver(markCurrentAgent);
  selection.observe(node("live-agent-target"), { childList:true, attributes:true, attributeFilter:["hidden"] });
  selection.observe(node("live-agents-list"), { childList:true });
  selection.observe(shell, { attributes:true, attributeFilter:["data-group-chat"] });
  markCurrentAgent();
  const suggestions = body.querySelector(".suggestions");
  function syncDraft() { suggestions.hidden = !!query.value || query.disabled; }
  query.addEventListener("input", syncDraft);
  new MutationObserver(syncDraft).observe(query, { attributes:true, attributeFilter:["disabled"] });
  syncDraft();
  node("live-voice-status").before(suggestions);
  node("live-voice-status").classList.add("orbit-mic");
  const notice = node("live-notice");
  const reduceRepetition = () => {
    notice.classList.toggle("orbit-quiet", notice.textContent === "Core local conectado. Pronto para um pedido.");
  };
  new MutationObserver(reduceRepetition).observe(notice, {childList:true});
  reduceRepetition();
  const receipt = document.createElement("details"), receiptTitle = document.createElement("summary");
  const recover = node("live-recover"), ticket = node("live-ticket"), result = node("live-result");
  const recoverSlot = document.createComment("recover"), ticketSlot = document.createComment("ticket");
  recover.before(recoverSlot);
  ticket.before(ticketSlot);
  receipt.id = "studio-receipt";
  receiptTitle.textContent = "Ticket e recuperação";
  receipt.append(receiptTitle);
  ticket.after(receipt);
  function syncReceipt() {
    const complete = !result.hidden && node("live-stop").disabled;
    if (complete && !receipt.contains(recover)) {
      receipt.append(ticket, recover);
    } else if (!complete && receipt.contains(recover)) {
      recoverSlot.after(recover);
      ticketSlot.after(ticket);
      receipt.open = false;
    }
    receipt.hidden = !complete;
  }
  new MutationObserver(syncReceipt).observe(result, { attributes:true, attributeFilter:["hidden"] });
  syncReceipt();
  const anchor = document.createComment("notice");
  notice.before(anchor);
  function syncSession() {
    clearWarning();
    if (shell.dataset.paired === "true") anchor.after(notice);
    else node("live-pairing-details").before(notice);
  }
  syncSession();
  const extras = [
    ["live-all-reports-consent", "Todos os relatórios"],
    ["live-auto-speak", "Fala automática"],
  ];
  for (const [id, caption] of extras) {
    const badge = document.createElement("label");
    badge.htmlFor = id;
    badge.className = "studio-badge";
    badge.textContent = caption + " ×";
    badge.title = "Desmarcar " + caption.toLowerCase();
    permissions.append(badge);
  }
  for (const panel of [engines, more, voice]) {
    panel.addEventListener("toggle", () => {
      if (panel.open) for (const other of [engines, more, voice]) if (other !== panel) other.open = false;
    });
  }
  node("live-mic-start").addEventListener("click", () => { voice.open = true; });
  const history = node("live-history-details");
  history.open = true;
  function setRail(open) {
    open = open && shell.dataset.paired === "true";
    shell.dataset.rail = open ? "open" : "closed";
    toggle.setAttribute("aria-expanded", String(open));
    rail.inert = !open;
    body.inert = open && small.matches;
  }
  let restoreRail = false;
  function view(dashboard) {
    if (dashboard && shell.dataset.view !== "board") restoreRail = !rail.inert;
    if (dashboard) setRail(false);
    else if (shell.dataset.view === "board") setRail(restoreRail && !small.matches);
    shell.dataset.view = dashboard ? "board" : "talk";
    board.setAttribute("aria-pressed", String(dashboard));
    talk.setAttribute("aria-pressed", String(!dashboard));
    if (small.matches) setRail(false);
    window.scrollTo({ top: 0 });
  }
  board.addEventListener("click", () => view(true));
  talk.addEventListener("click", () => view(false));
  const closeRail = () => { setRail(false); toggle.focus(); };
  toggle.addEventListener("click", () => {
    setRail(rail.inert);
    if (!rail.inert && small.matches) node("studio-close").focus();
  });
  node("studio-close").addEventListener("click", closeRail);
  small.addEventListener("change", () => setRail(!small.matches && shell.dataset.view !== "board"));
  rail.addEventListener("click", event => {
    if (!small.matches) return;
    if (event.target.closest("a, .history-conversation, #live-history-new, #live-groups-list > li > button, #live-agents-list > li > button"))
      setRail(false);
  });
  const normalize = value => value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  function search() {
    const term = normalize(filter.value.trim());
    if (term) history.open = true;
    let count = 0;
    for (const row of rail.querySelectorAll(".history-list > li")) {
      row.hidden = !!term && !normalize(row.textContent).includes(term);
      if (!row.hidden) count++;
    }
    node("studio-none").hidden = !term || count > 0;
  }
  filter.addEventListener("input", search);
  search();
  const lists = new MutationObserver(search);
  for (const item of rail.querySelectorAll(".history-list")) lists.observe(item, { childList: true, subtree: true });
  const reset = () => { filter.value = ""; search(); };
  window.addEventListener("pagehide", reset);
  let paired = shell.dataset.paired;
  // One set of settings controls: inline pairing before login, modal drawer afterwards.
  const settings = node("live-settings"), closeSettings = node("live-settings-close");
  const drawer = document.createElement("dialog");
  drawer.id = "live-settings-drawer";
  drawer.setAttribute("aria-labelledby", "live-settings-title");
  settings.after(drawer);
  function syncSettings() {
    closeSettings.hidden = paired !== "true";
    if (paired === "true") drawer.append(settings);
    else {
      drawer.close();
      drawer.before(settings);
    }
  }
  syncSettings();
  for (const link of shell.querySelectorAll('a[href="#live-settings"]')) {
    link.setAttribute("aria-controls", "live-settings");
    link.addEventListener("click", event => {
      if (paired !== "true") return;
      event.preventDefault();
      if (small.matches && !rail.inert) closeRail();
      drawer.showModal();
      closeSettings.focus();
    });
  }
  closeSettings.addEventListener("click", () => drawer.close());
  drawer.addEventListener("click", event => {
    if (event.target === drawer && event.clientX < drawer.getBoundingClientRect().left) drawer.close();
  });
  window.addEventListener("pagehide", () => drawer.close());
  new MutationObserver(() => {
    if (paired === shell.dataset.paired) return;
    paired = shell.dataset.paired;
    syncSettings();
    if (shell.dataset.paired !== "true") reset();
    syncSession();
    setRail(!small.matches && shell.dataset.view !== "board");
  }).observe(shell, { attributes: true, attributeFilter: ["data-paired"] });
  document.addEventListener("keydown", event => {
    if (event.isComposing || event.defaultPrevented || drawer.open || node("live-window-dialog").open) return;
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k" && shell.dataset.paired === "true") {
      event.preventDefault(); setRail(true); history.open = true; filter.focus(); filter.select();
    } else if (event.key === "Escape" && !rail.inert) {
      if (filter.value) reset();
      else if (small.matches) closeRail();
    }
  });
  setRail(!small.matches);
  view(false);
}
installWorkspace();
void controller.restoreSession();
