// Ephemeral presentation of admitted Core results. Never a memory/transport authority.
// Reload/disconnect discards this bounded view, not the Core's canonical records.
const same = (a, b) => a && b && Object.keys(a).length === Object.keys(b).length &&
  Object.keys(a).every((key) => a[key] === b[key]);
export const sendsOnEnter = (event) => event?.key === "Enter" && !event.shiftKey &&
  !event.altKey && !event.ctrlKey && !event.metaKey && !event.isComposing && event.keyCode !== 229;
export const sendsOnShortcut = (event) => event?.key === "Enter" && !event.shiftKey && !event.altKey &&
  (event.ctrlKey || event.metaKey) && !event.isComposing && event.keyCode !== 229;
export function formatLocalTime(value) {
  if (typeof value !== "string" || !value) return null;
  try {
    const date = new Date(value);
    if (!Number.isFinite(date.getTime())) return null;
    return Object.freeze({
      label: new Intl.DateTimeFormat("pt-BR", { hour: "2-digit", minute: "2-digit", hour12: false }).format(date),
      datetime: value,
      title: value,
    });
  } catch { return null; }
}
const INLINE_TOKEN = /(\*\*[^*\n]+?\*\*|`[^`\n]+`)/g;
function appendInline(doc, target, text) {
  if (!text.includes("**") && !text.includes("`")) { target.textContent = text; return; }
  const parts = text.split(INLINE_TOKEN);
  if (parts.length === 1) { target.textContent = text; return; }
  for (const part of parts) {
    if (!part) continue;
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      const strong = doc.createElement("strong"); strong.textContent = part.slice(2, -2); target.append(strong);
    } else if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      const code = doc.createElement("code"); code.className = "chat-inline-code"; code.textContent = part.slice(1, -1); target.append(code);
    } else if (typeof doc.createTextNode === "function") {
      target.append(doc.createTextNode(part));
    } else {
      const span = doc.createElement("span"); span.textContent = part; target.append(span);
    }
  }
}
// Safe DOM-only structured prose renderer: never uses innerHTML or parses HTML/links.
// Plain single-line text stays literal with zero wrapper overhead.
export function renderStructuredText(doc, container, rawText) {
  const value = String(rawText ?? "");
  container.textContent = "";
  if (!value) return;
  const hasBlock = /(?:^|\n)(?:```|#{1,3} |[-*] |\d+\. )|\n\s*\n/.test(value);
  const hasInline = /\*\*[^*\n]+?\*\*|`[^`\n]+`/.test(value);
  if (!hasBlock && !hasInline) { container.textContent = value; return; }
  const lines = value.replace(/\r\n?/g, "\n").split("\n");
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }
    if (line.trim().startsWith("```")) {
      const codeLines = []; i++;
      while (i < lines.length && !lines[i].trim().startsWith("```")) { codeLines.push(lines[i]); i++; }
      if (i < lines.length) i++;
      const pre = doc.createElement("pre"); pre.className = "chat-code-block";
      const code = doc.createElement("code"); code.textContent = codeLines.join("\n");
      pre.append(code); container.append(pre); continue;
    }
    const heading = /^(#{1,3})\s+(.+)$/.exec(line);
    if (heading) {
      const h = doc.createElement("h4"); h.className = "chat-heading-block";
      appendInline(doc, h, heading[2].trim()); container.append(h); i++; continue;
    }
    if (/^\s*[-*]\s+/.test(line)) {
      const ul = doc.createElement("ul"); ul.className = "chat-list";
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) {
        const li = doc.createElement("li"); appendInline(doc, li, lines[i].replace(/^\s*[-*]\s+/, ""));
        ul.append(li); i++;
      }
      container.append(ul); continue;
    }
    if (/^\s*\d+\.\s+/.test(line)) {
      const ol = doc.createElement("ol"); ol.className = "chat-list";
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
        const li = doc.createElement("li"); appendInline(doc, li, lines[i].replace(/^\s*\d+\.\s+/, ""));
        ol.append(li); i++;
      }
      container.append(ol); continue;
    }
    const paragraph = [];
    while (i < lines.length && lines[i].trim() && !lines[i].trim().startsWith("```") &&
      !/^#{1,3}\s+/.test(lines[i]) && !/^\s*(?:[-*]|\d+\.)\s+/.test(lines[i])) {
      paragraph.push(lines[i]); i++;
    }
    const p = doc.createElement("p"); p.className = "chat-paragraph";
    appendInline(doc, p, paragraph.join("\n")); container.append(p);
  }
}
export function createCopyButton(doc, getText, { className = "secondary chat-copy-button", label = "Copiar" } = {}) {
  const button = doc.createElement("button");
  button.type = "button"; button.className = className; button.textContent = label;
  button.setAttribute("aria-label", label + " resposta");
  let timer = null;
  button.addEventListener("click", async (event) => {
    event?.preventDefault?.();
    const content = getText();
    if (typeof content !== "string" || !content) return;
    const clipboard = globalThis.navigator?.clipboard;
    if (typeof clipboard?.writeText !== "function") return;
    try {
      await clipboard.writeText(content);
      button.textContent = "Copiado";
      button.dataset.copied = "true";
      if (timer !== null) clearTimeout(timer);
      timer = setTimeout(() => { button.textContent = label; delete button.dataset.copied; timer = null; }, 1800);
      timer.unref?.();
    } catch { /* Clipboard permission denied or unavailable; never throws into UI. */ }
  });
  return button;
}
export function createLiveChatView({ document = globalThis.document, maxTurns = 8 } = {}) {
  if (!Number.isInteger(maxTurns) || maxTurns < 1 || maxTurns > 12) throw new TypeError("invalid_chat_limit");
  const inert = Object.freeze({ update() {}, stage() {}, project() {}, hydrate() {}, clear() {} });
  if (typeof document?.createElement !== "function") return inert;
  const node = (id) => document.getElementById(id);
  const messages = node("live-chat-messages"), empty = node("live-chat-empty"), shell = node("live-shell");
  const jumpButton = node("live-chat-jump");
  if (!messages || !empty || !shell) return inert;
  if (jumpButton) {
    jumpButton.addEventListener?.("click", () => {
      const last = messages.children[messages.children.length - 1];
      last?.scrollIntoView?.({ behavior: "auto", block: "end" });
    });
  }
  let sessionRef = null, turns = [], staged = null, pending = null, latestTicket = null;
  const make = (tag, className, value = null) => {
    const element = document.createElement(tag); element.className = className;
    if (value !== null) element.textContent = value;
    return element;
  };
  function message(role, body, meta, timestamp = null, structured = false) {
    const article = make("article", "chat-message"); article.dataset.role = role;
    article.setAttribute("aria-label", role === "user" ? "Sua mensagem" : "Resposta do JARVIS");
    const metaNode = make("p", "chat-message-meta");
    const author = make("span", "chat-message-author", meta);
    metaNode.append(author);
    const stamp = formatLocalTime(timestamp);
    if (stamp) {
      const time = make("time", "chat-message-time", stamp.label);
      time.title = stamp.title; time.setAttribute("datetime", stamp.datetime);
      metaNode.append(time);
    }
    const bodyNode = make("div", "chat-message-body");
    if (structured) renderStructuredText(document, bodyNode, body);
    else bodyNode.textContent = body;
    article.append(metaNode, bodyNode);
    return article;
  }
  const decisionLabel = (decision) => ({ block: "Bloqueado pelo Core", defer_for_validation: "Requer validação",
    allow_with_conditions: "Permitido com condições" }[decision] ?? null);
  function assistant(turn) {
    const { result, projection } = turn;
    const qualifier = projection ? (projection.evidenceMode === "injected_transport" ?
      "JARVIS · demonstração com transporte de teste" : ["dialogue", "dialogue_tools"].includes(projection.presentationKind) ?
        "JARVIS · resposta não verificada" : "JARVIS · análise não verificada") : "JARVIS";
    const awaiting = result.governance_decision === "allow" &&
      (result.dialogue_tools_status === "completed" || result.dialogue_status === "completed" ||
        result.conversation_status === "completed" || result.generative_status === "accepted");
    const visibleBody = projection?.analysis ?? (awaiting ?
      (turn.archived ? "Resposta disponível em Fontes e registro integral." :
        "Preparando a leitura da resposta…") : result.response_text);
    const article = message("assistant", visibleBody, qualifier, result.timestamp, Boolean(projection?.analysis));
    const decision = decisionLabel(result.governance_decision);
    if (decision) article.append(make("p", "chat-message-warning", decision));
    if (projection?.recall) article.append(make("p", "chat-message-recall", projection.recall));
    const details = make("details", "chat-message-details");
    details.append(make("summary", "chat-message-actions", "Fontes e registro integral"));
    if (projection?.citations?.length) {
      for (const citation of projection.citations) details.append(make("p", "chat-message-citation",
        `${citation.sourceRef}\n${citation.quote}`));
    }
    if (projection?.assumptions?.length) details.append(make("p", "chat-message-citation",
      "Premissas declaradas\n" + projection.assumptions.join("\n")));
    if (projection?.limitations?.length) details.append(make("p", "chat-message-citation",
      "Limitações declaradas\n" + projection.limitations.join("\n")));
    details.append(make("p", "chat-message-meta", `${result.memory_record_ref} · ${result.timestamp} · sem autorização para ações`),
      make("pre", "chat-message-canonical", result.response_text));
    article.append(details);
    article.append(createCopyButton(document, () => turn.projection?.analysis ?? turn.result.response_text));
    return article;
  }
  function paint() {
    const children = [];
    for (const turn of turns) {
      turn.userNode ??= message("user", turn.result.query, "Você");
      turn.assistantNode ??= assistant(turn);
      children.push(turn.userNode, turn.assistantNode);
    }
    if (pending) {
      pending.userNode ??= message("user", pending.query, "Você · pedido em andamento");
      pending.assistantNode ??= message("assistant", pending.notice, "JARVIS");
      pending.assistantNode.dataset.status = "pending";
      const body = pending.assistantNode.children[1];
      if (body.textContent !== pending.notice) body.textContent = pending.notice;
      children.push(pending.userNode, pending.assistantNode);
    }
    // Preserve existing nodes, native disclosure state and keyboard focus. Replacing
    // the entire role=log would announce old messages again on every poll/recovery.
    for (let i = 0; i < children.length; i++) {
      if (messages.children[i] !== children[i]) messages.insertBefore(children[i], messages.children[i] ?? null);
    }
    while (messages.children.length > children.length) messages.removeChild(messages.children[children.length]);
    empty.hidden = children.length > 0;
    if (jumpButton) jumpButton.hidden = turns.length < 2;
    shell.dataset.chat = children.length ? "active" : "idle";
  }
  function clear() { turns = []; staged = null; pending = null; latestTicket = null; sessionRef = null; paint(); }
  return Object.freeze({
    hydrate(rows, binding, { prepend = false } = {}) {
      // Only the parent's authenticated, validated history pipeline may hydrate.
      // Archived request refs are not active tickets and never arm speech.
      if (!Array.isArray(rows) || rows.length > 4 || typeof binding !== "string" || pending) return;
      if (!prepend || binding !== sessionRef) clear();
      sessionRef = binding;
      const additions = rows.filter(row => !turns.some(turn => turn.requestRef === row.request_ref ||
        turn.ticket === row.request_ref)).map(row => ({
        ticket: "archive:" + row.request_ref, requestRef: row.request_ref, archived: true,
        result: Object.freeze({ ...row.result }), projection: row.projection ?? null,
      }));
      turns = [...additions, ...turns];
      // Bounded presentation window only. Older canonical pages remain navigable;
      // refreshing the list returns to the latest page. No source row is removed.
      while (turns.length > 12 || (turns.length > 1 && turns.reduce((size, turn) =>
        size + turn.result.response_text.length, 0) > 1572864)) turns.pop();
      paint();
    },
    stage(query) {
      staged = typeof query === "string" && query.trim() && Array.from(query).length <= 4000 ? query : null;
      pending = null; // New explicit submission, not a repeated state notification.
      for (const turn of turns) if (!turn.projection && turn.assistantNode &&
        turn.assistantNode.children[1].textContent === "Preparando a leitura da resposta…") {
        turn.assistantNode.children[1].textContent = "Resposta disponível em Fontes e registro integral.";
      }
    },
    update(state) {
      if (!state.sessionRef || state.sessionRef !== sessionRef ||
        ["invalid_response", "foreign_session", "session_expired", "session_refused", "csrf_refused"].includes(state.errorCode)) {
        clear(); sessionRef = state.sessionRef ?? null;
      }
      if (!sessionRef || state.errorCode === "invalid_response") return;
      if (state.status === "submitting" && staged && !pending) {
        pending = { query: staged, notice: "Enviando seu pedido ao Core…" };
      }
      if (pending && ["waiting", "stopped", "failed"].includes(state.status)) {
        pending.notice = state.status === "waiting" ? "Preparando sua resposta…" :
          "A resposta ainda não foi confirmada. O Core pode continuar; consulte o mesmo pedido.";
      }
      latestTicket = state.ticket ?? null;
      if (state.status === "completed" && state.ticket && state.result) {
        const known = turns.find((turn) => turn.ticket === state.ticket || turn.requestRef === state.ticket);
        // A completed ticket is immutable. A different snapshot is never a silent edit.
        if (known && !(known.archived ? ["query", "response_text", "intent", "governance_decision",
          "memory_record_ref", "timestamp"].every(key => known.result[key] === state.result[key]) :
          same(known.result, state.result))) { clear(); return; }
        if (!known) turns.push({ ticket: state.ticket, result: Object.freeze({ ...state.result }), projection: null });
        while (turns.length > maxTurns || (turns.length > 1 && turns.reduce((size, turn) =>
          size + turn.result.response_text.length, 0) > 524288)) turns.shift();
        staged = null; pending = null;
      } else if (state.errorCode && state.status !== "stopped" && state.status !== "waiting") {
        staged = null; pending = null;
      }
      paint();
    },
    project(state, projection) {
      if (state.sessionRef !== sessionRef || state.status !== "completed" ||
        latestTicket !== state.ticket || state.result?.governance_decision !== "allow") return;
      const turn = turns.find((item) => item.ticket === state.ticket);
      if (!turn || !same(turn.result, state.result)) return;
      if (!projection) {
        if (!turn.projection && turn.assistantNode) turn.assistantNode.children[1].textContent =
          "A leitura simplificada não pôde ser validada. A resposta completa está em Fontes e registro integral.";
        return;
      }
      if (typeof projection.analysis !== "string") return;
      if (turn.projection) return; // Same immutable canonical result, already validated.
      // Only called after the app's strict canonical parser, digest and epoch fence.
      turn.projection = projection;
      // Keep the message and its disclosure/focus stable when readable text arrives.
      if (turn.assistantNode) {
        const updated = assistant(turn), old = turn.assistantNode;
        const freshMeta = Array.from(updated.children[0].children);
        old.children[0].textContent = "";
        if (freshMeta.length) old.children[0].append(...freshMeta);
        else old.children[0].textContent = updated.children[0].textContent;
        renderStructuredText(document, old.children[1], projection.analysis);
        const details = Array.from(old.children).find((item) => item.tagName.toLowerCase() === "details");
        if (projection.recall) old.insertBefore(make("p", "chat-message-recall", projection.recall), details);
        const freshDetails = Array.from(updated.children).find((item) => item.tagName.toLowerCase() === "details");
        // The focused native summary itself remains in place; populate its body once.
        const freshChildren = Array.from(freshDetails.children).slice(1);
        while (details.children.length > 1) details.removeChild(details.children[1]);
        details.append(...freshChildren);
      }
      paint();
    },
    clear,
  });
}
