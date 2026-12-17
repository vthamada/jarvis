import { createConversationVoice } from "./live-conversation-voice.mjs";

// View binding only: review copies into the existing composer, never submits it.
export function createLiveVoiceControls({ document = globalThis.document, host = globalThis,
  request, onVoiceState = () => {}, beforeVoice = () => {}, createVoice = createConversationVoice } = {}) {
  const node = (id) => document?.getElementById?.(id);
  if (!node("live-mic-start")) return Object.freeze({ updateCore() {}, clear() {}, pageHide() {},
    refresh() {}, dispose() {}, cancel() {}, getLevel: () => 0 });
  const listeners = []; let paired = false, busy = false, disposed = false, sessionRef = null;
  const query = node("live-query"), apply = node("live-voice-apply");
  const transcript = node("live-voice-transcript"), status = node("live-voice-status");
  const section = node("live-voice-section") ?? node("studio-voice");
  const append = document.createElement?.("button");
  if (append) {
    append.type = "button"; append.id = "voice-append";
    append.hidden = true; append.disabled = true;
    append.textContent = "Adicionar ao rascunho";
    apply.before?.(append);
  }
  function updateReview() {
    const text = transcript.value;
    const blocked = !paired || busy || !text.trim() || [...text].length > 4000;
    apply.disabled = blocked;
    apply.textContent = query.value ? "Substituir rascunho · sem enviar" : "Usar no pedido · sem enviar";
    if (append) {
      append.hidden = !query.value;
      const tooLong = [...query.value].length + [...text].length + 1 > 4000;
      append.disabled = blocked || tooLong;
      append.textContent = tooLong ? "Limite de 4.000 caracteres excedido" : "Adicionar ao rascunho";
    }
  }
  let voice;
  const notices = {
    idle: "Voz local desligada até você preparar os motores. Nenhum microfone aberto.",
    loading_config: "Verificando os motores locais…",
    requesting_microphone: "Aguardando sua permissão para o microfone…",
    recording: "Gravando no navegador · até 30 segundos. Clique em Transcrever para revisar.",
    capture_ready: "Gravação encerrada. Clique em Transcrever; nada foi enviado ao Core.",
    transcribing: "Transcrevendo no computador. Aguarde para revisar; nada enviado ao Core.",
    transcript_ready: "Transcrição pronta para revisão. Use no pedido e clique em Enviar quando concordar.",
    synthesizing: "Gerando a fala local da resposta final do Core…",
    audio_ready: "Resposta em áudio pronta. Se não tocar, clique em Reproduzir resposta.",
    starting_audio: "Preparando a reprodução da resposta…",
    playing: "JARVIS falando · esfera sincronizada com a amplitude real.",
  };
  function microphoneHint(state, label) {
    if (!paired) return "Pareie a sessão e prepare a voz local para gravar";
    if (busy) return "Aguarde o fim do pedido para usar o microfone";
    if (state.status === "loading_config") return notices.loading_config;
    if (!state.asrEnabled) return node("live-voice-enable").dataset.prepared === "true" ?
      "Transcrição local indisponível. Use o teclado ou verifique os motores locais." :
      "Clique em “Preparar voz local” para habilitar o microfone";
    return node("live-mic-start").disabled ? notices[state.status] : label;
  }
  function render(state) {
    if (disposed) return;
    const capturing = ["requesting_microphone", "recording", "capture_ready"].includes(state.status);
    const active = capturing || ["transcribing", "synthesizing", "starting_audio", "playing"].includes(state.status);
    node("live-voice-enable").disabled = !paired || busy || active || state.status === "loading_config";
    node("live-mic-start").disabled = !paired || busy || !state.asrEnabled ||
      (active && !["recording", "capture_ready"].includes(state.status));
    const micLabel = state.status === "recording" ?
      "Encerrar gravação e transcrever localmente" : state.status === "capture_ready" ?
        "Transcrever gravação encerrada" : "Gravar microfone para revisão local";
    node("live-mic-start").setAttribute?.("aria-label", micLabel);
    node("live-mic-start").setAttribute?.("title", microphoneHint(state, micLabel));
    if (section) section.dataset.voiceState = !paired ? "idle" :
      active || ["loading_config", "error"].includes(state.status) ? state.status :
      state.pendingSpeech ? "armed" : state.asrEnabled || state.ttsEnabled ? "ready" : "idle";
    node("live-mic-finish").disabled = !paired || !["recording", "capture_ready"].includes(state.status);
    node("live-voice-cancel").disabled = !active && !state.audioReady && !state.pendingSpeech;
    node("live-voice-play").disabled = !paired || busy || !state.audioReady || state.status === "playing";
    node("live-auto-speak").disabled = !paired || !state.ttsEnabled;
    node("live-auto-speak").checked = state.autoSpeak;
    updateReview();
    status.dataset.phase = state.pendingSpeech ? "pending" : state.status;
    node("live-mic-start").dataset.phase = state.status;
    node("live-mic-finish").textContent = state.status === "recording" ?
      "Parar e transcrever" : "Transcrever gravação";
    node("live-voice-cancel").textContent = capturing ? "Descartar gravação" : "Parar voz";
    node("live-mic-start").setAttribute?.("aria-describedby", "live-voice-help live-voice-status");
    node("live-mic-start").setAttribute?.("aria-pressed", String(state.status === "recording"));
    node("live-voice-status").textContent = state.status === "error" ?
      `Voz indisponível (${state.errorCode}). O texto e a final do Core continuam disponíveis.` :
      state.pendingSpeech ? "Fala automática aguardando a resposta do Core. Parar voz mantém o pedido de texto." :
      state.status === "idle" && (state.asrEnabled || state.ttsEnabled) ?
        `Motores locais preparados · fala ${state.engine ?? "não configurada"} experimental, qualidade não homologada.` :
        state.status === "idle" && paired && node("live-voice-enable").dataset.prepared === "true" ?
          "Motores de voz não habilitados ou indisponíveis no host. O modo textual continua disponível." :
          notices[state.status] ?? "Voz local em repouso.";
    onVoiceState(state);
  }
  voice = createVoice({ request, host, onState: render, onTranscript(text) {
    if (!paired || disposed) return;
    node("live-voice-transcript").value = text;
    node("studio-voice").open = true;
    node("live-voice-options").open = true;
    node("live-voice-review").open = true;
    node("live-voice-transcript").focus?.();
    render(voice.getState());
  } });
  function listen(id, event, action) {
    const element = node(id); element.addEventListener(event, action);
    listeners.push(() => element.removeEventListener?.(event, action));
  }
  listen("live-voice-enable", "click", async () => {
    if (!paired || busy) return;
    node("live-voice-enable").dataset.prepared = "true";
    await voice.initialize();
  });
  listen("live-mic-start", "click", () => {
    if (!paired || busy) return;
    if (["recording", "capture_ready"].includes(voice.getState().status)) return voice.finishCapture();
    beforeVoice(); return voice.startCapture();
  });
  listen("live-mic-finish", "click", () => voice.finishCapture());
  listen("live-voice-cancel", "click", () => voice.cancel());
  listen("live-voice-play", "click", () => { beforeVoice(); return voice.playPending(); });
  listen("live-auto-speak", "change", () => {
    const selected = node("live-auto-speak").checked === true;
    if (selected) { beforeVoice(); void voice.arm(); }
    voice.setAutoSpeak(selected);
  });
  listen("live-voice-transcript", "input", () => render(voice.getState()));
  listen("live-query", "input", updateReview);
  function useReview(extend) {
    if (disposed || !paired || busy || !transcript.value.trim()) return;
    const text = extend && query.value ? query.value + "\n" + transcript.value : transcript.value;
    if ([...text].length > 4000) return;
    query.value = text;
    node("live-voice-review").open = false;
    for (const id of ["live-dialogue-consent", "live-generative-consent",
      "live-conversation-consent", "live-all-reports-consent"]) {
      const consent = node(id);
      if (consent) consent.checked = false;
    }
    query.dispatchEvent?.(new Event("input", { bubbles: true }));
    query.focus?.();
    updateReview();
  }
  const addReview = () => useReview(true);
  append?.addEventListener?.("click", addReview);
  listen("live-voice-apply", "click", () => useReview(false));
  function clearReview() {
    node("live-voice-transcript").value = ""; node("live-voice-review").open = false;
  }
  return Object.freeze({
    updateCore(state) {
      paired = state.paired === true;
      busy = ["connecting", "submitting", "waiting"].includes(state.status);
      if (!paired || sessionRef !== state.sessionRef) {
        clearReview(); node("live-voice-enable").dataset.prepared = "false";
      }
      sessionRef = paired ? state.sessionRef : null;
      voice.updateCore(state); render(voice.getState());
    },
    getLevel: () => voice.getLevel(),
    cancel() { voice.cancel(); },
    clear() { clearReview(); voice.clear(); },
    pageHide() { clearReview(); voice.pageHide(); },
    refresh() { voice.refresh(); },
    dispose() { if (disposed) return; for (const remove of listeners) remove();
      append?.removeEventListener?.("click", addReview); append?.remove?.();
      voice.dispose(); clearReview(); disposed = true; },
  });
}
