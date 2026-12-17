// Read-only view of the Core's exact tool-loop annex, not a source of authority.
// The Core owns quote/recall attribution. A local digest does not authenticate it.
const fields = ["query", "response_text", "intent", "governance_decision", "memory_record_ref",
  "timestamp", "evidence_mode", "generative_status", "authority", "conversation_status",
  "conversation_error_code", "conversation_evidence_mode", "conversation_observation_count",
  "conversation_analysis_characters", "conversation_recall_characters"];
const marker = "Model-generated analysis (unverified; not facts, grants or action confirmations):";
const special = "[]()!*_~#:/<>&`";
const invalid = () => { throw new Error("invalid_projection"); };
const count = (value) => Array.from(value).length;
function text(value, maximum) {
  if (typeof value !== "string" || value.length > maximum * 2 || !value.trim() || count(value) > maximum) return false;
  for (const char of value) {
    if (/[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u.test(char) && !"\r\n\t".includes(char)) return false;
  }
  return true;
}
// Match Python ensure_ascii=True exactly, optionally adding the Core's escaping.
function literal(value, escaped = true) {
  let encoded = '"';
  for (let index = 0; index < value.length; index++) {
    const char = value[index], code = value.charCodeAt(index);
    if (char === '"' || char === "\\") encoded += "\\" + char;
    else if (char === "\b") encoded += "\\b";
    else if (char === "\f") encoded += "\\f";
    else if (char === "\n") encoded += "\\n";
    else if (char === "\r") encoded += "\\r";
    else if (char === "\t") encoded += "\\t";
    else if (code < 32 || code > 126 || (escaped && special.includes(char))) {
      encoded += "\\u" + code.toString(16).padStart(4, "0");
    } else encoded += char;
  }
  return encoded + '"';
}
function read(source, maximum) {
  if (typeof source !== "string" || !source.startsWith('"') || source.length > maximum * 12 + 2) invalid();
  const value = JSON.parse(source);
  if (!text(value, maximum) || literal(value) !== source) invalid();
  return value;
}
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
function snapshot(result) {
  if (result === null || typeof result !== "object" || Array.isArray(result) ||
    Reflect.ownKeys(result).length !== fields.length || fields.some((field) => {
      const descriptor = Object.getOwnPropertyDescriptor(result, field);
      return !descriptor || !descriptor.enumerable || !Object.hasOwn(descriptor, "value");
    })) invalid();
  const value = Object.fromEntries(fields.map((field) => [field, result[field]]));
  if (!text(value.query, 4000) || !text(value.response_text, 131072) || value.intent !== "analysis" ||
    value.governance_decision !== "allow" || value.evidence_mode !== "core_local" ||
    value.generative_status !== "disabled" || value.authority !== "none" ||
    value.conversation_status !== "completed" || value.conversation_error_code !== null ||
    !["live", "injected_transport"].includes(value.conversation_evidence_mode) ||
    !Number.isInteger(value.conversation_observation_count) || value.conversation_observation_count < 1 ||
    value.conversation_observation_count > 3 || !Number.isInteger(value.conversation_analysis_characters) ||
    value.conversation_analysis_characters < 1 || value.conversation_analysis_characters > 4000 ||
    !Number.isInteger(value.conversation_recall_characters) || value.conversation_recall_characters < 1 ||
    value.conversation_recall_characters > 8192 || typeof value.memory_record_ref !== "string" ||
    !/^mem-record-[0-9a-f]{8}$/.test(value.memory_record_ref) || !utc(value.timestamp)) invalid();
  return value;
}
function readableRecall(value) {
  if (value === "Não identifiquei uma declaração sua para responder a essa parte; não sei.") return value;
  const prefix = "Você declarou anteriormente: ";
  if (!value.startsWith(prefix)) invalid();
  const source = value.slice(prefix.length), quote = JSON.parse(source);
  if (!text(quote, 1024) || literal(quote, false) !== source) invalid();
  return prefix + "“" + quote + "”";
}
// Decode an annex only after the parent has admitted the version and metadata.
// A gap never has a recall section or model analysis: only one excerpt per source.
export async function projectReportAnnex(final, analysisCount, recallCount, observations, evidenceMode, partial = false) {
  if (final.split(marker).length !== 2) invalid();
  const delimiter = "\n\n" + marker + "\n", index = final.indexOf(delimiter);
  if (index <= 0 || !text(final.slice(0, index), 131072)) invalid();
  const block = final.slice(index + 2);
  if (block.length > 131072 || /[^\x00-\x7f]/.test(block)) invalid();
  const lines = block.split("\n");
  const end = lines.length - (partial ? 0 : 1);
  if (end < 4 || end > 10 || end % 2 !== 0 ||
    lines[0] !== marker || !lines[1].startsWith("Analysis: ") ||
    (!partial && !lines.at(-1).startsWith("Conversation recall: "))) invalid();
  const analysis = read(lines[1].slice(10), 4000);
  const recall = partial ? "" : read(lines.at(-1).slice(21), 8192);
  if (count(analysis) !== analysisCount || count(recall) !== recallCount ||
    (partial && analysis !== "Partial: lacuna na verificação das fontes. Apenas trechos confirmados.")) invalid();
  const citations = [];
  for (let line = 2; line < end; line += 2) {
    if (!lines[line].startsWith("Selected report: ") || !lines[line + 1].startsWith("Observed quote: ")) invalid();
    const sourceRef = read(lines[line].slice(17), 80), quote = read(lines[line + 1].slice(16), 512);
    if (!/^[A-Za-z0-9_-]{1,64}$/.test(sourceRef)) invalid();
    citations.push(Object.freeze({ sourceRef, quote }));
  }
  const distinct = new Set(citations.map((item) => item.sourceRef)).size;
  if (distinct > observations || (partial && (distinct !== observations || distinct !== citations.length))) invalid();
  const attributedRecall = partial ? "" : readableRecall(recall);
  const digest = await globalThis.crypto.subtle.digest("SHA-256", new TextEncoder().encode(final));
  if (!(digest instanceof ArrayBuffer) || digest.byteLength !== 32) invalid();
  return Object.freeze({
    ...(partial ? { partial: true, analysis: "Não consegui concluir a análise. Estes são os trechos que pude confirmar:" } : { analysis }),
    recall: attributedRecall, citations: Object.freeze(citations), evidenceMode,
    canonicalSha256: Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("") });
}
export async function projectConversationResult(result) {
  try {
    const value = snapshot(result);
    const projection = await projectReportAnnex(value.response_text, value.conversation_analysis_characters,
      value.conversation_recall_characters, value.conversation_observation_count, value.conversation_evidence_mode);
    const current = snapshot(result);
    if (fields.some((field) => current[field] !== value[field])) invalid();
    return projection;
  } catch {
    return null;
  }
}

// Presentation primitives shared by the separately versioned dialogue view.
// They decode literal data only and confer no source or execution authority.
export { literal as canonicalLiteral, read as readCanonicalLiteral,
  readableRecall as readAttributedRecall, text as isProjectionText, utc as isProjectionTimestamp };

