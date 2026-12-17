import { exactRecord, boundedArray, isUtcTimestamp } from "./live-schema.mjs";

// Navigation only. The paired controller owns transport/CSRF and the Core owns
// every transcript. This panel neither stores messages nor grants model access.
const SESSION = /^session:\/\/web-live\/[a-f0-9]{32}$/;
const CONVERSATION = /^conversation-[a-f0-9]{32}$/;
const notices = {
  disconnected: "Pareie esta sessão para abrir as conversas salvas.",
  idle: "Conversas deste workspace local; sem chamadas ao modelo ao navegar.",
  loading: "Abrindo seu histórico local…",
  ready: "Histórico local disponível. Abrir uma conversa não reenvia mensagens.",
  disposed: "Consulta de histórico encerrada.",
  invalid_response: "O histórico recebido não pôde ser validado. Nenhuma mensagem foi reenviada.",
  unavailable: "Histórico persistente não habilitado neste servidor.",
  busy: "Aguarde o pedido atual terminar antes de trocar de conversa.",
  timeout: "A consulta de histórico excedeu o prazo. Atualize para consultar novamente.",
  read_failed: "Não foi possível abrir o histórico local. Nenhuma mensagem foi reenviada.",
};
class HistoryFailure extends Error {}
const refuse = () => { throw new HistoryFailure("invalid_response"); };
const record = (value, keys) => exactRecord(value, keys, refuse);
const array = (value) => boundedArray(value, 20, refuse);
const conversationId = (value) => typeof value === "string" && value.length === 45 && CONVERSATION.test(value);
const utc = isUtcTimestamp;
function validateList(value) {
  const item = record(value, ["schema_version", "selected_conversation_id", "conversations", "next_cursor"]);
  if (item.schema_version !== "jarvis-local-conversation-list-v1" ||
      !(item.selected_conversation_id === null || conversationId(item.selected_conversation_id)) ||
      !(item.next_cursor === null || (typeof item.next_cursor === "string" &&
        /^[1-9][0-9]{0,19}$/.test(item.next_cursor) && BigInt(item.next_cursor) <= 9223372036854775807n))) refuse();
  const conversations = array(item.conversations).map((row) => {
    const entry = record(row, ["conversation_id", "created_at"]);
    if (!conversationId(entry.conversation_id) || !utc(entry.created_at)) refuse();
    return Object.freeze(entry);
  });
  if (new Set(conversations.map((entry) => entry.conversation_id)).size !== conversations.length ||
      (item.next_cursor !== null && conversations.length === 0)) refuse();
  return { ...item, conversations };
}
function validateSelection(value, expected = null) {
  const item = record(value, ["schema_version", "conversation_id"]);
  if (item.schema_version !== "jarvis-local-conversation-selection-v1" || !conversationId(item.conversation_id) ||
      (expected !== null && expected !== item.conversation_id)) refuse();
  return item.conversation_id;
}
function errorCode(error) {
  if (error instanceof HistoryFailure && Object.hasOwn(notices, error.message)) return error.message;
  try {
    if (["history_disabled", "history_unavailable", "conversation_history_disabled"].includes(error?.message)) return "unavailable";
    if (["analysis_busy", "request_busy"].includes(error?.message)) return "busy";
  } catch { /* Arbitrary source exceptions never become presentation. */ }
  return "read_failed";
}

export function createConversationHistoryPanel({ document, readList, readPreviews = null, createConversation, selectConversation,
  onSelect, onOlder = async () => {}, onClear = () => {}, timeoutMs = 10000 } = {}) {
  const node = (id) => document?.getElementById?.(id);
  const section = node("live-history"), statusNode = node("live-history-status"), listNode = node("live-history-list");
  const refreshButton = node("live-history-refresh"), newButton = node("live-history-new"), moreButton = node("live-history-more"),
    olderButton = node("live-history-older"), filterInput = node("live-history-filter");
  const inert = Object.freeze({ setSession() {}, setOlderAvailable() {}, setPreview() {}, refresh() {}, refreshMetadata() {}, clear() {}, pageHide() {}, dispose() {},
    getState: () => Object.freeze({ status: "disconnected", sessionRef: null, selectedConversationId: null, errorCode: null }) });
  if (![section, statusNode, listNode, refreshButton, newButton, moreButton, olderButton].every(Boolean) ||
      typeof document?.createElement !== "function") return inert;
  if (![readList, createConversation, selectConversation, onSelect, onOlder, onClear].every((value) => typeof value === "function") ||
      (readPreviews !== null && typeof readPreviews !== "function") ||
      !Number.isSafeInteger(timeoutMs) || timeoutMs < 1 || timeoutMs > 60000) throw new TypeError("invalid_conversation_history_options");
  let sessionRef = null, enabled = false, externalBusy = false, disposed = false, generation = 0, current = null;
  let selected = null, rows = [], nextCursor = null, olderAvailable = false, status = "disconnected", error = null;
  let autoLoadPending = false, filterQuery = "";
  const previews = new Map();
  const listeners = [], entryButtons = [];
  const available = () => !disposed && enabled && sessionRef !== null;
  const canAct = () => available() && !externalBusy && current === null;
  const getState = () => Object.freeze({ status, sessionRef, selectedConversationId: selected,
    errorCode: error, nextCursor });
  function notifyClear() { try { onClear(); } catch { /* Presentation callback is not authority. */ } }
  function render() {
    section.hidden = !available(); statusNode.textContent = notices[error ?? status];
    const busy = !canAct();
    refreshButton.disabled = busy; newButton.disabled = busy;
    if (filterInput) filterInput.disabled = !available() || !rows.length;
    moreButton.disabled = busy || nextCursor === null;
    olderButton.disabled = busy || !selected || !olderAvailable;
    section.setAttribute("aria-busy", String(current !== null));
    for (const { button } of entryButtons) {
      button.disabled = busy; button.setAttribute("aria-pressed", String(button.dataset.conversationId === selected));
    }
  }
  function formatLocalSummary(iso) {
    try {
      const date = new Date(iso);
      if (!Number.isFinite(date.getTime())) return "Conversa";
      const day = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "2-digit" }).format(date);
      const time = new Intl.DateTimeFormat("pt-BR", { hour: "2-digit", minute: "2-digit", hour12: false }).format(date);
      return `Conversa · ${day} às ${time}`;
    } catch { return "Conversa"; }
  }
  function normalizePreview(text) {
    if (typeof text !== "string") return "";
    const cleaned = text.replace(/\s+/gu, " ").trim();
    if (!cleaned) return "";
    return cleaned.length > 72 ? cleaned.slice(0, 71).trimEnd() + "…" : cleaned;
  }
  function setPreview(id, text) {
    if (disposed || !conversationId(id)) return;
    const title = normalizePreview(text);
    if (!title || previews.get(id) === title) return;
    previews.set(id, title);
    if (rows.some((entry) => entry.conversation_id === id)) paintList();
  }
  function paintList() {
    for (const { button, listener } of entryButtons.splice(0))
      button.removeEventListener("click", listener);
    listNode.textContent = "";
    const needle = filterQuery.trim().toLocaleLowerCase();
    const visible = needle ? rows.filter((entry) => {
      const preview = previews.get(entry.conversation_id) ?? "";
      const label = (preview + " " + formatLocalSummary(entry.created_at) + " " + entry.created_at + " " + entry.conversation_id).toLocaleLowerCase();
      return label.includes(needle);
    }) : rows;
    for (const entry of visible) {
      const li = document.createElement("li"), button = document.createElement("button");
      const title = document.createElement("span"), meta = document.createElement("span");
      button.type = "button"; button.className = "history-conversation";
      button.dataset.conversationId = entry.conversation_id;
      title.className = "history-conv-title";
      const preview = previews.get(entry.conversation_id);
      title.textContent = (preview || formatLocalSummary(entry.created_at)) + " ";
      meta.className = "history-conv-meta";
      meta.textContent = entry.created_at.slice(0, 10) + " · " + entry.created_at.slice(11, 19) +
        " UTC · " + entry.conversation_id.slice(-6);
      button.append(title, meta);
      const listener = (event) => { event.preventDefault(); return open(entry.conversation_id); };
      button.addEventListener("click", listener);
      entryButtons.push({ button, listener }); li.append(button); listNode.append(li);
    }
    if (!rows.length && status === "ready") listNode.textContent = "Nenhuma conversa salva nesta página.";
    else if (rows.length && !visible.length) listNode.textContent = "Nenhuma conversa corresponde ao filtro.";
    render();
  }
  function invalidate() {
    generation++;
    const previous = current; current = null;
    if (previous) { clearTimeout(previous.timer); previous.controller.abort(); previous.reject(new HistoryFailure("cancelled")); }
  }
  function clear() {
    invalidate(); rows = []; selected = null; nextCursor = null; olderAvailable = false; autoLoadPending = false;
    previews.clear();
    filterQuery = ""; if (filterInput) filterInput.value = "";
    status = available() ? "idle" : "disconnected"; error = null; paintList(); notifyClear();
  }
  async function operation(action) {
    if (!canAct()) return getState();
    invalidate(); const version = generation, binding = sessionRef, controller = new AbortController();
    let reject;
    const cancelled = new Promise((_yes, no) => { reject = no; });
    const context = { controller, reject, timer: null };
    current = context; status = "loading"; error = null; render();
    context.timer = setTimeout(() => { controller.abort(); reject(new HistoryFailure("timeout")); }, timeoutMs);
    const check = () => {
      if (!available() || binding !== sessionRef || version !== generation || current !== context || controller.signal.aborted)
        throw new HistoryFailure("cancelled");
      if (externalBusy) throw new HistoryFailure("busy");
    };
    try {
      await Promise.race([Promise.resolve().then(() => { check(); return action(controller.signal, check); }), cancelled]);
      check(); status = "ready";
    } catch (failure) {
      if (version !== generation || current !== context) return getState();
      status = "error"; error = errorCode(failure);
      if (error === "invalid_response") { rows = []; nextCursor = null; paintList(); }
    } finally {
      clearTimeout(context.timer); if (current === context) current = null; render();
    }
    if (!rows.length && status === "ready") paintList();
    return getState();
  }
  async function loadList(before, signal, check, hydrate, expectedSelection = null, notifySelection = true) {
    const payload = await readList({ before, signal }); check(); const page = validateList(payload);
    if (expectedSelection !== null && page.selected_conversation_id !== expectedSelection) refuse();
    const changed = selected !== page.selected_conversation_id;
    rows = page.conversations; nextCursor = page.next_cursor; selected = page.selected_conversation_id; paintList();
    if (readPreviews && rows.length) {
      const binding = sessionRef;
      void Promise.resolve().then(() => readPreviews({ before, signal })).then((map) => {
        if (disposed || binding !== sessionRef || !map || typeof map !== "object") return;
        let updated = false;
        for (const [id, text] of Object.entries(map)) {
          const clean = normalizePreview(text);
          if (conversationId(id) && clean && previews.get(id) !== clean) { previews.set(id, clean); updated = true; }
        }
        if (updated) paintList();
      }).catch(() => { /* Previews are non-authoritative visual hints only. */ });
    }
    if (notifySelection && selected && (hydrate || changed)) {
      olderAvailable = false; await onSelect(selected, { signal }); check();
    } else if (notifySelection && changed && !selected) { olderAvailable = false; notifyClear(); }
  }
  function refresh() { return operation((signal, check) => loadList(null, signal, check, true)); }
  function refreshMetadata() {
    return operation((signal, check) => loadList(null, signal, check, false, null, false));
  }
  function more() {
    if (nextCursor === null) return getState();
    const cursor = nextCursor; return operation((signal, check) => loadList(cursor, signal, check, false));
  }
  function open(id) {
    if (!conversationId(id) || !rows.some((entry) => entry.conversation_id === id)) return getState();
    return operation(async (signal, check) => {
      const response = await selectConversation(id, { signal }); check();
      selected = validateSelection(response, id); olderAvailable = false;
      await onSelect(selected, { signal }); check();
    });
  }
  function create() {
    return operation(async (signal, check) => {
      const response = await createConversation({ signal }); check(); const id = validateSelection(response);
      if (rows.some((entry) => entry.conversation_id === id) || selected === id) refuse();
      selected = id; olderAvailable = false; await onSelect(id, { signal }); check();
      await loadList(null, signal, check, false, id);
    });
  }
  function older() {
    if (!selected || !olderAvailable) return getState();
    const id = selected; return operation(async (signal, check) => { await onOlder(id, { signal }); check(); });
  }
  function setSession(value, { enabled: nextEnabled = false, busy = false } = {}) {
    if (disposed) return getState();
    const next = typeof value === "string" && value.length === 51 && SESSION.test(value) ? value : null;
    const changed = next !== sessionRef || enabled !== (nextEnabled === true);
    sessionRef = next; enabled = nextEnabled === true; externalBusy = busy === true;
    if (changed) {
      clear(); autoLoadPending = available();
    } else render();
    if (autoLoadPending && canAct()) { autoLoadPending = false; void refresh(); }
    return getState();
  }
  function listen(button, action) {
    const listener = (event) => { event.preventDefault(); return action(); };
    button.addEventListener("click", listener); listeners.push(() => button.removeEventListener("click", listener));
  }
  listen(refreshButton, refresh); listen(newButton, create); listen(moreButton, more); listen(olderButton, older);
  if (filterInput) {
    const onFilter = () => { filterQuery = filterInput.value ?? ""; paintList(); };
    filterInput.addEventListener("input", onFilter);
    listeners.push(() => filterInput.removeEventListener("input", onFilter));
  }
  render();
  return Object.freeze({ setSession, refresh, refreshMetadata, clear, getState, setPreview,
    setOlderAvailable(value) { if (!disposed) { olderAvailable = value === true; render(); } },
    pageHide() { if (!disposed) { sessionRef = null; clear(); } },
    dispose() {
      if (disposed) return; disposed = true; sessionRef = null; clear();
      for (const remove of listeners.splice(0)) remove(); status = "disposed"; render();
    } });
}
