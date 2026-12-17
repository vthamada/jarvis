// One in-memory window. Never hand the stream to the conversation or voice transport.
export function createWindowReview({ document, host, createWindowFocus, createLiveWindowVoice,
  request, interruptVoice, conversationCapturing }) {
  const node = suffix => document.getElementById("live-window-" + suffix);
  const dialog = node("dialog"), video = node("video"), open = node("open");
  const start = node("start"), pause = node("pause"), takeover = node("takeover");
  const focus = createWindowFocus(video, dialog.querySelector("[data-live-focus]"));
  const supported = typeof host.navigator.mediaDevices?.getDisplayMedia === "function";
  let sessionRef = null, generation = 0, stream = null, phase = "idle", disposed = false;
  const available = () => !disposed && !!sessionRef && dialog.open && !document.hidden;
  const reviewing = () => phase === "playing" || phase === "paused";
  const voice = createLiveWindowVoice({
    host, request, getCore: () => ({ paired: !!sessionRef, sessionRef }),
    isActive: () => available() && reviewing() && !conversationCapturing(),
    onCommand(action) {
      if (!available() || !reviewing()) return;
      if (action === "pause" && phase === "playing") pauseImage();
      if (action === "takeover") interrupt();
      if (action === "stop") close();
    },
    onStatus({ phase, label, message }) {
      node("voice").textContent = label;
      node("voice-status").textContent = message;
      node("discard").hidden = phase === "idle";
    },
  });
  function render(next, message) {
    phase = next;
    dialog.dataset.phase = phase;
    node("status").textContent = message;
    start.hidden = phase !== "idle";
    start.disabled = !supported;
    pause.hidden = !reviewing();
    pause.textContent = phase === "paused" ? "Retomar imagem" : "Pausar imagem";
    node("commands").hidden = !reviewing();
    video.hidden = phase !== "playing";
  }
  function stopTracks(source) {
    for (const track of source.getTracks()) track.stop();
  }
  function clearPreview() {
    video.hidden = true;
    video.srcObject = null;
    focus.reset();
    voice.reset();
  }
  function end(message) {
    generation++;
    if (stream) stopTracks(stream);
    stream = null;
    clearPreview();
    render("idle", message);
  }
  function close() {
    end("");
    dialog.close();
  }
  function interrupt() {
    end("Você assumiu. Janela e voz interrompidas.");
    interruptVoice();
    start.focus();
  }
  // displaySurface in the picker is a hint, not a boundary. Verify the actual
  // source before binding it to the video, and recheck on resume.
  function windowTrack(source) {
    const tracks = source.getTracks();
    const track = tracks[0];
    return tracks.length === 1 && track.kind === "video" && track.readyState === "live" &&
      track.getSettings?.().displaySurface === "window" ? track : null;
  }
  async function play(ticket) {
    try {
      const track = windowTrack(stream);
      if (!track) return end("Seleção recusada. Escolha apenas uma janela, sem áudio.");
      render("starting", "Abrindo prévia local…");
      track.enabled = true;
      video.muted = true;
      video.srcObject = stream;
      await video.play();
      if (ticket !== generation) return;
      if (!available() || !windowTrack(stream)) return close();
      render("playing", "Janela ao vivo · somente neste navegador");
      focus.start();
      pause.focus();
    } catch {
      if (ticket === generation) end("Não foi possível exibir a janela. Captura encerrada.");
    }
  }
  async function choose(event) {
    if (!event.isTrusted || !available() || phase !== "idle" || !supported) return;
    const ticket = ++generation;
    render("selecting", "Selecione uma janela. Abas e telas inteiras serão recusadas.");
    try {
      const selected = await host.navigator.mediaDevices.getDisplayMedia({
        video: { displaySurface: "window" }, audio: false,
        monitorTypeSurfaces: "exclude", selfBrowserSurface: "exclude", surfaceSwitching: "exclude",
      });
      if (ticket !== generation || !available()) return stopTracks(selected);
      stream = selected;
      const stopped = () => {
        if (stream === selected) end("Compartilhamento encerrado pelo navegador.");
      };
      for (const track of stream.getTracks()) track.addEventListener("ended", stopped, { once: true });
      stream.addEventListener("addtrack", stopped, { once: true });
      stream.addEventListener("removetrack", event => {
        event.track.stop();
        stopped();
      }, { once: true });
      await play(ticket);
    } catch {
      if (ticket === generation) end("Nenhuma janela aberta. Tente novamente quando quiser.");
    }
  }
  function pauseImage() {
    generation++;
    for (const track of stream.getTracks()) track.enabled = false;
    clearPreview();
    render("paused", "Imagem pausada. O compartilhamento continua conectado até você encerrar.");
    pause.focus();
  }
  open.addEventListener("click", event => {
    if (disposed || !event.isTrusted || !sessionRef || document.hidden || dialog.open) return;
    if (conversationCapturing()) {
      document.getElementById("live-voice-status").textContent =
        "Conclua ou descarte a gravação da conversa antes de abrir o Live.";
      document.getElementById("live-voice-cancel").focus();
      return;
    }
    render("idle", supported ? "Nenhuma janela conectada." : "Este navegador não oferece a prévia de janela.");
    dialog.showModal();
  });
  start.addEventListener("click", choose);
  pause.addEventListener("click", event => {
    if (!event.isTrusted || !available()) return;
    if (phase === "playing") pauseImage();
    else if (phase === "paused") {
      voice.reset();
      return play(++generation);
    }
  });
  node("voice").addEventListener("click", event => voice.toggle(event));
  node("discard").addEventListener("click", () => voice.reset());
  takeover.addEventListener("click", interrupt);
  node("stop").addEventListener("click", close);
  dialog.addEventListener("cancel", event => {
    event.preventDefault();
    interrupt();
    dialog.close();
  });
  dialog.addEventListener("close", () => {
    if (!dialog.open && phase !== "idle") end("");
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden && dialog.open) close();
  });
  function setSession(next) {
    if (disposed || sessionRef === next) return;
    sessionRef = next;
    if (dialog.open || phase !== "idle") close();
    open.hidden = !next;
  }
  return Object.freeze({
    setSession,
    dispose() { setSession(null); disposed = true; voice.dispose(); },
  });
}
