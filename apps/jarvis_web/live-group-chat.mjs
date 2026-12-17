// Authored group conversation only. The host/Core owns identity, models, tools,
// canonical records and delegation admission. No generated prose dispatches work.
import { projectDialogueResult } from "./live-dialogue-projection.mjs";
import { adaptivePollDelay } from "./live-schema.mjs";
import { createCopyButton, renderStructuredText, sendsOnEnter, sendsOnShortcut } from "./live-chat-view.mjs";
import { isGroupProfileRefusal, isGroupSendRefusal } from "./live-controller.mjs";
import { AgentDestinationUnavailable, agentModel, agentModelLabel, isAgentModelRef, isLocalAgentModelRef } from "./live-agent-profiles.mjs";
import { projectDialogueToolsResult } from "./live-dialogue-tools-projection.mjs";
import { projectConversationResult, isProjectionTimestamp } from "./live-conversation-projection.mjs";

const patterns = { session: /^session:\/\/web-live\/[a-f0-9]{32}$/, agent: /^agent-[a-f0-9]{32}$/,
  group: /^group-[a-f0-9]{32}$/, run: /^group-run-[a-f0-9]{32}$/,
  message: /^chat-message-[a-f0-9]{32}$/, request: /^web-request-[a-f0-9]{32}$/ };
const lengths = { session: 51, agent: 38, group: 38, run: 42, message: 45, request: 44 };
const statuses = new Set(["running", "completed", "failed", "cancelled", "unknown", "paused"]);
const interruptedRun = run => run.status === "unknown" || run.status === "paused";
const reviewTask = "Quais pontos da resposta anterior são coerentes e quais precisam de confirmação? Use o repasse como contexto, não como fato verificado.";
const returnTask = "Prepare uma resposta final com base nesta revisão. Indique o que falta confirmar e não presuma dados do rascunho original.";
const fixedErrors = new Set(["group_chat_refused", "group_chat_unavailable", "group_chat_budget_exhausted",
  "group_chat_cancelled", "group_chat_timed_out", "group_chat_invalid", "group_chat_disabled", "group_chat_report_gap",
  "analysis_busy", "conversation_unavailable", "agent_profiles_refused"]);
const notices = {
  stage_invalid: "Escolha dois ou três agentes diferentes na ordem desejada e autorize somente o primeiro.",
  stage_paused: "Etapa entregue. Revise a resposta e use Pedidos interrompidos para decidir se autoriza o próximo agente.",
  stage_running: "A etapa ainda está em execução. Aguardando o recibo, sem repetir o envio.",
  stage_recheck: "A confirmação venceu. Consulte a retomada e confira novamente o destino antes de autorizar.",
  resume_unavailable: "Não foi possível confirmar uma retomada segura. O prazo pode ter expirado ou o pedido não admite retomada. Nada foi reenviado.",
  resume_pending: "Retomada sem confirmação. Use Atualizar grupo para consultar o mesmo recibo. Não repita o pedido.",
  resume_completed: "Retomada concluída. Volte à conversa para ver as respostas dos agentes.",
  interruption_pending: "Encerramento sem confirmação. Use Atualizar grupo nesta aba para consultar o recibo. Não repita o pedido.",
  interruption_closed: "Pedido interrompido encerrado. As respostas anteriores foram preservadas. Nada foi reenviado.",
  interruption_changed: "O estado do pedido mudou. Atualize o grupo para conferir. Nenhum cancelamento foi solicitado.",
  send_unavailable: "Não foi possível identificar o envio com segurança. Nada foi enviado. Confira o navegador e o destino.",
  send_pending: "Mensagem sem confirmação. Use Atualizar grupo nesta aba para consultar o recibo. Se reabrir, confira o histórico antes de prosseguir. Não reenvie.",
  send_profile_unavailable: "Perfil indisponível ou sem propostas restantes. A mensagem não foi enviada. Use Atualizar agentes para conferir o perfil.",
  group_chat_invalid: "Mensagem não enviada. Confira o texto, as @menções e os destinatários antes de autorizar novamente.",
  group_profile_unavailable: "O perfil do agente está indisponível ou atingiu o limite de propostas. A revisão não foi iniciada. Consulte Atualizar agentes para conferir o perfil.",
  group_author_evidence_unavailable: "Não foi possível incluir a análise e as fontes originais. A devolução não foi iniciada. Confira os trechos antes de autorizar outro envio.",
  agent_destination_unavailable: "Um agente do grupo não está disponível com o modelo configurado ou com a conta atual. O histórico continua salvo. Use o perfil original ou crie um novo grupo com agentes disponíveis.",
  disconnected: "Pareie a sessão e abra um grupo para conversar.",
  idle: "Abra um grupo para consultar as mensagens salvas.",
  loading: "Abrindo conversa…",
  submitting: "Enviando pedido ao grupo…",
  checking: "Conferindo o histórico do grupo…",
  ready: "Conversa do grupo",
  waiting: "Trabalho em andamento · execução sequencial no Core.",
  invalid_input: "Informe uma mensagem, um destinatário ou @menção e autorize este envio.",
  recipient_required: "Escolha o destinatário no seletor para confirmar o modelo, mesmo com @menção.",
  destination_changed: "O catálogo de modelos mudou. Nada foi enviado. Confira o destino e autorize novamente.",
  delegation_required: "Escolha outro agente e autorize explicitamente o repasse desta resposta.",
  review_recipient_required: "Escolha o destinatário da revisão no seletor, sem @menções no texto.",
  review_unavailable: "Não foi possível identificar a revisão com segurança. Nada foi enviado. Confira o navegador e o destino.",
  review_pending: "Revisão sem confirmação. Use Atualizar grupo nesta aba para consultar o recibo. Se reabrir, confira o histórico antes de prosseguir. Não reenvie.",
  review_unresolved: "Já existe um repasse incerto desta resposta para este agente. Verifique o histórico antes de prosseguir. Nenhuma nova revisão foi enviada.",
  invalid_response: "O resultado recebido não pôde ser validado. Nenhuma mensagem foi reenviada.",
  read_failed: "Não foi possível consultar o grupo. Atualize para recuperar por leitura, sem reenviar.",
  mutation_unknown: "O envio pode ter sido aceito. Atualize este grupo para consultar seu estado; não repetimos o pedido.",
  timeout: "A espera no navegador terminou. O grupo ainda pode estar trabalhando. Use Atualizar grupo para consultar o resultado sem reenviar.",
  group_chat_timed_out: "O prazo de resposta terminou no servidor. As respostas anteriores continuam no histórico. Nada foi reenviado.",
  group_chat_report_gap: "Resultado parcial. Nem todos os relatórios foram verificados. O pedido não foi concluído.",
  busy: "Aguarde o trabalho atual antes de mudar de grupo ou enviar outra mensagem.",
  unknown: "O trabalho anterior tem resultado incerto após interrupção. Não será executado novamente automaticamente.",
  failed: "O trabalho não foi concluído. Respostas já publicadas continuam no histórico; nada foi repetido.",
  cancelled: "Cancelamento confirmado pelo servidor. As respostas anteriores continuam no histórico.",
  cancel_unknown: "Não foi possível confirmar o cancelamento. Atualize para consultar o mesmo trabalho.",
  disposed: "Consulta do grupo encerrada.",
};
class GroupFailure extends Error {}
const fail = code => { throw new GroupFailure(code); };
const asHex = bytes => Array.from(bytes, byte => byte.toString(16).padStart(2, "0")).join("");
async function receiptIdentity(crypto, mode) {
  // GroupChatService.start defines the v1 receipt address. Derive it before
  // the POST so even a lost acknowledgement is recoverable by GET, never replay.
  try {
    const bytes = new Uint8Array(16);
    if (crypto.getRandomValues(bytes) !== bytes) fail("review_unavailable");
    const key = asHex(bytes);
    const prefix = mode === "send" ? "jarvis-group-send-v1:" :
      mode === "return-evidence" ? "jarvis-review-return-evidence-v1:" :
      mode === "return" ? "jarvis-review-return-v1:" : "jarvis-review-v1:";
    const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(prefix + key));
    if (!(digest instanceof ArrayBuffer) || digest.byteLength !== 32) fail("review_unavailable");
    return { key, runId: "group-run-" + asHex(new Uint8Array(digest, 0, 16)) };
  } catch { fail(mode === "send" ? "send_unavailable" : "review_unavailable"); }
}
const validId = (value, kind) => typeof value === "string" && value.length === lengths[kind] && patterns[kind].test(value);
const text = (value, maximum) => typeof value === "string" && value.trim().length > 0 &&
  Array.from(value).length <= maximum && !/[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u.test(value.replace(/[\r\n\t]/g, ""));
function record(value, fields) {
  if (value === null || typeof value !== "object" || Array.isArray(value) ||
    ![Object.prototype, null].includes(Object.getPrototypeOf(value)) || Reflect.ownKeys(value).length !== fields.length) fail("invalid_response");
  const descriptors = Object.getOwnPropertyDescriptors(value);
  if (fields.some(key => !Object.hasOwn(descriptors, key) || !descriptors[key].enumerable ||
    !Object.hasOwn(descriptors[key], "value"))) fail("invalid_response");
  return Object.fromEntries(fields.map(key => [key, descriptors[key].value]));
}
function array(value, maximum) {
  if (!Array.isArray(value) || Object.getPrototypeOf(value) !== Array.prototype || value.length > maximum ||
    Reflect.ownKeys(value).length !== value.length + 1) fail("invalid_response");
  const descriptors = Object.getOwnPropertyDescriptors(value);
  return Array.from({ length: value.length }, (_, index) => {
    const item = descriptors[index];
    if (!item || !item.enumerable || !Object.hasOwn(item, "value")) fail("invalid_response");
    return item.value;
  });
}
const cursor = value => value === null || (typeof value === "string" && /^[1-9][0-9]{0,19}$/.test(value) &&
  BigInt(value) <= 9223372036854775807n && value === String(BigInt(value)));
function recipients(value, members) {
  const ids = array(value, 3);
  if (!ids.length || new Set(ids).size !== ids.length || ids.some(id => !validId(id, "agent") || !members.includes(id))) fail("invalid_response");
  return Object.freeze(ids);
}
function validateRun(value, members, expected = null, envelope = true) {
  const fields = ["run_id", "status", "recipient_ids", "parent_message_id", "error_code"];
  const row = record(value, envelope ? ["schema_version", ...fields] : fields);
  if (envelope && row.schema_version !== "jarvis-group-run-v1" || !validId(row.run_id, "run") ||
    !statuses.has(row.status) || !(row.parent_message_id === null || validId(row.parent_message_id, "message")) ||
    !(row.error_code === null || fixedErrors.has(row.error_code)) ||
    (["running", "completed"].includes(row.status) && row.error_code !== null)) fail("invalid_response");
  row.recipient_ids = recipients(row.recipient_ids, members);
  if (row.status === "paused" && (row.error_code !== null || row.parent_message_id !== null ||
    row.recipient_ids.length < 2)) fail("invalid_response");
  if (row.error_code === "group_chat_report_gap" &&
    (row.status !== "failed" || row.parent_message_id !== null || row.recipient_ids.length !== 1)) fail("invalid_response");
  if (expected && (row.run_id !== expected.run_id || row.parent_message_id !== expected.parent_message_id ||
    expected.recipient_ids !== null && JSON.stringify(row.recipient_ids) !== JSON.stringify(expected.recipient_ids))) fail("invalid_response");
  return Object.freeze(row);
}
function receiptNotice(run) {
  if (!run || run.status === "running" || run.status === "completed" || run.status === "paused") return null;
  if (run.status === "unknown") return "unknown";
  if (run.error_code === "group_chat_report_gap") return "group_chat_report_gap";
  // Older group deadlines were recorded as cancelled with the timeout code.
  if (run.error_code === "group_chat_timed_out") return "group_chat_timed_out";
  return run.status === "cancelled" ? "cancelled" : "failed";
}
function validateResume(value, groupId, message, run) {
  const staged = Object.hasOwn(value ?? {}, "staged");
  const plan = record(value, ["schema_version", "group_id", "run_id", "message_id", "recipient_ids",
    "completed_ids", "pending_ids", "remaining_calls", "proof", ...(staged ? ["staged"] : [])]);
  const ids = array(plan.recipient_ids, 3), completed = array(plan.completed_ids, 3), pending = array(plan.pending_ids, 3);
  const ordered = [...completed, ...pending];
  // The original, validated receipt owns both membership and ordering.
  if (plan.schema_version !== "jarvis-group-resume-v1" || plan.group_id !== groupId ||
    (staged && plan.staged !== true) || (run.status === "paused" && (!staged || !completed.length)) ||
    plan.message_id !== message.message_id || plan.run_id !== run.run_id ||
    ids.length !== run.recipient_ids.length || ids.length !== ordered.length || !pending.length ||
    ids.some((id, i) => id !== run.recipient_ids[i] || id !== ordered[i]) ||
    !Number.isSafeInteger(plan.remaining_calls) || plan.remaining_calls < pending.length || plan.remaining_calls > 12 ||
    typeof plan.proof !== "string" || !/^[0-9a-f]{64}$/.test(plan.proof)) fail("invalid_response");
  return { completed, pending, staged, budget: plan.remaining_calls, proof: plan.proof };
}
function projection(value, message) {
  if (value === null) return null;
  const row = record(value, ["request_ref", "schema_version", "result"]);
  if (row.request_ref !== message.request_id || !["jarvis-local-dialogue-v1", "jarvis-local-dialogue-tools-v1",
    "jarvis-local-dialogue-tools-v2", "jarvis-local-conversation-v1"].includes(row.schema_version)) fail("invalid_response");
  if (row.result === null || typeof row.result !== "object" || Array.isArray(row.result)) fail("invalid_response");
  const fields = Reflect.ownKeys(row.result);
  if (fields.length > 24 || fields.some(key => typeof key !== "string")) fail("invalid_response");
  const result = record(row.result, fields);
  if (row.schema_version === "jarvis-local-dialogue-tools-v2") {
    const partial = result.dialogue_tools_status === "partial";
    if (message.parent_message_id !== null || (!partial && result.dialogue_tools_status !== "completed") ||
      result.dialogue_tools_error_code !== (partial ? "report_gap" : null)) fail("invalid_response");
  }
  if (Object.values(result).some(value => value !== null && !["string", "number", "boolean"].includes(typeof value)) ||
    !text(result.response_text, 131072) ||
    (message.content !== null && result.response_text !== message.content)) fail("invalid_response");
  return Object.freeze({ ...row, result: Object.freeze(result) });
}
function validatePage(value, groupId, inbox = false) {
  const page = record(value, ["schema_version", "group", "agents", "messages", "next_cursor", "runs"]);
  const group = record(page.group, ["group_id", "title", "agent_ids"]), members = array(group.agent_ids, 8);
  const schema = inbox ? "jarvis-group-interruptions-v1" : "jarvis-group-chat-v1";
  if (page.schema_version !== schema || group.group_id !== groupId || !validId(group.group_id, "group") ||
    !text(group.title, 120) || members.length < 2 || new Set(members).size !== members.length ||
    members.some(id => !validId(id, "agent")) || !cursor(page.next_cursor)) fail("invalid_response");
  const agents = array(page.agents, 32).map(raw => {
    const row = record(raw, ["agent_id", "name", "role", "model_ref", "status"]);
    if (!validId(row.agent_id, "agent") || !text(row.name, 80) || !text(row.role, 2000) ||
      !isAgentModelRef(row.model_ref) || !["active", "paused"].includes(row.status)) fail("invalid_response");
    return Object.freeze(row);
  });
  if (new Set(agents.map(row => row.agent_id)).size !== agents.length || members.some(id => !agents.some(row => row.agent_id === id))) fail("invalid_response");
  const messages = array(page.messages, 20).map(raw => {
    const fields = ["message_id", "speaker_agent_id", "content", "created_at", "request_id", "parent_message_id", "projection"];
    const returning = Object.hasOwn(raw ?? {}, "return_to_agent_id"), closed = Object.hasOwn(raw ?? {}, "handoff_closed");
    if (returning) fields.push("return_to_agent_id");
    else if (closed) fields.push("handoff_closed");
    else if (Object.hasOwn(raw ?? {}, "interrupted_run_id")) fields.push("interrupted_run_id");
    const row = record(raw, fields);
    if (Object.hasOwn(row, "interrupted_run_id") && (row.speaker_agent_id !== null ||
      !validId(row.interrupted_run_id, "run") || row.parent_message_id === row.message_id)) fail("invalid_response");
    const projected = row.speaker_agent_id !== null && row.projection !== null;
    if ((returning || closed) && (!projected || !row.parent_message_id || row.parent_message_id === row.message_id ||
      (returning ? !members.includes(row.return_to_agent_id) || row.return_to_agent_id === row.speaker_agent_id :
        row.handoff_closed !== true))) fail("invalid_response");
    if (!validId(row.message_id, "message") ||
      !(row.content === null && projected || text(row.content, row.speaker_agent_id === null ? 4000 : 131072)) ||
      !isProjectionTimestamp(row.created_at) || !(row.parent_message_id === null || validId(row.parent_message_id, "message")) ||
      (row.speaker_agent_id === null ? row.request_id !== null || row.projection !== null :
        !members.includes(row.speaker_agent_id) || !validId(row.request_id, "request"))) fail("invalid_response");
    const canonical = projection(row.projection, row);
    // The wire carries a projected response once. A legacy duplicate is accepted
    // only when exact; internal string references preserve the existing renderers.
    return Object.freeze({ ...row, content: row.content ?? canonical.result.response_text, projection: canonical });
  });
  if (new Set(messages.map(row => row.message_id)).size !== messages.length) fail("invalid_response");
  const runs = array(page.runs, 32).map(row => validateRun(row, members, null, false));
  if (new Set(runs.map(row => row.run_id)).size !== runs.length || runs.filter(row => row.status === "running").length > 1) fail("invalid_response");
  if (inbox) {
    const humanIds = new Set(messages.map(row => row.message_id));
    if (messages.length !== runs.length || (!messages.length && page.next_cursor !== null) ||
      messages.some((row, index) => row.interrupted_run_id !== runs[index].run_id ||
        humanIds.has(row.parent_message_id) ||
        index > 0 && Date.parse(row.created_at) < Date.parse(messages[index - 1].created_at))) fail("invalid_response");
  }
  const interrupted = new Set();
  for (const row of messages) {
    if (!row.interrupted_run_id) continue;
    const run = runs.find(item => item.run_id === row.interrupted_run_id);
    if (!run || !interruptedRun(run) || run.parent_message_id !== row.parent_message_id ||
      interrupted.has(run.run_id)) fail("invalid_response");
    interrupted.add(run.run_id);
  }
  return Object.freeze({ ...page, group: Object.freeze({ ...group, agent_ids: Object.freeze(members) }),
    agents: Object.freeze(agents), messages: Object.freeze(messages), runs: Object.freeze(runs) });
}
function notice(error) {
  if (error instanceof GroupFailure && Object.hasOwn(notices, error.message)) return error.message;
  if (["analysis_busy", "request_busy"].includes(error?.message)) return "busy";
  return "read_failed";
}
function mentionFor(agent, agents) {
  const ambiguous = agents.filter(item => item.name.toLocaleLowerCase() === agent.name.toLocaleLowerCase()).length !== 1;
  if (ambiguous || /["\r\n]/.test(agent.name)) return "@" + agent.agent_id;
  return /^[\p{L}\p{N}_-]+$/u.test(agent.name) ? "@" + agent.name : '@"' + agent.name + '"';
}
export function formatGroupMessageTime(value) {
  try {
    if (!isProjectionTimestamp(value)) throw new Error();
    const date = new Date(value);
    if (!Number.isFinite(date.getTime())) throw new Error();
    return Object.freeze({ label: new Intl.DateTimeFormat("pt-BR", {
      hour: "2-digit", minute: "2-digit", hour12: false,
    }).format(date), datetime: value, title: value });
  } catch { return Object.freeze({ label: "Horário indisponível", datetime: null, title: "Horário indisponível" }); }
}
function initials(value) {
  return value.trim().split(/\s+/u).slice(0, 2).map(part => Array.from(part)[0] ?? "").join("").toLocaleUpperCase();
}
function roleSummary(value) {
  const words = Array.from(value.replace(/\s+/gu, " ").trim());
  return words.length > 88 ? words.slice(0, 88).join("") + "…" : words.join("");
}

export function createGroupChatPanel({ document, request, enabled = false, sendReceipts = false, adaptiveGroups = false, onBusy = () => {},
  onVisibility = () => {}, crypto = globalThis.crypto, readTimeoutMs = 10000, waitTimeoutMs = 110000, pollIntervalMs = 500 } = {}) {
  const get = id => document?.getElementById?.("live-group-chat" + (id ? "-" + id : ""));
  const nodes = Object.fromEntries(["", "title", "status", "refresh", "older", "members", "messages", "form", "query", "recipient",
    "consent", "send", "cancel", "close", "parent", "delegation-consent"].map(id => [id || "section", get(id)]));
  const optional = { scroll: get("scroll"), empty: get("empty"), delegationWrap: get("delegation-wrap"), destination: get("destination"),
    count: get("count"), inlineError: get("inline-error"), errorRow: get("error-row"), retry: get("retry") };
  const inlineErrors = new Set(["invalid_input", "recipient_required", "delegation_required", "review_recipient_required", "stage_invalid"]);
  const mentionMenu = get("mention-menu");
  let suggestion = null;
  let routeButton = null, acceptedRoute = null;
  const inboxToggle = get("interruptions"), originalEmpty = optional.empty?.textContent;
  const reports = get("all-reports-consent"), reportsOption = get("all-reports-option"), reportsLabel = get("all-reports-label");
  const stage = { toggle: get("staged"), option: get("stage-option"), order: get("stage-order"),
    second: get("stage-second"), third: get("stage-third"), thirdRow: get("stage-third-row") };
  const stageInstalled = adaptiveGroups && sendReceipts && !!inboxToggle && Object.values(stage).every(Boolean);
  const staged = () => stage.toggle?.checked === true;
  const inert = Object.freeze({ update() {}, open() {}, close() {}, refresh() {}, pageHide() {}, dispose() {},
    getState: () => Object.freeze({ status: "disconnected", sessionRef: null, groupId: null, runId: null, errorCode: null, busy: false }) });
  if (Object.values(nodes).some(node => !node) || typeof document?.createElement !== "function") return inert;
  if (typeof sendReceipts !== "boolean" || typeof adaptiveGroups !== "boolean" || typeof request !== "function" || typeof enabled !== "boolean" ||
    typeof onBusy !== "function" || typeof onVisibility !== "function" ||
    !Number.isFinite(readTimeoutMs) || readTimeoutMs < 1 || readTimeoutMs > 60000 || !Number.isFinite(waitTimeoutMs) ||
    waitTimeoutMs < 1 || waitTimeoutMs > 110000 || !Number.isFinite(pollIntervalMs) || pollIntervalMs < 0 || pollIntervalMs > 5000)
    throw new TypeError("invalid_group_chat_options");
  let sessionRef = null, groupId = null, snapshot = null, rows = [], nextCursor = null, activeRun = null, parent = null;
  // Keep exactly one interruption page separate from the normal chat archive
  // and its unpublished draft. The inbox has no composer or send authority.
  let inbox = null;
  const shownRows = () => inbox ? inbox.page.messages : rows;
  const shownPage = () => inbox?.page ?? snapshot;
  const olderCursor = () => inbox ? inbox.page.next_cursor : nextCursor;
  let reviewMode = null, pendingReceipt = null, pendingClosure = null;
  let evidenceConsent = null;
  let resumeOffer = null, pendingResume = null, resumed = false, stageDelivered = false;
  // Standalone legacy callers know one host profile. The live app explicitly
  // provides its paired, validated catalog (including null while unavailable).
  let models = [{ model_ref: "default", label: "Modelo autorizado do host" }];
  const routable = agent => agent.status === "active" && !!agentModel(models, agent);
  // Only legacy default-only rooms can defer routing to a typed mention.
  // Two remote profiles are distinct destinations even with the same engine.
  const explicitTarget = () => snapshot?.agents.some(agent =>
    snapshot.group.agent_ids.includes(agent.agent_id) && agent.model_ref !== "default");
  const selectedTarget = () => snapshot?.agents.find(agent => agent.agent_id === nodes.recipient.value &&
    snapshot.group.agent_ids.includes(agent.agent_id) && canTarget(agent, parent, reviewMode));
  const reportTarget = () => adaptiveGroups && sendReceipts && reports && reportsOption && reportsLabel &&
    !parent && !inbox && !staged() ? selectedTarget() : null;
  let generation = 0, current = null, disposed = false, externalBusy = false, uncertain = false, cancelPending = false;
  let status = "disconnected", error = null, publishedBusy = false;
  let publishedGroup = null;
  let followNextPage = false, interruptionClosed = false;
  const listeners = [], rowListeners = [], actionButtons = [];
  const available = () => enabled && !disposed && sessionRef !== null;
  const running = () => activeRun?.status === "running";
  const showingReceipt = () => !pendingReceipt && error !== null && error === receiptNotice(activeRun);
  const closeBlocked = () => current?.write === true || running() || uncertain || cancelPending ||
    pendingReceipt !== null || pendingClosure !== null || pendingResume !== null;
  const held = () => current !== null || closeBlocked();
  const canRead = () => available() && groupId !== null && current === null && !externalBusy;
  const canRetryRead = () => !inbox && canRead() && !cancelPending &&
    (error === "read_failed" || error === "timeout" || error === "mutation_unknown");
  const canReconcile = () => canRead() && snapshot !== null && !held();
  const canSend = () => !inbox && canRead() && snapshot !== null && !held() &&
    snapshot.agents.some(agent => snapshot.group.agent_ids.includes(agent.agent_id) && routable(agent));
  const getState = () => Object.freeze({ status, sessionRef, groupId, runId: activeRun?.run_id ?? null,
    errorCode: error, busy: held(), parentMessageId: parent?.message_id ?? null });
  function publishBusy() {
    const next = held();
    if (next !== publishedBusy) { publishedBusy = next; try { onBusy(next); } catch { /* Not authority. */ } }
  }
  function updateComposerMetrics() {
    if (optional.count) {
      const length = [...(nodes.query.value ?? "")].length;
      optional.count.textContent = length.toLocaleString("pt-BR") + " / 4.000";
      optional.count.dataset.level = length > 4000 ? "error" : length >= 3600 ? "warning" : "normal";
    }
    if (!inbox && nodes.query.style && Number.isFinite(nodes.query.scrollHeight)) {
      nodes.query.style.height = "auto";
      nodes.query.style.height = Math.max(56, Math.min(180, nodes.query.scrollHeight)) + "px";
    }
  }
  function clearInputError() {
    if (!inlineErrors.has(error)) return false;
    error = null; status = "ready"; return true;
  }
  // Plain Enter is only for the enhanced composer with inline validation.
  // Multi-step or expanded-scope messages always require an explicit shortcut.
  function plainEnter() {
    return !!optional.inlineError && !parent && !staged() && !reports?.checked;
  }
  function render() {
    if (!canSend() || staged() || reviewMode) hideSuggestions();
    showRoute();
    nodes.section.hidden = !available() || groupId === null;
    nodes.section.setAttribute("aria-busy", String(current !== null));
    nodes.section.dataset.running = String(running());
    nodes.title.textContent = inbox ? "Pedidos interrompidos · " + inbox.page.group.title : snapshot?.group.title ?? "Conversa do grupo";
    nodes.section.dataset.interruptions = String(!!inbox);
    nodes.form.hidden = !!inbox;
    if (inboxToggle) {
      inboxToggle.hidden = !sendReceipts;
      inboxToggle.disabled = !sendReceipts || !canReconcile();
      inboxToggle.textContent = inbox ? "Voltar à conversa do grupo" : "Pedidos interrompidos";
      inboxToggle.setAttribute("aria-pressed", String(!!inbox));
    }
    if (inbox) clearConsent();
    nodes.older.textContent = inbox ? "Pedidos interrompidos mais antigos" : "Mensagens anteriores do grupo";
    nodes.messages.setAttribute("aria-label", inbox ? "Pedidos interrompidos" : "Mensagens com autoria do grupo");
    optional.scroll?.setAttribute("aria-label", inbox ? "Pedidos interrompidos do grupo" : "Histórico do grupo");
    const pendingNotice = pendingReceipt?.parent_message_id === null ? "send_pending" : "review_pending";
    const noticeCode = error === "group_profile_unavailable" && parent === null ? "send_profile_unavailable" : error;
    nodes.status.textContent = notices[pendingResume && error ? "resume_pending" :
      pendingClosure && error ? "interruption_pending" :
      pendingReceipt && error ? pendingNotice : noticeCode ?? (running() ? "waiting" :
        current?.write ? current.phase :
        resumed ? "resume_completed" : interruptionClosed && status === "ready" ? "interruption_closed" : status)];
    if (uncertain && showingReceipt()) nodes.status.textContent += " Use Atualizar grupo para recarregar o histórico.";
    if (!error && status === "ready" && (stageDelivered || !inbox && activeRun?.status === "paused"))
      nodes.status.textContent = stageDelivered ? "Etapa entregue. Volte à conversa para revisar a resposta antes de autorizar a próxima." : notices.stage_paused;
    if (pendingResume?.staged && pendingResume.running && !error) nodes.status.textContent = notices.stage_running;
    if (inbox && !error && status === "ready" && !interruptionClosed && !resumed && !stageDelivered)
      nodes.status.textContent = "Atualizar grupo volta aos pedidos mais recentes. Nenhuma mensagem será reenviada.";
    nodes.status.dataset.level = error ? "warning" : "normal";
    if (optional.inlineError) {
      const retry = !!optional.retry && canRetryRead();
      optional.inlineError.hidden = !!inbox || !(inlineErrors.has(error) || retry);
      optional.inlineError.textContent = retry ? nodes.status.textContent :
        optional.inlineError.hidden ? "" : notices[error];
      if (optional.errorRow) optional.errorRow.hidden = optional.inlineError.hidden;
      if (optional.retry) {
        optional.retry.hidden = !retry;
        optional.retry.textContent = "Consultar novamente";
      }
    }
    updateComposerMetrics();
    nodes.refresh.disabled = !canRead();
    nodes.older.disabled = !canRead() || held() || olderCursor() === null || (!inbox && rows.length >= 60);
    for (const key of ["query", "recipient", "consent", "delegation-consent", "send"]) nodes[key].disabled = !canSend();
    if (explicitTarget() && !selectedTarget()) nodes.consent.disabled = nodes.send.disabled = true;
    if (stageInstalled) {
      const eligible = !!snapshot && !inbox && !parent && stageMembers().length >= 2;
      stage.option.hidden = !eligible;
      stage.order.hidden = !eligible || !staged();
      stage.toggle.disabled = !eligible || !canSend();
      stage.second.disabled = stage.toggle.disabled || !staged();
      stage.third.disabled = stage.second.disabled || stage.thirdRow.hidden;
      if (staged() && !validStages()) nodes.consent.disabled = nodes.send.disabled = true;
      if (get("recipient-label")) get("recipient-label").textContent = staged() ? "1º agente" : "Destinatário";
      if (get("consent-label")) get("consent-label").textContent = staged() ? "Autorizar só o primeiro agente" : "Autorizar envio";
      nodes.recipient.setAttribute("aria-label", staged() ? "1º agente" : "Destinatário ou use @menções na mensagem");
    }
    const target = reportTarget();
    if (reportsOption) reportsOption.hidden = !target;
    if (reports) {
      reports.disabled = !target || !canSend();
      if (reports.disabled && reports.checked) clearConsent();
    }
    if (reportsLabel) reportsLabel.textContent = target ?
      "Autorizar a consulta de todos os relatórios de " + target.name +
      " nesta pergunta. Se faltar uma fonte, o resultado será parcial." : "";
    nodes["delegation-consent"].disabled ||= parent === null || nodes.consent.disabled;
    if (evidenceConsent) evidenceConsent.disabled = nodes["delegation-consent"].disabled || !selectedTarget();
    nodes["delegation-consent"].hidden = parent === null;
    if (optional.delegationWrap) optional.delegationWrap.hidden = parent === null;
    nodes.cancel.disabled = !available() || !running() || cancelPending || externalBusy;
    nodes.close.disabled = closeBlocked();
    nodes.send.setAttribute("aria-keyshortcuts", (plainEnter() ? "Enter " : "") + "Control+Enter Meta+Enter");
    nodes.send.title = plainEnter() ? "Enter para enviar · Shift + Enter para nova linha" : "Enviar com Ctrl + Enter ou ⌘ + Enter";
    // Mark only the explicit selector. Typed @mentions are resolved by the host.
    const selectedId = !inbox && selectedTarget()?.agent_id;
    for (const { button, allowed, reconcile, consent, memberId } of actionButtons) {
      if (memberId) {
        button.setAttribute("aria-current", String(memberId === selectedId));
        // A staged receipt names future recipients; only the first is authorized now.
        const targeted = running() && (pendingReceipt?.staged ? memberId === activeRun.recipient_ids[0] :
          (pendingReceipt || activeRun.recipient_ids.length === 1) && activeRun.recipient_ids.includes(memberId));
        if (targeted) button.dataset.activeRecipient = "true";
        else delete button.dataset.activeRecipient;
      }
      button.disabled = reconcile ? !canReconcile() || !!consent && !consent.checked : !canSend() || !allowed;
    }
    const visible = available() ? groupId : null;
    if (visible !== publishedGroup) { publishedGroup = visible; try { onVisibility(visible); } catch { /* Not authority. */ } }
    publishBusy();
  }
  function make(tag, className, value = null) {
    const node = document.createElement(tag); node.className = className;
    if (value !== null) node.textContent = value;
    return node;
  }
  function icon(kind) {
    if (typeof document.createElementNS !== "function") return make("span", "group-icon", "");
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    for (const [key, value] of Object.entries({ class: "group-icon", viewBox: "0 0 24 24", fill: "none",
      stroke: "currentColor", "stroke-width": "1.75", "aria-hidden": "true", focusable: "false" })) svg.setAttribute(key, value);
    const paths = { source: ["M14 3h7v7M21 3l-9 9", "M10 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-5"],
      handoff: ["M4 12h16m-6-6 6 6-6 6"], close: ["m6 6 12 12M18 6 6 18"] }[kind];
    for (const data of paths) { const path = document.createElementNS("http://www.w3.org/2000/svg", "path"); path.setAttribute("d", data); svg.append(path); }
    return svg;
  }
  function avatar(name, tone) {
    const node = make("span", "group-avatar", initials(name));
    node.setAttribute("aria-hidden", "true"); node.dataset.tone = String(tone % 4); return node;
  }
  function listen(element, event, callback, collection = listeners) {
    const listener = value => { value.preventDefault(); return callback(); };
    element.addEventListener(event, listener); collection.push(() => element.removeEventListener(event, listener));
  }
  function clearConsent() {
    nodes.consent.checked = false; nodes["delegation-consent"].checked = false;
    if (evidenceConsent) evidenceConsent.checked = false;
    if (reports) reports.checked = false;
  }
  function resetStages() {
    if (!stageInstalled) return;
    stage.toggle.checked = false;
    stage.second.value = stage.third.value = "";
  }
  const stageMembers = () => snapshot?.agents.filter(agent => snapshot.group.agent_ids.includes(agent.agent_id) && routable(agent)) ?? [];
  const stageIds = () => [nodes.recipient.value, stage.second.value, ...(stage.third.value ? [stage.third.value] : [])];
  function validStages() {
    if (!stageInstalled || parent || inbox || !staged()) return false;
    const ids = stageIds(), members = stageMembers();
    return new Set(ids).size === ids.length && ids.every(id => members.some(agent => agent.agent_id === id));
  }
  function paintStages() {
    if (!stageInstalled) return;
    const agents = stageMembers();
    stage.thirdRow.hidden = agents.length < 3;
    for (const select of [stage.second, stage.third]) {
      const selected = select.value;
      select.textContent = "";
      const placeholder = make("option", "", select === stage.second ? "Escolha o próximo" : "Opcional");
      placeholder.value = ""; select.append(placeholder);
      let keep = false;
      for (const agent of agents) {
        if (agent.agent_id === nodes.recipient.value || select === stage.third && agent.agent_id === stage.second.value) continue;
        const model = agentModelLabel(models, agentModel(models, agent));
        const option = make("option", "", agent.name + " · " + model);
        option.value = agent.agent_id; select.append(option);
        if (agent.agent_id === selected) keep = true;
      }
      select.value = keep && staged() ? selected : "";
    }
  }
  function canTarget(agent, row, mode) {
    return !row?.handoff_closed && routable(agent) && agent.agent_id !== row?.speaker_agent_id &&
      (mode === "return" ? agent.agent_id === row?.return_to_agent_id : agent.agent_id !== row?.return_to_agent_id);
  }
  function reviewPeers(row, mode) {
    return snapshot.agents.filter(agent => snapshot.group.agent_ids.includes(agent.agent_id) && canTarget(agent, row, mode));
  }
  // A hint, not an inferred permission. Never choose between several replies,
  // use generated prose as an address, or substitute for an unavailable model.
  function routeCandidate() {
    if (!optional.destination || !snapshot || parent || inbox) return null;
    const members = snapshot.agents.filter(agent => agent.status === "active" &&
      snapshot.group.agent_ids.includes(agent.agent_id));
    const last = rows.at(-1), run = snapshot.runs.at(-1);
    if (!last && !run && members.length === 1 && routable(members[0])) return members[0];
    const question = rows.at(-2);
    if (!last || !reviewable(last) || last.readable.partial || last.parent_message_id !== null ||
        question?.speaker_agent_id !== null || question.parent_message_id !== null || question.interrupted_run_id ||
        run?.status !== "completed" || run.parent_message_id !== null || run.recipient_ids.length !== 1 ||
        run.recipient_ids[0] !== last.speaker_agent_id) return null;
    return members.find(agent => agent.agent_id === last.speaker_agent_id && routable(agent));
  }
  function showRoute() {
    if (routeButton) routeButton.hidden = !canSend() || !!error || !!parent || staged() ||
      !!nodes.recipient.value || nodes.query.value.includes("@");
  }
  function retireRoute() {
    if (acceptedRoute && nodes.recipient.value === acceptedRoute) {
      nodes.recipient.value = "";
      clearConsent();
    }
    acceptedRoute = null;
  }
  function paintRoute() {
    const agent = routeCandidate();
    routeButton = null;
    if (!agent || snapshot.agents.filter(other => snapshot.group.agent_ids.includes(other.agent_id) &&
      other.name.normalize("NFC").toLowerCase() === agent.name.normalize("NFC").toLowerCase()).length !== 1) return;
    const label = agentModelLabel(models, agentModel(models, agent));
    const button = make("button", "secondary group-route-suggestion",
      (rows.length ? "Continuar com " : "Único ativo: ") + agent.name + " · " + label);
    button.type = "button";
    routeButton = button;
    listen(button, "click", () => {
      showRoute();
      if (routeButton !== button || button.hidden || routeCandidate() !== agent) return;
      nodes.recipient.value = agent.agent_id;
      destinationChanged();
      acceptedRoute = agent.agent_id;
      nodes.query.focus?.({ preventScroll: true });
    }, rowListeners);
  }
  function hideSuggestions() {
    if (!mentionMenu) return;
    suggestion = null;
    mentionMenu.hidden = true;
    mentionMenu.textContent = "";
    nodes.query.removeAttribute?.("aria-activedescendant");
  }
  function highlightSuggestion() {
    for (const [index, button] of Array.from(mentionMenu.children).entries()) {
      const selected = index === suggestion.index;
      button.setAttribute("aria-selected", String(selected));
      button.dataset.selected = String(selected);
      if (selected) {
        nodes.query.setAttribute("aria-activedescendant", button.id);
        button.scrollIntoView?.({ block: "nearest" });
      }
    }
  }
  function chooseSuggestion(index) {
    const current = suggestion;
    hideSuggestions();
    const query = nodes.query;
    if (!current || !canSend() || reviewMode || staged() || query.value !== current.text ||
        (query.selectionStart ?? current.end) !== current.end || (query.selectionEnd ?? current.end) !== current.end) return;
    const agent = current.matches[index];
    if (!reviewPeers(parent, null).includes(agent)) return;
    const members = snapshot.agents.filter(a => snapshot.group.agent_ids.includes(a.agent_id));
    const tail = current.text.slice(current.end);
    const inserted = mentionFor(agent, members) + (/^\s/u.test(tail) ? "" : " ");
    const next = current.text.slice(0, current.start) + inserted + tail;
    if (Array.from(next).length > 4000 || query.maxLength > 0 && next.length > query.maxLength) return;
    const caret = current.start + inserted.length + (tail.startsWith(" ") ? 1 : 0);
    query.value = next;
    nodes.recipient.value = explicitTarget() ? agent.agent_id : "";
    destinationChanged();
    query.focus?.({ preventScroll: true });
    query.setSelectionRange?.(caret, caret);
  }
  function showSuggestions() {
    hideSuggestions();
    if (!mentionMenu || !canSend() || staged() || reviewMode) return;
    const text = nodes.query.value, end = nodes.query.selectionStart ?? text.length;
    if ((nodes.query.selectionEnd ?? end) !== end || /[\p{L}\p{N}_-]/u.test(text.charAt(end))) return;
    const match = /(?:^|\s)@([^\s@"]*)$/u.exec(text.slice(0, end));
    if (!match) return;
    const prefix = match[1].toLocaleLowerCase();
    const matches = reviewPeers(parent, null).filter(agent =>
      agent.name.toLocaleLowerCase().includes(prefix) || agent.agent_id.toLocaleLowerCase().includes(prefix)).slice(0, 6);
    if (!matches.length) return;
    suggestion = { text, start: end - match[1].length - 1, end, matches, index: 0 };
    for (const [index, agent] of matches.entries()) {
      const button = make("button", "group-mention-option");
      button.id = "live-group-mention-" + index;
      button.type = "button"; button.tabIndex = -1;
      button.setAttribute("role", "option");
      const label = agentModelLabel(models, agentModel(models, agent));
      button.append(make("strong", "", agent.name), make("span", "group-mention-option-role",
        roleSummary(agent.role) + (explicitTarget() ? " · " + label : "")));
      button.addEventListener("mousedown", event => event.preventDefault());
      button.addEventListener("click", () => chooseSuggestion(index));
      mentionMenu.append(button);
    }
    mentionMenu.hidden = false;
    highlightSuggestion();
  }
  function reviewable(row) { return row?.projection != null && row.readable != null; }
  function sameReviewSource(source, prepared) {
    if (!reviewable(source) || source.request_id !== prepared.request_id ||
      source.return_to_agent_id !== prepared.return_to_agent_id || source.handoff_closed ||
      source.speaker_agent_id !== prepared.speaker_agent_id || source.created_at !== prepared.created_at ||
      source.parent_message_id !== prepared.parent_message_id || source.content !== prepared.content) return false;
    const current = source.projection, original = prepared.projection;
    const fields = Object.keys(original.result);
    return current.request_ref === original.request_ref && current.schema_version === original.schema_version &&
      Object.keys(current.result).length === fields.length &&
      fields.every(key => Object.hasOwn(current.result, key) && Object.is(current.result[key], original.result[key]));
  }
  function clearParent() {
    if (reviewMode) nodes.query.value = nodes.recipient.value = "";
    parent = null; reviewMode = null; clearConsent();
  }
  function chooseParent(row, mode = null) {
    if (!canSend() || !row.speaker_agent_id || !rows.includes(row) || row.handoff_closed || row.readable?.partial) return getState();
    const peers = reviewPeers(row, mode);
    if (!peers.length || mode && !reviewable(row)) return getState();
    resetStages();
    retireRoute();
    const selected = mode ? peers.length === 1 ? peers[0].agent_id : "" : nodes.recipient.value;
    const prompt = mode === "return" ? returnTask : reviewTask;
    if (!mode || (reviewMode && reviewMode !== mode) || !nodes.query.value.trim()) nodes.query.value = mode ? prompt : "";
    parent = row; reviewMode = mode;
    status = "ready"; error = null; clearConsent();
    paint({ selected }); nodes.query.focus?.({ preventScroll: true }); return getState();
  }
  function parentCaption() {
    const author = snapshot?.agents.find(agent => agent.agent_id === parent?.speaker_agent_id);
    if (!author) return "";
    const target = snapshot.agents.find(agent => agent.agent_id === nodes.recipient.value &&
      snapshot.group.agent_ids.includes(agent.agent_id) && agent.agent_id !== author.agent_id && routable(agent));
    const route = "Repasse de " + author.name + (target ? " para " + target.name : " · escolha outro destinatário");
    if (reviewMode === "return") return "Devolução única · " + route + " · " + formatGroupMessageTime(parent.created_at).label +
      (evidenceConsent ? " · Sua pergunta e esta revisão, sem histórico ou novas consultas." :
      " · Só sua pergunta e esta revisão serão enviadas, sem rascunho original, histórico ou ferramentas. Inclua na pergunta os trechos necessários.");
    return reviewMode ? "Revisão preparada · " + route + " · " + formatGroupMessageTime(parent.created_at).label +
      " · Apenas a resposta selecionada, sem histórico ou ferramentas." : route;
  }
  function updateParentCaption() {
    paintStages();
    if (parent && nodes.parent.firstElementChild) nodes.parent.firstElementChild.textContent = parentCaption();
    if (!optional.destination) return;
    const target = selectedTarget();
    const model = target && agentModel(models, target);
    if (stageInstalled && staged()) {
      optional.destination.textContent = (target && model ?
        "Agora: " + target.name + " · " + agentModelLabel(models, model) + ". " : "Selecione o primeiro agente. ") +
        "Só o primeiro será chamado. Os demais aguardam sua revisão e autorização em Pedidos interrompidos. " +
        "Até 24 h por pedido e 110 s por etapa. O contexto autorizado pode sair deste computador.";
      return;
    }
    optional.destination.textContent = !snapshot ? "" : !model ?
      (explicitTarget() ? "Escolha o destino antes de autorizar. Neste grupo, envie a um agente por vez." :
        "A mensagem e eventuais repasses podem sair deste computador para o modelo dos destinatários.") :
      agentModelLabel(models, model) + " · " + (parent ? "A mensagem e a resposta selecionada serão enviadas" : "A mensagem será enviada") +
      (isLocalAgentModelRef(target.model_ref) ? " ao serviço local, que pode encaminhar dados." : " ao Codex remoto.");
    if (snapshot && !parent) {
      optional.destination.textContent += " Conforme o perfil, o envio pode incluir histórico e trechos de relatórios autorizados.";
      if (routeButton && !target) optional.destination.append(routeButton);
    }
  }
  // Never infer the original from adjacency, generated prose or timestamps.
  function linkedOriginal(review, authorId) {
    if (!review?.readable?.analysis || review.readable.partial || review.speaker_agent_id === authorId) return null;
    const source = rows.find(row => row.message_id === review.parent_message_id);
    if (!source?.readable?.analysis || source.readable.partial || source.parent_message_id !== null ||
        source.speaker_agent_id !== authorId || rows.indexOf(source) >= rows.indexOf(review)) return null;
    return source;
  }
  function returnEvidence() {
    if (inbox || reviewMode !== "return" || !parent?.return_to_agent_id) return null;
    const review = rows.find(row => row.message_id === parent.message_id);
    const source = linkedOriginal(review, parent.return_to_agent_id);
    if (source?.projection.schema_version !== "jarvis-local-dialogue-tools-v2" ||
        source.readable.replyKind !== "report_analysis") return null;
    const reports = new Set(source.readable.citations.map(item => item.sourceRef));
    if (reports.size !== source.projection.result.dialogue_tools_observation_count) return null;
    return source;
  }
  function paintEvidenceConsent() {
    const source = returnEvidence();
    if (!source) return;
    const label = make("label", "group-author-evidence");
    const input = make("input", "group-author-evidence-consent");
    input.type = "checkbox"; input.autocomplete = "off"; input.checked = false;
    if (optional.destination) input.setAttribute("aria-describedby", "live-group-chat-destination");
    evidenceConsent = input;
    const refs = [...new Set(source.readable.citations.map(item => item.sourceRef))];
    label.append(input, make("span", "", "Autorizar também o envio da análise original e dos trechos citados ao modelo do autor: " + refs.join(", ")));
    nodes.parent.append(label);
    listen(input, "change", () => {
      nodes.consent.checked = nodes["delegation-consent"].checked = false;
      clearInputError(); render();
    }, rowListeners);
  }
  // Sources describe the original only. This page has no proof that the final
  // model received the excerpts or that the review verified their contents.
  function missionMemory(article, final, members) {
    const review = rows.find(row => row.message_id === final.parent_message_id);
    const source = linkedOriginal(review, final.speaker_agent_id);
    if (!source || review.handoff_closed || review.return_to_agent_id || rows.indexOf(review) >= rows.indexOf(final)) return;
    const panel = make("details", "chat-message-details group-mission-memory");
    panel.append(make("summary", "chat-message-actions", "Memória da missão"));
    for (const [label, step] of [["Análise", source], ["Revisão", review]]) {
      const member = members.find(agent => agent.agent_id === step.speaker_agent_id);
      if (!member) return;
      panel.append(make("strong", "group-message-parent", label + " · " + member.name));
      const prose = make("div", "chat-message-recall");
      renderStructuredText(document, prose, step.readable.analysis);
      panel.append(prose);
    }
    const quotes = source.readable.citations ?? [];
    if (quotes.length) {
      const sources = make("section", "group-mission-sources");
      sources.setAttribute("aria-label", "Fontes da análise original");
      const title = "Fontes da análise original" + (source.readable.evidenceMode === "injected_transport" ? " · transporte de teste" : "");
      sources.append(make("strong", "group-source-heading", title));
      for (const { sourceRef, quote } of quotes) {
        const citation = make("p", "chat-message-citation");
        citation.append(make("strong", "group-source-ref", sourceRef), make("span", "group-source-quote", quote));
        sources.append(citation);
      }
      article.append(sources);
    }
    article.append(panel);
  }

  function paint({ prepend = false, forceFollow = false, selected = nodes.recipient.value } = {}) {
    hideSuggestions();
    const scroller = optional.scroll;
    const measurable = scroller && [scroller.scrollTop, scroller.scrollHeight, scroller.clientHeight].every(Number.isFinite);
    const scroll = measurable ? { top: scroller.scrollTop, height: scroller.scrollHeight,
      nearEnd: scroller.scrollHeight - scroller.clientHeight - scroller.scrollTop <= 48 } : null;
    for (const remove of rowListeners.splice(0)) remove(); actionButtons.splice(0);
    if (evidenceConsent?.checked) clearConsent();
    evidenceConsent = null;
    nodes.members.textContent = ""; nodes.recipient.textContent = ""; nodes.messages.textContent = ""; nodes.parent.textContent = "";
    nodes.parent.hidden = parent === null;
    const placeholder = make("option", "", explicitTarget() ? "Escolha um destinatário" : "Use @menções ou escolha"); placeholder.value = "";
    nodes.recipient.append(placeholder);
    if (snapshot) {
      const members = snapshot.agents.filter(agent => snapshot.group.agent_ids.includes(agent.agent_id));
      for (const agent of members) {
        const allowed = canTarget(agent, parent, reviewMode);
        const label = agentModelLabel(models, agentModel(models, agent)) ?? "Modelo indisponível";
        const chip = make("button", "group-member"); chip.type = "button"; chip.title = agent.role;
        chip.setAttribute("aria-label", "@" + agent.name);
        const copy = make("span", "group-member-copy"); copy.append(make("strong", "", agent.name),
          make("span", "group-member-role", agent.status === "paused" ? "Pausado" : roleSummary(agent.role)));
        if (explicitTarget() || !agentModel(models, agent)) {
          chip.setAttribute("aria-label", "@" + agent.name + " · " + label);
          copy.append(make("span", "group-member-engine", label));
        }
        chip.append(avatar(agent.name, members.indexOf(agent)), copy);
        actionButtons.push({ button: chip, allowed, memberId: agent.agent_id });
        listen(chip, "click", () => {
          if (!canSend() || !allowed) return;
          acceptedRoute = null;
          clearConsent(); clearInputError();
          if (reviewMode || staged()) nodes.recipient.value = agent.agent_id;
          else {
            nodes.query.value += (nodes.query.value && !/\s$/.test(nodes.query.value) ? " " : "") + mentionFor(agent, members) + " ";
            nodes.recipient.value = explicitTarget() ? agent.agent_id : "";
          }
          updateParentCaption(); render(); nodes.query.focus?.();
        }, rowListeners); nodes.members.append(chip);
        if (allowed) { const option = make("option", "", agent.name + " · " + label); option.value = agent.agent_id; nodes.recipient.append(option); }
      }
      nodes.recipient.value = members.some(agent => agent.agent_id === selected && canTarget(agent, parent, reviewMode)) ? selected : "";
      if (parent) {
        const caption = make("span", "", parentCaption());
        if (reviewMode) caption.title = parent.created_at + " · " + parent.message_id;
        nodes.parent.append(caption);
        const label = reviewMode === "return" ? "Descartar devolução" : reviewMode ? "Descartar revisão" : "Cancelar repasse";
        const clear = make("button", "secondary"); clear.type = "button"; clear.title = label;
        clear.setAttribute("aria-label", label); clear.append(icon("close"), make("span", "group-sr-only", label));
        actionButtons.push({ button: clear, allowed: true });
        listen(clear, "click", () => { if (canSend()) { clearParent(); paint(); } }, rowListeners); nodes.parent.append(clear);
        paintEvidenceConsent();
      }
      for (const row of shownRows()) {
        const author = members.find(agent => agent.agent_id === row.speaker_agent_id), readable = row.readable;
        const label = author ? author.name : "Você";
        const article = make("article", "chat-message group-message"); article.dataset.groupMessageId = row.message_id;
        article.dataset.role = author ? "assistant" : "user";
        if (author) article.dataset.speakerAgentId = author.agent_id;
        const meta = make("p", "chat-message-meta group-message-meta"), stamp = formatGroupMessageTime(row.created_at);
        article.setAttribute("aria-label", label + " · " + stamp.label);
        const time = make("time", "", stamp.label); time.title = stamp.title;
        if (stamp.datetime !== null) time.setAttribute("datetime", stamp.datetime);
        meta.append(avatar(label, author ? members.indexOf(author) : 0), make("strong", "", label), time);
        if (readable?.evidenceMode === "injected_transport") meta.append(make("span", "group-message-evidence", "transporte de teste"));
        const body = make("div", "chat-message-body");
        if (author && readable?.analysis && !readable.partial) renderStructuredText(document, body, readable.analysis);
        else body.textContent = readable?.analysis ?? row.content;
        article.append(meta, body);
        if (row.parent_message_id && !inbox) {
          const source = rows.find(item => item.message_id === row.parent_message_id);
          const sourceAuthor = members.find(agent => agent.agent_id === source?.speaker_agent_id);
          article.append(make("p", "group-message-parent", sourceAuthor ? "Repasse de " + sourceAuthor.name : "Continuação de uma resposta do grupo"));
        }
        const interrupted = row.interrupted_run_id && shownPage().runs.find(run => run.run_id === row.interrupted_run_id &&
          interruptedRun(run) && run.parent_message_id === row.parent_message_id);
        if (interrupted) {
          if (inbox) {
            const recipients = interrupted.recipient_ids.map(id => inbox.page.agents.find(agent => agent.agent_id === id).name);
            article.append(make("p", "group-message-parent", (row.parent_message_id ? "Repasse para " : "Para ") + recipients.join(", ")));
          }
          const paused = interrupted.status === "paused";
          article.append(make("p", paused ? "group-message-parent" : "chat-message-warning", paused ?
            "Por etapas · aguardando sua decisão. Encerrar preserva as respostas e não chama os próximos agentes." :
            "Pedido interrompido. Encerrar não reenvia a mensagem, não desfaz efeitos e não apaga respostas."));
          if (resumable(row, interrupted)) paintResume(article, row, interrupted);
          const button = make("button", "secondary group-handoff", paused ? "Encerrar etapas" : "Encerrar pedido interrompido");
          button.type = "button";
          actionButtons.push({ button, reconcile: true });
          listen(button, "click", () => closeInterruption(row), rowListeners);
          article.append(button);
        }
        if (author) {
          const details = make("details", "chat-message-details");
          const summary = make("summary", "chat-message-actions");
          summary.append(icon("source"), make("span", "", readable?.partial || !readable?.citations?.length ? "Registro integral" : "Fontes e registro integral"));
          details.append(summary);
          // A partial answer consists of verified excerpts, not a finished analysis.
          const sources = readable?.partial ? article : details;
          for (const citation of readable?.citations ?? []) sources.append(make("p", "chat-message-citation", citation.sourceRef + "\n" + citation.quote));
          if (readable?.recall) details.append(make("p", "chat-message-recall", readable.recall));
          details.append(make("pre", "chat-message-canonical", row.content));
          if (!inbox && row.handoff_closed && !readable?.partial) missionMemory(article, row, members);
          article.append(details);
          if (readable?.partial) {
            article.dataset.status = "partial";
            meta.append(make("span", "chat-message-warning", "Resultado parcial · relatórios incompletos, sem repasse"));
          } else if (row.handoff_closed) {
            meta.append(make("span", "group-message-evidence", "Resposta final · repasses encerrados"));
            article.dataset.status = "final";
          } else {
            const action = (mode, label) => {
              const button = make("button", "secondary group-handoff"); button.type = "button";
              if (!mode) button.append(icon("handoff"));
              button.append(make("span", "", label));
              actionButtons.push({ button, allowed: reviewPeers(row, mode).length > 0 });
              listen(button, "click", () => chooseParent(row, mode), rowListeners); article.append(button);
            };
            if (!row.return_to_agent_id || reviewPeers(row).length) {
              action(null, "Delegar");
              if (reviewable(row)) action("review", "Preparar revisão");
            }
            const original = members.find(agent => agent.agent_id === row.return_to_agent_id);
            if (original && reviewable(row)) action("return", "Devolver a " + original.name);
            article.append(createCopyButton(document, () => readable?.analysis ?? row.content, {
              className: "secondary group-chat-copy chat-copy-button",
              available: () => available() && shownRows().includes(row),
            }));
          }
        }
        nodes.messages.append(article);
      }
    }
    if (optional.empty) {
      optional.empty.hidden = shownRows().length > 0 || snapshot === null;
      optional.empty.textContent = !inbox ? originalEmpty : inbox.before ?
        "Não há mais pedidos nesta página. Use Atualizar grupo para ver os mais recentes." :
        "Nenhum pedido interrompido neste grupo.";
    }
    paintRoute();
    updateParentCaption();
    render();
    if (scroll) {
      if (inbox) scroller.scrollTop = 0;
      else if (prepend) scroller.scrollTop = scroll.top + scroller.scrollHeight - scroll.height;
      else if (forceFollow || scroll.nearEnd) scroller.scrollTop = scroller.scrollHeight;
      else scroller.scrollTop = scroll.top;
    }
  }
  function invalidate() {
    generation++; const old = current; current = null;
    if (old) { clearTimeout(old.timer); old.controller.abort(); old.reject(new GroupFailure("cancelled")); }
  }
  function clear() {
    retireRoute();
    resetStages();
    resumeOffer = pendingResume = null; resumed = stageDelivered = false;
    invalidate(); clearParent(); pendingReceipt = pendingClosure = null; groupId = null; snapshot = inbox = null; rows = []; nextCursor = activeRun = null;
    uncertain = cancelPending = false; error = null; status = available() ? "idle" : "disconnected";
    followNextPage = interruptionClosed = false;
    nodes.query.value = ""; clearConsent(); paint();
  }
  async function operation(action, { write = false, timeout = readTimeoutMs } = {}) {
    if (!canRead()) return getState();
    resumed = stageDelivered = false;
    if (resumeOffer) { resumeOffer = null; paint(); }
    interruptionClosed = false;
    const binding = sessionRef, selected = groupId, version = ++generation, controller = new AbortController();
    let reject; const retired = new Promise((_yes, no) => { reject = no; });
    const context = { controller, reject, write, timer: null, phase: "submitting", wake: null };
    current = context; status = "loading"; error = null; render();
    const check = () => {
      if (!available() || current !== context || version !== generation || binding !== sessionRef || selected !== groupId || controller.signal.aborted)
        fail("cancelled");
      if (externalBusy) fail("busy");
    };
    context.timer = setTimeout(() => { controller.abort(); reject(new GroupFailure("timeout")); }, timeout);
    try {
      await Promise.race([Promise.resolve().then(() => { check(); return action(controller.signal, check); }), retired]);
      check(); status = error ? "error" : "ready";
    } catch (failure) {
      if (version !== generation || current !== context) return getState();
      status = "error";
      // Each operation clears the previous notice. A receipt observed during
      // this operation remains valid even if fetching the transcript fails.
      if (showingReceipt()) uncertain = true;
      else {
        const unavailable = failure instanceof GroupFailure && ["review_unavailable", "send_unavailable"].includes(failure.message);
        error = unavailable ? failure.message : failure instanceof GroupFailure && failure.message === "timeout" ? "timeout" :
          write || running() || uncertain ? "mutation_unknown" : notice(failure);
        if (write && !unavailable) uncertain = true;
      }
    } finally { clearTimeout(context.timer); if (current === context) current = null; render(); }
    return getState();
  }
  async function call(path, options, parentSignal, expectedCatalog = undefined) {
    const controller = new AbortController(); let reject;
    const expired = new Promise((_yes, no) => { reject = no; });
    const stop = () => { controller.abort(); reject(new GroupFailure("cancelled")); };
    const timer = setTimeout(() => { controller.abort(); reject(new GroupFailure("timeout")); }, readTimeoutMs);
    parentSignal.addEventListener("abort", stop, { once: true });
    try {
      if (parentSignal.aborted) stop();
      return await Promise.race([Promise.resolve().then(() => {
        if (controller.signal.aborted) fail("cancelled");
        if (expectedCatalog !== undefined && expectedCatalog !== models) fail("destination_changed");
        return request(path, { ...options, signal: controller.signal });
      }), expired]);
    } finally { clearTimeout(timer); parentSignal.removeEventListener("abort", stop); }
  }
  function adoptRun(value, expected = null, submitted = null) {
    const next = validateRun(value, snapshot.group.agent_ids, expected);
    if (submitted && (next.parent_message_id !== submitted.parent_message_id ||
      (submitted.recipient_ids.length && JSON.stringify(next.recipient_ids) !== JSON.stringify(submitted.recipient_ids))))
      fail("invalid_response");
    // Typed mentions are resolved only by the host. Bind the first validated
    // list to this exact receipt before polling or checking the room.
    if (pendingReceipt?.recipient_ids === null && expected === pendingReceipt)
      pendingReceipt = Object.freeze({ ...pendingReceipt, recipient_ids: next.recipient_ids });
    // A late status/cancel acknowledgement cannot resurrect completed work.
    if (activeRun?.run_id === next.run_id && activeRun.status !== "running" && next.status === "running") return;
    activeRun = next;
    if (current && !running()) {
      current.phase = "checking";
      current.wake?.();
    }
  }
  async function readInterruptions(signal, check, before = null, receipt = null) {
    const path = "/api/groups/" + groupId + "/interruptions" + (before ? "/before/" + before : "");
    const value = await call(path, { method: "GET" }, signal);
    check();
    const page = validatePage(value, groupId, true);
    if (before && page.next_cursor && BigInt(page.next_cursor) >= BigInt(before)) fail("invalid_response");
    if (before && before === inbox?.page.next_cursor && page.messages.some(row =>
      inbox.page.messages.some(current => current.message_id === row.message_id ||
        current.interrupted_run_id === row.interrupted_run_id))) fail("invalid_response");
    if (pendingClosure || pendingResume) {
      // Resolved requests disappear from this view. Their absence alone is
      // not evidence of closure: require a terminal result from the exact GET.
      const target = pendingClosure ?? pendingResume.run;
      if (!receipt || receipt.run_id !== target.run_id) fail("invalid_response");
      const linked = page.runs.find(run => run.run_id === target.run_id);
      const original = page.messages.find(row => row.message_id === pendingResume?.messageId);
      if (receipt.status === "paused") {
        // A paused run keeps its id across steps. Only a strictly advanced prefix
        // proves the last authorization was consumed, even after a lost ACK.
        if (!pendingResume?.staged || !linked || linked.status !== "paused" ||
          original?.interrupted_run_id !== target.run_id) fail("invalid_response");
        validateRun(linked, page.group.agent_ids, target, false);
        const progress = await call(resumePath(target), { method: "GET" }, signal);
        check();
        const plan = validateResume(progress, groupId, original, linked);
        if (plan.completed.length !== pendingResume.completed + 1) fail("invalid_response");
        stageDelivered = true;
      } else if (linked || original) fail("invalid_response");
      if (pendingResume) {
        resumed = receipt.status === "completed";
        error = receiptNotice(receipt);
        pendingResume = null;
      } else {
        interruptionClosed = receipt.status === "cancelled";
        pendingClosure = null;
      }
    }
    inbox = { page, before };
    clearConsent(); paint();
  }
  function toggleInterruptions() {
    if (!sendReceipts || !inboxToggle || !canReconcile()) return getState();
    clearConsent();
    return operation(async (signal, check) => {
      if (!inbox) return readInterruptions(signal, check);
      await readPage(signal, check);
      if (running()) { await poll(signal, check); await readPage(signal, check); }
    }, { timeout: waitTimeoutMs });
  }
  async function readPage(signal, check, before = null, closure = null) {
    const value = await call(`/api/groups/${groupId}/chat` + (before ? "/before/" + before : ""), { method: "GET" }, signal);
    check(); const page = validatePage(value, groupId);
    // A review and its original can straddle pages. The host is authoritative;
    // never retain a prepared destination across conflicting visible lineage.
    const visible = before ? [...page.messages, ...rows] : page.messages;
    const bound = new Map();
    for (const row of visible) {
      if (row.interrupted_run_id) {
        const prior = bound.get(row.interrupted_run_id);
        if (prior && prior !== row.message_id) fail("invalid_response");
        bound.set(row.interrupted_run_id, row.message_id);
      }
      if (!row.return_to_agent_id) continue;
      const original = visible.find(item => item.message_id === row.parent_message_id);
      if (original && (original.speaker_agent_id !== row.return_to_agent_id || original.parent_message_id !== null)) {
        if (!inbox) { clearParent(); snapshot = null; rows = []; nextCursor = null; paint(); }
        fail("invalid_response");
      }
    }
    const incoming = await Promise.all(page.messages.map(async row => {
      let readable = null;
      if (row.projection) {
        const parser = { "jarvis-local-dialogue-v1": projectDialogueResult,
          "jarvis-local-dialogue-tools-v1": projectDialogueToolsResult,
          "jarvis-local-dialogue-tools-v2": result => projectDialogueToolsResult(result, row.projection.schema_version),
          "jarvis-local-conversation-v1": projectConversationResult }[row.projection.schema_version];
        readable = await parser(row.projection.result);
        if (row.projection.schema_version === "jarvis-local-dialogue-tools-v2" &&
          row.projection.result.dialogue_tools_status === "partial" && !readable?.partial) fail("invalid_response");
      }
      return Object.freeze({ ...row, readable });
    }));
    check();
    if (pendingClosure) {
      // The room only lists recent runs. If an older one fell out of that
      // window, require a terminal GET of the exact previously bound run.
      const row = page.runs.find(run => run.run_id === pendingClosure.run_id);
      if (!closure) fail("invalid_response");
      if (!row && !closure.byGet) {
        if (!sendReceipts) fail("invalid_response");
        const confirmed = await readBoundRun(pendingClosure, signal, check);
        check();
        if (confirmed.status !== closure.receipt.status ||
          confirmed.error_code !== closure.receipt.error_code) fail("invalid_response");
      }
      if (row) {
        validateRun(row, page.group.agent_ids, pendingClosure, false);
        if (row.status !== closure.receipt.status || row.error_code !== closure.receipt.error_code) fail("invalid_response");
      }
      interruptionClosed = closure.receipt.status === "cancelled";
      pendingClosure = null;
    }
    const confirmed = pendingReceipt;
    if (confirmed) {
      // The single-run receipt lacks a group field. Cross-check the group page
      // before releasing the send fence; "unknown" is not a terminal proof.
      const row = page.runs.find(run => run.run_id === confirmed.run_id);
      if (!row || page.group.group_id !== confirmed.group_id || activeRun?.run_id !== row.run_id ||
        !confirmed.recipient_ids ||
        row.status !== activeRun.status || row.error_code !== activeRun.error_code ||
        !(confirmed.staged && row.status === "paused" ||
          ["completed", "failed", "cancelled"].includes(row.status))) fail("invalid_response");
      validateRun(row, page.group.agent_ids, confirmed, false);
      if (confirmed.staged) resetStages();
      if (confirmed.parent_message_id === null) nodes.query.value = "";
      pendingReceipt = null;
      clearParent();
    }
    if (before) {
      for (const row of incoming) {
        const old = rows.find(item => item.message_id === row.message_id);
        if (old && JSON.stringify({ ...old, readable: null }) !== JSON.stringify({ ...row, readable: null })) fail("invalid_response");
      }
      const additions = incoming.filter(row => !rows.some(old => old.message_id === row.message_id));
      if (additions.length + rows.length > 60) fail("invalid_response");
      rows = [...additions, ...rows];
    } else rows = incoming;
    retireRoute();
    const previousTarget = snapshot?.agents.find(agent => agent.agent_id === nodes.recipient.value);
    const currentTarget = page.agents.find(agent => agent.agent_id === nodes.recipient.value);
    const requiredSelection = explicitTarget();
    snapshot = page; nextCursor = page.next_cursor; uncertain = false;
    if (staged() || requiredSelection !== explicitTarget() || JSON.stringify(previousTarget) !== JSON.stringify(currentTarget)) {
      clearConsent();
      if (staged() && stageMembers().length < 2) resetStages();
      if (previousTarget?.model_ref !== currentTarget?.model_ref) nodes.recipient.value = "";
    }
    if (parent) {
      const source = rows.find(row => row.message_id === parent.message_id);
      if (!source || source.handoff_closed || reviewMode && !sameReviewSource(source, parent)) {
        const draft = nodes.query.value;
        clearParent();
        if (inbox) nodes.query.value = draft;
      }
    }
    if (inbox) { inbox = null; clearConsent(); followNextPage = true; }
    const candidate = page.runs.find(row => row.status === "running");
    if (!activeRun || activeRun.status !== "running") activeRun = candidate ?? (confirmed ? activeRun : page.runs.at(-1)) ?? null;
    if (!interruptionClosed || activeRun?.run_id !== closure?.receipt.run_id) error = receiptNotice(activeRun) ?? error;
    paint({ prepend: before !== null, forceFollow: before === null && followNextPage });
    followNextPage = false;
  }
  async function pause(signal, attempt) {
    const context = current;
    if (!context || signal.aborted) fail("cancelled");
    await new Promise((resolve, reject) => {
      const done = () => {
        clearTimeout(timer);
        signal.removeEventListener("abort", done);
        context.wake = null;
        if (signal.aborted) reject(new GroupFailure("cancelled"));
        else resolve();
      };
      const timer = setTimeout(done, adaptivePollDelay(pollIntervalMs, attempt));
      context.wake = done;
      signal.addEventListener("abort", done, { once: true });
    });
  }
  async function poll(signal, check) {
    const expected = activeRun;
    let attempt = 0;
    while (running()) {
      check(); const value = await call("/api/group-runs/" + expected.run_id, { method: "GET" }, signal); check();
      // Every receipt is validated; a matching running receipt has no new
      // display fields. Keep focus and the status live region stable.
      adoptRun(value, expected);
      if (running()) await pause(signal, attempt++);
      else render();
    }
    error = receiptNotice(activeRun);
  }
  async function readBoundRun(expected, signal, check) {
    const value = await call("/api/group-runs/" + expected.run_id, { method: "GET" }, signal);
    check();
    return validateRun(value, shownPage().group.agent_ids, expected);
  }
  function resumable(row, run) {
    return adaptiveGroups && sendReceipts && inbox?.page.group.group_id === groupId &&
      inbox.page.messages.includes(row) && inbox.page.runs.includes(run) &&
      row.parent_message_id === null && row.speaker_agent_id === null && row.interrupted_run_id === run.run_id &&
      interruptedRun(run) && run.parent_message_id === null && run.recipient_ids.length >= 2;
  }
  const resumePath = run => "/api/groups/" + groupId + "/runs/" + run.run_id + "/resume";
  function paintResume(article, row, run) {
    const offer = resumeOffer?.row === row ? resumeOffer : null;
    const button = make("button", "secondary group-handoff", offer ?
      offer.staged ? "Executar próxima etapa" : "Retomar pendentes" : "Consultar retomada");
    button.type = "button"; button.dataset.resumeAction = offer ? "confirm" : "preview";
    let consent;
    if (offer) {
      const names = ids => ids.map(id => {
        const agent = inbox.page.agents.find(item => item.agent_id === id);
        return agent.name + " · " + (agentModelLabel(models, agentModel(models, agent)) ?? "perfil indisponível");
      }).join("; ");
      article.append(make("p", "group-message-parent", "Já responderam: " + (names(offer.completed) || "ninguém") + "."),
        make("p", "group-message-parent", "Pendentes: " + names(offer.pending) + "."),
        make("p", "chat-message-warning", "Limite restante: " + offer.budget + " chamada(s). " +
          (offer.staged ? "Só o próximo será chamado: " + names(offer.pending.slice(0, 1)) +
            ". Revise antes de prosseguir. Até 24 h desde o pedido, 110 s por etapa. " : "Só os pendentes serão chamados. ") +
          "O pedido e o contexto autorizado podem sair deste computador, inclusive por um serviço local. O prazo original continua valendo."));
      const label = make("label", "group-consent");
      consent = make("input", ""); consent.type = "checkbox"; consent.checked = false;
      consent.dataset.resumeConsent = "true";
      label.append(consent, make("span", "", offer.staged ? "Autorizar só o próximo agente" : "Autorizar apenas os agentes pendentes"));
      article.append(label);
      actionButtons.push({ button: consent, reconcile: true });
      listen(consent, "change", render, rowListeners);
    }
    actionButtons.push({ button, reconcile: true, consent });
    listen(button, "click", () => offer ? confirmResume(offer, consent) : previewResume(row, run), rowListeners);
    article.append(button);
  }
  function previewResume(row, run) {
    if (!canReconcile() || !resumable(row, run)) return getState();
    const catalog = models, requestedAt = Date.now();
    return operation(async (signal, check) => {
      let value;
      try { value = await call(resumePath(run), { method: "GET" }, signal); }
      catch { check(); fail("resume_unavailable"); }
      check();
      const plan = validateResume(value, groupId, row, run);
      const authorized = plan.staged ? plan.pending.slice(0, 1) : plan.pending;
      if (catalog !== models || !resumable(row, run) ||
        authorized.some(id => !inbox.page.agents.some(agent => agent.agent_id === id && routable(agent))))
        fail("resume_unavailable");
      resumeOffer = { ...plan, row, run, catalog, session: sessionRef, requestedAt, authorized };
      paint();
    });
  }
  function confirmResume(offer, consent) {
    if (!canReconcile() || resumeOffer !== offer || consent.checked !== true || offer.catalog !== models ||
      offer.session !== sessionRef || !resumable(offer.row, offer.run)) return getState();
    const { run } = offer;
    const elapsed = Date.now() - offer.requestedAt;
    if (offer.staged && (elapsed < 0 || elapsed >= 110000)) {
      consent.checked = false; resumeOffer = null; paint();
      return invalidInput("stage_recheck");
    }
    const body = { consent: true, proof: offer.proof, recipient_ids: [...offer.authorized] };
    consent.checked = false;
    // Retire the plan before dispatch. The reconciliation fence contains no proof or draft.
    pendingResume = { run, messageId: offer.row.message_id, terminal: null, staged: offer.staged,
      completed: offer.completed.length, running: false };
    return operation(async (signal, check) => {
      if (offer.catalog !== models || !resumable(offer.row, run)) {
        pendingResume = null; fail("resume_unavailable");
      }
      let ack;
      try { ack = await call(resumePath(run), { method: "POST", body }, signal, offer.catalog); }
      catch { check(); return reconcileResume(signal, check); }
      check();
      const receipt = validateRun(ack, inbox.page.group.agent_ids, run);
      if (receipt.status === "unknown" || receipt.status === "paused" && !offer.staged) fail("invalid_response");
      if (receipt.status !== "running") pendingResume.terminal = receipt;
      else { pendingResume.running = true; render(); }
      return reconcileResume(signal, check);
    }, { timeout: waitTimeoutMs });
  }
  async function reconcileResume(signal, check) {
    const pending = pendingResume;
    let attempt = 0;
    for (;;) {
      check();
      const receipt = await readBoundRun(pending.run, signal, check);
      check();
      const wasRunning = pending.running;
      pending.running = receipt.status === "running";
      if (receipt.status === "unknown" || pending.terminal && (receipt.status !== pending.terminal.status ||
        receipt.error_code !== pending.terminal.error_code)) fail("invalid_response");
      if (receipt.status !== "running") {
        if (receipt.status !== "paused") pending.terminal = receipt;
        return readInterruptions(signal, check, inbox.before, receipt);
      }
      if (!wasRunning) render();
      await pause(signal, attempt++);
    }
  }
  function closeInterruption(row) {
    if (!canReconcile() || !shownRows().includes(row) || row.speaker_agent_id !== null) return getState();
    const expected = shownPage().runs.find(run => run.run_id === row.interrupted_run_id &&
      interruptedRun(run) && run.parent_message_id === row.parent_message_id);
    if (!expected) return getState();
    clearConsent();
    return operation(async (signal, check) => {
      const fresh = await readBoundRun(expected, signal, check);
      check();
      if (fresh.status !== expected.status || fresh.error_code !== expected.error_code) {
        error = "interruption_changed";
        if (inbox) await readInterruptions(signal, check, inbox.before);
        else await readPage(signal, check);
        return;
      }
      // From here even a timeout can mean success. Keep the tab locked to
      // GET-only reconciliation, independent of the normal send/review path.
      pendingClosure = expected; render();
      const result = await call("/api/group-runs/" + expected.run_id + "/cancel", { method: "POST", body: {} }, signal);
      check();
      const receipt = validateRun(result, shownPage().group.agent_ids, expected);
      if (receipt.status !== "cancelled" || receipt.error_code !== "group_chat_cancelled") fail("invalid_response");
      if (inbox) {
        const confirmed = await readBoundRun(expected, signal, check);
        check();
        if (confirmed.status !== receipt.status || confirmed.error_code !== receipt.error_code) fail("invalid_response");
        return readInterruptions(signal, check, inbox.before, confirmed);
      }
      await readPage(signal, check, null, { receipt, byGet: false });
    });
  }
  function refresh() {
    return operation(async (signal, check) => {
      if (pendingResume) return reconcileResume(signal, check);
      if (pendingClosure) {
        const receipt = await readBoundRun(pendingClosure, signal, check);
        check();
        if (!["completed", "failed", "cancelled"].includes(receipt.status)) fail("invalid_response");
        if (inbox) return readInterruptions(signal, check, inbox.before, receipt);
        await readPage(signal, check, null, { receipt, byGet: true });
        return;
      }
      if (inbox) return readInterruptions(signal, check);
      if (pendingReceipt) {
        const receipt = await call("/api/group-runs/" + pendingReceipt.run_id, { method: "GET" }, signal);
        check(); adoptRun(receipt, pendingReceipt);
        if (activeRun.status === "unknown") fail("invalid_response");
        render();
      }
      if (pendingReceipt || running()) await poll(signal, check);
      await readPage(signal, check);
      if (running()) { await poll(signal, check); await readPage(signal, check); }
    }, { timeout: waitTimeoutMs });
  }
  function invalidInput(code = "invalid_input") { status = "error"; error = code; render(); return getState(); }
  function send() {
    if (!canSend()) return getState();
    const content = nodes.query.value, consent = nodes.consent.checked === true;
    const mentioned = /(?:^|\s)@\S/u.test(content), recipient = nodes.recipient.value;
    const allReports = reports?.checked === true;
    const withEvidence = evidenceConsent?.checked === true;
    if (withEvidence && (evidenceConsent.disabled || !returnEvidence() || recipient !== parent.return_to_agent_id)) {
      clearConsent(); return invalidInput("review_recipient_required");
    }
    const byStage = staged();
    if (byStage && (allReports || !validStages() || stage.toggle.disabled || nodes["delegation-consent"].checked)) {
      clearConsent(); return invalidInput("stage_invalid");
    }
    if (allReports && (reports.disabled || !reportTarget())) {
      clearConsent();
      return invalidInput("recipient_required");
    }
    if (reviewMode && (content.includes("@") || !reviewPeers(parent, reviewMode).some(agent => agent.agent_id === recipient)))
      return invalidInput("review_recipient_required");
    if (explicitTarget() && !validId(recipient, "agent")) return invalidInput("recipient_required");
    const ids = byStage ? stageIds() : !explicitTarget() && !reviewMode && !allReports && mentioned ? [] :
      validId(recipient, "agent") ? [recipient] : [];
    if (!text(content, 4000) || !consent || (!mentioned && !ids.length)) return invalidInput();
    if (ids.some(id => !snapshot.group.agent_ids.includes(id) ||
      !snapshot.agents.some(agent => agent.agent_id === id && routable(agent)))) return invalidInput();
    if (parent && (nodes["delegation-consent"].checked !== true || (!mentioned && ids[0] === parent.speaker_agent_id)))
      return invalidInput("delegation_required");
    if (reviewMode && snapshot.runs.some(row => row.status === "unknown" &&
      row.parent_message_id === parent.message_id && row.recipient_ids.includes(recipient))) {
      clearConsent(); return invalidInput("review_unresolved");
    }
    const body = { content, recipient_ids: ids, consent: true, parent_message_id: parent?.message_id ?? null,
      delegation_consent: parent !== null && nodes["delegation-consent"].checked === true };
    const reviewSource = reviewMode ? parent : null, mode = reviewMode, catalog = models;
    const keyedSend = sendReceipts && parent === null;
    clearConsent();
    return operation(async (signal, check) => {
      if (reviewSource || keyedSend) {
        const identity = await receiptIdentity(crypto, keyedSend ? "send" : withEvidence ? "return-evidence" : mode);
        check();
        if (reviewSource !== parent || reviewMode !== mode || catalog !== models || byStage !== staged() ||
          byStage && (!validStages() || JSON.stringify(stageIds()) !== JSON.stringify(ids)) ||
          nodes.query.value !== content || nodes.recipient.value !== recipient)
          fail(keyedSend ? "send_unavailable" : "review_unavailable");
        if (keyedSend) {
          body.send_key = identity.key;
          if (allReports) body.coverage = "all_authorized";
          if (byStage) body.staged = true;
        } else body.review_key = identity.key;
        if (mode === "return") body.return_review = true;
        if (withEvidence) body.author_evidence_consent = true;
        // Tab-local pointer only. Neither the key nor content is persisted here.
        pendingReceipt = Object.freeze({ group_id: groupId, run_id: identity.runId, staged: byStage,
          parent_message_id: body.parent_message_id, recipient_ids: ids.length ? Object.freeze([...ids]) : null });
        render();
      }
      followNextPage = true;
      let value;
      try {
        value = await call(`/api/groups/${groupId}/messages`, { method: "POST", body }, signal, catalog);
      } catch (failure) {
        if (failure instanceof GroupFailure && failure.message === "destination_changed") {
          check();
          pendingReceipt = null; followNextPage = false; error = "destination_changed";
          return;
        }
        const unavailable = pendingReceipt !== null && isGroupProfileRefusal(failure, body);
        if (byStage && !isGroupSendRefusal(failure, body)) {
          check();
          const receipt = await readBoundRun(pendingReceipt, signal, check);
          check(); adoptRun(receipt, pendingReceipt);
          if (activeRun.status === "unknown") fail("invalid_response");
          render();
          await poll(signal, check); await readPage(signal, check);
          return;
        }
        if (keyedSend ? !isGroupSendRefusal(failure, body) :
          !unavailable && !(failure instanceof AgentDestinationUnavailable)) throw failure;
        check();
        // Confirmed pre-admission refusal only. Never retire a pending receipt
        // on a failed receipt read or a lost acknowledgement.
        pendingReceipt = null; followNextPage = false;
        error = keyedSend || unavailable ? failure.message : "agent_destination_unavailable";
        return;
      }
      check();
      adoptRun(value, pendingReceipt, body);
      uncertain = false; nodes.query.value = ""; clearParent(); paint();
      await poll(signal, check); await readPage(signal, check);
    }, { write: true, timeout: waitTimeoutMs });
  }
  async function cancel() {
    if (!available() || !running() || cancelPending || externalBusy) return getState();
    const binding = sessionRef, selected = groupId, expected = activeRun, version = generation;
    const controller = new AbortController(); cancelPending = true; render();
    try {
      const value = await call("/api/group-runs/" + expected.run_id + "/cancel", { method: "POST", body: {} }, controller.signal);
      if (disposed || controller.signal.aborted || binding !== sessionRef || selected !== groupId || version !== generation) return getState();
      if (!running() || activeRun.run_id !== expected.run_id) return getState();
      adoptRun(value, expected);
      if (!running()) {
        error = receiptNotice(activeRun);
        if (!pendingReceipt && activeRun.status !== "unknown") uncertain = false;
        if (!current) status = error ? "error" : "ready";
      }
    } catch {
      if (binding === sessionRef && selected === groupId && version === generation && running() &&
        activeRun.run_id === expected.run_id) error = "cancel_unknown";
    }
    finally { if (binding === sessionRef && selected === groupId) { cancelPending = false; render(); } }
    return getState();
  }
  function update(state) {
    if (disposed) return getState();
    const next = state?.paired === true && validId(state.sessionRef, "session") ? state.sessionRef : null;
    externalBusy = state?.busy === true || ["connecting", "submitting", "waiting", "issued", "running"].includes(state?.status);
    const changed = Object.hasOwn(state ?? {}, "agentModels") && state.agentModels !== models;
    const target = changed && snapshot?.agents.find(agent => agent.agent_id === nodes.recipient.value);
    const priorLabel = target && agentModel(models, target)?.label;
    if (changed) models = state.agentModels;
    if (next !== sessionRef) { sessionRef = next; clear(); }
    else if (changed && snapshot) {
      retireRoute();
      resumeOffer = null;
      clearConsent();
      if (staged() && stageMembers().length < 2) resetStages();
      if (target && priorLabel !== agentModel(models, target)?.label) nodes.recipient.value = "";
      paint();
    }
    else render();
    return getState();
  }
  async function open(id) {
    if (!available() || externalBusy || !validId(id, "group") || current || (held() && id !== groupId)) return getState();
    const changed = id !== groupId, binding = sessionRef, initiallyFocused = document.activeElement;
    let focusRetired = false;
    const retireFocus = () => { focusRetired = true; };
    if (changed) {
      for (const event of ["pointerdown", "keydown", "focusin"]) document.addEventListener?.(event, retireFocus);
      clear(); groupId = id; followNextPage = true;
    }
    try {
      const state = await refresh(), active = document.activeElement;
      if (changed && !focusRetired && available() && sessionRef === binding && groupId === id && state.status === "ready" &&
        !state.errorCode && !held() && (!active || active === document.body || active === initiallyFocused)) nodes.query.focus?.({ preventScroll: true });
      return state;
    } finally { if (changed) for (const event of ["pointerdown", "keydown", "focusin"]) document.removeEventListener?.(event, retireFocus); }
  }
  function close() { if (!closeBlocked()) clear(); return getState(); }
  listen(nodes.refresh, "click", refresh); listen(nodes.form, "submit", send); listen(nodes.cancel, "click", cancel);
  // A lost acknowledgement is not authority to repeat a POST. Read the same receipt or page.
  if (optional.retry) listen(optional.retry, "click", () => {
    if (!canRetryRead()) return;
    clearConsent();
    return refresh();
  });
  function destinationChanged() {
    acceptedRoute = null;
    hideSuggestions(); clearConsent(); clearInputError(); updateParentCaption(); render();
  }
  listen(nodes.recipient, "change", destinationChanged);
  if (stageInstalled) for (const field of [stage.toggle, stage.second, stage.third])
    listen(field, "change", destinationChanged);
  listen(nodes.query, "input", () => {
    clearConsent();
    const retire = acceptedRoute && nodes.query.value.includes("@");
    if (retire) { retireRoute(); updateParentCaption(); }
    if (clearInputError() || retire) render();
    else updateComposerMetrics();
    showRoute();
    showSuggestions();
  });
  if (mentionMenu) {
    nodes.query.setAttribute("aria-controls", "live-group-chat-mention-menu");
    nodes.query.setAttribute("aria-autocomplete", "list");
    const blur = event => {
      if (!mentionMenu.contains?.(event.relatedTarget)) hideSuggestions();
    };
    nodes.query.addEventListener("click", hideSuggestions);
    nodes.query.addEventListener("blur", blur);
    listeners.push(() => nodes.query.removeEventListener("click", hideSuggestions),
      () => nodes.query.removeEventListener("blur", blur));
  }
  for (const field of [nodes.consent, nodes["delegation-consent"], reports].filter(Boolean))
    listen(field, "change", () => { if (clearInputError() || field === reports) render(); });
  function submitShortcut(event) {
    if (suggestion && !event.defaultPrevented && !event.isComposing && event.keyCode !== 229) {
      if (event.key === "Escape") { event.preventDefault(); hideSuggestions(); return; }
      if (["ArrowUp", "ArrowDown"].includes(event.key) && !event.shiftKey) {
        event.preventDefault();
        const count = suggestion.matches.length;
        suggestion.index = (suggestion.index + (event.key === "ArrowDown" ? 1 : -1) + count) % count;
        highlightSuggestion(); return;
      }
      if (event.key === "Enter" || event.key === "Tab") {
        if (!event.shiftKey) {
          event.preventDefault();
          if (!event.repeat) chooseSuggestion(suggestion.index);
        }
        return;
      }
      if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) hideSuggestions();
    }
    if (!(sendsOnShortcut(event) || plainEnter() && sendsOnEnter(event)) ||
        event.repeat || event.defaultPrevented || !canSend() || nodes.send.disabled ||
        !nodes.consent.checked || (parent && !nodes["delegation-consent"].checked)) return;
    event.preventDefault();
    if (typeof nodes.form.requestSubmit === "function") nodes.form.requestSubmit(nodes.send);
    else void send();
  }
  nodes.query.addEventListener("keydown", submitShortcut);
  listeners.push(() => nodes.query.removeEventListener("keydown", submitShortcut));
  if (inboxToggle) listen(inboxToggle, "click", toggleInterruptions);
  listen(nodes.older, "click", () => {
    if (held() || olderCursor() === null || (!inbox && rows.length >= 60)) return getState();
    return operation((signal, check) => inbox ? readInterruptions(signal, check, inbox.page.next_cursor) :
      readPage(signal, check, nextCursor));
  });
  listen(nodes.close, "click", close);
  render();
  return Object.freeze({ update, open, close, refresh, pageHide() { if (!disposed) { sessionRef = null; clear(); } }, getState,
    dispose() { if (disposed) return; disposed = true; sessionRef = null; clear();
      for (const remove of listeners.splice(0)) remove(); status = "disposed"; render(); } });
}
