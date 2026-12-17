// Imports the actual app text/parser/controller. Untouched presentation/voice
// modules come from the repository when run against ART candidates.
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
  async dispatch(name, changes = {}) { await Promise.all((this.handlers.get(name) ?? []).map((fn) => fn({ target: this, preventDefault() {}, ...changes }))); }
  focus() { globalThis.document.activeElement = this; }
}
const projectionIds = ["live-conversation-origin", "live-conversation-analysis", "live-conversation-recall", "live-conversation-citations"];
async function withApp(responses, callback, digest = (...args) => webcrypto.subtle.digest(...args)) {
  const keys = ["document", "window", "fetch", "crypto", "localStorage", "sessionStorage", "Audio", "AudioContext", "navigator"];
  const saved = new Map(keys.map((key) => [key, Object.getOwnPropertyDescriptor(globalThis, key)]));
  const elements = new Map(ids.map((id) => [id, new Element(id)]));
  const node = (id) => { assert.ok(elements.has(id), `missing actual HTML ID ${id}`); return elements.get(id); };
  const page = new Element("window"), calls = [], hashes = [], pendingHashes = [];
  const forbidden = () => assert.fail("storage/audio/microphone IO forbidden");
  const values = {
    document: { getElementById: node, createElement(tag) { const item = new Element(""); item.tagName = tag.toUpperCase(); return item; },
      querySelectorAll(selector) { assert.equal(selector, "[data-prompt]"); return []; } },
    window: { addEventListener: page.addEventListener.bind(page) },
    fetch: async (url, init) => {
      assert.match(url, /^\/api\/(?:session|pair|tickets|analysis|generative-tickets|generative-analysis|conversation-tickets|conversation|dialogue-tickets|dialogue|disconnect|results\/web-request-[a-f0-9]{32})$/);
      calls.push({ url, ...init }); const next = responses.shift(); assert.ok(next, `unexpected fetch ${url}`);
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
    await import("data:text/javascript;base64," + Buffer.from(appSource + `\n// owned app instance ${++sequence}\n`).toString("base64"));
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
  }
}
function assertCleared(node) {
  assert.equal(node("live-conversation-projection").hidden, true);
  for (const id of projectionIds) assert.equal(node(id).textContent, "");
}
test("markup adds only opt-in conversation and human projection, keeps cinematic assets and canonical", () => {
  assert.equal(new Set(ids).size, ids.length);
  assert.match(markup, /href="\/live-style.css"/); assert.match(markup, /href="\/cinematic.css"/);
  assert.match(markup, /id="live-particle-sphere"/);
  assert.match(markup, /id="live-conversation-consent"[^>]*disabled/);
  assert.doesNotMatch(markup.match(/<input id="live-conversation-consent"[^>]*>/)[0], /checked/);
  assert.match(markup, /histórico selecionados pelo Core podem sair/);
  assert.match(markup, /turno não é limite de inferências/);
  assert.match(markup, /Não habilita conversa irrestrita nem ações/);
  assert.ok(markup.indexOf('id="live-final"') > markup.indexOf('id="live-conversation-projection"'));
});
test("default boot is unchecked, empty, no hash/discovery/model/voice IO", async () => {
  await withApp([response(session())], async ({ node, calls, hashes }) => {
    assertCleared(node); assert.equal(node("live-conversation-consent").checked, false);
    assert.equal(hashes.length, 0); assert.deepEqual(calls.map((call) => call.url), ["/api/session"]);
  });
});

function toolDialogueFinal(kind = "report_analysis", changes = {}) {
  const value = final();
  const { conversation_status: _status, conversation_error_code: _error, conversation_evidence_mode: _mode,
    conversation_observation_count: _observations, conversation_analysis_characters: _analysis,
    conversation_recall_characters: _recall, ...core } = value;
  return { ...core, intent: kind === "dialogue" ? "general_assistance" : "analysis",
    response_text: kind === "dialogue" ? "Final soberana intacta.\n\n" + [marker,
      "Dialogue reply: " + literal(analysis), "Conversation recall: " + literal(recall),
      "Scope: conversation_only; no tools or external actions."].join("\n") : value.response_text,
    dialogue_tools_status: "completed", dialogue_tools_error_code: null,
    dialogue_tools_evidence_mode: "injected_transport", dialogue_tools_reply_kind: kind,
    dialogue_tools_observation_count: kind === "dialogue" ? 0 : 1,
    dialogue_tools_reply_characters: Array.from(analysis).length, dialogue_tools_recall_characters: Array.from(recall).length,
    ...changes };
}
const toolEnvelope = (status, value = toolDialogueFinal()) => ({ schema_version: "jarvis-local-dialogue-tools-v1",
  status, ticket, error_code: null, result: status === "completed" ? value : null });
const toolFlow = (value) => [response(session()), response(toolEnvelope("issued"), 201),
  response(toolEnvelope("running"), 202), response(toolEnvelope("completed", value))];

for (const kind of ["dialogue", "report_analysis"]) test(`boot restores ${kind} naturally with GET only and no audio/storage IO`, async () => {
  const value = toolDialogueFinal(kind);
  await withApp([response(session({ last_ticket: ticket })), response(toolEnvelope("completed", value))],
    async ({ node, calls, finishHashes }) => {
      await finishHashes();
      assert.equal(node("live-chat-messages").children.length, 2);
      assert.equal(node("live-chat-messages").children[1].children[1].textContent, analysis);
      assert.equal(node("live-final").textContent, value.response_text);
      assert.equal(node("live-conversation-projection").hidden, false);
      assert.equal(node("live-canonical-details").open, false);
      assert.equal(node("live-query").value, "");
      assert.equal(node("live-auto-speak").checked, false);
      assert.equal(node("live-dialogue-consent").checked, false);
      assert.deepEqual(calls.map(({ method, url }) => [method, url]),
        [["GET", "/api/session"], ["GET", "/api/results/" + ticket]]);
    });
});
test("BFCache restores only the last valid ticket, without duplicating messages or replaying consent/audio", async () => {
  await withApp([...toolFlow(toolDialogueFinal("report_analysis")), response(session({ last_ticket: ticket })),
    response(toolEnvelope("completed"))], async ({ node, calls, page, finishHashes }) => {
    node("live-query").value = query; node("live-dialogue-consent").checked = true;
    await node("live-form").dispatch("submit"); await finishHashes();
    assert.equal(node("live-chat-messages").children.length, 2);
    await page("pagehide", true); assert.equal(node("live-chat-messages").children.length, 0);
    await page("pageshow", true); await finishHashes();
    await waitFor(() => node("live-conversation-projection").hidden === false);
    assert.equal(node("live-chat-messages").children.length, 2);
    assert.equal(node("live-conversation-analysis").textContent, analysis);
    assert.equal(node("live-dialogue-consent").checked, false);
    assert.equal(node("live-auto-speak").checked, false);
    assert.deepEqual(calls.slice(4).map(({ method }) => method), ["GET", "GET"]);
  });
});
test("restored projection finishing after pagehide cannot republish retired content", async () => {
  const gate = deferred();
  await withApp([response(session({ last_ticket: ticket })), response(toolEnvelope("completed"))],
    async ({ node, hashes, page, finishHashes }) => {
      await waitFor(() => hashes.length === 1); await page("pagehide", true);
      gate.resolve(new ArrayBuffer(32)); await finishHashes(); assertCleared(node);
      assert.equal(node("live-chat-messages").children.length, 0);
    }, async () => gate.promise);
});

for (const kind of ["dialogue", "report_analysis"]) test(`app keeps unified ${kind} in same natural chat with exact sources/recall and canonical collapsed`, async () => {
  const value = toolDialogueFinal(kind);
  await withApp(toolFlow(value), async ({ node, calls, finishHashes }) => {
    node("live-query").value = query; node("live-dialogue-consent").checked = true;
    await node("live-form").dispatch("submit"); await finishHashes();
    assert.deepEqual(calls.map((call) => call.url), ["/api/session", "/api/dialogue-tickets", "/api/dialogue", "/api/results/" + ticket]);
    assert.deepEqual(JSON.parse(calls[1].body), { consent: true });
    assert.deepEqual(JSON.parse(calls[2].body), { ticket, query, consent: true });
    assert.equal(node("live-conversation-analysis").textContent, analysis);
    assert.equal(node("live-conversation-recall").textContent, "Você declarou anteriormente: “" + quote + "”");
    assert.equal(node("live-conversation-citations").textContent, kind === "dialogue" ? "" : "documentation\nTreze itens atuais.");
    const assistant = node("live-chat-messages").children[1];
    assert.equal(assistant.children[1].textContent, analysis);
    assert.equal(assistant.children.find((item) => item.tagName === "DETAILS").open, false);
    assert.equal(node("live-final").textContent, value.response_text);
    assert.equal(node("live-canonical-details").open, false);
    assert.equal(node("live-dialogue-consent").checked, false);
    assert.equal(node("live-conversation-consent").checked, false);
    assert.match(node("live-metadata").textContent, kind === "dialogue" ? /conversa ·/ : /conversa com fontes locais/);
  });
});

test("unified invalid annex stays out of chat prose while canonical remains accessible", async () => {
  const value = toolDialogueFinal("report_analysis", { response_text: "TECHNICAL_NATIVE_PRELUDE_WITH_NO_ANNEX" });
  await withApp(toolFlow(value), async ({ node, finishHashes }) => {
    node("live-query").value = query; node("live-dialogue-consent").checked = true;
    await node("live-form").dispatch("submit"); await finishHashes();
    const assistant = node("live-chat-messages").children[1];
    assert.doesNotMatch(assistant.children[1].textContent, /TECHNICAL_NATIVE_PRELUDE/);
    assert.match(assistant.children[1].textContent, /resposta completa/);
    assert.equal(node("live-final").textContent, value.response_text);
    assert.equal(node("live-canonical-details").open, true);
  });
});
for (const mode of ["live", "injected_transport"]) {
  test(`app presents accepted ${mode} analysis/USER recall/report quotes without rewriting final`, async () => {
    const value = final({ conversation_evidence_mode: mode });
    await withApp(flow(value), async ({ node, calls, hashes, submit }) => {
      await submit(); await waitFor(() => node("live-conversation-projection").hidden === false);
      assert.equal(node("live-conversation-analysis").textContent, analysis);
      assert.equal(node("live-conversation-recall").textContent, "Você declarou anteriormente: “" + quote + "”");
      assert.equal(node("live-conversation-citations").textContent, "documentation\nTreze itens atuais.");
      assert.equal(node("live-final").textContent, value.response_text);
      assert.equal(node("live-chat-messages").children.length, 2);
      assert.equal(node("live-chat-messages").children[1].children[1].textContent, analysis);
      assert.match(node("live-chat-messages").textContent, /Minha preferência é café/);
      assert.equal(node("live-response-details").open, false);
      assert.equal(node("live-query").value, "");
      assert.equal(node("live-result-query").textContent, query); assert.equal(node("live-projection").hidden, true);
      assert.equal(node("live-conversation-consent").checked, false); assert.equal(calls.length, 4);
      assert.equal(hashes.length, 1); assert.equal(new TextDecoder().decode(hashes[0][1]), value.response_text);
      assert.equal(node("live-canonical-details").open, false);
      assert.match(node("live-conversation-origin").textContent, mode === "live" ? /Codex nativo declarado/ : /injetado de teste/);
    });
  });
}
test("legacy/new consent mutually exclusive and forged double selection sends nothing", async () => {
  await withApp([response(session())], async ({ node, calls }) => {
    node("live-generative-consent").checked = true;
    node("live-conversation-consent").checked = true; await node("live-conversation-consent").dispatch("change");
    assert.equal(node("live-generative-consent").checked, false);
    node("live-generative-consent").checked = true; await node("live-generative-consent").dispatch("change");
    assert.equal(node("live-conversation-consent").checked, false);
    node("live-conversation-consent").checked = true; node("live-query").value = query;
    await node("live-form").dispatch("submit");
    assert.equal(calls.length, 1); assert.match(node("live-notice").textContent, /Nada foi enviado/);
    assert.equal(node("live-conversation-consent").checked, false); assert.equal(node("live-generative-consent").checked, false);
  });
});
test("not-completed result exposes only canonical fallback, never labels Codex success", async () => {
  const value = final({ conversation_status: "not_completed", conversation_error_code: "conversation_not_completed",
    conversation_evidence_mode: null, conversation_observation_count: 0, conversation_analysis_characters: 0,
    conversation_recall_characters: 0, response_text: "Final nativa íntegra." });
  await withApp(flow(value), async ({ node, submit, hashes }) => {
    await submit(); await settle(); assertCleared(node); assert.equal(hashes.length, 0);
    assert.equal(node("live-final").textContent, value.response_text); assert.equal(node("live-canonical-details").open, true);
    assert.match(node("live-context-model").textContent, /não concluída/);
  });
});
for (const changed of [
  (text) => text + "\ntrailing", (text) => text.replace("Observed quote:", "Other quote:"),
  (text) => text.replace("Conversation recall:", "Recall:"),
]) {
  test("invalid projection preserves full native prelude and canonical final", async () => {
    const value = final({ response_text: changed(canonical()) });
    await withApp(flow(value), async ({ node, submit }) => {
      await submit(); await settle(); assertCleared(node);
      assert.equal(node("live-final").textContent, value.response_text); assert.equal(node("live-canonical-details").open, true);
    });
  });
}
test("manual canonical disclosure is restored only after same-result projection validates", async () => {
  await withApp([...flow(), response(session({ last_ticket: ticket })), response(envelope())], async ({ node, submit, click }) => {
    await submit(); await waitFor(() => node("live-conversation-projection").hidden === false);
    await click("live-canonical-summary"); node("live-canonical-details").open = true;
    await click("live-recover"); await waitFor(() => node("live-conversation-projection").hidden === false);
    assert.equal(node("live-canonical-details").open, true); assert.equal(node("live-final").textContent, canonical());
  });
});
for (const action of ["disconnect", "pagehide", "recover-foreign-session"]) {
  test(`late async final projection after ${action} cannot restore old content`, async () => {
    const gate = deferred();
    const tail = action === "disconnect" ? [response({ status: "disconnected" })] : action === "recover-foreign-session" ?
      [response(session({ session_ref: "session://web-live/" + "d".repeat(32) }))] : [];
    await withApp([...flow(), ...tail], async ({ node, submit, click, page, hashes, finishHashes }) => {
      await submit(); await waitFor(() => hashes.length === 1);
      if (action === "disconnect") await click("live-disconnect");
      else if (action === "pagehide") await page("pagehide", true);
      else await click("live-recover");
      gate.resolve(new ArrayBuffer(32)); await finishHashes(); assertCleared(node);
      assert.equal(node("live-final").textContent, "");
    }, async () => gate.promise);
  });
}
test("new submission clears old projection before IO, late digest cannot republish", async () => {
  const hash = deferred(), issued = deferred();
  await withApp([...flow(), () => issued.promise], async ({ node, submit, hashes, calls, page, finishHashes }) => {
    await submit(); await waitFor(() => hashes.length === 1);
    node("live-query").value = query;
    const pending = node("live-form").dispatch("submit"); await waitFor(() => calls.length === 5);
    assertCleared(node); hash.resolve(new ArrayBuffer(32)); await finishHashes(); assertCleared(node);
    await page("pagehide", true); await pending;
    issued.resolve(response({ schema_version: "jarvis-local-analysis-v1", status: "issued", ticket, error_code: null, result: null }, 201));
  }, async () => hash.promise);
});
test("unavailable host does not enable plain or generative fallback", async () => {
  await withApp([response(session()), response({ error_code: "conversation_unavailable" }, 409)], async ({ node, submit, calls }) => {
    await submit(); assert.equal(calls.length, 2); assertCleared(node);
    assert.match(node("live-notice").textContent, /desativada ou sem orçamento/);
  });
});

test("a forged duplicate busy submission clears both consents without staging or sending again", async () => {
  const gate = deferred();
  await withApp([response(session()), response(envelope("issued"), 201), () => gate.promise],
    async ({ node, calls, submit, click }) => {
      const pending = submit(); await waitFor(() => calls.length === 3);
      node("live-generative-consent").checked = true;
      node("live-conversation-consent").checked = true;
      await node("live-form").dispatch("submit");
      assert.equal(calls.length, 3);
      assert.equal(node("live-generative-consent").checked, false);
      assert.equal(node("live-conversation-consent").checked, false);
      await click("live-stop"); await pending;
      gate.resolve(response(envelope("running"), 202));
    });
});

test("a response does not steal focus deliberately moved to source details during waiting", async () => {
  const done = deferred();
  await withApp([...flow().slice(0, 3), () => done.promise], async ({ node, calls, submit }) => {
    node("live-query").focus();
    const pending = submit(); await waitFor(() => calls.length === 4);
    node("live-response-summary").focus(); done.resolve(response(envelope()));
    await pending; await settle();
    assert.equal(document.activeElement, node("live-response-summary"));
    assert.equal(node("live-query").value, "");
  });
});

for (const keepDraft of [false, true]) {
  test(`same-ticket recovery clears only the original submitted composer, new draft=${keepDraft}`, async () => {
    const done = deferred();
    await withApp([...flow().slice(0, 3), () => done.promise, response(session({ last_ticket: ticket })), response(envelope())],
      async ({ node, calls, submit, click }) => {
        const pending = submit(); await waitFor(() => calls.length === 4);
        await click("live-stop"); await pending;
        if (keepDraft) node("live-query").value = "Outro rascunho ainda não enviado";
        await click("live-recover"); await settle();
        assert.equal(node("live-query").value, keepDraft ? "Outro rascunho ainda não enviado" : "");
        assert.equal(node("live-chat-messages").children.length, 2);
        assert.equal(calls.filter((call) => call.method === "POST").length, 2);
        done.resolve(response(envelope()));
      });
  });
}

