import { createLiveController, LIVE_SESSION_LABEL } from "./live-controller.mjs";
import { projectGenerativeResult } from "./live-generative-projection.mjs";
import { projectConversationResult } from "./live-conversation-projection.mjs";
import { projectDialogueResult } from "./live-dialogue-projection.mjs";
import { projectDialogueToolsResult } from "./live-dialogue-tools-projection.mjs";
import { createJobActivityPanel } from "./live-job-activity.mjs";
import { createLivePresence } from "./live-presence.mjs";
import { createLiveVoiceControls } from "./live-voice-controls.mjs";
import { createLiveChatView, sendsOnEnter, sendsOnShortcut } from "./live-chat-view.mjs";
import { createChatPresence } from "./live-chat-presence.mjs";
import { createConversationHistoryPanel } from "./live-conversation-history.mjs";
import { createAgentProfilesPanel } from "./live-agent-profiles.mjs";
import { createGroupChatPanel } from "./live-group-chat.mjs";

const node = (id) => document.getElementById(id);
const consentIds = ["live-generative-consent", "live-conversation-consent", "live-dialogue-consent"];
const modeLabels = {
  "live-dialogue-consent": "Modo: Codex · conversa",
  "live-conversation-consent": "Modo: Codex · relatórios",
  "live-generative-consent": "Modo: Complemento generativo",
};
function updateModeBadge() {
  const badge = node("live-mode-badge");
  if (!badge) return;
  const active = consentIds.find((id) => node(id)?.checked === true);
  badge.textContent = active ? modeLabels[active] : "Modo: Core local (padrão)";
  badge.dataset.mode = active ? active.replace("live-", "").replace("-consent", "") : "native";
}
function updateQueryMetrics() {
  const counter = node("live-query-count");
  if (!counter) return;
  const length = Array.from(node("live-query")?.value ?? "").length;
  counter.textContent = `${length.toLocaleString("pt-BR")} / 4.000`;
  counter.dataset.level = length > 4000 ? "error" : length >= 3600 ? "warning" : "normal";
}
const clearConsents = () => {
  for (const id of consentIds) { if (node(id)) node(id).checked = false; }
  updateModeBadge();
};
let projectionEpoch = 0, projectionContext = null;
let lastPaired = false, lastSessionRef = null, canonicalChoice = null, pairingFocusIntent = null;
let waitStartedAt = null, waitTimer = null, expiryCheckTimer = null;
const serverCapabilitiesKnown = node("live-shell")?.dataset.capabilitiesKnown === "true";
const phaseLabels = {
  queued: "Na fila do Core…",
  governance_and_core: "Processando no Core…",
  verifying_readback: "Verificando memória canônica…",
};
let stageCollapsed = Boolean(globalThis.window?.matchMedia?.("(max-width: 760px)")?.matches);
let safetyExpanded = false, modePanelOpen = false;
let activeView = "chat", sidebarOpen = false, sidebarCollapsed = false, settingsOpen = false;
function isDesktopShell() {
  return Boolean(globalThis.window?.matchMedia?.("(min-width: 1024px)")?.matches);
}
function syncStageToggle() {
  const shell = node("live-shell"), toggle = node("live-stage-toggle");
  if (shell) shell.dataset.stageCollapsed = String(stageCollapsed);
  if (toggle) {
    toggle.setAttribute("aria-expanded", String(!stageCollapsed));
    toggle.textContent = stageCollapsed ? "Mostrar painéis" : "Recolher painéis";
  }
}
function syncSafetyToggle() {
  const safety = node("live-composer-safety"), toggle = node("live-safety-toggle"), modeToggle = node("live-mode-toggle");
  if (safety) {
    safety.dataset.expanded = String(safetyExpanded);
    safety.dataset.panelOpen = String(modePanelOpen || safetyExpanded);
  }
  if (toggle) {
    toggle.setAttribute("aria-expanded", String(safetyExpanded));
    toggle.textContent = safetyExpanded ? "Ocultar detalhes" : "Uso dos dados";
  }
  if (modeToggle) {
    const open = modePanelOpen || safetyExpanded;
    modeToggle.setAttribute("aria-expanded", String(open));
    modeToggle.textContent = open ? "Modo e autorizações ▴" : "Modo e autorizações ▾";
  }
}
function syncShellChrome(paired) {
  const shell = node("live-shell");
  if (!shell) return;
  shell.dataset.view = activeView;
  shell.dataset.sidebarOpen = String(sidebarOpen);
  shell.dataset.sidebarCollapsed = String(sidebarCollapsed);
  shell.dataset.settingsOpen = String(paired && settingsOpen);
  node("live-tab-chat")?.setAttribute("aria-selected", String(activeView === "chat"));
  node("live-tab-panel")?.setAttribute("aria-selected", String(activeView === "panel"));
  const sidebarToggle = node("live-sidebar-toggle");
  if (sidebarToggle) sidebarToggle.setAttribute("aria-expanded", String(isDesktopShell() ? !sidebarCollapsed : sidebarOpen));
  const sidebarBackdrop = node("live-sidebar-backdrop");
  if (sidebarBackdrop) sidebarBackdrop.hidden = !sidebarOpen;
  const settingsBackdrop = node("live-settings-backdrop");
  if (settingsBackdrop) settingsBackdrop.hidden = !(paired && settingsOpen);
  const settingsOpenBtn = node("live-settings-open");
  if (settingsOpenBtn) settingsOpenBtn.setAttribute("aria-expanded", String(paired && settingsOpen));
  const sidebarSession = node("live-sidebar-session");
  if (sidebarSession) sidebarSession.textContent = paired ? "Sessão local pareada" : "Sessão não pareada";
}
function updatePhaseBadge(phase) {
  const badge = node("live-phase-badge");
  if (!badge) return;
  const label = phase && phaseLabels[phase] ? phaseLabels[phase] : "";
  badge.hidden = !label;
  badge.textContent = label;
}
function clearUnavailableCards() {
  for (const id of ["live-dialogue-card", "live-conversation-card", "live-generative-card"]) {
    const card = node(id);
    if (card?.dataset) delete card.dataset.unavailable;
  }
}
function syncExpiryNotice(paired) {
  const badge = node("live-session-expiry");
  if (!paired || pageRetiring) {
    if (expiryCheckTimer !== null) { clearInterval(expiryCheckTimer); expiryCheckTimer = null; }
    if (badge) { badge.hidden = true; badge.textContent = ""; }
    return;
  }
  const update = () => {
    const exp = controller.getExpiresAt?.() ?? 0;
    if (!exp || !badge || pageRetiring) return;
    const remaining = Math.max(0, Math.ceil((exp - Date.now()) / 1000));
    if (remaining > 0 && remaining <= 120) {
      const mins = Math.ceil(remaining / 60);
      badge.hidden = false;
      badge.textContent = mins <= 1 ? "Sessão expira em < 1 min" : `Sessão expira em ~${mins} min`;
    } else {
      badge.hidden = true; badge.textContent = "";
    }
  };
  update();
  if (expiryCheckTimer === null && badge) {
    expiryCheckTimer = setInterval(update, 15000);
    expiryCheckTimer.unref?.();
  }
}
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
let historyPanel = null, historyLoads = 0, archiveEpoch = 0, activeArchive = null, historyCursor = null;
let archiveHasRows = false;
let refreshedHistoryTicket = null;
let agentPanel = null, agentLoads = 0;
let agentContextReady = true, selectedAgent = null;
let groupPanel = null, groupBusy = false, groupOpen = false, pageRetiring = false;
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
    state.result.dialogue_tools_status !== "completed" &&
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
  const dialogueTools = state.result?.dialogue_tools_status === "completed";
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
      latest.result?.query === context.query && latest.result.response_text === context.final &&
      Object.keys(snapshot).length === Object.keys(latest.result).length &&
      Object.keys(snapshot).every((field) => latest.result[field] === snapshot[field]);
  };
  void Promise.resolve().then(() => current() ? (dialogueTools ? projectDialogueToolsResult(snapshot) : dialogue ? projectDialogueResult(snapshot) : conversation ?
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
        dialogue || dialogueTools ? "Resposta com transporte Codex nativo declarado; não comprova verdade ou qualidade geral." :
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
const messages = {
  invalid_response: "Resposta incompatível recusada. O conteúdo anterior foi removido.",
  network_error: "A conexão falhou. Não houve reenvio automático. Consulte o mesmo ticket, se disponível.",
  session_expired: "A sessão local expirou. Pareie novamente.",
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
  session_refused: "Sessão local ausente ou expirada. Pareie novamente.",
  csrf_refused: "A sessão não pôde ser validada. Pareie novamente.",
  pairing_refused: "Segredo recusado, expirado ou já utilizado.",
  pairing_rate_limited: "Muitas tentativas de pareamento. Aguarde antes de tentar novamente.",
  pairing_unavailable: "O pareamento não está disponível nesta sessão do servidor.",
  auth_unavailable: "Autenticação local indisponível.",
  consent_required: "Autorize explicitamente o complemento para esta pergunta antes do envio.",
  generative_unavailable: "O complemento generativo não está habilitado neste host. Nenhum pedido foi reenviado.",
  conversation_unavailable: "A opção solicitada está desativada ou sem orçamento no perfil Codex nativo deste host. Nenhum pedido foi reenviado.",
  conversation_history_refused: "A conversa selecionada mudou ou foi recusada. Atualize o histórico antes de enviar novamente. Nada foi reenviado.",
};
function render(state) {
  clearProjection();
  const paired = state.sessionRef !== null;
  const coreBusy = ["connecting", "submitting", "waiting"].includes(state.status);
  const busy = coreBusy || historyLoads > 0 || agentLoads > 0 || groupBusy || groupOpen ||
    (node("live-shell").dataset.agentProfilesEnabled === "true" &&
      (!agentContextReady || selectedAgent?.status === "paused"));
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
  node("live-title").textContent = state.errorCode ? "Um ajuste antes de continuar" :
    ({ disconnected: "Vamos começar?", connecting: "Conectando ao seu Core…", ready: "Pronto para conversar",
      submitting: "Seu pedido está a caminho", waiting: "Preparando sua resposta…", completed: "Aqui está sua resposta",
      failed: "Um ajuste antes de continuar", stopped: "Espera interrompida" }[state.status] ?? "À sua disposição");
  node("live-context-session").textContent = state.status === "connecting" ? "Verificando…" :
    paired ? "Sessão local pareada" : "Não pareada";
  const showingArchive = activeArchive !== null && archiveHasRows && state.status === "ready" && !state.ticket;
  node("live-context-memory").textContent = state.result ? "Final canônica recebida" :
    showingArchive ? "Histórico canônico carregado" : "Sem registro nesta tela";
  node("live-context-model").textContent = !state.result ?
    (showingArchive ? "Arquivo · sem nova inferência" : "Não informado pelo host") :
    state.result.dialogue_tools_status === "completed" ?
      (state.result.dialogue_tools_evidence_mode === "injected_transport" ? "Conversa de teste" : "Codex nativo · conversa") :
    state.result.dialogue_tools_status === "not_completed" ? "Conversa não concluída" :
    state.result.dialogue_status === "completed" ?
      (state.result.dialogue_evidence_mode === "injected_transport" ? "Conversa de teste" : "Codex nativo · conversa") :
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
  node("live-generative-consent").disabled = !paired || busy;
  node("live-conversation-consent").disabled = !paired || busy;
  if (node("live-dialogue-consent")) node("live-dialogue-consent").disabled = !paired || busy;
  // Clear consents on session change, disconnect, Core busy/error/completion, or group open —
  // never on idle background refreshes while the user is preparing a prompt.
  const sessionChanged = state.sessionRef !== lastSessionRef;
  lastSessionRef = state.sessionRef;
  if (!paired || sessionChanged) clearUnavailableCards();
  if (state.errorCode === "generative_unavailable" && node("live-generative-card")) {
    node("live-generative-card").dataset.unavailable = "true";
  }
  if (state.errorCode === "conversation_unavailable") {
    if (node("live-dialogue-card")) node("live-dialogue-card").dataset.unavailable = "true";
    if (node("live-conversation-card")) node("live-conversation-card").dataset.unavailable = "true";
  }
  if (!paired || coreBusy || groupOpen || sessionChanged || Boolean(state.errorCode) || state.status === "completed") {
    clearConsents();
  } else {
    updateModeBadge();
  }
  updateQueryMetrics();
  node("live-shell").dataset.status = state.status;
  node("live-shell").dataset.hasTicket = String(Boolean(state.ticket));
  if (!paired) { sidebarOpen = false; settingsOpen = false; activeView = "chat"; }
  syncStageToggle();
  syncSafetyToggle();
  syncShellChrome(paired);
  syncExpiryNotice(paired);
  syncWaitTimer(state.status === "submitting" || state.status === "waiting");
  if (!["submitting", "waiting"].includes(state.status)) updatePhaseBadge(null);
  node("live-send").disabled = !paired || busy;
  node("live-stop").disabled = !busy;
  const cancelBtn = node("live-cancel-core");
  if (cancelBtn) {
    const canCancel = paired && serverCapabilitiesKnown && Boolean(state.ticket) &&
      ["submitting", "waiting"].includes(state.status);
    cancelBtn.hidden = !canCancel;
    cancelBtn.disabled = !canCancel;
  }
  node("live-recover").disabled = !paired || !state.ticket || busy;
  node("live-form").setAttribute("aria-busy", String(busy));
  node("live-notice").textContent = state.errorCode ? (messages[state.errorCode] ?? "Solicitação recusada. Nenhum reenvio automático.") :
    ({ disconnected: "Pareie a sessão local para começar.", connecting: "Verificando sessão local…",
      ready: state.ticket ? "Sessão recuperada. Consulte explicitamente o resultado do último ticket." : "Core local conectado. Pronto para um pedido.",
      submitting: "Enviando um pedido ao Core…", waiting: "Aguardando a síntese final canônica…",
      completed: "Resposta final recebida da memória canônica do Core.", failed: "A análise não retornou um resultado confirmado.",
      stopped: "A espera foi interrompida. Consulte o mesmo ticket." }[state.status] ?? "Sessão indisponível.");
  node("live-ticket").textContent = state.ticket ? "Ticket: " + state.ticket : "";
  const active = document.activeElement;
  if (!state.result && active && node("live-result").contains?.(active)) {
    node(busy ? "live-stop" : paired ? "live-query" : "live-pairing-summary").focus({ preventScroll: true });
  }
  node("live-result").hidden = !state.result;
  node("live-result-query").textContent = state.result?.query ?? "";
  node("live-final").textContent = state.result?.response_text ?? "";
  node("live-governance").textContent = state.result ?
    ({ allow: "ALLOW · resposta permitida", allow_with_conditions: "ALLOW WITH CONDITIONS · permitido com condições",
      block: "BLOCK · bloqueado", defer_for_validation: "DEFER · requer validação" }[state.result.governance_decision]) : "";
  let generativeLabel = "modelo generativo desativado";
  if (state.result?.dialogue_tools_status === "completed") {
    generativeLabel = (state.result.dialogue_tools_reply_kind === "report_analysis" ? "conversa com fontes locais · " : "conversa · ") +
      (state.result.dialogue_tools_evidence_mode === "injected_transport" ? "transporte injetado de teste; não comprova modelo real" :
        "Codex nativo declarado; sem garantia de verdade ou qualidade geral");
  } else if (state.result?.dialogue_tools_status === "not_completed") {
    generativeLabel = "conversa não concluída · final canônica preservada";
  } else if (state.result?.dialogue_status === "completed") {
    generativeLabel = "conversa sem relatórios · " + (state.result.dialogue_evidence_mode === "injected_transport" ?
      "transporte injetado de teste; não comprova modelo real" : "Codex nativo declarado; sem garantia de verdade ou qualidade geral");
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
  jobActivityPanel?.setSession(paired ? state.sessionRef : null);
  livePresence?.update({ status: state.status, paired, errorCode: state.errorCode });
  voiceControls?.updateCore({ ...state, paired,
    ...(groupOpen ? { status: "waiting", result: null } : {}) });
  chatView.update(state);
  historyPanel?.setSession(paired ? state.sessionRef : null,
    { enabled: node("live-shell").dataset.historyEnabled === "true", busy: coreBusy || agentLoads > 0 || groupBusy });
  agentPanel?.update({ ...state, paired, busy: coreBusy || historyLoads > 0 ||
    historyPanel?.getState().status === "loading" || groupBusy });
  groupPanel?.update({ ...state, paired, busy: coreBusy || historyLoads > 0 || agentLoads > 0 });
  if (historyPanel && state.status === "completed" && state.ticket !== refreshedHistoryTicket) {
    refreshedHistoryTicket = state.ticket;
    if (activeArchive && state.result?.query) historyPanel.setPreview?.(activeArchive, state.result.query);
    queueMicrotask(() => { if (controller.getState().status === "completed" &&
      controller.getState().ticket === refreshedHistoryTicket) void historyPanel.refreshMetadata(); });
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
const controller = createLiveController({
  onState: render,
  onPhase: updatePhaseBadge,
  useEventStream: serverCapabilitiesKnown,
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
  target.textContent = agent ? `Conversa com ${agent.name} · ${agent.status === "paused" ? "agente pausado" : "papel configurado"} · modelo autorizado pelo host` : "";
}
async function historyUi(action) {
  historyLoads++; render(controller.getState());
  try { return await action(); }
  finally {
    historyLoads--; render(controller.getState());
    // A history operation also validates/hydrates between its HTTP reads.
    // Defer profile auto-load until that complete operation relinquishes UI.
    if (node("live-shell").dataset.agentProfilesEnabled === "true")
      setTimeout(() => render(controller.getState()), 0);
  }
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
      const projector = value.dialogue_tools_status === "completed" ? projectDialogueToolsResult :
        value.dialogue_status === "completed" ? projectDialogueResult :
        value.conversation_status === "completed" ? projectConversationResult :
        value.generative_status === "accepted" ? projectGenerativeResult : null;
      let projection = null;
      try { if (projector) projection = await projector(value); } catch { /* Keep canonical fallback. */ }
      return { ...row, projection };
    }));
    if (!current()) throw new Error("wait_stopped");
    chatView.hydrate(rows, binding, { prepend });
    if (rows.length && rows[0]?.result?.query) historyPanel?.setPreview?.(id, rows[0].result.query);
    archiveHasRows = archiveHasRows || rows.length > 0;
    historyCursor = page.next_cursor; historyPanel.setOlderAvailable(historyCursor !== null);
    chatPresence.update(node("live-shell").dataset.chat === "active");
  });
}
if (node("live-shell").dataset.historyEnabled === "true") historyPanel = createConversationHistoryPanel({ document,
  readList: options => historyUi(() => controller.readConversationList(options)),
  readPreviews: serverCapabilitiesKnown ? (options => controller.readConversationPreviews(options)) : null,
  createConversation: options => historyUi(async () => {
    groupPanel?.close(); activeView = "chat"; sidebarOpen = false;
    const selected = await controller.createConversation(options);
    controller.clearConversationView(); return selected;
  }),
  selectConversation: (id, options) => historyUi(async () => {
    groupPanel?.close(); activeView = "chat"; sidebarOpen = false;
    const selected = await controller.selectConversation(id, options);
    controller.clearConversationView(); return selected;
  }),
  onSelect: (id, options) => loadArchive(id, options),
  onOlder: (id, options) => loadArchive(id, options, true), onClear: clearArchive,
});
if (node("live-shell").dataset.agentProfilesEnabled === "true") agentPanel = createAgentProfilesPanel({ document,
  enabled: true,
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
    groupPanel?.close(); activeView = "chat"; sidebarOpen = false;
    clearArchive(); agentContextReady = false;
    node("live-query").value = "";
    controller.clearConversationView(); clearConsents(); voiceControls.clear(); livePresence.clear();
    const restored = await historyPanel.refresh();
    render(controller.getState());
    if (restored.status !== "ready" || !agentContextReady) throw new Error("invalid_response");
    if (signal.aborted) throw new Error("wait_stopped");
    node("live-query").focus?.({ preventScroll: true });
  },
  onGroup: id => { activeView = "chat"; sidebarOpen = false; syncShellChrome(controller.getState().sessionRef !== null); return groupPanel?.open(id); },
});
if (node("live-shell").dataset.agentProfilesEnabled === "true") groupPanel = createGroupChatPanel({ document,
  enabled: true, request: controller.groupChatRequest,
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
  if (historyLoads > 0 || agentLoads > 0 || groupBusy || groupOpen || ["connecting", "submitting", "waiting"].includes(controller.getState().status)) {
    clearConsents();
    return;
  }
  canonicalChoice = null; clearProjection(); const consent = node("live-generative-consent").checked === true;
  const conversation = node("live-conversation-consent").checked === true;
  const dialogue = node("live-dialogue-consent")?.checked === true;
  clearConsents();
  if ([consent, conversation, dialogue].filter(Boolean).length > 1) {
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
  if (dialogue) await controller.submitDialogue(query, { consent: true });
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
node("live-query").addEventListener("input", updateQueryMetrics);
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
node("live-stage-toggle")?.addEventListener("click", () => {
  stageCollapsed = !stageCollapsed;
  syncStageToggle();
});
node("live-mode-toggle")?.addEventListener("click", () => {
  modePanelOpen = !modePanelOpen;
  if (!modePanelOpen) safetyExpanded = false;
  syncSafetyToggle();
});
node("live-safety-toggle")?.addEventListener("click", () => {
  safetyExpanded = !safetyExpanded;
  if (safetyExpanded) modePanelOpen = true;
  else if (!consentIds.some((id) => node(id)?.checked === true)) modePanelOpen = false;
  syncSafetyToggle();
});
node("live-tab-chat")?.addEventListener("click", () => {
  activeView = "chat";
  syncShellChrome(controller.getState().sessionRef !== null);
});
node("live-tab-panel")?.addEventListener("click", () => {
  activeView = "panel";
  syncShellChrome(controller.getState().sessionRef !== null);
});
node("live-sidebar-toggle")?.addEventListener("click", () => {
  if (isDesktopShell()) sidebarCollapsed = !sidebarCollapsed;
  else sidebarOpen = !sidebarOpen;
  syncShellChrome(controller.getState().sessionRef !== null);
});
node("live-sidebar-close")?.addEventListener("click", () => {
  sidebarOpen = false;
  syncShellChrome(controller.getState().sessionRef !== null);
});
node("live-sidebar-backdrop")?.addEventListener("click", () => {
  sidebarOpen = false;
  syncShellChrome(controller.getState().sessionRef !== null);
});
const toggleSettings = (next) => {
  if (controller.getState().sessionRef === null) return;
  settingsOpen = typeof next === "boolean" ? next : !settingsOpen;
  if (settingsOpen) sidebarOpen = false;
  syncShellChrome(true);
  if (settingsOpen) node("live-settings-close")?.focus?.({ preventScroll: true });
};
node("live-settings-open")?.addEventListener("click", () => toggleSettings());
node("live-settings-toggle")?.addEventListener("click", () => toggleSettings(true));
node("live-settings-close")?.addEventListener("click", () => toggleSettings(false));
node("live-settings-backdrop")?.addEventListener("click", () => toggleSettings(false));
document.addEventListener?.("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && String(event.key).toLowerCase() === "k") {
    const filter = node("live-history-filter");
    if (filter && !filter.disabled) {
      event.preventDefault();
      if (isDesktopShell()) sidebarCollapsed = false;
      else sidebarOpen = true;
      if (node("live-history-details")) node("live-history-details").open = true;
      syncShellChrome(controller.getState().sessionRef !== null);
      filter.focus?.();
    }
  } else if (event.key === "Escape") {
    if (settingsOpen) { toggleSettings(false); return; }
    if (sidebarOpen) { sidebarOpen = false; syncShellChrome(controller.getState().sessionRef !== null); }
  }
});
node("live-refresh").addEventListener("click", () => controller.initialize());
node("live-recover").addEventListener("click", () => controller.recover());
node("live-stop").addEventListener("click", () => { voiceControls.cancel(); return controller.stopWaiting(); });
node("live-cancel-core")?.addEventListener("click", () => { voiceControls.cancel(); return controller.cancelTicket(); });
node("live-disconnect").addEventListener("click", () => {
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
    node("live-query").value = button.dataset.prompt; updateQueryMetrics(); node("live-query").focus();
  });
}
// Briefing is a preparation shortcut only. It never dispatches or grants consent.
for (const [id, prompt] of [
  ["live-briefing-compare", "Compare os relatórios de documentação e observabilidade do piloto."],
  ["live-briefing-review", "Revise a documentação, o painel de telemetria e o relatório de baseline do piloto."],
]) {
  node(id).addEventListener("click", () => {
    if (node("live-query").disabled) return;
    activeView = "chat"; syncShellChrome(controller.getState().sessionRef !== null);
    node("live-query").value = prompt; updateQueryMetrics(); node("live-query").focus();
  });
}
node("live-briefing-settings").addEventListener("click", () => {
  if (controller.getState().sessionRef !== null) toggleSettings(true);
  node("live-pairing-details").open = true;
  node("live-pairing-summary").focus();
});
window.addEventListener("pagehide", (event) => {
  pageRetiring = true; syncWaitTimer(false); syncExpiryNotice(false); clearUnavailableCards(); groupPanel?.pageHide();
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
void controller.restoreSession();
