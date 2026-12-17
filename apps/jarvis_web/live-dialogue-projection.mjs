// Exact read-side projection of a canonical Core dialogue, never model JSON parsing.
import { readCanonicalLiteral, readAttributedRecall, isProjectionText, isProjectionTimestamp }
  from "./live-conversation-projection.mjs";

const fields = ["query", "response_text", "intent", "governance_decision", "memory_record_ref",
  "timestamp", "evidence_mode", "generative_status", "authority", "dialogue_status",
  "dialogue_error_code", "dialogue_evidence_mode", "dialogue_reply_characters", "dialogue_recall_characters"];
const marker = "Model-generated analysis (unverified; not facts, grants or action confirmations):";
const scope = "Scope: conversation_only; no tools or external actions.";
const count = (value) => Array.from(value).length;
const invalid = () => { throw new Error("invalid_projection"); };
function snapshot(result) {
  if (result === null || typeof result !== "object" || Array.isArray(result) ||
    Reflect.ownKeys(result).length !== fields.length || fields.some((field) => {
      const value = Object.getOwnPropertyDescriptor(result, field);
      return !value || !value.enumerable || !Object.hasOwn(value, "value");
    })) invalid();
  const value = Object.fromEntries(fields.map((field) => [field, result[field]]));
  if (!isProjectionText(value.query, 4000) || !isProjectionText(value.response_text, 131072) ||
    value.intent !== "general_assistance" || value.governance_decision !== "allow" ||
    value.evidence_mode !== "core_local" || value.generative_status !== "disabled" || value.authority !== "none" ||
    value.dialogue_status !== "completed" || value.dialogue_error_code !== null ||
    !["live", "injected_transport"].includes(value.dialogue_evidence_mode) ||
    !Number.isInteger(value.dialogue_reply_characters) || value.dialogue_reply_characters < 1 ||
    value.dialogue_reply_characters > 4000 || !Number.isInteger(value.dialogue_recall_characters) ||
    value.dialogue_recall_characters < 1 || value.dialogue_recall_characters > 8192 ||
    typeof value.memory_record_ref !== "string" || !/^mem-record-[0-9a-f]{8}$/.test(value.memory_record_ref) ||
    !isProjectionTimestamp(value.timestamp)) invalid();
  return value;
}
export async function projectDialogueResult(result) {
  try {
    const value = snapshot(result), final = value.response_text;
    if (final.split(marker).length !== 2) invalid();
    const delimiter = "\n\n" + marker + "\n", index = final.indexOf(delimiter);
    if (index <= 0 || !isProjectionText(final.slice(0, index), 131072)) invalid();
    const block = final.slice(index + delimiter.length);
    if (/[^\x00-\x7f]/.test(block)) invalid();
    const lines = block.split("\n");
    if (lines.length !== 3 || !lines[0].startsWith("Dialogue reply: ") ||
      !lines[1].startsWith("Conversation recall: ") || lines[2] !== scope) invalid();
    const reply = readCanonicalLiteral(lines[0].slice(16), 4000);
    const recall = readCanonicalLiteral(lines[1].slice(21), 8192);
    if (count(reply) !== value.dialogue_reply_characters || count(recall) !== value.dialogue_recall_characters) invalid();
    const readable = readAttributedRecall(recall);
    const digest = await globalThis.crypto.subtle.digest("SHA-256", new TextEncoder().encode(final));
    if (!(digest instanceof ArrayBuffer) || digest.byteLength !== 32) invalid();
    const current = snapshot(result);
    if (fields.some((field) => current[field] !== value[field])) invalid();
    return Object.freeze({ analysis: reply, presentationKind: "dialogue",
      recall: readable.startsWith("Você declarou anteriormente: ") ? readable : "",
      citations: Object.freeze([]), evidenceMode: value.dialogue_evidence_mode,
      canonicalSha256: Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("") });
  } catch { return null; }
}
