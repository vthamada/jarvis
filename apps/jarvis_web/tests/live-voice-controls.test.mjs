import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createLiveVoiceControls } from "../live-voice-controls.mjs";

const html = readFileSync(new URL("../live-index.html", import.meta.url), "utf8");
class Element {
  constructor(id) { this.id = id; this.value = ""; this.disabled = false; this.checked = false;
    this.open = false; this.dataset = {}; this.events = new Map(); this.textContent = ""; }
  addEventListener(name, fn) { this.events.set(name, fn); }
  removeEventListener(name) { this.events.delete(name); }
  setAttribute(name, value) { (this.attributes ??= {})[name] = value; }
  focus() { this.focused = true; }
  trigger(name) { return this.events.get(name)?.({ target: this }); }
}
function scene() {
  const nodes = new Map([...html.matchAll(/\bid="([^"]+)"/g)].map((match) => [match[1], new Element(match[1])]));
  const node = (id) => { assert.ok(nodes.has(id), id); return nodes.get(id); };
  const calls = [], visual = []; let options;
  let state = { status: "idle", asrEnabled: false, ttsEnabled: false, autoSpeak: false, audioReady: false };
  const set = (change) => { state = { ...state, ...change }; options.onState(state); };
  const voice = { getState: () => state, getLevel: () => .37,
    initialize: async () => { calls.push("initialize"); set({ asrEnabled: true, ttsEnabled: true, engine: "qwen3_tts" }); },
    startCapture: () => calls.push("capture"), finishCapture: () => calls.push("finish"),
    cancel: () => calls.push("cancel"), clear: () => calls.push("clear"),
    pageHide: () => calls.push("hide"), refresh: () => calls.push("refresh"),
    dispose: () => calls.push("dispose"), updateCore: (value) => calls.push(["core", value]),
    arm: async () => { calls.push("arm"); }, setAutoSpeak: (value) => { calls.push(["auto", value]); set({ autoSpeak: value }); },
    playPending: () => calls.push("play") };
  node("live-voice-apply").before = item => nodes.set(item.id, item);
  const controls = createLiveVoiceControls({ document: { getElementById: node, createElement: () => new Element() }, request() { assert.fail("no direct HTTP"); },
    createVoice(value) { options = value; return voice; }, beforeVoice: () => calls.push("arbitrate"),
    onVoiceState: (value) => visual.push(value.status) });
  return { controls, node, calls, set, visual, transcript: (text) => options.onTranscript(text),
    paired: (sessionRef = "one", status = "ready") => controls.updateCore({ paired: true, sessionRef, status }) };
}

test("real markup has explicit disabled capture and opt-in speech; no permission on preparation", async () => {
  assert.match(html, /id="live-mic-start"[^>]+disabled/);
  assert.match(html, /id="live-auto-speak"[^>]+disabled/);
  assert.doesNotMatch(html.match(/<input id="live-auto-speak"[^>]*>/)[0], /checked/);
  const s = scene(); assert.equal(s.calls.length, 0);
  s.paired(); assert.equal(s.node("live-mic-start").disabled, true);
  await s.node("live-voice-enable").trigger("click");
  assert.equal(s.node("live-mic-start").disabled, false);
  assert.equal(s.calls.filter((item) => item === "capture").length, 0);
});
test("voice hints match the actual capture action; phase changes do not request microphone access", async () => {
  const s = scene(), mic = s.node("live-mic-start"), panel = s.node("live-voice-section");
  s.paired();
  assert.match(mic.attributes.title, /Preparar voz local/);
  await s.node("live-voice-enable").trigger("click");
  assert.equal(panel.dataset.voiceState, "ready");
  for (const [status, expected] of [["recording", /Encerrar gravação/], ["capture_ready", /Transcrever gravação/]]) {
    s.set({ status });
    assert.equal(panel.dataset.voiceState, status);
    assert.match(mic.attributes.title, expected);
    assert.equal(mic.attributes.title, mic.attributes["aria-label"]);
  }
  s.set({ status: "transcribing" });
  assert.equal(mic.disabled, true);
  assert.match(mic.attributes.title, /Transcrevendo/);
  s.set({ status: "idle", pendingSpeech: true });
  assert.equal(panel.dataset.voiceState, "armed");
  s.set({ pendingSpeech: false, asrEnabled: false });
  assert.match(mic.attributes.title, /Transcrição local indisponível/);
  assert.equal(mic.disabled, true);
  s.controls.updateCore({ paired: false, status: "disconnected" });
  assert.equal(panel.dataset.voiceState, "idle");
  assert.match(mic.attributes.title, /Pareie/);
  assert.equal(s.calls.includes("capture"), false);
});
test("microphone and response playback explicitly arbitrate the manual audio player", async () => {
  const s = scene(); s.paired(); await s.node("live-voice-enable").trigger("click");
  s.node("live-mic-start").trigger("click");
  assert.deepEqual(s.calls.slice(-2), ["arbitrate", "capture"]);
  s.set({ audioReady: true, status: "audio_ready" }); s.node("live-voice-play").trigger("click");
  assert.deepEqual(s.calls.slice(-2), ["arbitrate", "play"]);
});
test("the dock microphone can explicitly finish a recording or transcribe its retained bounded clip", async () => {
  const s = scene(); s.paired(); await s.node("live-voice-enable").trigger("click");
  for (const status of ["recording", "capture_ready"]) {
    s.set({ status }); assert.equal(s.node("live-mic-start").disabled, false);
    s.node("live-mic-start").trigger("click"); assert.equal(s.calls.at(-1), "finish");
  }
});
test("ASR creates a separate editable review without overwriting or submitting the composer", () => {
  const s = scene(); s.paired(); s.node("live-query").value = "Existing draft";
  s.transcript("Texto exato\n<literal> 😀");
  assert.equal(s.node("live-query").value, "Existing draft");
  assert.equal(s.node("live-voice-review").open, true);
  assert.equal(s.node("live-voice-transcript").focused, true);
  s.node("live-voice-transcript").value = "Texto revisado";
  s.node("live-voice-apply").trigger("click");
  assert.equal(s.node("live-query").value, "Texto revisado");
  assert.equal(s.node("live-query").focused, true);
  assert.equal(s.node("live-voice-review").open, false);
  assert.equal(s.calls.some((item) => item === "submit"), false);
});
test("busy Core never accepts review and a foreign session discards the visible draft", () => {
  const s = scene(); s.paired(); s.transcript("private draft"); s.paired("one", "waiting");
  s.node("live-voice-apply").trigger("click"); assert.equal(s.node("live-query").value, "");
  s.paired("two"); assert.equal(s.node("live-voice-transcript").value, "");
  assert.equal(s.node("live-voice-review").open, false);
});
test("speech consent uses a gesture arm and is reflected honestly without a microphone call", async () => {
  const s = scene(); s.paired(); await s.node("live-voice-enable").trigger("click");
  s.node("live-auto-speak").checked = true; s.node("live-auto-speak").trigger("change");
  assert.deepEqual(s.calls.slice(-2), ["arm", ["auto", true]]);
  assert.equal(s.calls.includes("capture"), false);
  s.set({ status: "playing" }); assert.match(s.node("live-voice-status").textContent, /JARVIS falando/);
  assert.equal(s.controls.getLevel(), .37);
});
test("hide and disposal clear review and remove every input listener", () => {
  const s = scene(); s.paired(); s.transcript("private draft"); s.controls.pageHide();
  assert.equal(s.node("live-voice-transcript").value, "");
  s.controls.dispose(); const before = s.calls.length;
  s.node("live-mic-start").trigger("click"); assert.equal(s.calls.length, before);
});

test("armed narration can be stopped while the textual response is still pending", () => {
  const s = scene(); s.paired("one", "waiting");
  s.set({ pendingSpeech: true });
  assert.equal(s.node("live-voice-cancel").disabled, false);
  assert.match(s.node("live-voice-status").textContent, /aguardando a resposta/);
  s.node("live-voice-cancel").trigger("click");
  assert.deepEqual(s.calls.slice(-1), ["cancel"]);
  s.set({ pendingSpeech: false });
  assert.equal(s.node("live-voice-cancel").disabled, true);
});

test("review opens both disclosures, appends explicitly and drops prior request grants", () => {
  const s = scene(); s.paired();
  const query = s.node("live-query"), choice = s.node("live-dialogue-consent");
  query.value = "Introdução"; choice.checked = true;
  let inputs = 0;
  query.dispatchEvent = e => { assert.equal(e.type, "input"); inputs++; };
  s.transcript("Segunda parte");
  assert.ok(s.node("studio-voice").open && s.node("live-voice-options").open);
  assert.match(s.node("live-voice-apply").textContent, /Substituir rascunho/);
  const append = s.node("voice-append");
  assert.ok(!append.hidden && !append.disabled);
  append.trigger("click");
  assert.equal(query.value, "Introdução\nSegunda parte");
  assert.equal(inputs, 1); assert.equal(choice.checked, false);
  query.value = "x".repeat(4000); query.trigger("input");
  assert.ok(append.disabled);
  append.trigger("click");
  assert.equal(query.value.length, 4000); assert.equal(inputs, 1);
  s.controls.dispose(); append.trigger("click"); assert.equal(inputs, 1);
});

test("phase feedback distinguishes recording, retained capture and local transcription", () => {
  const s = scene(); s.paired();
  for (const phase of ["recording", "capture_ready", "transcribing", "playing", "idle"]) {
    s.set({status:phase});
    assert.equal(s.node("live-voice-status").dataset.phase, phase);
    assert.equal(s.node("live-mic-start").dataset.phase, phase);
    if (phase === "recording") assert.match(s.node("live-mic-finish").textContent, /Parar e transcrever/);
    assert.equal(s.node("live-mic-finish").disabled, !["recording","capture_ready"].includes(phase));
  }
  assert.equal(s.calls.includes("capture"), false);
});
