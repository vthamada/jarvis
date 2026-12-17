// Keep the existing live canvas in view while reading/writing a conversation.
// Presentation only: no second canvas, audio owner, capture, timer or transport.
const INERT = Object.freeze({ update() {}, clear() {} });
export function createChatPresence({ document = globalThis.document } = {}) {
  if (typeof document?.getElementById !== "function" ||
      typeof document?.createComment !== "function") return INERT;
  const core = document.getElementById("live-presence-core");
  const destination = document.getElementById("live-chat-presence");
  const home = core?.parentNode;
  if (!core || !destination || !home || typeof home.insertBefore !== "function" ||
      typeof destination.append !== "function" || typeof core.contains !== "function" ||
      core === destination || core.contains(destination)) return INERT;
  const placeholder = document.createComment("Original home of the live JARVIS presence");
  if (!placeholder) return INERT;
  home.insertBefore(placeholder, core);
  let active = false;
  function update(next) {
    if (typeof next !== "boolean" || next === active) return;
    if (!next && typeof placeholder.parentNode?.insertBefore !== "function") return;
    const focused = document.activeElement;
    const preserveFocus = focused && core.contains(focused) && typeof focused.focus === "function";
    if (next) destination.append(core);
    else placeholder.parentNode.insertBefore(core, placeholder.nextSibling);
    active = next;
    // insertBefore/append can blur a focused descendant even though it is the
    // same element with the same listeners. Do not steal unrelated user focus.
    if (preserveFocus && document.activeElement !== focused) focused.focus({ preventScroll: true });
  }
  return Object.freeze({ update, clear() { update(false); } });
}
