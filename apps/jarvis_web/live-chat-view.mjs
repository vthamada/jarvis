// Ephemeral presentation of admitted Core results. Never a memory/transport authority.
// Reload/disconnect discards this bounded view, not the Core's canonical records.
const same = (a, b) => a && b && Object.keys(a).length === Object.keys(b).length &&
  Object.keys(a).every((key) => a[key] === b[key]);
const submitKey = (event) => event?.key === "Enter" && !event.shiftKey && !event.altKey &&
  !event.repeat && !event.defaultPrevented && !event.isComposing && event.keyCode !== 229;
export const sendsOnEnter = (event) => submitKey(event) && !event.ctrlKey && !event.metaKey;
export const sendsOnShortcut = (event) => submitKey(event) && Boolean(event.ctrlKey || event.metaKey);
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
// Only present validated readable prose. Never interpret links or HTML, and
// preserve the whole literal message if any code delimiter is ambiguous.
export function renderStructuredText(doc, container, rawText) {
  const value = String(rawText ?? "");
  container.textContent = value;
  if (!value || value.length > 65536 || /\r(?!\n)|~~~/u.test(value)) return;
  if (!/(?:^|\n)(?:\s*[-*]\s|\s*\d+\.\s|#{1,3}\s)|\r?\n\s*\r?\n|\*\*|`/.test(value)) return;
  const lines = value.split(/\r?\n/);
  if (lines.length > 2048) return;
  const parts = [];
  let list = null, paragraph = [], language = null, code = [];
  function flush() {
    if (!paragraph.length) return;
    const p = doc.createElement("p"); p.className = "chat-paragraph";
    appendInline(doc, p, paragraph.join("\n")); parts.push(p);
    paragraph = [];
  }
  for (const line of lines) {
    if (line.includes("```")) {
      flush(); list = null;
      if (language === null) {
        const opening = /^```([A-Za-z0-9_.+#-]{0,32})[ \t]*$/.exec(line);
        if (!opening) return;
        language = opening[1];
      } else {
        const chunk = code.join("\n");
        if (!/^```[ \t]*$/.test(line) || !chunk.trim()) return;
        const pre = doc.createElement("pre"); pre.className = "chat-code-block";
        pre.dataset.language = language || "Código";
        pre.setAttribute("aria-label", language ? "Código: " + language : "Código");
        const body = doc.createElement("code"); body.className = "chat-code-text";
        body.textContent = chunk; pre.append(body); parts.push(pre);
        language = null; code = [];
      }
      continue;
    }
    if (language !== null) { code.push(line); continue; }
    const item = /^\s*(?:[-*]|(\d{1,9})\.)\s+(.+)$/.exec(line);
    if (item) {
      flush();
      const kind = item[1] ? "ol" : "ul";
      if (list?.tagName.toLowerCase() !== kind) {
        list = doc.createElement(kind); list.className = "chat-list"; parts.push(list);
      }
      const li = doc.createElement("li");
      if (item[1]) li.setAttribute("value", item[1]);
      appendInline(doc, li, item[2]); list.append(li);
      continue;
    }
    list = null;
    if (!line.trim()) { flush(); continue; }
    const heading = /^#{1,3}\s+(.+)$/.exec(line);
    if (heading) {
      flush();
      const h = doc.createElement("h4"); h.className = "chat-heading-block";
      appendInline(doc, h, heading[1].trim()); parts.push(h);
    } else paragraph.push(line);
  }
  if (language !== null) return;
  flush();
  if (parts.length) { container.textContent = ""; container.append(...parts); }
}

export function createCopyButton(doc, getText, {
  className = "secondary chat-copy-button", label = "Copiar", feedback = null, available = () => true,
} = {}) {
  const button = doc.createElement("button");
  button.type = "button"; button.className = className; button.textContent = label;
  button.setAttribute("aria-label", label + " texto da resposta");
  let timer = null, writing = false;
  function notice(text, copied) {
    if (!available()) return;
    if (feedback) { feedback.textContent = text; return; }
    button.textContent = text;
    if (copied) button.dataset.copied = "true";
    else delete button.dataset.copied;
    if (timer !== null) clearTimeout(timer);
    timer = setTimeout(() => { button.textContent = label; delete button.dataset.copied; timer = null; }, 1800);
    timer.unref?.();
  }
  button.addEventListener("click", async (event) => {
    if (event?.isTrusted === false || (feedback && !event?.isTrusted) || writing || !available()) return;
    event?.preventDefault?.();
    const content = getText();
    if (typeof content !== "string" || !content) return;
    writing = true;
    button.setAttribute("aria-disabled", "true");
    if (feedback) feedback.textContent = "Copiando…";
    try {
      await (doc.defaultView ?? globalThis).navigator.clipboard.writeText(content);
      notice("Copiado", true);
    } catch {
      notice(feedback ? "Não foi possível copiar. Selecione o texto manualmente." : "Copie manualmente", false);
    } finally {
      writing = false;
      button.removeAttribute?.("aria-disabled");
    }
  });
  return button;
}

export function createLiveChatView({ document = globalThis.document, maxTurns = 8 } = {}) {
  if (!Number.isInteger(maxTurns) || maxTurns < 1 || maxTurns > 12) throw new TypeError("invalid_chat_limit");
  const inert = Object.freeze({ update() {}, stage() {}, project() {}, hydrate() {}, clear() {} });
  if (typeof document?.createElement !== "function") return inert;
  const node = (id) => document.getElementById(id);
  const messages = node("live-chat-messages"), empty = node("live-chat-empty"), shell = node("live-shell");
  if (!messages || !empty || !shell) return inert;
  let sessionRef = null, turns = [], staged = null, pending = null, latestTicket = null;
  const make = (tag, className, value = null) => {
    const element = document.createElement(tag); element.className = className;
    if (value !== null) element.textContent = value;
    return element;
  };
  const jump = make("button", "chat-jump-latest", "Última mensagem ↓");
  jump.type = "button";
  jump.hidden = true;
  jump.addEventListener("click", () => {
    const latest = messages.children[messages.children.length - 1];
    if (!latest || jump.hidden) return;
    latest.setAttribute("tabindex", "-1");
    latest.focus({ preventScroll: true });
    latest.scrollIntoView({ block: "start", behavior: "instant" });
  });
  node("live-chat")?.insertBefore(jump, messages);
  // This document scrolls as a whole. Follow the visible end of the transcript,
  // not the bottom of settings/consent. Never move focus or skip the first lines
  // of a long answer, and never schedule a delayed jump after the user scrolls.
  function atTranscriptEnd() {
    const win = document.defaultView;
    if (document.hidden || shell.dataset.groupChat === "active" || shell.dataset.view === "board" ||
        !win?.innerHeight || !messages.getBoundingClientRect || messages.closest?.("[inert]") ||
        messages.contains?.(document.activeElement) || win.getSelection?.()?.isCollapsed === false) return false;
    const rect = messages.getBoundingClientRect();
    return rect.width > 0 && rect.bottom > 0 && rect.bottom <= win.innerHeight + 24;
  }
  function followAnswer(article) {
    const win = document.defaultView, rect = article?.getBoundingClientRect?.();
    if (!rect || !rect.width || rect.bottom <= win.innerHeight) return;
    const distance = Math.min(rect.top - 86, rect.bottom - win.innerHeight + 20);
    if (distance > 0) win.scrollBy?.({ top: distance, behavior: "instant" });
  }
  function copyControl(turn) {
    const box = make("div", "chat-copy-controls");
    const feedback = make("span", "chat-copy-status");
    feedback.setAttribute("role", "status");
    // Only readable text; never traverse the rendered DOM, source quotes or canonical record.
    const readable = () => turn.projection ?
      [turn.projection.analysis, turn.projection.recall].filter(Boolean).join("\n\n") : turn.result.response_text;
    const button = createCopyButton(document, readable, {
      className: "chat-copy-button", feedback, available: () => turns.includes(turn),
    });
    box.append(button, feedback);
    return box;
  }
  function message(role, body, meta, timestamp = null) {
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
    bodyNode.textContent = body;
    article.append(metaNode, bodyNode);
    return article;
  }
  const decisionLabel = (decision) => ({ block: "Bloqueado pelo Core", defer_for_validation: "Requer validação",
    allow_with_conditions: "Permitido com condições" }[decision] ?? null);
  function assistant(turn) {
    const { result, projection } = turn;
    const partial = result.dialogue_tools_status === "partial";
    const qualifier = partial ? "JARVIS · resultado parcial" +
      (result.dialogue_tools_evidence_mode === "injected_transport" ? " · demonstração de teste" : "") :
      projection ? (projection.evidenceMode === "injected_transport" ?
      "JARVIS · demonstração com transporte de teste" : ["dialogue", "dialogue_tools"].includes(projection.presentationKind) ?
        "JARVIS · resposta não verificada" : "JARVIS · análise não verificada") : "JARVIS";
    const awaiting = result.governance_decision === "allow" &&
      (partial || result.dialogue_tools_status === "completed" || result.dialogue_status === "completed" ||
        result.conversation_status === "completed" || result.generative_status === "accepted");
    const article = message("assistant", projection?.analysis ?? (awaiting ?
      (partial ? (turn.archived ? "Consulta parcial. Confira o registro integral." : "Conferindo os trechos disponíveis…") :
        turn.archived ? "Resposta disponível em Fontes e registro integral." :
        "Preparando a leitura da resposta…") : result.response_text), qualifier, result.timestamp);
    if (partial) article.dataset.status = "partial";
    if (!partial && result.governance_decision === "allow" && projection && !projection.partial) {
      renderStructuredText(document, article.children[1], projection.analysis);
    }
    const decision = decisionLabel(result.governance_decision);
    if (decision) article.append(make("p", "chat-message-warning", decision));
    if (projection?.recall) article.append(make("p", "chat-message-recall", projection.recall));
    const details = make("details", "chat-message-details");
    details.append(make("summary", "chat-message-actions", "Fontes e registro integral"));
    if (projection?.citations?.length) {
      const target = partial ? article : make("section", "group-mission-sources");
      if (!partial) {
        target.append(make("strong", "group-message-parent", "Fontes da resposta"));
      }
      for (const citation of projection.citations) target.append(make("blockquote", "chat-message-citation",
        `${citation.sourceRef}\n${citation.quote}`));
      if (!partial) article.append(target);
    }
    if (projection?.assumptions?.length) details.append(make("p", "chat-message-citation",
      "Premissas declaradas\n" + projection.assumptions.join("\n")));
    if (projection?.limitations?.length) details.append(make("p", "chat-message-citation",
      "Limitações declaradas\n" + projection.limitations.join("\n")));
    details.append(make("p", "chat-message-meta", `${result.memory_record_ref} · ${result.timestamp} · sem autorização para ações`),
      make("pre", "chat-message-canonical", result.response_text));
    if (!partial && result.governance_decision === "allow" && (projection || !awaiting)) {
      article.append(copyControl(turn));
    }
    article.append(details);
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
      pending.userNode ??= message("user", pending.query, "Você");
      pending.assistantNode ??= message("assistant", pending.notice, "JARVIS");
      pending.assistantNode.dataset.phase = pending.phase;
      pending.assistantNode.dataset.status = ["waiting", "submitting"].includes(pending.phase) ? "pending" : "stopped";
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
    jump.hidden = children.length < 6;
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
        ["Preparando a leitura da resposta…", "Conferindo os trechos disponíveis…"].includes(turn.assistantNode.children[1].textContent)) {
        turn.assistantNode.children[1].textContent = "Resposta disponível em Fontes e registro integral.";
      }
    },
    update(state) {
      if (!state.sessionRef || state.sessionRef !== sessionRef ||
        ["invalid_response", "foreign_session", "session_expired", "session_refused", "csrf_refused"].includes(state.errorCode)) {
        clear(); sessionRef = state.sessionRef ?? null;
      }
      if (!sessionRef || state.errorCode === "invalid_response") return;
      const starting = state.status === "submitting" && staged && !pending;
      const follow = (starting || (pending && state.status === "completed" && pending.phase !== "stopped")) &&
        atTranscriptEnd();
      if (starting) {
        pending = { query: staged, phase: "submitting", notice: "Enviando seu pedido ao Core…" };
      }
      if (pending && ["waiting", "stopped", "failed"].includes(state.status)) {
        pending.phase = state.status;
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
      if (follow) followAnswer(messages.children[messages.children.length - 1]);
    },
    project(state, projection) {
      if (state.sessionRef !== sessionRef || state.status !== "completed" ||
        latestTicket !== state.ticket || state.result?.governance_decision !== "allow") return;
      const turn = turns.find((item) => item.ticket === state.ticket);
      if (!turn || !same(turn.result, state.result)) return;
      if (!projection) {
        if (!turn.projection && turn.assistantNode) turn.assistantNode.children[1].textContent =
          turn.result.dialogue_tools_status === "partial" ? "Não consegui validar os trechos. Consulte o registro parcial em Fontes e registro integral." :
          "A leitura simplificada não pôde ser validada. A resposta completa está em Fontes e registro integral.";
        return;
      }
      if (typeof projection.analysis !== "string") return;
      if ((turn.result.dialogue_tools_status === "partial") !== (projection.partial === true)) return;
      if (turn.projection) return; // Same immutable canonical result, already validated.
      const follow = !turn.archived && turn === turns[turns.length - 1] && atTranscriptEnd();
      // Only called after the app's strict canonical parser, digest and epoch fence.
      turn.projection = projection;
      // Keep the message and its disclosure/focus stable when readable text arrives.
      if (turn.assistantNode) {
        const updated = assistant(turn), old = turn.assistantNode;
        old.children[0].children[0].textContent = updated.children[0].children[0].textContent;
        const formatted = updated.children[1].children;
        if (formatted.length) {
          old.children[1].textContent = "";
          old.children[1].append(...Array.from(formatted));
        }
        else old.children[1].textContent = projection.analysis;
        const details = Array.from(old.children).find((item) => item.tagName.toLowerCase() === "details");
        const control = Array.from(updated.children).find((item) => item.className === "chat-copy-controls");
        const previous = Array.from(old.children).find((item) => item.className === "chat-copy-controls");
        if (previous) old.removeChild(previous);
        for (const child of Array.from(updated.children)) {
          if (child.tagName.toLowerCase() === "blockquote" || child.className === "group-mission-sources") {
            old.insertBefore(child, details);
          }
        }
        if (projection.recall) old.insertBefore(make("p", "chat-message-recall", projection.recall), details);
        if (control) old.insertBefore(control, details);
        const freshDetails = Array.from(updated.children).find((item) => item.tagName.toLowerCase() === "details");
        // The focused native summary itself remains in place; populate its body once.
        const freshChildren = Array.from(freshDetails.children).slice(1);
        while (details.children.length > 1) details.removeChild(details.children[1]);
        details.append(...freshChildren);
      }
      paint();
      if (follow) followAnswer(turn.assistantNode);
    },
    clear,
  });
}
