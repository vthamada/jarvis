import { createConversationVoice } from "./live-conversation-voice.mjs";
import { createMicrophoneCapture } from "./microphone-capture.mjs";

const labels = {
  idle: "Gravar comando de voz", requesting: "Cancelar preparação",
  recording: "Parar e interpretar", ready: "Interpretar comando", transcribing: "Cancelar interpretação",
};
const help = "Diga pausar, assumir ou encerrar. Até 5 s · interpretação local mediante confirmação.";
const unavailable = "Voz local indisponível. Use os botões da janela.";

// Match the whole utterance. Never interpret negations, compound instructions,
// permissions or anything that would expand access. Do not publish raw speech.
export function windowVoiceCommand(text) {
  if (typeof text !== "string" || text.length > 80 || /[\r\n]/.test(text)) return null;
  const command = text.normalize("NFC").trim().toLowerCase().replace(/ +/g, " ")
    .replace(/^jarvis,? /, "").replace(/[.!]$/, "");
  if (/^(pausar|pause|pausa)$/.test(command)) return "pause";
  if (/^(interromper|interrompa|assumir|eu assumo)$/.test(command)) return "takeover";
  if (/^(encerrar|encerre)( (a )?visualiza[çc][ãa]o)?$/.test(command)) return "stop";
  return null;
}

// One isolated ASR instance per gesture pair. The Live controller owns the
// paired local transport, the panel owns the window and resets on transitions.
export function createLiveWindowVoice({ host = globalThis, request, getCore, isActive,
  onCommand, onStatus = () => {} }) {
  let active = null, disposed = false;
  const eligible = () => !disposed && !host.document?.hidden && isActive() === true &&
    getCore()?.paired === true && typeof request === "function";
  function reset(message = "") {
    const attempt = active;
    active = null;
    if (attempt) {
      host.clearTimeout(attempt.timer);
      attempt.voice.dispose();
    }
    if (!disposed) onStatus({ phase: "idle", label: labels.idle, message });
  }
  function current(attempt) {
    if (active !== attempt) return false;
    if (eligible() && getCore().sessionRef === attempt.sessionRef) return true;
    reset();
    return false;
  }
  function show(attempt, phase, message, limitMs) {
    host.clearTimeout(attempt.timer);
    attempt.phase = phase;
    attempt.timer = host.setTimeout(() => {
      if (active === attempt) reset("Comando expirado e descartado. Use os botões da janela.");
    }, limitMs);
    onStatus({ phase, label: labels[phase], message });
  }
  async function start() {
    const core = getCore();
    const attempt = { sessionRef: core.sessionRef };
    attempt.voice = createConversationVoice({
      host, capture: createMicrophoneCapture({ host, maxSeconds: 5 }),
      request(path, options) {
        // Even cancellation must never cross into a different session.
        if (getCore()?.sessionRef !== attempt.sessionRef || getCore()?.paired !== true ||
            (path !== "/api/voice/cancel" && !current(attempt))) throw new Error("voice_cancelled");
        return request(path, options);
      },
      onState({ status }) {
        if (active !== attempt) return;
        if (status === "error") reset(unavailable);
        if (status === "capture_ready" && attempt.phase === "recording" && current(attempt))
          show(attempt, "ready", "Microfone desligado. Confirme a interpretação local ou descarte.", 30000);
      },
      onTranscript(text) {
        if (!current(attempt) || attempt.phase !== "transcribing") return;
        const command = windowVoiceCommand(text);
        if (!command) return reset("Comando não reconhecido. " + help);
        reset();
        if (eligible() && getCore().sessionRef === attempt.sessionRef) onCommand(command);
      },
    });
    active = attempt;
    attempt.voice.updateCore(core);
    show(attempt, "requesting", "Verificando a transcrição local…", 2500);
    const prepared = await attempt.voice.initialize();
    if (!current(attempt)) return;
    if (!prepared || !attempt.voice.getState().asrEnabled) return reset(unavailable);
    if (host.navigator?.userActivation?.isActive === false) return reset("Clique novamente para gravar.");
    show(attempt, "requesting", "Aguardando permissão para o microfone…", 15000);
    const started = await attempt.voice.startCapture();
    if (!current(attempt)) return;
    if (!started) return reset(unavailable);
    show(attempt, "recording", "Gravando até 5 s. Diga pausar, assumir ou encerrar.", 7000);
  }
  async function toggle(event) {
    if (disposed || event?.type !== "click" || event.isTrusted !== true) return;
    const attempt = active;
    if (!attempt) {
      if (eligible()) await start();
      return;
    }
    if (!current(attempt)) return;
    if (!["recording", "ready"].includes(attempt.phase)) return reset();
    show(attempt, "transcribing", "Interpretando localmente… Os botões continuam disponíveis.", 15000);
    const completed = await attempt.voice.finishCapture();
    if (!completed && current(attempt)) reset(unavailable);
  }
  const clear = () => reset();
  const hidden = () => { if (host.document?.hidden) reset(); };
  host.document?.addEventListener?.("visibilitychange", hidden);
  host.addEventListener?.("pagehide", clear);
  return Object.freeze({ toggle, reset: clear, dispose() {
    if (disposed) return;
    disposed = true;
    reset();
    host.document?.removeEventListener?.("visibilitychange", hidden);
    host.removeEventListener?.("pagehide", clear);
  } });
}
