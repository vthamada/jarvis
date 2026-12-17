// Strict union adapter over the existing canonical parsers, not another memory.
import { projectDialogueResult } from "./live-dialogue-projection.mjs";
import { projectReportAnnex, isProjectionText, isProjectionTimestamp }
  from "./live-conversation-projection.mjs";

const base = ["query", "response_text", "intent", "governance_decision", "memory_record_ref",
  "timestamp", "evidence_mode", "generative_status", "authority"];
const fields = [...base, "dialogue_tools_status", "dialogue_tools_error_code", "dialogue_tools_evidence_mode",
  "dialogue_tools_reply_kind", "dialogue_tools_observation_count", "dialogue_tools_reply_characters",
  "dialogue_tools_recall_characters"];
const invalid = () => { throw new Error("invalid_projection"); };
function snapshot(result, adaptive) {
  if (result === null || typeof result !== "object" || Array.isArray(result) ||
    Reflect.ownKeys(result).length !== fields.length || fields.some((field) => {
      const item = Object.getOwnPropertyDescriptor(result, field);
      return !item || !item.enumerable || !Object.hasOwn(item, "value");
    })) invalid();
  const value = Object.fromEntries(fields.map((field) => [field, result[field]]));
  const kind = value.dialogue_tools_reply_kind, observations = value.dialogue_tools_observation_count;
  const reply = value.dialogue_tools_reply_characters, recall = value.dialogue_tools_recall_characters;
  const partial = adaptive && value.dialogue_tools_status === "partial";
  if (!isProjectionText(value.query, 4000) || !isProjectionText(value.response_text, 131072) ||
    value.governance_decision !== "allow" || value.evidence_mode !== "core_local" ||
    value.generative_status !== "disabled" || value.authority !== "none" ||
    (!partial && value.dialogue_tools_status !== "completed") || value.dialogue_tools_error_code !== (partial ? "report_gap" : null) ||
    !["live", "injected_transport"].includes(value.dialogue_tools_evidence_mode) ||
    ![observations, reply, recall].every(Number.isInteger) || observations < 0 || observations > 3 ||
    reply < 1 || reply > 4000 || (partial ? recall !== 0 || kind !== "report_analysis" : recall < 1 || recall > 8192) ||
    !["dialogue", "report_analysis"].includes(kind) ||
    (kind === "dialogue" ? value.intent !== "general_assistance" || observations !== 0 :
      value.intent !== (adaptive ? "general_assistance" : "analysis") || observations < 1) ||
    typeof value.memory_record_ref !== "string" || !/^mem-record-[0-9a-f]{8}$/.test(value.memory_record_ref) ||
    !isProjectionTimestamp(value.timestamp)) invalid();
  return value;
}

export async function projectDialogueToolsResult(result, schema = "jarvis-local-dialogue-tools-v1") {
  try {
    const adaptive = schema === "jarvis-local-dialogue-tools-v2";
    if (!adaptive && schema !== "jarvis-local-dialogue-tools-v1") invalid();
    const value = snapshot(result, adaptive), kind = value.dialogue_tools_reply_kind;
    const projection = kind === "dialogue" ? await projectDialogueResult({
      ...Object.fromEntries(base.map((field) => [field, value[field]])),
      dialogue_status: "completed", dialogue_error_code: null, dialogue_evidence_mode: value.dialogue_tools_evidence_mode,
      dialogue_reply_characters: value.dialogue_tools_reply_characters,
      dialogue_recall_characters: value.dialogue_tools_recall_characters,
    }) : await projectReportAnnex(value.response_text, value.dialogue_tools_reply_characters,
      value.dialogue_tools_recall_characters, value.dialogue_tools_observation_count,
      value.dialogue_tools_evidence_mode, value.dialogue_tools_status === "partial");
    if (!projection) invalid();
    // Recheck the ORIGINAL across the async digest, not just the mapped fields.
    const current = snapshot(result, adaptive);
    if (fields.some((field) => current[field] !== value[field])) invalid();
    return Object.freeze({ ...projection, presentationKind: "dialogue_tools", replyKind: kind,
      recall: projection.recall.startsWith("Você declarou anteriormente: ") ? projection.recall : "" });
  } catch { return null; }
}
