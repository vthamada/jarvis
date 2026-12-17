// Authored group conversation only. The host/Core owns identity, models, tools,
// canonical records and delegation admission. No generated prose dispatches work.
import { projectDialogueResult } from "./live-dialogue-projection.mjs";
import { projectDialogueToolsResult } from "./live-dialogue-tools-projection.mjs";
import { projectConversationResult, isProjectionTimestamp } from "./live-conversation-projection.mjs";
import { sendsOnEnter, sendsOnShortcut, renderStructuredText, createCopyButton } from "./live-chat-view.mjs";
import { exactRecord, boundedArray, boundedText, adaptivePollDelay } from "./live-schema.mjs";

const patterns = { session: /^session:\/\/web-live\/[a-f0-9]{32}$/, agent: /^agent-[a-f0-9]{32}$/,
  group: /^group-[a-f0-9]{32}$/, run: /^group-run-[a-f0-9]{32}$/,
  message: /^chat-message-[a-f0-9]{32}$/, request: /^web-request-[a-f0-9]{32}$/ };
const lengths = { session: 51, agent: 38, group: 38, run: 42, message: 45, request: 44 };
const statuses = new Set(["running", "completed", "failed", "cancelled", "unknown"]);
const reviewTask = "Quais pontos da resposta anterior são coerentes e quais precisam de confirmação? Use o repasse como contexto, não como fato verificado.";
const fixedErrors = new Set(["group_chat_refused", "group_chat_unavailable", "group_chat_budget_exhausted",
  "group_chat_cancelled", "group_chat_timed_out", "group_chat_invalid", "group_chat_disabled",
  "analysis_busy", "conversation_unavailable", "agent_profiles_refused"]);
const notices = {
  disconnected: "Pareie a sessão e abra um grupo para conversar.",
  idle: "Abra um grupo para consultar as mensagens salvas.",
  loading: "Abrindo conversa…",
  ready: "Conversa do grupo",
  waiting: "Trabalho em andamento · execução sequencial no Core.",
  invalid_input: "Informe uma mensagem, um destinatário ou @menção e autorize este envio.",
  delegation_required: "Escolha outro agente e autorize explicitamente o repasse desta resposta.",
  review_recipient_required: "Escolha o destinatário da revisão no seletor, sem @menções no texto.",
  invalid_response: "O resultado recebido não pôde ser validado. Nenhuma mensagem foi reenviada.",
  read_failed: "Não foi possível consultar o grupo. Atualize para recuperar por leitura, sem reenviar.",
  mutation_unknown: "O envio pode ter sido aceito. Atualize este grupo para consultar seu estado; não repetimos o pedido.",
  timeout: "A espera terminou. Atualize para consultar o mesmo trabalho ou solicite cancelamento; não reenvie a pergunta.",
  busy: "Aguarde o trabalho atual antes de mudar de grupo ou enviar outra mensagem.",
  unknown: "O trabalho anterior tem resultado incerto após interrupção. Não será executado novamente automaticamente.",
  failed: "O trabalho não foi concluído. Respostas já publicadas continuam no histórico; nada foi repetido.",
  cancelled: "Cancelamento registrado. Isso não desfaz respostas ou trabalho já realizado pelo Core.",
  cancel_unknown: "Não foi possível confirmar o cancelamento. Atualize para consultar o mesmo trabalho.",
  disposed: "Consulta do grupo encerrada.",
};
class GroupFailure extends Error {}
const fail = code => { throw new GroupFailure(code); };
const validId = (value, kind) => typeof value === "string" && value.length === lengths[kind] && patterns[kind].test(value);
const text = boundedText;
const record = (value, fields) => exactRecord(value, fields, () => fail("invalid_response"));
const array = (value, maximum) => boundedArray(value, maximum, () => fail("invalid_response"));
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
  if (expected && (row.run_id !== expected.run_id || row.parent_message_id !== expected.parent_message_id ||
    JSON.stringify(row.recipient_ids) !== JSON.stringify(expected.recipient_ids))) fail("invalid_response");
  return Object.freeze(row);
}
function projection(value, message) {
  if (value === null) return null;
  const row = record(value, ["request_ref", "schema_version", "result"]);
  if (row.request_ref !== message.request_id || !["jarvis-local-dialogue-v1", "jarvis-local-dialogue-tools-v1",
    "jarvis-local-conversation-v1"].includes(row.schema_version)) fail("invalid_response");
  if (row.result === null || typeof row.result !== "object" || Array.isArray(row.result)) fail("invalid_response");
  const fields = Reflect.ownKeys(row.result);
  if (fields.length > 24 || fields.some(key => typeof key !== "string")) fail("invalid_response");
  const result = record(row.result, fields);
  if (Object.values(result).some(value => value !== null && !["string", "number", "boolean"].includes(typeof value)) ||
    !text(result.response_text, 131072) ||
    (message.content !== null && result.response_text !== message.content)) fail("invalid_response");
  return Object.freeze({ ...row, result: Object.freeze(result) });
}
function validatePage(value, groupId) {
  const page = record(value, ["schema_version", "group", "agents", "messages", "next_cursor", "runs"]);
  const group = record(page.group, ["group_id", "title", "agent_ids"]), members = array(group.agent_ids, 8);
  if (page.schema_version !== "jarvis-group-chat-v1" || group.group_id !== groupId || !validId(group.group_id, "group") ||
    !text(group.title, 120) || members.length < 2 || new Set(members).size !== members.length ||
    members.some(id => !validId(id, "agent")) || !cursor(page.next_cursor)) fail("invalid_response");
  const agents = array(page.agents, 32).map(raw => {
    const row = record(raw, ["agent_id", "name", "role", "model_ref", "status"]);
    if (!validId(row.agent_id, "agent") || !text(row.name, 80) || !text(row.role, 2000) ||
      row.model_ref !== "default" || !["active", "paused"].includes(row.status)) fail("invalid_response");
    return Object.freeze(row);
  });
  if (new Set(agents.map(row => row.agent_id)).size !== agents.length || members.some(id => !agents.some(row => row.agent_id === id))) fail("invalid_response");
  const messages = array(page.messages, 20).map(raw => {
    const row = record(raw, ["message_id", "speaker_agent_id", "content", "created_at", "request_id", "parent_message_id", "projection"]);
    const projected = row.speaker_agent_id !== null && row.projection !== null;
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

export function createGroupChatPanel({ document, request, enabled = false, onBusy = () => {},
  onVisibility = () => {}, readTimeoutMs = 10000, waitTimeoutMs = 110000, pollIntervalMs = 500 } = {}) {
  const get = id => document?.getElementById?.("live-group-chat" + (id ? "-" + id : ""));
  const nodes = Object.fromEntries(["", "title", "status", "refresh", "older", "members", "messages", "form", "query", "recipient",
    "consent", "send", "cancel", "close", "parent", "delegation-consent"].map(id => [id || "section", get(id)]));
  const optional = {
    scroll: get("scroll"), empty: get("empty"), delegationWrap: get("delegation-wrap"),
    count: get("count"), inlineError: get("inline-error"), errorRow: get("error-row"),
    retry: get("retry"), mentionMenu: get("mention-menu"),
  };
  let mentionMatches = [], mentionIndex = 0, mentionToken = null;
  const inlineErrors = new Set(["invalid_input", "delegation_required", "review_recipient_required"]);
  const retryableErrors = new Set(["failed", "timeout", "read_failed", "cancelled"]);
  const inert = Object.freeze({ update() {}, open() {}, close() {}, refresh() {}, pageHide() {}, dispose() {},
    getState: () => Object.freeze({ status: "disconnected", sessionRef: null, groupId: null, runId: null, errorCode: null, busy: false }) });
  if (Object.values(nodes).some(node => !node) || typeof document?.createElement !== "function") return inert;
  if (typeof request !== "function" || typeof enabled !== "boolean" || typeof onBusy !== "function" || typeof onVisibility !== "function" ||
    !Number.isFinite(readTimeoutMs) || readTimeoutMs < 1 || readTimeoutMs > 60000 || !Number.isFinite(waitTimeoutMs) ||
    waitTimeoutMs < 1 || waitTimeoutMs > 110000 || !Number.isFinite(pollIntervalMs) || pollIntervalMs < 0 || pollIntervalMs > 5000)
    throw new TypeError("invalid_group_chat_options");
  let sessionRef = null, groupId = null, snapshot = null, rows = [], nextCursor = null, activeRun = null, parent = null;
  let reviewPrepared = false;
  let generation = 0, current = null, disposed = false, externalBusy = false, uncertain = false, cancelPending = false;
  let status = "disconnected", error = null, publishedBusy = false;
  let publishedGroup = null;
  let followNextPage = false;
  const listeners = [], rowListeners = [], actionButtons = [];
  const available = () => enabled && !disposed && sessionRef !== null;
  const running = () => activeRun?.status === "running";
  const held = () => current !== null || running() || uncertain || cancelPending;
  const canRead = () => available() && groupId !== null && current === null && !externalBusy;
  const canSend = () => canRead() && snapshot !== null && !held();
  const getState = () => Object.freeze({ status, sessionRef, groupId, runId: activeRun?.run_id ?? null,
    errorCode: error, busy: held(), parentMessageId: parent?.message_id ?? null });
  function publishBusy() {
    const next = held();
    if (next !== publishedBusy) { publishedBusy = next; try { onBusy(next); } catch { /* Not authority. */ } }
  }
  function render() {
    nodes.section.hidden = !available() || groupId === null;
    nodes.section.setAttribute("aria-busy", String(current !== null));
    nodes.section.dataset.running = String(running());
    nodes.title.textContent = snapshot?.group.title ?? "Conversa do grupo";
    nodes.status.textContent = notices[error ?? (running() ? "waiting" : status)];
    nodes.status.dataset.level = error ? "warning" : "normal";
    if (optional.inlineError) {
      const showInline = error !== null && (inlineErrors.has(error) || retryableErrors.has(error));
      const showRetry = error !== null && retryableErrors.has(error) && canSend() &&
        Boolean((nodes.query.value ?? "").trim());
      optional.inlineError.hidden = !showInline;
      optional.inlineError.textContent = showInline ? notices[error] : "";
      if (optional.errorRow) optional.errorRow.hidden = !showInline;
      if (optional.retry) optional.retry.hidden = !showRetry;
    }
    updateComposerMetrics();
    const activeIds = new Set(running() ? (activeRun?.recipient_ids ?? []) : []);
    for (const { button, allowed, agentId } of actionButtons) {
      button.disabled = !canSend() || !allowed;
      if (agentId) {
        if (activeIds.has(agentId)) button.dataset.activeRecipient = "true";
        else delete button.dataset.activeRecipient;
      }
    }
    nodes.refresh.disabled = !canRead(); nodes.older.disabled = !canRead() || held() || nextCursor === null || rows.length >= 60;
    for (const key of ["query", "recipient", "consent", "delegation-consent", "send"]) nodes[key].disabled = !canSend();
    nodes["delegation-consent"].disabled ||= parent === null;
    nodes["delegation-consent"].hidden = parent === null;
    if (optional.delegationWrap) optional.delegationWrap.hidden = parent === null;
    nodes.cancel.disabled = !available() || !running() || cancelPending || externalBusy;
    nodes.close.disabled = running() || uncertain || cancelPending;
    const visible = available() ? groupId : null;
    if (visible !== publishedGroup) { publishedGroup = visible; try { onVisibility(visible); } catch { /* Not authority. */ } }
    publishBusy();
  }
  function updateComposerMetrics() {
    const length = Array.from(nodes.query.value ?? "").length;
    if (optional.count) {
      optional.count.textContent = `${length.toLocaleString("pt-BR")} / 4.000`;
      optional.count.dataset.level = length > 4000 ? "error" : length >= 3600 ? "warning" : "normal";
    }
    if (nodes.query.style && Number.isFinite(nodes.query.scrollHeight)) {
      nodes.query.style.height = "auto";
      nodes.query.style.height = Math.max(56, Math.min(180, nodes.query.scrollHeight)) + "px";
    }
  }
  function hideMentionMenu() {
    mentionMatches = []; mentionIndex = 0; mentionToken = null;
    if (optional.mentionMenu) { optional.mentionMenu.hidden = true; optional.mentionMenu.textContent = ""; }
  }
  function acceptMention(agent) {
    if (!snapshot || !mentionToken) return;
    const members = snapshot.agents.filter((a) => snapshot.group.agent_ids.includes(a.agent_id));
    const inserted = mentionFor(agent, members) + " ";
    const currentText = nodes.query.value ?? "";
    const nextValue = currentText.slice(0, mentionToken.start) + inserted + currentText.slice(mentionToken.end);
    nodes.query.value = nextValue;
    nodes.recipient.value = "";
    hideMentionMenu();
    if (parent) clearConsent();
    updateParentCaption();
    updateComposerMetrics();
    const caret = mentionToken ? mentionToken.start + inserted.length : nextValue.length;
    nodes.query.setSelectionRange?.(caret, caret);
    nodes.query.focus?.();
  }
  function paintMentionMenu() {
    const menu = optional.mentionMenu;
    if (!menu) return;
    menu.textContent = "";
    if (!mentionMatches.length) { menu.hidden = true; return; }
    menu.hidden = false;
    mentionMatches.forEach((agent, idx) => {
      const option = make("button", "group-mention-option");
      option.type = "button";
      option.setAttribute("role", "option");
      option.setAttribute("aria-selected", String(idx === mentionIndex));
      if (idx === mentionIndex) option.dataset.selected = "true";
      option.append(make("strong", "", agent.name), make("span", "group-mention-option-role", roleSummary(agent.role)));
      option.addEventListener("click", (event) => { event.preventDefault(); acceptMention(agent); });
      menu.append(option);
    });
  }
  function syncMentionMenu() {
    if (!optional.mentionMenu || !snapshot || !canSend() || reviewPrepared) { hideMentionMenu(); return; }
    const val = nodes.query.value ?? "";
    const pos = typeof nodes.query.selectionStart === "number" ? nodes.query.selectionStart : val.length;
    const before = val.slice(0, pos);
    const match = /(?:^|\s)@([^\s@"]*)$/u.exec(before);
    if (!match) { hideMentionMenu(); return; }
    const prefix = match[1].toLocaleLowerCase();
    const start = pos - match[1].length - 1;
    const eligible = snapshot.agents.filter((agent) =>
      snapshot.group.agent_ids.includes(agent.agent_id) &&
      agent.status === "active" &&
      agent.agent_id !== parent?.speaker_agent_id &&
      (!prefix || agent.name.toLocaleLowerCase().includes(prefix) || agent.agent_id.toLocaleLowerCase().includes(prefix)));
    if (!eligible.length) { hideMentionMenu(); return; }
    mentionMatches = eligible.slice(0, 6);
    mentionIndex = Math.min(mentionIndex, mentionMatches.length - 1);
    mentionToken = { start, end: pos };
    paintMentionMenu();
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
  function clearConsent() { nodes.consent.checked = false; nodes["delegation-consent"].checked = false; }
  function reviewPeers(row) {
    return snapshot.agents.filter(agent => snapshot.group.agent_ids.includes(agent.agent_id) &&
      agent.agent_id !== row.speaker_agent_id && agent.status === "active");
  }
  function reviewable(row) { return row?.projection != null && row.readable != null; }
  function sameReviewSource(source, prepared) {
    if (!reviewable(source) || source.request_id !== prepared.request_id ||
      source.speaker_agent_id !== prepared.speaker_agent_id || source.created_at !== prepared.created_at ||
      source.parent_message_id !== prepared.parent_message_id || source.content !== prepared.content) return false;
    const current = source.projection, original = prepared.projection;
    const fields = Object.keys(original.result);
    return current.request_ref === original.request_ref && current.schema_version === original.schema_version &&
      Object.keys(current.result).length === fields.length &&
      fields.every(key => Object.hasOwn(current.result, key) && Object.is(current.result[key], original.result[key]));
  }
  function clearParent() {
    if (reviewPrepared) nodes.query.value = nodes.recipient.value = "";
    parent = null; reviewPrepared = false; clearConsent();
  }
  function chooseParent(row, prepareReview = false) {
    if (!canSend() || !row.speaker_agent_id || !rows.includes(row)) return getState();
    const peers = prepareReview ? reviewPeers(row) : [];
    if (prepareReview && (!reviewable(row) || peers.length === 0)) return getState();
    parent = row; reviewPrepared = prepareReview;
    const selected = prepareReview ? peers.length === 1 ? peers[0].agent_id : "" : nodes.recipient.value;
    nodes.query.value = prepareReview ? nodes.query.value.trim() ? nodes.query.value : reviewTask : "";
    status = "ready"; error = null; clearConsent();
    paint({ selected }); nodes.query.focus?.({ preventScroll: true }); return getState();
  }
  function parentCaption() {
    const author = snapshot?.agents.find(agent => agent.agent_id === parent?.speaker_agent_id);
    if (!author) return "";
    const target = snapshot.agents.find(agent => agent.agent_id === nodes.recipient.value &&
      snapshot.group.agent_ids.includes(agent.agent_id) && agent.agent_id !== author.agent_id && agent.status === "active");
    const route = "Repasse de " + author.name + (target ? " para " + target.name : " · escolha outro destinatário");
    return reviewPrepared ? "Revisão preparada · " + route + " · " + formatGroupMessageTime(parent.created_at).label : route;
  }
  function updateParentCaption() {
    if (parent && nodes.parent.firstElementChild) nodes.parent.firstElementChild.textContent = parentCaption();
  }
  function paint({ prepend = false, forceFollow = false, selected = nodes.recipient.value } = {}) {
    const scroller = optional.scroll;
    const measurable = scroller && [scroller.scrollTop, scroller.scrollHeight, scroller.clientHeight].every(Number.isFinite);
    const scroll = measurable ? { top: scroller.scrollTop, height: scroller.scrollHeight,
      nearEnd: scroller.scrollHeight - scroller.clientHeight - scroller.scrollTop <= 48 } : null;
    for (const remove of rowListeners.splice(0)) remove(); actionButtons.splice(0);
    nodes.members.textContent = ""; nodes.recipient.textContent = ""; nodes.messages.textContent = ""; nodes.parent.textContent = "";
    nodes.parent.hidden = parent === null;
    const placeholder = make("option", "", "Use @menções ou escolha"); placeholder.value = "";
    nodes.recipient.append(placeholder);
    if (snapshot) {
      const members = snapshot.agents.filter(agent => snapshot.group.agent_ids.includes(agent.agent_id));
      for (const agent of members) {
        const allowed = agent.status === "active" && agent.agent_id !== parent?.speaker_agent_id;
        const chip = make("button", "group-member"); chip.type = "button"; chip.title = agent.role;
        chip.setAttribute("aria-label", "@" + agent.name);
        const copy = make("span", "group-member-copy"); copy.append(make("strong", "", agent.name),
          make("span", "group-member-role", agent.status === "paused" ? "Pausado" : roleSummary(agent.role)));
        chip.append(avatar(agent.name, members.indexOf(agent)), copy);
        actionButtons.push({ button: chip, allowed, agentId: agent.agent_id });
        listen(chip, "click", () => {
          if (!canSend() || !allowed) return;
          if (parent) clearConsent();
          if (reviewPrepared) nodes.recipient.value = agent.agent_id;
          else {
            nodes.query.value += (nodes.query.value && !/\s$/.test(nodes.query.value) ? " " : "") + mentionFor(agent, members) + " ";
            nodes.recipient.value = "";
          }
          updateParentCaption(); updateComposerMetrics(); nodes.query.focus?.();
        }, rowListeners); nodes.members.append(chip);
        if (allowed) { const option = make("option", "", agent.name); option.value = agent.agent_id; nodes.recipient.append(option); }
      }
      nodes.recipient.value = members.some(agent => agent.agent_id === selected && agent.status === "active" &&
        agent.agent_id !== parent?.speaker_agent_id) ? selected : "";
      if (parent) {
        const caption = make("span", "", parentCaption());
        if (reviewPrepared) caption.title = parent.created_at + " · " + parent.message_id;
        nodes.parent.append(caption);
        const label = reviewPrepared ? "Descartar revisão" : "Cancelar repasse";
        const clear = make("button", "secondary"); clear.type = "button"; clear.title = label;
        clear.setAttribute("aria-label", label); clear.append(icon("close"), make("span", "group-sr-only", label));
        actionButtons.push({ button: clear, allowed: true });
        listen(clear, "click", () => { if (canSend()) { clearParent(); paint(); } }, rowListeners); nodes.parent.append(clear);
      }
      for (const row of rows) {
        const author = members.find(agent => agent.agent_id === row.speaker_agent_id), readable = row.readable;
        const label = author ? author.name : "Você";
        const article = make("article", "chat-message group-message"); article.dataset.groupMessageId = row.message_id;
        article.dataset.role = author ? "assistant" : "user";
        if (author) article.dataset.speakerAgentId = author.agent_id;
        const meta = make("p", "chat-message-meta group-message-meta"), stamp = formatGroupMessageTime(row.created_at);
        const time = make("time", "", stamp.label); time.title = stamp.title;
        if (stamp.datetime !== null) time.setAttribute("datetime", stamp.datetime);
        meta.append(avatar(label, author ? members.indexOf(author) : 0), make("strong", "", label), time);
        if (readable?.evidenceMode === "injected_transport") meta.append(make("span", "group-message-evidence", "transporte de teste"));
        const body = make("div", "chat-message-body");
        if (author && readable?.analysis) renderStructuredText(document, body, readable.analysis);
        else body.textContent = readable?.analysis ?? row.content;
        article.append(meta, body);
        if (row.parent_message_id) {
          const source = rows.find(item => item.message_id === row.parent_message_id);
          const sourceAuthor = members.find(agent => agent.agent_id === source?.speaker_agent_id);
          article.append(make("p", "group-message-parent", sourceAuthor ? "Repasse de " + sourceAuthor.name : "Continuação de uma resposta do grupo"));
        }
        if (author) {
          const details = make("details", "chat-message-details");
          const summary = make("summary", "chat-message-actions"); summary.append(icon("source"), make("span", "", "Fontes e registro integral")); details.append(summary);
          for (const citation of readable?.citations ?? []) details.append(make("p", "chat-message-citation", citation.sourceRef + "\n" + citation.quote));
          if (readable?.recall) details.append(make("p", "chat-message-recall", readable.recall));
          details.append(make("pre", "chat-message-canonical", row.content)); article.append(details);
          const handoff = make("button", "secondary group-handoff"); handoff.type = "button";
          handoff.append(icon("handoff"), make("span", "", "Delegar"));
          actionButtons.push({ button: handoff, allowed: members.some(agent => agent.agent_id !== author.agent_id && agent.status === "active") });
          listen(handoff, "click", () => chooseParent(row), rowListeners); article.append(handoff);
          if (reviewable(row)) {
            const review = make("button", "secondary group-handoff", "Preparar revisão"); review.type = "button";
            actionButtons.push({ button: review, allowed: reviewPeers(row).length > 0 });
            listen(review, "click", () => chooseParent(row, true), rowListeners); article.append(review);
          }
          article.append(createCopyButton(document, () => readable?.analysis ?? row.content, { className: "secondary group-handoff chat-copy-button" }));
        }
        nodes.messages.append(article);
      }
    }
    if (optional.empty) optional.empty.hidden = rows.length > 0 || snapshot === null;
    render();
    if (scroll) {
      if (prepend) scroller.scrollTop = scroll.top + scroller.scrollHeight - scroll.height;
      else if (forceFollow || scroll.nearEnd) scroller.scrollTop = scroller.scrollHeight;
      else scroller.scrollTop = scroll.top;
    }
  }
  function invalidate() {
    generation++; const old = current; current = null;
    if (old) { clearTimeout(old.timer); old.controller.abort(); old.reject(new GroupFailure("cancelled")); }
  }
  function clear() {
    invalidate(); clearParent(); groupId = null; snapshot = null; rows = []; nextCursor = activeRun = null;
    uncertain = cancelPending = false; error = null; status = available() ? "idle" : "disconnected";
    followNextPage = false;
    nodes.query.value = ""; clearConsent(); hideMentionMenu(); paint();
  }
  async function operation(action, { write = false, timeout = readTimeoutMs } = {}) {
    if (!canRead()) return getState();
    const binding = sessionRef, selected = groupId, version = ++generation, controller = new AbortController();
    let reject; const retired = new Promise((_yes, no) => { reject = no; });
    const context = { controller, reject, timer: null }; current = context; status = "loading"; error = null; render();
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
      status = "error"; error = failure instanceof GroupFailure && failure.message === "timeout" ? "timeout" :
        write || running() || uncertain ? "mutation_unknown" : notice(failure);
      if (write) uncertain = true;
    } finally { clearTimeout(context.timer); if (current === context) current = null; render(); }
    return getState();
  }
  async function call(path, options, parentSignal) {
    const controller = new AbortController(); let reject;
    const expired = new Promise((_yes, no) => { reject = no; });
    const stop = () => { controller.abort(); reject(new GroupFailure("cancelled")); };
    const timer = setTimeout(() => { controller.abort(); reject(new GroupFailure("timeout")); }, readTimeoutMs);
    parentSignal.addEventListener("abort", stop, { once: true });
    try {
      if (parentSignal.aborted) stop();
      return await Promise.race([Promise.resolve().then(() => {
        if (controller.signal.aborted) fail("cancelled");
        return request(path, { ...options, signal: controller.signal });
      }), expired]);
    } finally { clearTimeout(timer); parentSignal.removeEventListener("abort", stop); }
  }
  function adoptRun(value, expected = null, submitted = null) {
    const next = validateRun(value, snapshot.group.agent_ids, expected);
    if (submitted && (next.parent_message_id !== submitted.parent_message_id ||
      (submitted.recipient_ids.length && JSON.stringify(next.recipient_ids) !== JSON.stringify(submitted.recipient_ids))))
      fail("invalid_response");
    // A late status/cancel acknowledgement cannot resurrect completed work.
    if (activeRun?.run_id === next.run_id && activeRun.status !== "running" && next.status === "running") return;
    activeRun = next;
  }
  async function readPage(signal, check, before = null) {
    const value = await call(`/api/groups/${groupId}/chat` + (before ? "/before/" + before : ""), { method: "GET" }, signal);
    check(); const page = validatePage(value, groupId);
    const incoming = await Promise.all(page.messages.map(async row => {
      let readable = null;
      if (row.projection) {
        const parser = { "jarvis-local-dialogue-v1": projectDialogueResult,
          "jarvis-local-dialogue-tools-v1": projectDialogueToolsResult,
          "jarvis-local-conversation-v1": projectConversationResult }[row.projection.schema_version];
        readable = await parser(row.projection.result);
      }
      return Object.freeze({ ...row, readable });
    }));
    check();
    if (before) {
      for (const row of incoming) {
        const old = rows.find(item => item.message_id === row.message_id);
        if (old && JSON.stringify({ ...old, readable: null }) !== JSON.stringify({ ...row, readable: null })) fail("invalid_response");
      }
      const additions = incoming.filter(row => !rows.some(old => old.message_id === row.message_id));
      if (additions.length + rows.length > 60) fail("invalid_response");
      rows = [...additions, ...rows];
    } else rows = incoming;
    const previousTarget = snapshot?.agents.find(agent => agent.agent_id === nodes.recipient.value);
    snapshot = page; nextCursor = page.next_cursor; uncertain = false;
    if (parent) {
      const source = rows.find(row => row.message_id === parent.message_id);
      if (!source || reviewPrepared && !sameReviewSource(source, parent)) clearParent();
      else if (reviewPrepared && previousTarget &&
        JSON.stringify(previousTarget) !== JSON.stringify(page.agents.find(agent => agent.agent_id === previousTarget.agent_id))) clearConsent();
    }
    const candidate = page.runs.find(row => row.status === "running");
    if (!activeRun || activeRun.status !== "running") activeRun = candidate ?? page.runs.at(-1) ?? null;
    if (activeRun?.status === "unknown") error = "unknown";
    paint({ prepend: before !== null, forceFollow: before === null && followNextPage });
    followNextPage = false;
  }
  async function pause(signal, attempt = 0) {
    const delay = adaptivePollDelay(pollIntervalMs, attempt);
    await new Promise((resolve, reject) => {
      const cancel = () => { clearTimeout(timer); reject(new GroupFailure("cancelled")); };
      const timer = setTimeout(() => { signal.removeEventListener("abort", cancel); resolve(); }, delay);
      signal.addEventListener("abort", cancel, { once: true });
      if (signal.aborted) cancel();
    });
  }
  async function poll(signal, check) {
    const expected = activeRun;
    let attempt = 0;
    while (running()) {
      check(); const value = await call("/api/group-runs/" + expected.run_id, { method: "GET" }, signal); check();
      adoptRun(value, expected); render();
      if (running()) await pause(signal, attempt++);
    }
    if (activeRun.status !== "completed") error = activeRun.status === "unknown" ? "unknown" : activeRun.status === "cancelled" ? "cancelled" : "failed";
  }
  function refresh() {
    return operation(async (signal, check) => {
      if (running()) await poll(signal, check);
      await readPage(signal, check);
      if (running()) { await poll(signal, check); await readPage(signal, check); }
    }, { timeout: waitTimeoutMs });
  }
  function invalidInput(code = "invalid_input") { status = "error"; error = code; render(); return getState(); }
  function send() {
    if (!canSend()) return getState();
    const content = nodes.query.value, consent = nodes.consent.checked === true;
    const mentioned = /(?:^|\s)@\S/u.test(content), recipient = nodes.recipient.value;
    if (reviewPrepared && (!validId(recipient, "agent") || content.includes("@")))
      return invalidInput("review_recipient_required");
    const ids = !reviewPrepared && mentioned ? [] : validId(recipient, "agent") ? [recipient] : [];
    if (!text(content, 4000) || !consent || (!mentioned && !ids.length)) return invalidInput();
    if (ids.some(id => !snapshot.group.agent_ids.includes(id) ||
      !snapshot.agents.some(agent => agent.agent_id === id && agent.status === "active"))) return invalidInput();
    if (parent && (nodes["delegation-consent"].checked !== true || (!mentioned && ids[0] === parent.speaker_agent_id)))
      return invalidInput("delegation_required");
    const body = { content, recipient_ids: ids, consent: true, parent_message_id: parent?.message_id ?? null,
      delegation_consent: parent !== null && nodes["delegation-consent"].checked === true };
    clearConsent();
    followNextPage = true;
    return operation(async (signal, check) => {
      const value = await call(`/api/groups/${groupId}/messages`, { method: "POST", body }, signal); check();
      adoptRun(value, null, body);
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
      adoptRun(value, expected);
    } catch { if (binding === sessionRef && selected === groupId && version === generation) error = "cancel_unknown"; }
    finally { if (binding === sessionRef && selected === groupId) { cancelPending = false; render(); } }
    return getState();
  }
  function update(state) {
    if (disposed) return getState();
    const next = state?.paired === true && validId(state.sessionRef, "session") ? state.sessionRef : null;
    externalBusy = state?.busy === true || ["connecting", "submitting", "waiting", "issued", "running"].includes(state?.status);
    if (next !== sessionRef) { sessionRef = next; clear(); } else render();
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
  function close() { if (!running() && !uncertain && !cancelPending) clear(); return getState(); }
  listen(nodes.refresh, "click", refresh); listen(nodes.form, "submit", send); listen(nodes.cancel, "click", cancel);
  listen(nodes.recipient, "change", () => { if (parent) clearConsent(); if (error && inlineErrors.has(error)) { error = null; status = "ready"; render(); } updateParentCaption(); });
  listen(nodes.query, "input", () => {
    if (parent) clearConsent();
    if (error && inlineErrors.has(error)) { error = null; status = "ready"; render(); }
    else updateComposerMetrics();
    syncMentionMenu();
  });
  const onQueryKeydown = (event) => {
    if (mentionMatches.length) {
      if (event.key === "ArrowDown") {
        event.preventDefault(); mentionIndex = (mentionIndex + 1) % mentionMatches.length; paintMentionMenu(); return;
      }
      if (event.key === "ArrowUp") {
        event.preventDefault(); mentionIndex = (mentionIndex - 1 + mentionMatches.length) % mentionMatches.length; paintMentionMenu(); return;
      }
      if (event.key === "Escape") { event.preventDefault(); hideMentionMenu(); return; }
      if ((event.key === "Enter" || event.key === "Tab") && !event.shiftKey && !event.isComposing) {
        event.preventDefault(); acceptMention(mentionMatches[mentionIndex]); return;
      }
    }
    if (!nodes.query.disabled && (sendsOnEnter(event) || sendsOnShortcut(event))) {
      event.preventDefault();
      if (typeof nodes.form.requestSubmit === "function") nodes.form.requestSubmit();
      else void send();
    }
  };
  nodes.query.addEventListener("keydown", onQueryKeydown);
  listeners.push(() => nodes.query.removeEventListener("keydown", onQueryKeydown));
  const onConsentChange = () => { if (error && inlineErrors.has(error)) { error = null; status = "ready"; render(); } };
  nodes.consent.addEventListener("change", onConsentChange);
  listeners.push(() => nodes.consent.removeEventListener("change", onConsentChange));
  nodes["delegation-consent"].addEventListener("change", onConsentChange);
  listeners.push(() => nodes["delegation-consent"].removeEventListener("change", onConsentChange));
  listen(nodes.older, "click", () => !held() && nextCursor !== null && rows.length < 60 ? operation((signal, check) => readPage(signal, check, nextCursor)) : getState());
  if (optional.retry) {
    listen(optional.retry, "click", () => {
      if (!canSend()) return;
      error = null; status = "ready"; render();
      if (!nodes.consent.checked) nodes.consent.focus?.();
      else nodes.query.focus?.();
    });
  }
  listen(nodes.close, "click", close);
  render();
  return Object.freeze({ update, open, close, refresh, pageHide() { if (!disposed) { sessionRef = null; clear(); } }, getState,
    dispose() { if (disposed) return; disposed = true; sessionRef = null; clear();
      for (const remove of listeners.splice(0)) remove(); status = "disposed"; render(); } });
}
