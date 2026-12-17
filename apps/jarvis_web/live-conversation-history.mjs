// Navigation only. The paired controller owns transport/CSRF and the Core owns
// every transcript. This panel neither stores messages nor grants model access.
const SESSION = /^session:\/\/web-live\/[a-f0-9]{32}$/;
const CONVERSATION = /^conversation-[a-f0-9]{32}$/;
const notices = {
  disconnected: "Pareie esta sessão para abrir as conversas salvas.",
  idle: "Conversas deste workspace local; sem chamadas ao modelo ao navegar.",
  loading: "Abrindo seu histórico local…",
  ready: "Histórico local disponível.",
  disposed: "Consulta de histórico encerrada.",
  invalid_response: "O histórico recebido não pôde ser validado. Nenhuma mensagem foi reenviada.",
  unavailable: "Histórico persistente não habilitado neste servidor.",
  busy: "Aguarde o pedido atual terminar antes de trocar de conversa.",
  timeout: "A consulta de histórico excedeu o prazo. Atualize para consultar novamente.",
  read_failed: "Não foi possível abrir o histórico local. Nenhuma mensagem foi reenviada.",
};
class HistoryFailure extends Error {}
const refuse = () => { throw new HistoryFailure("invalid_response"); };
function record(value, keys) {
  if (value === null || typeof value !== "object" || Array.isArray(value) ||
      ![Object.prototype, null].includes(Object.getPrototypeOf(value)) || Reflect.ownKeys(value).length !== keys.length) refuse();
  const descriptors = Object.getOwnPropertyDescriptors(value);
  if (keys.some((key) => !Object.hasOwn(descriptors, key) || !descriptors[key].enumerable ||
      !Object.hasOwn(descriptors[key], "value"))) refuse();
  return Object.fromEntries(keys.map((key) => [key, descriptors[key].value]));
}
function array(value) {
  if (!Array.isArray(value) || Object.getPrototypeOf(value) !== Array.prototype || value.length > 20 ||
      Reflect.ownKeys(value).length !== value.length + 1) refuse();
  const descriptors = Object.getOwnPropertyDescriptors(value);
  return Array.from({ length: value.length }, (_, index) => {
    const item = descriptors[index];
    if (!item || !item.enumerable || !Object.hasOwn(item, "value")) refuse();
    return item.value;
  });
}
const conversationId = (value) => typeof value === "string" && value.length === 45 && CONVERSATION.test(value);
function utc(value) {
  return typeof value === "string" && value.length <= 32 && !value.startsWith("0000") &&
    /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)$/.test(value) &&
    Number.isFinite(Date.parse(value)) && new Date(value).toISOString().slice(0, 19) === value.slice(0, 19);
}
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
// An absolute local date also remains correct in a tab kept open overnight.
// Keep the UTC stamp and short reference in the searchable, accessible label.
const localDay = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "short", year: "numeric" });
const localTime = new Intl.DateTimeFormat("pt-BR", { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
function localLabel(value) {
  const date = new Date(value);
  const parts = localDay.formatToParts(date);
  const day = parts.filter(part => part.type !== "literal").map(part => part.value).join(" ");
  return day + " · " + localTime.format(date);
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
    olderButton = node("live-history-older");
  const inert = Object.freeze({ setSession() {}, setOlderAvailable() {}, refresh() {}, refreshMetadata() {}, clear() {}, pageHide() {}, dispose() {},
    getState: () => Object.freeze({ status: "disconnected", sessionRef: null, selectedConversationId: null, errorCode: null }) });
  if (![section, statusNode, listNode, refreshButton, newButton, moreButton, olderButton].every(Boolean) ||
      typeof document?.createElement !== "function") return inert;
  if (![readList, createConversation, selectConversation, onSelect, onOlder, onClear].every((value) => typeof value === "function") ||
      (readPreviews !== null && typeof readPreviews !== "function") ||
      !Number.isSafeInteger(timeoutMs) || timeoutMs < 1 || timeoutMs > 60000) throw new TypeError("invalid_conversation_history_options");
  let sessionRef = null, enabled = false, externalBusy = false, disposed = false, generation = 0, current = null;
  let selected = null, rows = [], nextCursor = null, olderAvailable = false, status = "disconnected", error = null;
  let autoLoadPending = false, previewRequest = null;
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
    moreButton.disabled = busy || nextCursor === null;
    olderButton.disabled = busy || !selected || !olderAvailable;
    section.setAttribute("aria-busy", String(current !== null));
    for (const { button } of entryButtons) {
      button.disabled = busy; button.setAttribute("aria-pressed", String(button.dataset.conversationId === selected));
    }
  }
  function paintList() {
    previewRequest?.abort(); previewRequest = null;
    for (const { button, listener } of entryButtons.splice(0))
      button.removeEventListener("click", listener);
    listNode.textContent = "";
    const labels = rows.map(entry => localLabel(entry.created_at));
    const shortIds = rows.map(entry => entry.conversation_id.slice(-6));
    for (const [index, entry] of rows.entries()) {
      const li = document.createElement("li"), button = document.createElement("button");
      button.type = "button"; button.className = "history-conversation";
      button.dataset.conversationId = entry.conversation_id;
      const local = document.createElement("time"), meta = document.createElement("span"),
        utcStamp = document.createElement("span"),
        reference = document.createElement("span");
      const stamp = entry.created_at.slice(0, 10) + " · " + entry.created_at.slice(11, 19) + " UTC";
      local.className = "history-conv-title";
      local.setAttribute("datetime", entry.created_at);
      local.textContent = labels[index];
      utcStamp.className = "history-utc"; utcStamp.textContent = " · " + stamp + " · ";
      // Two distinct IDs can have identical suffixes. Disambiguate within the
      // bounded page without exposing more characters of the conversation ID.
      const duplicate = labels.some((label, i) => i !== index && label === labels[index] && shortIds[i] === shortIds[index]);
      reference.className = "history-code";
      reference.textContent = (duplicate ? (index + 1) + " / " : "") + shortIds[index];
      button.title = "Horário local · " + local.textContent + " · " + stamp + " · " + reference.textContent;
      button.setAttribute("aria-label", "Conversa · " + button.title);
      meta.className = "history-conv-meta";
      meta.append(utcStamp, reference);
      button.append(local, meta);
      const listener = (event) => { event.preventDefault(); return open(entry.conversation_id); };
      button.addEventListener("click", listener);
      entryButtons.push({ button, listener }); li.append(button); listNode.append(li);
    }
    if (!rows.length && status === "ready") listNode.textContent = "Nenhuma conversa por aqui ainda.";
    render();
  }
  // A page of titles is optional. Never block hydration, change selections,
  // rebuild focused buttons, or retain private titles beyond this list.
  async function addTitles(before) {
    if (!readPreviews || !rows.length) return;
    const request = previewRequest = new AbortController();
    const timer = setTimeout(() => request.abort(), timeoutMs);
    try {
      const titles = await readPreviews({ before, signal: request.signal });
      if (!available() || request.signal.aborted || previewRequest !== request) return;
      for (const { button } of entryButtons) {
        const id = button.dataset.conversationId;
        const title = Object.getOwnPropertyDescriptor(titles, id)?.value;
        if (typeof title !== "string" || !title.trim() || /[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u.test(title) ||
            [...title].length > 120) continue;
        const label = document.createElement("span");
        label.className = "history-preview";
        label.textContent = title.trim() + " ";
        button.prepend(label);
        button.title = label.textContent + "· " + button.title;
        button.setAttribute("aria-label", "Conversa · " + button.title);
      }
    } catch { /* The verified date and short reference remain usable. */ }
    finally { clearTimeout(timer); if (previewRequest === request) previewRequest = null; }
  }
  function invalidate() {
    generation++;
    const previous = current; current = null;
    if (previous) { clearTimeout(previous.timer); previous.controller.abort(); previous.reject(new HistoryFailure("cancelled")); }
  }
  function clear() {
    invalidate(); rows = []; selected = null; nextCursor = null; olderAvailable = false; autoLoadPending = false;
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
    void addTitles(before);
    if (notifySelection && selected && (hydrate || changed)) {
      olderAvailable = false; await onSelect(selected, { signal }); check();
    } else if (notifySelection && changed && !selected) { olderAvailable = false; notifyClear(); }
  }
  function refresh() { return operation((signal, check) => loadList(null, signal, check, true)); }
  function refreshMetadata(onChange) {
    return operation(async (signal, check) => {
      const before = selected;
      await loadList(null, signal, check, false, null, false);
      check();
      if (before !== selected && onChange) await onChange(selected, { signal });
    });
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
  render();
  return Object.freeze({ setSession, refresh, refreshMetadata, clear, getState,
    setOlderAvailable(value) { if (!disposed) { olderAvailable = value === true; render(); } },
    pageHide() { if (!disposed) { sessionRef = null; clear(); } },
    dispose() {
      if (disposed) return; disposed = true; sessionRef = null; clear();
      for (const remove of listeners.splice(0)) remove(); status = "disposed"; render();
    } });
}
