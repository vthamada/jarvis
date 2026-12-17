// Actual app/controller/history/projectors against an owned DOM fixture.
// History uses injected HTTP only; storage, audio and microphone are forbidden.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { webcrypto } from "node:crypto";

const markup = readFileSync(new URL("../live-index.html", import.meta.url), "utf8");
const ids = [...markup.matchAll(/\bid="([^"]+)"/g)].map((match) => match[1]);
const appUrl = new URL("../live-app.mjs", import.meta.url);
const appSource = readFileSync(appUrl, "utf8").replace(/from "(\.\/[^"\n]+)"/g, (_all, relative) => {
  const local = new URL(relative, appUrl);
  return `from ${JSON.stringify(local.href)}`;
});
const ticket = "web-request-" + "a".repeat(32), sessionRef = "session://web-live/" + "b".repeat(32);
const query = "Compare os relatórios de documentação e observabilidade.";
const marker = "Model-generated analysis (unverified; not facts, grants or action confirmations):";
const analysis = '<img src=x onerror="bad()"> Café 😀 · treze itens.';
const ascii = (value) => JSON.stringify(value).replace(/[\u007f-\uffff]/g,
  (char) => "\\u" + char.charCodeAt(0).toString(16).padStart(4, "0"));
const literal = (value) => ascii(value).replace(/[\[\]()!*_~#:/<>&`]/g,
  (char) => "\\u" + char.charCodeAt(0).toString(16).padStart(4, "0"));
const quote = "Minha preferência é café.", recall = "Você declarou anteriormente: " + ascii(quote);
const canonical = () => 'Final soberana intacta 😀\r\nALLOW · prefixo preservado.\n\n' + [marker,
  "Analysis: " + literal(analysis), 'Selected report: "documentation"',
  "Observed quote: " + literal("Treze itens atuais."), "Conversation recall: " + literal(recall)].join("\n");
const final = (changes = {}) => ({ query, response_text: canonical(), intent: "analysis", governance_decision: "allow",
  memory_record_ref: "mem-record-0123abcd", timestamp: "2026-10-30T12:00:00Z", evidence_mode: "core_local",
  generative_status: "disabled", authority: "none", conversation_status: "completed", conversation_error_code: null,
  conversation_evidence_mode: "injected_transport", conversation_observation_count: 1,
  conversation_analysis_characters: Array.from(analysis).length, conversation_recall_characters: Array.from(recall).length,
  ...changes });
const session = (changes = {}) => ({ schema_version: "jarvis-local-session-v1", authenticated: true,
  session_ref: sessionRef, csrf_token: "c".repeat(64), expires_in_seconds: 900, last_ticket: null, ...changes });
const envelope = (status = "completed", changes = {}) => ({ schema_version: "jarvis-local-conversation-v1", status,
  ticket, error_code: null, result: status === "completed" ? final() : null, ...changes });
const response = (value, status = 200) => new Response(JSON.stringify(value), { status,
  headers: { "content-type": "application/json; charset=utf-8" } });
const flow = (value = final()) => [response(session()), response(envelope("issued"), 201),
  response(envelope("running"), 202), response(envelope("completed", { result: value }))];
const deferred = () => { let resolve; const promise = new Promise((yes) => { resolve = yes; }); return { promise, resolve }; };
const flush = () => new Promise((yes) => setImmediate(yes));
async function settle() { for (let n = 0; n < 12; n++) await flush(); }
async function waitFor(predicate) {
  const deadline = Date.now() + 2000;
  while (!predicate() && Date.now() < deadline) await flush();
  assert.ok(predicate(), "expected owned app boundary");
}
let sequence = 0;
class Element {
  constructor(id) { this.id = id; this.handlers = new Map(); this.disabled = false; this.hidden = false;
    this.value = ""; this.checked = false; this.open = false; this.dataset = {}; this.attributes = new Map(); this._text = ""; this.children = []; this.tagName = "DIV"; }
  set textContent(value) { this._text = String(value); this.children = []; }
  get textContent() { return this._text + this.children.map((child) => child.textContent).join(""); }
  append(...children) { this.children.push(...children); }
  insertBefore(child, reference) { const old = this.children.indexOf(child); if (old >= 0) this.children.splice(old, 1);
    this.children.splice(reference ? this.children.indexOf(reference) : this.children.length, 0, child); }
  removeChild(child) { this.children.splice(this.children.indexOf(child), 1); }
  set innerHTML(_value) { assert.fail("HTML sink forbidden"); }
  setAttribute(name, value) { this.attributes.set(name, value); }
  addEventListener(name, callback) { const handlers = this.handlers.get(name) ?? []; handlers.push(callback); this.handlers.set(name, handlers); }
  removeEventListener(name, callback) { this.handlers.set(name, (this.handlers.get(name) ?? []).filter((fn) => fn !== callback)); }
  async dispatch(name, changes = {}) { await Promise.all((this.handlers.get(name) ?? []).map((fn) => fn({ target: this, preventDefault() {}, ...changes }))); }
  focus() { globalThis.document.activeElement = this; }
}
const projectionIds = ["live-conversation-origin", "live-conversation-analysis", "live-conversation-recall", "live-conversation-citations"];
async function withApp(responses, callback, digest = (...args) => webcrypto.subtle.digest(...args), source = appSource, adaptive = false) {
  const keys = ["document", "window", "fetch", "crypto", "localStorage", "sessionStorage", "Audio", "AudioContext", "navigator"];
  const saved = new Map(keys.map((key) => [key, Object.getOwnPropertyDescriptor(globalThis, key)]));
  const elements = new Map(ids.map((id) => [id, new Element(id)]));
  const node = (id) => { assert.ok(elements.has(id), `missing actual HTML ID ${id}`); return elements.get(id); };
  node("live-shell").dataset.historyEnabled = "true";
  node("live-shell").dataset.adaptiveDialogue = String(adaptive);
  const page = new Element("window"), calls = [], hashes = [], pendingHashes = [];
  let forbiddenCalls = 0;
  const forbidden = () => { forbiddenCalls++; assert.fail("storage/audio/microphone/unscripted IO forbidden"); };
  const values = {
    document: { getElementById: node, createElement(tag) { const item = new Element(""); item.tagName = tag.toUpperCase(); return item; },
      querySelectorAll(selector) { assert.equal(selector, "[data-prompt]"); return []; } },
    window: { addEventListener: page.addEventListener.bind(page) },
    fetch: async (url, init) => {
      if (!/^\/api\/(?:session|pair|tickets|analysis|generative-tickets|generative-analysis|conversation-tickets|conversation|dialogue-tickets|dialogue|disconnect|results\/web-request-[a-f0-9]{32}|conversations(?:\/page\/[1-9][0-9]{0,19}|\/conversation-[a-f0-9]{32}\/(?:select|turns(?:\/before\/[1-9][0-9]{0,19})?))?)$/.test(url)) forbidden();
      calls.push({ url, ...init }); const next = responses.shift(); if (!next) forbidden();
      if (typeof next === "function") return next(url, init); if (next instanceof Error) throw next; return next;
    },
    crypto: { subtle: { digest: async (...args) => { hashes.push(args); const pending = Promise.resolve().then(() => digest(...args)); pendingHashes.push(pending); return pending; } } },
    localStorage: { getItem: forbidden, setItem: forbidden, removeItem: forbidden },
    sessionStorage: { getItem: forbidden, setItem: forbidden, removeItem: forbidden },
    Audio: class { constructor() { forbidden(); } }, AudioContext: class { constructor() { forbidden(); } },
    navigator: { mediaDevices: { getUserMedia: forbidden } },
  };
  for (const [name, value] of Object.entries(values)) Object.defineProperty(globalThis, name, { configurable: true, value });
  try {
    await import("data:text/javascript;base64," + Buffer.from(source + `\n// owned app instance ${++sequence}\n`).toString("base64"));
    await settle();
    await callback({ node, calls, hashes,
      submit: async () => { node("live-query").value = query; node("live-conversation-consent").checked = true; await node("live-form").dispatch("submit"); },
      click: (id) => node(id).dispatch("click"),
      page: (name, persisted = false) => page.dispatch(name, { persisted }),
      finishHashes: async () => { await Promise.allSettled(pendingHashes); await settle(); },
    });
  } finally {
    await page.dispatch("pagehide");
    for (const [key, descriptor] of saved) { if (descriptor) Object.defineProperty(globalThis, key, descriptor); else delete globalThis[key]; }
    assert.equal(forbiddenCalls, 0, "no swallowed forbidden storage/audio/microphone/network attempt");
  }
}

const conversationId = (number = 1) => "conversation-" + number.toString(16).padStart(32, "0");
const requestRef = (number = 1) => "web-request-" + number.toString(16).padStart(32, "0");
const listing = (selected = conversationId(), ids = [1, 2]) => ({
  schema_version: "jarvis-local-conversation-list-v1", selected_conversation_id: selected,
  conversations: ids.map((number) => ({ conversation_id: conversationId(number), created_at: "2026-11-15T12:00:00Z" })),
  next_cursor: null,
});
const chosen = (number = 1) => ({ schema_version: "jarvis-local-conversation-selection-v1", conversation_id: conversationId(number) });
function saved(number = 1, prose = "Resposta salva " + number, kind = "dialogue") {
  const request = "Pergunta salva " + number;
  const canonicalText = "Final soberana preservada.\n\n" + (kind === "dialogue" ? [
    marker, "Dialogue reply: " + literal(prose), "Conversation recall: " + literal(recall),
    "Scope: conversation_only; no tools or external actions.",
  ] : [marker, "Analysis: " + literal(prose), 'Selected report: "documentation"',
    "Observed quote: " + literal("Treze itens atuais."), "Conversation recall: " + literal(recall)]).join("\n");
  return { request_ref: requestRef(number), schema_version: "jarvis-local-dialogue-tools-v1", result: {
    query: request, response_text: canonicalText, intent: kind === "dialogue" ? "general_assistance" : "analysis",
    governance_decision: "allow", memory_record_ref: "mem-record-" + number.toString(16).padStart(8, "0"),
    timestamp: "2026-11-15T12:00:00Z", evidence_mode: "core_local", generative_status: "disabled", authority: "none",
    dialogue_tools_status: "completed", dialogue_tools_error_code: null, dialogue_tools_evidence_mode: "injected_transport",
    dialogue_tools_reply_kind: kind, dialogue_tools_observation_count: kind === "dialogue" ? 0 : 1,
    dialogue_tools_reply_characters: Array.from(prose).length, dialogue_tools_recall_characters: Array.from(recall).length,
  } };
}
const turnPage = (number = 1, rows = [saved()], cursor = null) => ({
  schema_version: "jarvis-local-conversation-turns-v1", conversation_id: conversationId(number), turns: rows, next_cursor: cursor,
});
const initialHistory = (rows = [saved()], cursor = null) => [
  response(session()), response(listing()), response(turnPage(1, rows, cursor)),
];
const chatBodies = (node) => node("live-chat-messages").children.map((item) => item.children[1].textContent);
const liveEnvelope = (status, row = saved(9, "LIVE_KEEP")) => ({
  schema_version: row.schema_version, status, ticket: row.request_ref, error_code: null,
  result: status === "completed" ? row.result : null,
});

function adaptiveRow(number, partial = true) {
  const row = saved(number, partial ? "Partial: lacuna na verificação das fontes. Apenas trechos confirmados." :
    "Conferi os números.", "report_analysis");
  row.schema_version = "jarvis-local-dialogue-tools-v2";
  row.result.intent = "general_assistance";
  if (partial) Object.assign(row.result, {
    dialogue_tools_status: "partial", dialogue_tools_error_code: "report_gap", dialogue_tools_recall_characters: 0,
    response_text: row.result.response_text.split("\nConversation recall:")[0],
  });
  return row;
}

function assertGap(node) {
  const article = node("live-chat-messages").children[1];
  assert.equal(article.dataset.status, "partial");
  assert.match(article.children[0].textContent, /parcial/i);
  assert.equal(article.children[1].textContent, "Não consegui concluir a análise. Estes são os trechos que pude confirmar:");
  const quote = article.children.find(item => item.tagName === "BLOCKQUOTE");
  assert.match(quote.textContent, /documentation/);
  assert.match(quote.textContent, /Treze itens atuais/);
  assert.ok(article.children.find(item => item.tagName === "DETAILS").textContent.includes("Partial"));
}
test("adaptive history shows admitted excerpts before details, alongside completed answers; no speech or replay", async () => {
  await withApp(initialHistory([adaptiveRow(1), adaptiveRow(2, false)]), async ({ node, finishHashes, calls }) => {
    await finishHashes(); await settle();
    assertGap(node); assert.equal(chatBodies(node).at(-1), "Conferi os números.");
    assert.equal(node("live-ticket").textContent, "");
    assert.ok(calls.every(item => item.method === "GET"));
  });
});
test("two verified excerpts survive a rejected synthesis without implying an unread source", async () => {
  const row = adaptiveRow(1);
  row.result.dialogue_tools_observation_count = 2;
  row.result.response_text += '\nSelected report: "observability"\nObserved quote: ' + literal("p95: 170 ms.");
  await withApp(initialHistory([row]), async ({ node, finishHashes, calls }) => {
    await finishHashes(); await settle();
    assertGap(node);
    const article = node("live-chat-messages").children[1];
    const visible = article.children.slice(2).filter(item => item.tagName !== "DETAILS");
    assert.deepEqual(visible.map(item => [item.tagName, item.textContent]), [
      ["BLOCKQUOTE", "documentation\nTreze itens atuais."],
      ["BLOCKQUOTE", "observability\np95: 170 ms."],
    ]);
    assert.doesNotMatch(article.textContent, /Conversation recall:|Unsupported conclusion|999 invented items/);
    assert.ok(article.children.find(item => item.tagName === "DETAILS").textContent.includes(row.result.response_text));
    assert.ok(calls.every(item => item.method === "GET"));
  });
});
test("history retains the canonical fallback but never projects unmatched partial citations", async () => {
  const row = adaptiveRow(1);
  row.result.dialogue_tools_observation_count = 2;
  await withApp(initialHistory([row]), async ({ node, finishHashes }) => {
    await finishHashes(); await settle();
    const article = node("live-chat-messages").children[1];
    assert.equal(article.dataset.status, "partial");
    assert.equal(article.children.some(item => item.tagName === "BLOCKQUOTE"), false);
    assert.match(article.children[1].textContent, /parcial/i);
    assert.ok(article.children.find(item => item.tagName === "DETAILS").textContent.includes(row.result.response_text));
  });
});
test("all authorized reports is exclusive, explicit and cleared after one question", async () => {
  const row = adaptiveRow(9);
  await withApp([...initialHistory([]), response(liveEnvelope("issued", row), 201), response(liveEnvelope("running", row), 202),
    response(liveEnvelope("completed", row)), response(listing())], async ({ node, finishHashes, calls }) => {
    await finishHashes(); await waitFor(() => !node("live-send").disabled);
    const choice = node("live-all-reports-consent");
    assert.equal(node("live-all-reports-option").hidden, false);
    assert.equal(choice.disabled, false); assert.equal(choice.checked, false);
    node("live-query").value = row.result.query; node("live-dialogue-consent").checked = true;
    choice.checked = true; await choice.dispatch("change");
    assert.equal(node("live-dialogue-consent").checked, false);
    await node("live-form").dispatch("submit"); await finishHashes(); await settle();
    assertGap(node); assert.equal(choice.checked, false);
    const sent = calls.filter(item => item.method === "POST").map(item => JSON.parse(item.body));
    assert.equal(sent.length, 2);
    assert.ok(sent.every(item => item.consent === true && item.coverage === "all_authorized"));
  }, undefined, appSource, true);
});
test("partial live result remains distinct from transport completion and keeps exact native final", async () => {
  const row = adaptiveRow(9);
  await withApp([...initialHistory([]), response(liveEnvelope("issued", row), 201), response(liveEnvelope("running", row), 202),
    response(liveEnvelope("completed", row)), response(listing())], async ({ node, finishHashes, calls }) => {
    await finishHashes(); await waitFor(() => !node("live-send").disabled);
    node("live-query").value = row.result.query; node("live-dialogue-consent").checked = true;
    await node("live-form").dispatch("submit"); await finishHashes(); await settle();
    assertGap(node);
    for (const id of ["live-title", "live-notice", "live-context-memory", "live-metadata"])
      assert.match(node(id).textContent, /parcial/i, id);
    assert.equal(node("live-final").textContent, row.result.response_text);
    assert.deepEqual(calls.filter(item => item.method === "POST").map(item => item.url), ["/api/dialogue-tickets", "/api/dialogue"]);
  });
});

test("opt-in boot lists and hydrates canonical archive naturally without POST, active ticket, storage or voice", async () => {
  const row = saved(1, "Resposta com fonte preservada", "report_analysis");
  await withApp(initialHistory([row]), async ({ node, calls, finishHashes }) => {
    await finishHashes(); await waitFor(() => node("live-chat-messages").children.length === 2);
    assert.deepEqual(calls.map(({ method, url }) => [method, url]), [
      ["GET", "/api/session"], ["GET", "/api/conversations"], ["GET", "/api/conversations/" + conversationId() + "/turns"],
    ]);
    assert.deepEqual(chatBodies(node), [row.result.query, "Resposta com fonte preservada"]);
    assert.equal(node("live-recover").disabled, true); assert.equal(node("live-ticket").textContent, "");
    assert.equal(node("live-result").hidden, true); assert.equal(node("live-final").textContent, "");
    assert.equal(node("live-auto-speak").checked, false); assert.equal(node("live-dialogue-consent").checked, false);
    assert.equal(node("live-all-reports-option").hidden, true);
    assert.equal(node("live-all-reports-consent").disabled, true);
    const details = node("live-chat-messages").children[1].children.find((item) => item.tagName === "DETAILS");
    assert.equal(details.open, false); assert.ok(details.textContent.includes(row.result.response_text));
    assert.match(details.textContent, /documentation/);
    assert.equal(node("live-history").hidden, false);
  });
});

test("explicit selection posts only metadata, clears old draft/consent and replaces archive with no active ticket", async () => {
  await withApp([...initialHistory(), response(chosen(2)), response(turnPage(2, [saved(2)]))],
    async ({ node, calls, finishHashes }) => {
      await finishHashes(); await waitFor(() => !node("live-history-new").disabled);
      node("live-query").value = "Rascunho não enviado";
      node("live-dialogue-consent").checked = true; node("live-generative-consent").checked = true;
      await node("live-history-list").children[1].children[0].dispatch("click"); await finishHashes();
      assert.deepEqual(chatBodies(node), ["Pergunta salva 2", "Resposta salva 2"]);
      assert.equal(node("live-query").value, ""); assert.equal(node("live-dialogue-consent").checked, false);
      assert.equal(node("live-generative-consent").checked, false); assert.equal(node("live-recover").disabled, true);
      assert.equal(node("live-ticket").textContent, ""); assert.equal(node("live-final").textContent, "");
      assert.equal(node("live-context-memory").textContent, "Histórico canônico carregado");
      assert.equal(node("live-context-model").textContent, "Arquivo · sem nova inferência");
      assert.deepEqual(calls.slice(3).map(({ method, url }) => [method, url]), [
        ["POST", "/api/conversations/" + conversationId(2) + "/select"],
        ["GET", "/api/conversations/" + conversationId(2) + "/turns"],
      ]);
      assert.deepEqual(JSON.parse(calls[3].body), {});
    });
});

test("older canonical pages prepend in chronological order and duplicate refs never append a second copy", async () => {
  await withApp([...initialHistory([saved(3), saved(4)], "3"),
    response(turnPage(1, [saved(1), saved(2)], "1")), response(turnPage(1, [saved(1)]))],
    async ({ node, calls, click, finishHashes }) => {
      await finishHashes(); await waitFor(() => !node("live-history-older").disabled);
      await click("live-history-older"); await finishHashes();
      assert.deepEqual(chatBodies(node), [1, 2, 3, 4].flatMap((n) => ["Pergunta salva " + n, "Resposta salva " + n]));
      await click("live-history-older"); await finishHashes();
      assert.equal(node("live-chat-messages").children.length, 8);
      assert.equal(node("live-history-older").disabled, true);
      assert.deepEqual(calls.slice(3).map(({ url }) => url), [
        "/api/conversations/" + conversationId() + "/turns/before/3",
        "/api/conversations/" + conversationId() + "/turns/before/1",
      ]);
      assert.ok(calls.every(({ method }) => method === "GET"));
    });
});

for (const boundary of ["GET", "digest"]) test("late archive " + boundary + " after pagehide cannot resurrect messages", async () => {
  const gate = deferred();
  const responses = boundary === "GET" ? [response(session()), response(listing()), () => gate.promise] : initialHistory();
  const digest = boundary === "digest" ? async (...args) => { await gate.promise; return webcrypto.subtle.digest(...args); } :
    (...args) => webcrypto.subtle.digest(...args);
  await withApp(responses, async ({ node, calls, hashes, page, finishHashes }) => {
    if (boundary === "GET") await waitFor(() => calls.length === 3);
    else await waitFor(() => hashes.length > 0);
    await page("pagehide", true);
    if (boundary === "GET") assert.equal(calls[2].signal.aborted, true);
    if (boundary === "GET") gate.resolve(response(turnPage())); else gate.resolve();
    await finishHashes(); await settle();
    assert.equal(node("live-chat-messages").children.length, 0); assert.equal(node("live-final").textContent, "");
    assert.equal(node("live-history-list").children.length, 0);
    assert.equal(calls.filter(({ method }) => method === "POST").length, 0);
  }, digest);
});

test("late archive digest cannot resurrect the prior conversation after BFCache selects a different archive", async () => {
  const gate = deferred();
  const digest = async (...args) => {
    if (new TextDecoder().decode(args[1]).includes("OLD_ARCHIVE")) await gate.promise;
    return webcrypto.subtle.digest(...args);
  };
  await withApp([...initialHistory([saved(1, "OLD_ARCHIVE")]), response(session()),
    response(listing(conversationId(2))), response(turnPage(2, [saved(2, "NEW_ARCHIVE")]))],
    async ({ node, calls, hashes, page, finishHashes }) => {
      await waitFor(() => hashes.length > 0);
      await page("pagehide", true); await page("pageshow", true);
      await waitFor(() => chatBodies(node).includes("NEW_ARCHIVE"));
      gate.resolve(); await finishHashes();
      assert.deepEqual(chatBodies(node), ["Pergunta salva 2", "NEW_ARCHIVE"]);
      assert.equal(calls.length, 6); assert.ok(calls.every(({ method }) => method === "GET"));
      assert.equal(node("live-ticket").textContent, ""); assert.equal(node("live-recover").disabled, true);
    }, digest);
});

test("forged form submit during archive loading cannot stage or POST a Core request", async () => {
  const gate = deferred();
  await withApp([response(session()), response(listing()), () => gate.promise], async ({ node, calls, finishHashes }) => {
    await waitFor(() => calls.length === 3); assert.equal(node("live-send").disabled, true);
    node("live-query").value = "Pergunta forjada durante consulta";
    node("live-dialogue-consent").checked = true; await node("live-form").dispatch("submit");
    assert.equal(calls.length, 3); assert.equal(node("live-dialogue-consent").checked, false);
    gate.resolve(response(turnPage())); await finishHashes(); await waitFor(() => !node("live-send").disabled);
    assert.deepEqual(chatBodies(node), ["Pergunta salva 1", "Resposta salva 1"]);
    assert.equal(calls.filter(({ method }) => method === "POST").length, 0);
  });
});

test("metadata refresh after live completion keeps current chat and active ticket, never reloads archive or arms audio", async () => {
  const row = saved(9, "LIVE_KEEP");
  await withApp([...initialHistory(), response(liveEnvelope("issued"), 201), response(liveEnvelope("running"), 202),
    response(liveEnvelope("completed")), response(listing())],
    async ({ node, calls, finishHashes }) => {
      await finishHashes(); await waitFor(() => !node("live-send").disabled);
      node("live-query").value = row.result.query; node("live-dialogue-consent").checked = true;
      await node("live-form").dispatch("submit"); await finishHashes(); await settle();
      assert.deepEqual(chatBodies(node), ["Pergunta salva 1", "Resposta salva 1", row.result.query, "LIVE_KEEP"]);
      assert.equal(calls.filter(({ url }) => url.endsWith("/turns")).length, 1);
      assert.equal(node("live-ticket").textContent, "Ticket: " + row.request_ref);
      assert.equal(node("live-recover").disabled, false);
      assert.equal(node("live-final").textContent, row.result.response_text);
      assert.equal(node("live-auto-speak").checked, false);
      assert.deepEqual(calls.filter(({ method }) => method === "POST").map(({ url }) => url),
        ["/api/dialogue-tickets", "/api/dialogue"]);
      assert.equal(calls.at(-1).url, "/api/conversations");
    });
});

test("late live-result digest cannot overwrite a newly selected archive in the same auth session", async () => {
  const row = saved(9, "LIVE_KEEP"), gate = deferred();
  const digest = async (...args) => {
    if (new TextDecoder().decode(args[1]).includes("LIVE_KEEP")) await gate.promise;
    return webcrypto.subtle.digest(...args);
  };
  await withApp([...initialHistory(), response(liveEnvelope("issued"), 201), response(liveEnvelope("running"), 202),
    response(liveEnvelope("completed")), response(listing()), response(chosen(2)),
    response(turnPage(2, [saved(2, "NEW_ARCHIVE")]))],
    async ({ node, calls, hashes, finishHashes }) => {
      await waitFor(() => chatBodies(node).includes("Resposta salva 1"));
      node("live-query").value = row.result.query; node("live-dialogue-consent").checked = true;
      await node("live-form").dispatch("submit");
      await waitFor(() => calls.length === 7 && !node("live-history-new").disabled);
      await node("live-history-list").children[1].children[0].dispatch("click");
      await waitFor(() => chatBodies(node).includes("NEW_ARCHIVE"));
      assert.ok(hashes.length >= 2); gate.resolve(); await finishHashes();
      assert.deepEqual(chatBodies(node), ["Pergunta salva 2", "NEW_ARCHIVE"]);
      assert.equal(node("live-ticket").textContent, ""); assert.equal(node("live-recover").disabled, true);
    }, digest);
});

test("a stopped live ticket survives a failed readonly history refresh and recovers by GET without POST replay", async () => {
  async function exercise(source) {
    const gate = deferred(), row = saved(9, "LIVE_KEEP");
    await withApp([...initialHistory(), response(liveEnvelope("issued"), 201), response(liveEnvelope("running"), 202),
      () => gate.promise, response(listing()), response({ error_code: "analysis_busy" }, 409),
      response(session({ last_ticket: row.request_ref })), response(liveEnvelope("completed")), response(listing())],
      async ({ node, calls, click, finishHashes }) => {
        try {
          await finishHashes(); await waitFor(() => !node("live-send").disabled);
          node("live-query").value = row.result.query; node("live-dialogue-consent").checked = true;
          const pending = node("live-form").dispatch("submit"); await waitFor(() => calls.length === 6);
          await click("live-stop"); await pending;
          assert.equal(calls[5].signal.aborted, true);
          assert.equal(node("live-ticket").textContent, "Ticket: " + row.request_ref);
          await click("live-history-refresh"); await settle();
          assert.equal(node("live-recover").disabled, false, "stopped ticket remains recoverable after readonly history denial");
          assert.equal(node("live-ticket").textContent, "Ticket: " + row.request_ref);
          assert.deepEqual(calls.slice(6).map(({ method, url }) => [method, url]), [
            ["GET", "/api/conversations"], ["GET", "/api/conversations/" + conversationId() + "/turns"],
          ]);
          await click("live-recover"); await finishHashes(); await settle();
          assert.equal(node("live-final").textContent, row.result.response_text);
          assert.ok(chatBodies(node).includes("LIVE_KEEP"));
          assert.deepEqual(calls.slice(8).map(({ method, url }) => [method, url]), [
            ["GET", "/api/session"], ["GET", "/api/results/" + row.request_ref], ["GET", "/api/conversations"],
          ]);
          assert.deepEqual(calls.filter(({ method }) => method === "POST").map(({ url }) => url),
            ["/api/dialogue-tickets", "/api/dialogue"]);
        } finally { gate.resolve(response(liveEnvelope("completed"))); await settle(); }
      }, (...args) => webcrypto.subtle.digest(...args), source);
  }
  // Reintroduce only the prior placement in this isolated imported app text.
  // No shared source or production controller is modified for the RED proof.
  const placement = 'node("live-query").value = ""; clearConsents(); voiceControls.clear(); livePresence.clear();';
  assert.equal(appSource.split(placement).length, 2);
  const prior = appSource.replace(placement, placement + "\n    controller.clearConversationView();");
  await assert.rejects(exercise(prior), /stopped ticket remains recoverable after readonly history denial/);
  await exercise(appSource);
});

