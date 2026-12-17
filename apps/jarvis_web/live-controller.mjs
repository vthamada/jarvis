// Local Core analysis client. Pairing is not human identity or an execution grant.
import { AgentDestinationUnavailable, isAgentModelRef } from "./live-agent-profiles.mjs";
import { adaptivePollDelay } from "./live-schema.mjs";
const ticketPattern = /^web-request-[a-f0-9]{32}$/;
const sessionPattern = /^session:\/\/web-live\/[a-f0-9]{32}$/;
const hex = /^[a-f0-9]{64}$/;
const nativeSchema = "jarvis-local-analysis-v1", generativeSchema = "jarvis-local-analysis-v2";
const conversationSchema = "jarvis-local-conversation-v1";
const dialogueSchema = "jarvis-local-dialogue-v1";
const dialogueToolsSchema = "jarvis-local-dialogue-tools-v1";
const adaptiveSchema = "jarvis-local-dialogue-tools-v2";
const generativeErrors = new Set(["invalid_context", "invalid_composition", "input_sensitive", "cancelled",
  "invalid_clock", "timed_out", "invalid_result", "binding_mismatch", "inference_failed", "output_limit",
  "invalid_candidate", "invalid_citation", "candidate_limit", "output_sensitive", "render_limit",
  "context_changed", "result_changed", "inference_unavailable", "scope_denied", "reviewed_source_invalid"]);
const serviceErrors = new Set(["analysis_invalid", "analysis_busy", "analysis_ticket_refused",
  "analysis_closed", "analysis_outcome_unknown", "analysis_expired"]);
const httpErrors = new Set(["auth_unavailable", "pairing_unavailable", "pairing_rate_limited",
  "pairing_refused", "session_refused", "csrf_refused", "analysis_invalid", "analysis_busy",
  "analysis_ticket_refused", "analysis_closed", "request_invalid", "request_too_large",
  "origin_refused", "client_refused", "service_unavailable", "asset_unavailable", "server_busy", "generative_unavailable", "conversation_unavailable",
  "job_activity_disabled", "job_activity_unavailable", "voice_disabled", "voice_busy", "voice_invalid",
  "conversation_history_disabled", "conversation_history_refused", "conversation_history_unavailable",
  "agent_profiles_refused", "agent_profiles_unavailable", "agent_profiles_disabled",
  "group_chat_invalid", "group_chat_refused", "group_chat_disabled", "group_chat_unavailable",
  "group_chat_budget_exhausted", "group_chat_cancelled", "group_chat_timed_out",
  "voice_unavailable", "voice_cancelled", "voice_expired", "voice_ticket_refused"]);
const clientErrors = new Set(["invalid_response", "network_error", "session_expired", "foreign_session",
  "invalid_query", "invalid_secret", "wait_stopped", "wait_timeout", "not_paired", "request_busy", "consent_required"]);
const fail = (code) => { throw new Error(code); };
// Only the parsed, same-origin response for this submission can release a
// pending review. A transport exception (including a prior refusal) cannot.
const declinedReviews = new WeakMap();
export const isGroupProfileRefusal = (error, body) => declinedReviews.has(body) && declinedReviews.get(body) === error;
const declinedSends = new WeakMap();
export const isGroupSendRefusal = (error, body) => declinedSends.has(body) && declinedSends.get(body) === error;
const exact = (value, fields) => value !== null && typeof value === "object" && !Array.isArray(value) &&
  Object.keys(value).length === fields.length && fields.every((field) => Object.hasOwn(value, field));
const text = (value, max) => {
  if (typeof value !== "string" || !value.trim()) return false;
  let count = 0;
  for (const char of value) {
    if (/[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u.test(char) && !"\r\n\t".includes(char)) return false;
    if (++count > max) return false;
  }
  return true;
};
function utc(value) {
  if (typeof value !== "string") return false;
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.\d{1,6})?(?:Z|\+00:00)$/.exec(value);
  if (!match) return false;
  const [year, month, day, hour, minute, second] = match.slice(1).map(Number);
  const leap = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
  return year > 0 && month > 0 && month <= 12 && day > 0 &&
    day <= [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1] &&
    hour <= 23 && minute <= 59 && second <= 59;
}
function session(value) {
  if (!exact(value, ["schema_version", "authenticated", "session_ref", "csrf_token",
    "expires_in_seconds", "last_ticket"]) || value.schema_version !== "jarvis-local-session-v1" ||
    value.authenticated !== true || typeof value.session_ref !== "string" || !sessionPattern.test(value.session_ref) ||
    typeof value.csrf_token !== "string" || !hex.test(value.csrf_token) ||
    !Number.isInteger(value.expires_in_seconds) || value.expires_in_seconds < 1 || value.expires_in_seconds > 900 ||
    !(value.last_ticket === null || (typeof value.last_ticket === "string" && ticketPattern.test(value.last_ticket)))) fail("invalid_response");
  return value;
}
function envelope(value, ticket, query = null, schema = nativeSchema) {
  if (!exact(value, ["schema_version", "status", "ticket", "error_code", "result"]) ||
    ![nativeSchema, generativeSchema, conversationSchema, dialogueSchema, dialogueToolsSchema, adaptiveSchema].includes(value.schema_version) ||
    (schema !== null && value.schema_version !== schema) || typeof value.ticket !== "string" || !ticketPattern.test(value.ticket) ||
    (ticket !== null && value.ticket !== ticket) ||
    !["issued", "running", "completed", "failed"].includes(value.status)) fail("invalid_response");
  if (value.status === "failed") {
    if (!["analysis_outcome_unknown", "analysis_expired"].includes(value.error_code) || value.result !== null) fail("invalid_response");
  } else if (value.error_code !== null) fail("invalid_response");
  if (value.status !== "completed") {
    if (value.result !== null) fail("invalid_response");
    return value;
  }
  const result = value.result;
  const generative = value.schema_version === generativeSchema;
  const conversation = value.schema_version === conversationSchema;
  const dialogue = value.schema_version === dialogueSchema;
  const adaptive = value.schema_version === adaptiveSchema;
  const dialogueTools = adaptive || value.schema_version === dialogueToolsSchema;
  const fields = ["query", "response_text", "intent", "governance_decision", "memory_record_ref",
    "timestamp", "evidence_mode", "generative_status", "authority"];
  if (generative) fields.push("generative_error_code", "generative_evidence_mode", "generative_analysis_characters");
  if (conversation) fields.push("conversation_status", "conversation_error_code", "conversation_evidence_mode",
    "conversation_observation_count", "conversation_analysis_characters", "conversation_recall_characters");
  if (dialogue) fields.push("dialogue_status", "dialogue_error_code", "dialogue_evidence_mode",
    "dialogue_reply_characters", "dialogue_recall_characters");
  if (dialogueTools) fields.push("dialogue_tools_status", "dialogue_tools_error_code", "dialogue_tools_evidence_mode",
    "dialogue_tools_reply_kind", "dialogue_tools_observation_count", "dialogue_tools_reply_characters", "dialogue_tools_recall_characters");
  if (!exact(result, fields) ||
    !text(result.query, 4000) || !text(result.response_text, 131072) ||
    (query !== null && result.query !== query) ||
    typeof result.intent !== "string" || !/^[a-z][a-z_]{0,63}$/.test(result.intent) ||
    !["allow", "block", "defer_for_validation", ...(conversation || dialogue || dialogueTools ? ["allow_with_conditions"] : [])].includes(result.governance_decision) ||
    typeof result.memory_record_ref !== "string" || !/^mem-record-[a-f0-9]{8}$/.test(result.memory_record_ref) || !utc(result.timestamp) ||
    result.evidence_mode !== "core_local" || (!generative && result.generative_status !== "disabled") ||
    result.authority !== "none") fail("invalid_response");
  if (generative) {
    const count = result.generative_analysis_characters;
    if (!Number.isInteger(count) || !["accepted", "withheld", "rejected"].includes(result.generative_status)) fail("invalid_response");
    if (result.generative_status === "accepted") {
      if (result.governance_decision !== "allow" || count < 1 || count > 4000 || result.generative_error_code !== null ||
        !["live", "injected_transport"].includes(result.generative_evidence_mode)) fail("invalid_response");
    } else if (count !== 0 || result.generative_evidence_mode !== null || !generativeErrors.has(result.generative_error_code) ||
      (result.generative_status === "withheld" && !["scope_denied", "reviewed_source_invalid"].includes(result.generative_error_code))) fail("invalid_response");
  }
  if (conversation) {
    const observations = result.conversation_observation_count, analysis = result.conversation_analysis_characters;
    const recall = result.conversation_recall_characters;
    if (![observations, analysis, recall].every(Number.isInteger) || observations < 0 || observations > 3 ||
      analysis < 0 || analysis > 4000 || recall < 0 || recall > 8192 ||
      !["completed", "not_completed"].includes(result.conversation_status)) fail("invalid_response");
    if (result.conversation_status === "completed") {
      if (result.governance_decision !== "allow" || result.conversation_error_code !== null ||
        !["live", "injected_transport"].includes(result.conversation_evidence_mode) ||
        observations < 1 || analysis < 1 || recall < 1) fail("invalid_response");
    } else if (result.conversation_error_code !== "conversation_not_completed" ||
      result.conversation_evidence_mode !== null || observations !== 0 || analysis !== 0 || recall !== 0) fail("invalid_response");
  }
  if (dialogue) {
    const reply = result.dialogue_reply_characters, recall = result.dialogue_recall_characters;
    if (![reply, recall].every(Number.isInteger) || reply < 0 || reply > 4000 || recall < 0 || recall > 8192 ||
      !["completed", "not_completed"].includes(result.dialogue_status)) fail("invalid_response");
    if (result.dialogue_status === "completed") {
      if (result.intent !== "general_assistance" || result.governance_decision !== "allow" ||
        result.dialogue_error_code !== null || reply < 1 || recall < 1 ||
        !["live", "injected_transport"].includes(result.dialogue_evidence_mode)) fail("invalid_response");
    } else if (result.dialogue_error_code !== "dialogue_not_completed" || result.dialogue_evidence_mode !== null ||
      reply !== 0 || recall !== 0) fail("invalid_response");
  }
  if (dialogueTools) {
    const reply = result.dialogue_tools_reply_characters, recall = result.dialogue_tools_recall_characters;
    const observations = result.dialogue_tools_observation_count, kind = result.dialogue_tools_reply_kind;
    const partial = adaptive && result.dialogue_tools_status === "partial";
    if ((adaptive && result.intent !== "general_assistance") ||
      ![reply, recall, observations].every(Number.isInteger) || reply < 0 || reply > 4000 ||
      recall < 0 || recall > 8192 || observations < 0 || observations > 3 ||
      (!partial && !["completed", "not_completed"].includes(result.dialogue_tools_status))) fail("invalid_response");
    if (result.dialogue_tools_status === "completed" || partial) {
      if (result.governance_decision !== "allow" || result.dialogue_tools_error_code !== (partial ? "report_gap" : null) ||
        reply < 1 || (partial ? recall !== 0 || kind !== "report_analysis" : recall < 1) ||
        !["live", "injected_transport"].includes(result.dialogue_tools_evidence_mode) ||
        !["dialogue", "report_analysis"].includes(kind) ||
        (kind === "dialogue" ? result.intent !== "general_assistance" || observations !== 0 :
          (!adaptive && result.intent !== "analysis") || observations < 1)) fail("invalid_response");
    } else if (result.dialogue_tools_error_code !== "dialogue_tools_not_completed" ||
      result.dialogue_tools_evidence_mode !== null || kind !== null || observations !== 0 || reply !== 0 || recall !== 0)
      fail("invalid_response");
  }
  return value;
}

// Reject duplicate keys, including escaped duplicates, before native JSON decoding.
function decodeJson(source, history = false) {
  let offset = 0;
  const space = () => { while (/[ \t\r\n]/.test(source[offset] ?? "!")) offset++; };
  const string = () => {
    const start = offset++;
    let escaped = false;
    while (offset < source.length) {
      const char = source[offset++];
      if (!escaped && char === '"') return JSON.parse(source.slice(start, offset));
      escaped = !escaped && char === "\\";
    }
    fail("invalid_response");
  };
  const value = (depth = 0, keyLimit = 16) => {
    if (depth > (history ? 6 : 3)) fail("invalid_response");
    space();
    if (history && source[offset] === "[") {
      offset++; space(); let count = 0;
      if (source[offset] === "]") { offset++; return; }
      while (true) {
        if (++count > 20) fail("invalid_response");
        value(depth + 1); space();
        if (source[offset] === "]") { offset++; return; }
        if (source[offset++] !== ",") fail("invalid_response"); space();
      }
    }
    if (source[offset] === '"') { string(); return; }
    if (source[offset] === "{") {
      offset++; space(); const seen = new Set();
      if (source[offset] === "}") { offset++; return; }
      while (true) {
        if (source[offset] !== '"') fail("invalid_response");
        const key = string(); if (seen.has(key)) fail("invalid_response"); seen.add(key);
        if (seen.size > keyLimit) fail("invalid_response");
        space(); if (source[offset++] !== ":") fail("invalid_response");
        value(depth + 1, history && depth === 0 && key === "previews" ? 20 : 16); space();
        if (source[offset] === "}") { offset++; return; }
        if (source[offset++] !== ",") fail("invalid_response"); space();
      }
    }
    const match = /^(?:true|false|null|-?(?:0|[1-9]\d*))/.exec(source.slice(offset));
    if (!match) fail("invalid_response"); offset += match[0].length;
  };
  try { value(); space(); if (offset !== source.length) fail("invalid_response"); return JSON.parse(source); }
  catch { fail("invalid_response"); }
}
async function responseJson(response, maxBytes = 2097152, history = false) {
  if (response.redirected || response.type === "opaque" || response.type === "opaqueredirect") fail("invalid_response");
  if (!/^application\/json(?:\s*;\s*charset=utf-8)?$/i.test(response.headers?.get("content-type") ?? "")) fail("invalid_response");
  // Default includes escaped surrogate pairs for the bounded canonical final.
  const length = response.headers?.get("content-length");
  if (length !== null && length !== undefined && (!/^\d+$/.test(length) || Number(length) > maxBytes)) fail("invalid_response");
  let source;
  if (response.body?.getReader) {
    const reader = response.body.getReader(), chunks = []; let size = 0;
    try {
      while (true) {
        const { done, value } = await reader.read(); if (done) break;
        size += value.byteLength;
        if (size > maxBytes) fail("invalid_response"); chunks.push(value);
      }
      const bytes = new Uint8Array(size); let start = 0;
      for (const chunk of chunks) { bytes.set(chunk, start); start += chunk.byteLength; }
      if (length !== null && length !== undefined && Number(length) !== size) fail("invalid_response");
      try { source = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(bytes); }
      catch { fail("invalid_response"); }
    } finally { await reader.cancel().catch(() => {}); }
  } else {
    source = await response.text(); // Injected transport seam; native fetch uses bounded reader above.
    if (new TextEncoder().encode(source).byteLength > maxBytes) fail("invalid_response");
  }
  return decodeJson(source, history);
}

export const LIVE_SESSION_LABEL = "Sessão local pareada — não identidade humana";
export function createLiveController({ transport = globalThis.fetch, onState = () => {}, now = () => Date.now(),
  useEventStream = false, onPhase = () => {},
  pollIntervalMs = 500, waitTimeoutMs = 30000, dialogueWaitTimeoutMs = 110000, allowGroupResume = false } = {}) {
  if (typeof transport !== "function" || typeof onState !== "function" || typeof now !== "function" ||
    typeof useEventStream !== "boolean" || typeof onPhase !== "function" ||
    typeof allowGroupResume !== "boolean" || !Number.isFinite(pollIntervalMs) || pollIntervalMs < 0 || !Number.isFinite(waitTimeoutMs) ||
    waitTimeoutMs <= 0 || waitTimeoutMs > 30000 || !Number.isFinite(dialogueWaitTimeoutMs) ||
    dialogueWaitTimeoutMs <= 0 || dialogueWaitTimeoutMs > 110000) throw new TypeError("invalid_live_options");
  let generation = 0, auth = null, expires = 0, abort = null, expectedQuery = null, expectedSchema = null, expiryTimer = null;
  let authLifetime = 0;
  let confirmedConversation = null, conversationKnown = false;
  let state = { status: "disconnected", sessionRef: null, ticket: null, result: null, errorCode: null };
  const getState = () => Object.freeze({ ...state,
    ...(state.result && expectedSchema === adaptiveSchema ? { resultSchema: adaptiveSchema } : {}),
    result: state.result ? Object.freeze({ ...state.result }) : null });
  const phase = (name) => { try { onPhase(name); } catch { /* Presentation only. */ } };
  const publish = () => {
    if (useEventStream && state.status !== "waiting") phase(null);
    try { onState(getState()); } catch { /* No authority in rendering. */ }
  };
  const invalidate = (status = "disconnected", errorCode = null) => {
    authLifetime++;
    generation++; abort?.abort(); abort = null; clearTimeout(expiryTimer); expiryTimer = null;
    auth = null; expires = 0; expectedQuery = null; expectedSchema = null;
    confirmedConversation = null; conversationKnown = false;
    state = { status, sessionRef: null, ticket: null, result: null, errorCode }; publish();
  };
  const paired = () => {
    if (!auth) fail("not_paired");
    if (now() >= expires) { invalidate("disconnected", "session_expired"); fail("session_expired"); }
  };
  const groupTranscript = /^\/api\/groups\/group-[a-f0-9]{32}\/chat(?:\/before\/[1-9][0-9]{0,19})?$/;
  const groupInterruptions = /^\/api\/groups\/group-[a-f0-9]{32}\/interruptions(?:\/before\/[1-9][0-9]{0,19})?$/;
  const request = async (path, method, body, signal, csrf = auth?.csrf_token, history = false, agentAdmission = false) => {
    const headers = { "X-Jarvis-Client": "local-web-v1" };
    if (method === "GET" && (groupTranscript.test(path) || groupInterruptions.test(path))) {
      if (groupTranscript.test(path)) headers["X-Jarvis-Review-Return"] = "1";
      headers["X-Jarvis-Group-Receipts"] = "1";
    }
    if (method === "GET" && path === "/api/agents") headers["X-Jarvis-Agent-Info"] = "1";
    if (body !== undefined) headers["Content-Type"] = "application/json";
    if (csrf && path !== "/api/pair" && path !== "/api/session") headers["X-Jarvis-CSRF"] = csrf;
    const ticketRequest = method === "POST" && ["/api/tickets", "/api/generative-tickets",
      "/api/conversation-tickets", "/api/dialogue-tickets"].includes(path);
    if (conversationKnown && ticketRequest) {
      headers["X-Jarvis-Conversation"] = confirmedConversation ?? "none";
    }
    const response = await transport(path, { method, headers, mode: "same-origin", credentials: "same-origin",
      cache: "no-store", redirect: "error", signal, ...(body === undefined ? {} : { body: JSON.stringify(body) }) });
    const maxBytes = path === "/api/job-activity" ? 8192 : path.startsWith("/api/browser-missions") ? 16384 : 2097152;
    const value = await responseJson(response, maxBytes, history);
    if (!response.ok) {
      // A refusal before admission is not an uncertain write. A transport
      // exception, a missing receipt or a different status cannot assert it.
      if (agentAdmission && method === "POST" && path.endsWith("/messages") && body?.send_key &&
        exact(value, ["error_code"]) && ((response.status === 400 && value.error_code === "group_chat_invalid") ||
          (response.status === 409 && ["agent_destination_unavailable", "group_profile_unavailable"].includes(value.error_code)))) {
        const rejection = new Error(value.error_code);
        declinedSends.set(body, rejection);
        throw rejection;
      }
      if ((agentAdmission || ticketRequest) && response.status === 409 && exact(value, ["error_code"]) &&
        value.error_code === "agent_destination_unavailable") throw new AgentDestinationUnavailable();
      if (agentAdmission && method === "POST" && path.endsWith("/messages") && response.status === 409 &&
        exact(value, ["error_code"]) && (value.error_code === "group_profile_unavailable" ||
          value.error_code === "group_author_evidence_unavailable" && body?.return_review === true &&
            body.author_evidence_consent === true) &&
        typeof body?.review_key === "string" && /^[0-9a-f]{32}$/.test(body.review_key)) {
        const rejection = new Error(value.error_code);
        declinedReviews.set(body, rejection);
        throw rejection;
      }
      if (!exact(value, ["error_code"]) || !httpErrors.has(value.error_code)) fail("invalid_response");
      fail(value.error_code);
    }
    return { value, status: response.status };
  };
  const operation = async (status, action, timeoutMs = waitTimeoutMs) => {
    const version = ++generation; abort?.abort(); abort = new AbortController();
    const signal = abort.signal;
    state = { ...state, status, result: null, errorCode: null }; publish();
    const timer = setTimeout(() => {
      if (version === generation) { abort?.abort(); generation++;
        state = { ...state, status: state.ticket ? "stopped" : "error", result: null, errorCode: "wait_timeout" }; publish(); }
    }, timeoutMs);
    const current = () => { if (version !== generation || signal.aborted) fail("wait_stopped"); };
    let rejectCancelled;
    const cancelled = new Promise((_resolve, reject) => { rejectCancelled = () => reject(new Error("wait_stopped")); });
    signal.addEventListener("abort", rejectCancelled, { once: true });
    try { current(); await Promise.race([action(signal, current), cancelled]); current(); publish(); }
    catch (error) {
      if (version !== generation) return getState();
      const code = error instanceof AgentDestinationUnavailable ? "agent_destination_unavailable" :
        serviceErrors.has(error?.message) || httpErrors.has(error?.message) ||
        clientErrors.has(error?.message) ? error.message : "network_error";
      if (["session_refused", "csrf_refused"].includes(code)) {
        invalidate("disconnected", code); return getState();
      }
      state = { ...state, status: state.ticket ? "stopped" : "error", result: null, errorCode: code }; publish();
    } finally { clearTimeout(timer); signal.removeEventListener("abort", rejectCancelled); }
    return getState();
  };
  const adopt = (value) => {
    let next;
    try { next = session(value); }
    catch { invalidate("disconnected", "invalid_response"); fail("invalid_response"); }
    if (auth && next.session_ref !== auth.session_ref) { invalidate("disconnected", "foreign_session"); fail("foreign_session"); }
    if (!auth || next.csrf_token !== auth.csrf_token) authLifetime++;
    auth = { ...next }; expires = now() + next.expires_in_seconds * 1000;
    clearTimeout(expiryTimer);
    expiryTimer = setTimeout(() => invalidate("disconnected", "session_expired"), next.expires_in_seconds * 1000);
    state = { ...state, sessionRef: next.session_ref };
  };
  const readSession = async (signal, current) => {
    const { value, status } = await request("/api/session", "GET", undefined, signal); current();
    if (status !== 200) fail("invalid_response"); adopt(value);
    if (state.ticket !== auth.last_ticket) { expectedQuery = null; expectedSchema = null; }
    state = { ...state, ticket: auth.last_ticket };
  };
  const initialize = () => operation("connecting", async (signal, current) => {
    await readSession(signal, current); current();
    state = { ...state, status: "ready" };
  });
  const restoreSession = () => {
    if (busy()) return getState();
    return operation("connecting", async (signal, current) => {
      await readSession(signal, current); current();
      if (!state.ticket) { state = { ...state, status: "ready" }; return; }
      // One cancellable GET-only operation. Never reissue an expired/issued job,
      // publish an intervening ready state, or replay submitting/voice consent.
      state = { ...state, status: "waiting" }; publish(); current();
      await poll(signal, current);
    });
  };
  const pair = (secret) => {
    if (auth || busy()) return getState();
    if (typeof secret !== "string" || !hex.test(secret)) {
      state = { ...state, status: "error", result: null, errorCode: "invalid_secret" }; publish(); return getState();
    }
    return operation("connecting", async (signal, current) => {
      const { value, status } = await request("/api/pair", "POST", { secret }, signal); current();
      if (status !== 200) fail("invalid_response"); adopt(value);
      state = { ...state, status: "ready", ticket: auth.last_ticket };
    });
  };
  // The local server sends bounded phase notifications, never generated text.
  // Only a canonical terminal envelope can complete the active operation.
  const streamResult = async (signal, current) => {
    current(); paired();
    const ticket = state.ticket;
    const response = await transport("/api/results/" + ticket + "/events", {
      method: "GET", headers: { "X-Jarvis-Client": "local-web-v1", "X-Jarvis-CSRF": auth.csrf_token,
        Accept: "text/event-stream" }, mode: "same-origin", credentials: "same-origin",
      cache: "no-store", redirect: "error", signal,
    });
    current(); paired();
    if (response.redirected || ["opaque", "opaqueredirect"].includes(response.type)) fail("invalid_response");
    if (response.status === 404 || response.status === 503 || !response.body?.getReader) return null;
    if (!response.ok) {
      const error = await responseJson(response, 8192);
      if (!exact(error, ["error_code"]) || !httpErrors.has(error.error_code)) fail("invalid_response");
      fail(error.error_code);
    }
    if (response.status !== 200 ||
      !/^text\/event-stream(?:\s*;\s*charset=utf-8)?$/i.test(response.headers.get("content-type") ?? ""))
      fail("invalid_response");
    const reader = response.body.getReader(), decoder = new TextDecoder("utf-8", { fatal: true });
    let buffer = "", bytes = 0;
    try {
      while (true) {
        const { done, value } = await reader.read();
        current(); paired();
        if (done) return null;
        bytes += value.byteLength;
        if (bytes > 2097152) fail("invalid_response");
        try { buffer += decoder.decode(value, { stream: true }); } catch { fail("invalid_response"); }
        let end;
        while ((end = buffer.indexOf("\n\n")) !== -1) {
          const frame = /^event: (status|done)\ndata: ([^\r\n]+)$/.exec(buffer.slice(0, end));
          buffer = buffer.slice(end + 2);
          if (!frame) fail("invalid_response");
          const payload = decodeJson(frame[2]);
          if (frame[1] === "done") {
            const next = envelope(payload, ticket, expectedQuery, expectedSchema);
            if (!["completed", "failed"].includes(next.status)) fail("invalid_response");
            return next;
          }
          if (!exact(payload, ["ticket", "status", "phase"]) || payload.ticket !== ticket ||
            !(payload.status === "issued" && payload.phase === "issued" || payload.status === "running" &&
              ["queued", "governance_and_core", "verifying_readback"].includes(payload.phase))) fail("invalid_response");
          phase(payload.phase); current(); paired();
        }
      }
    } finally { void reader.cancel().catch(() => {}); }
  };
  const poll = async (signal, current) => {
    if (useEventStream) {
      let terminal;
      try { terminal = await streamResult(signal, current); }
      catch (error) {
        if (httpErrors.has(error?.message) || clientErrors.has(error?.message)) throw error;
        // A transport interruption can only fall back to GET for this same ticket.
      }
      current(); paired();
      if (terminal) {
        expectedSchema = terminal.schema_version;
        state = { ...state, status: terminal.status, result: terminal.result, errorCode: terminal.error_code };
        return;
      }
      phase(null);
    }
    let attempts = 0;
    while (true) {
      paired(); current();
      const { value, status } = await request("/api/results/" + state.ticket, "GET", undefined, signal); current(); paired();
      if (status !== 200) fail("invalid_response");
      const next = envelope(value, state.ticket, expectedQuery, expectedSchema);
      expectedSchema = next.schema_version; // Reload adopts once; the same ticket may not switch versions later.
      if (next.status === "completed" || next.status === "failed") {
        state = { ...state, status: next.status, result: next.result, errorCode: next.error_code }; return;
      }
      if (next.status === "issued") {
        state = { ...state, status: "stopped", result: null, errorCode: "analysis_outcome_unknown" }; return;
      }
      await new Promise((resolve) => {
        const timer = setTimeout(done, adaptivePollDelay(pollIntervalMs, attempts++));
        function done() { clearTimeout(timer); signal.removeEventListener("abort", done); resolve(); }
        signal.addEventListener("abort", done, { once: true });
      }); current();
    }
  };
  const busy = () => ["connecting", "submitting", "waiting"].includes(state.status);
  const submitRequest = (query, mode = "native", allReports = false) => {
    const generative = mode === "generative", conversation = mode === "conversation", dialogue = mode === "dialogue";
    const permission = generative || conversation || dialogue ?
      { consent: true, ...(allReports ? { coverage: "all_authorized" } : {}) } : {};
    if (busy()) return getState();
    try { paired(); if (!text(query, 4000)) fail("invalid_query"); }
    catch (error) { state = { ...state, result: null, errorCode: error.message }; publish(); return getState(); }
    expectedQuery = query; expectedSchema = dialogue ? dialogueSchema : conversation ? conversationSchema : generative ? generativeSchema : nativeSchema;
    state = { ...state, ticket: null };
    return operation("submitting", async (signal, current) => {
      const issued = await request(dialogue ? "/api/dialogue-tickets" : conversation ? "/api/conversation-tickets" : generative ? "/api/generative-tickets" : "/api/tickets", "POST",
        permission, signal); current(); paired();
      // Only the initial dialogue ticket may negotiate the explicitly supported
      // host tool mode. Started/result envelopes are pinned to this same version.
      const issuedSchema = dialogue && [dialogueToolsSchema, adaptiveSchema].includes(issued.value?.schema_version) ?
        issued.value.schema_version : expectedSchema;
      const ticket = envelope(issued.value, null, null, issuedSchema);
      if (issued.status !== 201 || ticket.status !== "issued" ||
        (allReports && ticket.schema_version !== adaptiveSchema)) fail("invalid_response");
      expectedSchema = ticket.schema_version;
      state = { ...state, ticket: ticket.ticket }; publish(); current();
      const started = await request(dialogue ? "/api/dialogue" : conversation ? "/api/conversation" : generative ? "/api/generative-analysis" : "/api/analysis", "POST",
        { ticket: ticket.ticket, query, ...permission }, signal); current(); paired();
      const accepted = envelope(started.value, ticket.ticket, null, expectedSchema);
      if (started.status !== 202 || !["running", "failed"].includes(accepted.status)) fail("invalid_response");
      if (accepted.status === "failed") {
        state = { ...state, status: "failed", errorCode: accepted.error_code, result: null }; return;
      }
      state = { ...state, status: "waiting" }; publish(); current(); await poll(signal, current);
    }, dialogue ? dialogueWaitTimeoutMs : waitTimeoutMs);
  };
  const submit = (query) => submitRequest(query);
  const submitGenerative = (query, options = { consent: false }) => {
    if (busy()) return getState();
    if (!exact(options, ["consent"]) || options.consent !== true) {
      state = { ...state, result: null, errorCode: "consent_required" }; publish(); return getState();
    }
    return submitRequest(query, "generative");
  };
  const submitConversation = (query, options = { consent: false }) => {
    if (busy()) return getState();
    if (!exact(options, ["consent"]) || options.consent !== true) {
      state = { ...state, result: null, errorCode: "consent_required" }; publish(); return getState();
    }
    return submitRequest(query, "conversation");
  };
  const submitDialogue = (query, options = { consent: false }) => {
    if (busy()) return getState();
    const allReports = exact(options, ["consent", "coverage"]) && options.coverage === "all_authorized";
    if ((!allReports && !exact(options, ["consent"])) || options.consent !== true) {
      state = { ...state, result: null, errorCode: "consent_required" }; publish(); return getState();
    }
    return submitRequest(query, "dialogue", allReports);
  };
  const recover = () => {
    if (busy()) return getState();
    try { paired(); if (!state.ticket) fail("analysis_ticket_refused"); }
    catch (error) { state = { ...state, result: null, errorCode: error.message }; publish(); return getState(); }
    return operation("waiting", async (signal, current) => {
      const fresh = await request("/api/session", "GET", undefined, signal); current();
      if (fresh.status !== 200) fail("invalid_response"); adopt(fresh.value); await poll(signal, current);
    }, [dialogueSchema, dialogueToolsSchema, adaptiveSchema].includes(expectedSchema) ? dialogueWaitTimeoutMs : waitTimeoutMs);
  };
  const stopWaiting = () => {
    generation++; abort?.abort(); abort = null;
    state = { ...state, status: auth ? (state.ticket ? "stopped" : "ready") : "disconnected",
      result: null, errorCode: "wait_stopped" }; publish(); return getState();
  };
  const cancelTicket = async () => {
    if (!auth || !state.ticket || !["submitting", "waiting"].includes(state.status)) return getState();
    const { ticket } = state, csrf = auth.csrf_token, lifetime = authLifetime;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 5000);
    try {
      paired();
      const pending = request("/api/results/" + ticket + "/cancel", "POST", {}, controller.signal, csrf);
      stopWaiting();
      await pending;
    } catch (error) {
      // Best effort only. Even a successful signal does not imply a rollback.
      if (lifetime === authLifetime && ["session_refused", "csrf_refused"].includes(error?.message))
        invalidate("disconnected", error.message);
    } finally { clearTimeout(timer); }
    return getState();
  };
  const disconnect = async () => {
    const csrf = auth?.csrf_token; invalidate();
    if (!csrf) return getState();
    const version = generation, signal = new AbortController(); abort = signal;
    const timer = setTimeout(() => signal.abort(), waitTimeoutMs);
    try {
      const { value, status } = await request("/api/disconnect", "POST", {}, signal.signal, csrf);
      if (status !== 200 || !exact(value, ["status"]) || value.status !== "disconnected") fail("invalid_response");
    } catch {
      if (version === generation) { state = { ...state, errorCode: "network_error" }; publish(); }
    } finally { clearTimeout(timer); }
    return getState();
  };
  const pageHide = () => { invalidate(); return getState(); };
  const conversationPattern = /^conversation-[a-f0-9]{32}$/;
  const cursor = (value) => value === null || (typeof value === "string" && /^[1-9][0-9]{0,19}$/.test(value) &&
    BigInt(value) <= 9223372036854775807n);
  const conversationRequest = async (path, { method = "GET", signal } = {}) => {
    paired(); const lifetime = authLifetime, version = generation, binding = auth.session_ref;
    const check = () => {
      paired();
      if (signal?.aborted || version !== generation || lifetime !== authLifetime || binding !== auth.session_ref)
        fail("wait_stopped");
    };
    try {
      check(); const response = await request(path, method, method === "POST" ? {} : undefined,
        signal, auth.csrf_token, true); check();
      if (response.status !== (method === "POST" && path === "/api/conversations" ? 201 : 200)) fail("invalid_response");
      return response.value;
    } catch (error) {
      if (lifetime === authLifetime && auth && ["session_refused", "csrf_refused"].includes(error?.message))
        invalidate("disconnected", error.message);
      throw new Error(httpErrors.has(error?.message) || clientErrors.has(error?.message) ? error.message : "network_error");
    }
  };
  const readCapabilities = async ({ signal } = {}) => {
    const selected = confirmedConversation;
    const value = await conversationRequest("/api/capabilities", { signal });
    if (selected !== confirmedConversation) fail("wait_stopped");
    const fields = ["generative", "conversation", "dialogue", "job_activity", "voice", "history", "agent_profiles"];
    if (value?.browser_missions === true) fields.push("browser_missions");
    if (!exact(value, ["schema_version", ...fields]) || value.schema_version !== "jarvis-local-capabilities-v1" ||
      fields.some(key => typeof value[key] !== "boolean") ||
      [value.generative, value.conversation, value.dialogue].filter(Boolean).length > 1) fail("invalid_response");
    return Object.freeze({ ...value });
  };
  const readConversationList = async ({ before = null, signal } = {}) => {
    if (!cursor(before)) fail("invalid_response");
    const value = await conversationRequest("/api/conversations" + (before ? "/page/" + before : ""), { signal });
    if (!exact(value, ["schema_version", "selected_conversation_id", "conversations", "next_cursor"]) ||
      value.schema_version !== "jarvis-local-conversation-list-v1" || !cursor(value.next_cursor) ||
      !(value.selected_conversation_id === null || (typeof value.selected_conversation_id === "string" &&
        conversationPattern.test(value.selected_conversation_id))) ||
      !Array.isArray(value.conversations) || value.conversations.length > 20 || value.conversations.some(row =>
        !exact(row, ["conversation_id", "created_at"]) || typeof row.conversation_id !== "string" ||
        !conversationPattern.test(row.conversation_id) || !utc(row.created_at)) ||
      new Set(value.conversations.map(row => row.conversation_id)).size !== value.conversations.length) fail("invalid_response");
    confirmedConversation = value.selected_conversation_id; conversationKnown = true;
    return value;
  };
  const readConversationPreviews = async ({ before = null, signal } = {}) => {
    if (!cursor(before)) fail("invalid_response");
    const value = await conversationRequest("/api/conversations/previews" + (before ? "/page/" + before : ""), { signal });
    if (!exact(value, ["schema_version", "previews"]) ||
      value.schema_version !== "jarvis-local-conversation-previews-v1" ||
      !value.previews || typeof value.previews !== "object" || Array.isArray(value.previews) ||
      Object.entries(value.previews).some(([id, title]) => !conversationPattern.test(id) || !text(title, 120)))
      fail("invalid_response");
    return Object.freeze(value.previews);
  };
  const selectConversation = async (id = null, { signal } = {}) => {
    if (busy()) fail("request_busy");
    if (id !== null && (typeof id !== "string" || !conversationPattern.test(id))) fail("invalid_response");
    const value = await conversationRequest("/api/conversations" + (id ? "/" + id + "/select" : ""), { method: "POST", signal });
    if (!exact(value, ["schema_version", "conversation_id"]) || value.schema_version !== "jarvis-local-conversation-selection-v1" ||
      typeof value.conversation_id !== "string" || !conversationPattern.test(value.conversation_id) ||
      (id !== null && value.conversation_id !== id)) fail("invalid_response");
    confirmedConversation = value.conversation_id; conversationKnown = true;
    return value;
  };
  const readConversationTurns = async (id, { before = null, signal } = {}) => {
    if (typeof id !== "string" || !conversationPattern.test(id) || !cursor(before)) fail("invalid_response");
    const value = await conversationRequest("/api/conversations/" + id + "/turns" + (before ? "/before/" + before : ""), { signal });
    if (!exact(value, ["schema_version", "conversation_id", "turns", "next_cursor"]) ||
      value.schema_version !== "jarvis-local-conversation-turns-v1" || value.conversation_id !== id ||
      !cursor(value.next_cursor) || !Array.isArray(value.turns) || value.turns.length > 4) fail("invalid_response");
    for (const row of value.turns) {
      if (!exact(row, ["request_ref", "schema_version", "result"])) fail("invalid_response");
      // Reuse strict canonical validation only; archived refs never enter the active ticket ledger.
      envelope({ schema_version: row.schema_version, status: "completed", ticket: row.request_ref,
        error_code: null, result: row.result }, null, null, null);
    }
    if (new Set(value.turns.map(row => row.request_ref)).size !== value.turns.length ||
      (value.next_cursor !== null && value.turns.length === 0)) fail("invalid_response");
    return value;
  };
  const clearConversationView = () => {
    if (busy()) fail("request_busy");
    paired(); generation++; abort?.abort(); abort = null; expectedQuery = expectedSchema = null;
    state = { ...state, status: "ready", ticket: null, result: null, errorCode: null }; publish(); return getState();
  };
  const agentProfilesRequest = async (path, { method = "GET", body, signal } = {}) => {
    const metadataGet = method === "GET" && ["/api/agents", "/api/agent-context"].includes(path);
    const create = method === "POST" && ["/api/agents", "/api/groups"].includes(path);
    const action = method === "POST" && /^\/api\/agents\/agent-[a-f0-9]{32}\/(?:status|conversations)$/.test(path);
    if (!(metadataGet || create || action) || (method === "GET" && body !== undefined)) fail("invalid_response");
    paired(); if (busy()) fail("request_busy");
    const lifetime = authLifetime, version = generation, binding = auth.session_ref;
    const current = () => {
      paired();
      if (signal?.aborted || version !== generation || lifetime !== authLifetime || binding !== auth.session_ref)
        fail("wait_stopped");
    };
    try {
      const selection = action && path.endsWith("/conversations");
      current(); const response = await request(path, method, body, signal, auth.csrf_token, true, selection); current();
      if (response.status !== (create || selection ? 201 : 200)) fail("invalid_response");
      const value = response.value;
      if (selection) {
        if (!exact(value, ["schema_version", "conversation_id"]) ||
          value.schema_version !== "jarvis-local-conversation-selection-v1" ||
          typeof value.conversation_id !== "string" || !conversationPattern.test(value.conversation_id)) fail("invalid_response");
        confirmedConversation = value.conversation_id; conversationKnown = true;
      }
      return value;
    } catch (error) {
      if (error instanceof AgentDestinationUnavailable) { current(); throw error; }
      if (lifetime === authLifetime && auth && ["session_refused", "csrf_refused"].includes(error?.message))
        invalidate("disconnected", error.message);
      throw new Error(httpErrors.has(error?.message) || clientErrors.has(error?.message) ? error.message : "network_error");
    }
  };
  // Authentication belongs to the selected host profile, never to a chat
  // ticket. No generic endpoint, URL, credential or reply enters shared state.
  const nativeAccountRequest = async (input, { signal } = {}) => {
    const login = input?.action === "login";
    const proof = value => typeof value === "string" && /^[0-9a-f]{32}$/.test(value);
    const keys = ["action", "model_ref", "consent"];
    if (login) keys.push("challenge");
    if (!exact(input, keys)) fail("invalid_response");
    const {action, model_ref, consent, challenge} = input;
    if (consent !== true || !["default", "codex-agent"].includes(model_ref) ||
        !(login ? action === "login" && proof(challenge) : action === "status")) fail("invalid_response");
    paired();
    if (busy()) fail("request_busy");
    const lifetime = authLifetime, version = generation;
    const body = {action, model_ref, consent};
    if (login) body.challenge = challenge;
    try {
      if (signal?.aborted) fail("wait_stopped");
      const {status, value} = await request("/api/native-account", "POST", body, signal);
      paired();
      if (signal?.aborted || lifetime !== authLifetime || version !== generation) fail("wait_stopped");
      if (status !== 200) fail("invalid_response");
      if (exact(value, ["status"]) && ["authenticated","refused"].includes(value.status)) return value;
      if (!login && exact(value, ["status","challenge"]) && value.status === "login_required" &&
          proof(value.challenge)) return value;
      fail("invalid_response");
    } catch (error) {
      if (lifetime === authLifetime && auth && ["session_refused","csrf_refused"].includes(error?.message))
        invalidate("disconnected", error.message);
      throw new Error(httpErrors.has(error?.message) || clientErrors.has(error?.message) ? error.message : "network_error");
    }
  };
  const readAgentContext = async ({ signal } = {}) => {
    const selected = confirmedConversation;
    const value = await agentProfilesRequest("/api/agent-context", { signal });
    if (!exact(value, ["schema_version", "conversation_id", "agent"]) ||
      value.schema_version !== "jarvis-agent-context-v1" || value.conversation_id !== selected ||
      !(value.conversation_id === null || conversationPattern.test(value.conversation_id))) fail("invalid_response");
    if (value.agent !== null) {
      const agent = value.agent;
      if (!exact(agent, ["agent_id", "name", "role", "model_ref", "status"]) ||
        typeof agent.agent_id !== "string" || !/^agent-[a-f0-9]{32}$/.test(agent.agent_id) ||
        !text(agent.name, 80) || !text(agent.role, 2000) || !isAgentModelRef(agent.model_ref) ||
        !["active", "paused"].includes(agent.status)) fail("invalid_response");
    }
    return value;
  };
  const groupChatRequest = async (path, { method = "GET", body, signal } = {}) => {
    if (typeof path !== "string" || path.length > 256 || /\s/.test(path)) fail("invalid_response");
    const resume = allowGroupResume && /^\/api\/groups\/group-[a-f0-9]{32}\/runs\/group-run-[a-f0-9]{32}\/resume$/.test(path);
    const resumePost = resume && method === "POST";
    const get = method === "GET" && (resume || groupTranscript.test(path) || groupInterruptions.test(path) ||
      /^\/api\/group-runs\/group-run-[a-f0-9]{32}$/.test(path));
    const send = method === "POST" && /^\/api\/groups\/group-[a-f0-9]{32}\/messages$/.test(path);
    const cancel = method === "POST" && /^\/api\/group-runs\/group-run-[a-f0-9]{32}\/cancel$/.test(path);
    if (!(get || send || cancel || resumePost) || (get && body !== undefined)) fail("invalid_response");
    if (resumePost) {
      if (!exact(body, ["consent", "proof", "recipient_ids"])) fail("invalid_response");
      const { consent, proof, recipient_ids: ids } = body;
      if (consent !== true || typeof proof !== "string" || !hex.test(proof) ||
        !Array.isArray(ids) || ids.length < 1 || ids.length > 3 ||
        Reflect.ownKeys(ids).length !== ids.length + 1) fail("invalid_response");
      const recipients = Array.from(ids);
      if (new Set(recipients).size !== ids.length || recipients.some(id =>
        typeof id !== "string" || !/^agent-[a-f0-9]{32}$/.test(id))) fail("invalid_response");
      body = { consent, proof, recipient_ids: recipients };
    }
    if (send) {
      declinedReviews.delete(body); declinedSends.delete(body);
      if (Object.hasOwn(body ?? {}, "author_evidence_consent") &&
        (!exact(body, ["content", "recipient_ids", "consent", "parent_message_id", "delegation_consent",
          "review_key", "return_review", "author_evidence_consent"]) ||
          body.author_evidence_consent !== true || body.return_review !== true ||
          body.consent !== true || body.delegation_consent !== true ||
          !text(body.content, 4000) || body.content.includes("@") ||
          typeof body.review_key !== "string" || !/^[0-9a-f]{32}$/.test(body.review_key) ||
          typeof body.parent_message_id !== "string" || !/^chat-message-[a-f0-9]{32}$/.test(body.parent_message_id) ||
          !Array.isArray(body.recipient_ids) || body.recipient_ids.length !== 1 ||
          Reflect.ownKeys(body.recipient_ids).length !== 2 ||
          typeof body.recipient_ids[0] !== "string" || !/^agent-[a-f0-9]{32}$/.test(body.recipient_ids[0]))) fail("invalid_response");
      const coverage = Object.hasOwn(body ?? {}, "coverage");
      const staged = Object.hasOwn(body ?? {}, "staged");
      const fields = ["content", "recipient_ids", "consent", "parent_message_id", "delegation_consent", "send_key"];
      if (coverage) fields.push("coverage");
      if (staged) fields.push("staged");
      if ((coverage || staged || Object.hasOwn(body ?? {}, "send_key")) &&
        (!exact(body, fields) ||
          (staged && (!allowGroupResume || coverage || body.staged !== true ||
            !Array.isArray(body.recipient_ids) || ![2, 3].includes(body.recipient_ids.length) ||
            Reflect.ownKeys(body.recipient_ids).length !== body.recipient_ids.length + 1 ||
            new Set(body.recipient_ids).size !== body.recipient_ids.length ||
            Array.from(body.recipient_ids).some(id => typeof id !== "string" || !/^agent-[a-f0-9]{32}$/.test(id)))) ||
          (coverage && (body.coverage !== "all_authorized" || !Array.isArray(body.recipient_ids) ||
            body.recipient_ids.length !== 1 || typeof body.recipient_ids[0] !== "string" ||
            !/^agent-[a-f0-9]{32}$/.test(body.recipient_ids[0]))) ||
          body.parent_message_id !== null || body.delegation_consent !== false || body.consent !== true ||
          typeof body.send_key !== "string" || !/^[0-9a-f]{32}$/.test(body.send_key))) fail("invalid_response");
    }
    paired(); if (busy()) fail("request_busy");
    const lifetime = authLifetime, version = generation, binding = auth.session_ref;
    const current = () => {
      paired();
      if (signal?.aborted || version !== generation || lifetime !== authLifetime || binding !== auth.session_ref)
        fail("wait_stopped");
    };
    try {
      current(); const response = await request(path, method, body, signal, auth.csrf_token, true, send); current();
      if (response.status !== (send || resumePost ? 202 : 200)) fail("invalid_response");
      return response.value;
    } catch (error) {
      if (error instanceof AgentDestinationUnavailable || send && (isGroupProfileRefusal(error, body) || isGroupSendRefusal(error, body))) {
        current(); throw error;
      }
      if (lifetime === authLifetime && auth && ["session_refused", "csrf_refused"].includes(error?.message))
        invalidate("disconnected", error.message);
      throw new Error(httpErrors.has(error?.message) || clientErrors.has(error?.message) ? error.message : "network_error");
    }
  };
  const activitySnapshot = async (path, field, schema, signal, method = "GET") => {
    let lifetime = null;
    try {
      paired();
      lifetime = authLifetime;
      const expectedSession = auth.session_ref, expectedCsrf = auth.csrf_token;
      if (signal?.aborted) fail("wait_stopped");
      const { value, status } = await request(path, method, method === "POST" ? {} : undefined,
        signal, expectedCsrf, field === "missions");
      // Activity has independent waiting state and must not change a conversation
      // ticket, final or consent. Refuse a late response after session retirement.
      paired();
      if (authLifetime !== lifetime || auth.session_ref !== expectedSession ||
        auth.csrf_token !== expectedCsrf) fail("foreign_session");
      if (signal?.aborted) fail("wait_stopped");
      if (status !== 200 || !exact(value, ["schema_version", "session_ref", field]) ||
        value.schema_version !== schema ||
        value.session_ref !== expectedSession) fail("invalid_response");
      return value; // The activity panel validates the exact bounded inner schema.
    } catch (error) {
      const code = httpErrors.has(error?.message) || clientErrors.has(error?.message) ? error.message : "network_error";
      if (lifetime === authLifetime && auth &&
        ["session_refused", "csrf_refused", "foreign_session"].includes(code)) invalidate("disconnected", code);
      throw new Error(code);
    }
  };
  const readJobActivity = ({ signal } = {}) =>
    activitySnapshot("/api/job-activity", "activity", "jarvis-local-job-activity-v1", signal);
  const readBrowserMissions = ({ signal } = {}) =>
    activitySnapshot("/api/browser-missions", "missions", "jarvis-local-browser-missions-v1", signal);
  const cancelBrowserMission = async (id, { signal } = {}) => {
    if (typeof id !== "string" || !/^browser-[a-f0-9]{32}$/.test(id)) fail("invalid_response");
    return activitySnapshot("/api/browser-missions/" + id + "/cancel", "missions",
      "jarvis-local-browser-missions-v1", signal, "POST");
  };
  const voiceRequest = async (path, { method = "GET", body, headers: supplied = {}, signal,
    binary = false } = {}) => {
    const lifetime = authLifetime;
    try {
      paired();
      if (signal?.aborted) fail("voice_cancelled");
      const expectedSession = auth.session_ref, csrf = auth.csrf_token;
      const isCapture = path === "/api/voice/transcriptions";
      const validGet = method === "GET" && (path === "/api/voice/config" ||
        /^\/api\/voice\/(?:jobs|audio)\/voice-job-[a-f0-9]{32}$/.test(path));
      const validPost = method === "POST" && ["/api/voice/transcriptions", "/api/voice/speech",
        "/api/voice/cancel"].includes(path);
      if ((!validGet && !validPost) || (validGet && body !== undefined) ||
          binary !== /^\/api\/voice\/audio\//.test(path)) fail("voice_invalid");
      if (isCapture && (!(body instanceof ArrayBuffer) || new DataView(body).byteLength > 6 * 1024 * 1024 ||
          !exact(supplied, ["Content-Type", "X-Jarvis-Voice-Consent"]) ||
          supplied["Content-Type"] !== "audio/wav" || supplied["X-Jarvis-Voice-Consent"] !== "local-audio-v1"))
        fail("voice_invalid");
      if (!isCapture && (Object.keys(supplied).length ||
          (method === "POST" && !(path.endsWith("/speech") ?
            exact(body, ["ticket", "consent"]) && ticketPattern.test(body.ticket) && body.consent === true :
            exact(body, ["job_id"]) && /^voice-job-[a-f0-9]{32}$/.test(body.job_id))))) fail("voice_invalid");
      const headers = { "X-Jarvis-Client": "local-web-v1", "X-Jarvis-CSRF": csrf,
        ...(body === undefined ? {} : { "Content-Type": isCapture ? "audio/wav" : "application/json" }),
        ...supplied };
      const response = await transport(path, { method, headers, mode: "same-origin", credentials: "same-origin",
        cache: "no-store", redirect: "error", signal,
        ...(body === undefined ? {} : { body: isCapture ? body : JSON.stringify(body) }) });
      let value;
      if (!binary || !response.ok) value = await responseJson(response, 32768);
      else {
        if (response.redirected || ["opaque", "opaqueredirect"].includes(response.type) ||
            response.headers?.get("content-type") !== "audio/wav") fail("invalid_response");
        const length = response.headers?.get("content-length"), maximum = 32 * 1024 * 1024;
        if (!/^\d+$/.test(length ?? "") || Number(length) > maximum || Number(length) < 46 ||
            !response.body?.getReader) fail("invalid_response");
        const reader = response.body.getReader(), chunks = []; let size = 0;
        try {
          while (true) {
            const item = await reader.read(); if (item.done) break;
            size += item.value.byteLength;
            if (signal?.aborted || size > maximum) fail("invalid_response");
            chunks.push(item.value);
          }
        } finally { try { await reader.cancel(); } catch {} }
        if (size !== Number(length)) fail("invalid_response");
        const bytes = new Uint8Array(size); let offset = 0;
        for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.byteLength; }
        value = bytes.buffer;
      }
      paired();
      if (signal?.aborted) fail("voice_cancelled");
      if (authLifetime !== lifetime || auth.session_ref !== expectedSession ||
          auth.csrf_token !== csrf) fail("foreign_session");
      if (!response.ok) {
        if (!exact(value, ["error_code"]) || !httpErrors.has(value.error_code)) fail("invalid_response");
        fail(value.error_code);
      }
      return { status: response.status, value };
    } catch (error) {
      const code = httpErrors.has(error?.message) || clientErrors.has(error?.message) ? error.message : "network_error";
      if (lifetime === authLifetime && auth &&
          ["session_refused", "csrf_refused", "foreign_session"].includes(code)) invalidate("disconnected", code);
      throw new Error(code);
    }
  };
  return Object.freeze({ initialize, restoreSession, pair, submit, submitGenerative, submitConversation, submitDialogue, recover, stopWaiting, disconnect, pageHide,
    cancelTicket, readConversationPreviews, readBrowserMissions, cancelBrowserMission,
    getState, getExpiresAt: () => expires, readCapabilities, readJobActivity, voiceRequest, readConversationList, readConversationTurns,
    agentProfilesRequest, nativeAccountRequest, readAgentContext, groupChatRequest,
    selectConversation, createConversation: (options) => selectConversation(null, options), clearConversationView });
}
