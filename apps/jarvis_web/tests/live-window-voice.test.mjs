import test from "node:test";
import assert from "node:assert/strict";
import { createLiveWindowVoice, windowVoiceCommand } from "../live-window-voice.mjs";

const click = { type: "click", isTrusted: true };
const flush = () => new Promise(resolve => setImmediate(resolve));
const config = { status: 200, value: { schema_version: "jarvis-local-voice-config-v1",
  asr_enabled: true, tts_enabled: false, engine: null, max_capture_seconds: 30, max_wav_bytes: 6291456 } };
const job = transcript => ({ status: 202, value: { schema_version: "jarvis-local-voice-job-v1",
  job_id: "voice-job-" + "a".repeat(32), kind: "transcription", status: "completed",
  error_code: null, transcript, audio_available: false } });

// Exercise the real microphone, WAV encoder and ASR controller with simulated
// browser hardware, time and paired transport. No real device or server.
function scene({ prepare = config, reply = job("pausar"), permission } = {}) {
  const statuses = [], actions = [], calls = [], timers = new Map(), inputs = [];
  const core = { paired: true, sessionRef: "session://web-live/" + "a".repeat(32), status: "ready" };
  const track = { stops: 0, stop() { this.stops++; } };
  const stream = { getTracks: () => [track], getAudioTracks: () => [track] };
  const host = new EventTarget(), document = new EventTarget();
  const node = { connect() {}, disconnect() {} };
  let processor, active = true;
  Object.assign(host, { document, navigator: { mediaDevices: {
    getUserMedia(options) { inputs.push(options); return permission ?? stream; },
  } },
  setTimeout(fn, ms) { timers.set(fn, ms); return fn; },
  clearTimeout(fn) { timers.delete(fn); },
  AudioContext: class {
    sampleRate = 8000;
    resume() {}
    close() {}
    createMediaStreamSource() { return node; }
    createScriptProcessor() { return processor = { ...node }; }
    createGain() { return { ...node, gain: {} }; }
  } });
  const voice = createLiveWindowVoice({ host, getCore: () => core, isActive: () => active,
    onStatus: status => statuses.push(status), onCommand: action => actions.push(action),
    request(path, options) {
      calls.push({ path, options });
      if (path === "/api/voice/config") return prepare;
      if (path === "/api/voice/transcriptions") return reply;
      throw new Error("unexpected_request");
    },
  });
  return { host, document, statuses, actions, calls, timers, inputs, core, stream, track, voice,
    phase: () => statuses.at(-1)?.phase, toggle: () => voice.toggle(click),
    deactivate() { active = false; },
    async record() {
      await voice.toggle(click);
      assert.equal(statuses.at(-1).phase, "recording");
      const channel = { getChannelData: () => new Float32Array(800).fill(.2) };
      processor.onaudioprocess({ inputBuffer: channel, outputBuffer: channel });
    },
    expire(ms) {
      const [fn] = [...timers].find(([, delay]) => delay === ms);
      timers.delete(fn); fn();
    },
  };
}

test("only whole, restrictive commands match", () => {
  for (const [text, command] of [["Pausar.", "pause"], ["Jarvis, pause!", "pause"],
    ["interromper", "takeover"], ["Eu assumo.", "takeover"], ["assumir", "takeover"],
    ["encerrar", "stop"], ["Encerre a visualização.", "stop"]])
    assert.equal(windowVoiceCommand(text), command);
  for (const text of [null, "", "retomar", "abrir", "conceder acesso", "aceitar", "não pausar",
    "pausar?", "pausar e retomar", "Assumir\nencerrar", "encerrar o chat", "Jarvis, mande parar"])
    assert.equal(windowVoiceCommand(text), null);
});

test("no access from setup, synthetic clicks, other events or ineligible sessions", async () => {
  const s = scene();
  for (const event of [null, { type: "click", isTrusted: false }, { type: "input", isTrusted: true }])
    await s.voice.toggle(event);
  s.core.paired = false; await s.toggle();
  s.core.paired = true; s.document.hidden = true; await s.toggle();
  s.document.hidden = false; s.deactivate(); await s.toggle();
  assert.deepEqual(s.calls, []); assert.deepEqual(s.inputs, []);
});

test("disabled ASR and expired gesture never start the microphone", async () => {
  const expired = scene(); expired.host.navigator.userActivation = { isActive: false };
  for (const s of [scene({ prepare: { status: 200, value: { ...config.value, asr_enabled: false } } }), expired]) {
    await s.toggle();
    assert.deepEqual(s.inputs, []); assert.equal(s.phase(), "idle");
  }
});

for (const [text, expected] of [["Pausar.", ["pause"]], ["Interromper!", ["takeover"]],
  ["Encerrar visualização.", ["stop"]], ["não pausar", []], ["retomar", []]]) {
  test("two explicit clicks authorize just one local ASR command: " + text, async () => {
    const s = scene({ reply: job(text) });
    await s.record();
    assert.equal(s.inputs.length, 1); assert.equal(s.inputs[0].video, false);
    assert.equal(s.calls.length, 1); assert.deepEqual(s.actions, []);
    await s.toggle();
    assert.equal(s.track.stops, 1); assert.equal(s.phase(), "idle"); assert.equal(s.timers.size, 0);
    assert.deepEqual(s.calls.map(c => c.path), ["/api/voice/config", "/api/voice/transcriptions"]);
    const { body, headers, method } = s.calls[1].options;
    assert.ok(body instanceof ArrayBuffer); assert.equal(method, "POST");
    assert.equal(headers["X-Jarvis-Voice-Consent"], "local-audio-v1");
    assert.deepEqual(s.actions, expected);
  });
}

test("five-second cap releases the mic without upload; separate confirmation or expiry", async () => {
  for (const confirm of [true, false]) {
    const s = scene(); await s.record(); s.expire(5000);
    assert.equal(s.track.stops, 1); assert.equal(s.phase(), "ready"); assert.equal(s.calls.length, 1);
    if (confirm) await s.toggle();
    else s.expire(30000);
    assert.equal(s.phase(), "idle"); assert.deepEqual(s.actions, confirm ? ["pause"] : []);
    assert.equal(s.calls.length, confirm ? 2 : 1);
  }
});

test("late ASR preparation and late permission cannot revive an abandoned attempt", async () => {
  for (const stage of ["prepare", "permission"]) {
    let resolve;
    const s = scene({ [stage]: new Promise(done => { resolve = done; }) });
    const starting = s.toggle(); await flush();
    assert.equal(s.phase(), "requesting");
    if (stage === "prepare") s.expire(2500);
    else await s.toggle();
    resolve(stage === "prepare" ? config : s.stream);
    await starting; await flush();
    assert.equal(s.phase(), "idle"); assert.equal(s.calls.length, 1);
    assert.equal(s.inputs.length, stage === "permission" ? 1 : 0);
    assert.equal(s.track.stops, s.inputs.length);
  }
});

test("discard and page lifecycle release a recording without interpretation", async () => {
  for (const discard of [s => s.voice.reset(), s => s.host.dispatchEvent(new Event("pagehide")),
    s => { s.document.hidden = true; s.document.dispatchEvent(new Event("visibilitychange")); },
    s => s.voice.dispose()]) {
    const s = scene(); await s.record(); discard(s);
    assert.equal(s.track.stops, 1); assert.equal(s.calls.length, 1); assert.equal(s.timers.size, 0);
    s.voice.dispose(); await s.toggle(); assert.equal(s.inputs.length, 1);
  }
});

test("late ASR cannot affect a cancelled, replaced, expired or inactive view", async () => {
  for (const interrupt of [s => s.toggle(), s => s.voice.reset(), s => s.voice.dispose(),
    s => s.expire(15000), s => s.deactivate(), s => { s.core.sessionRef = "session://web-live/" + "b".repeat(32); },
    async s => { s.voice.reset(); await s.record(); }]) {
    let resolve;
    const s = scene({ reply: new Promise(done => { resolve = done; }) });
    await s.record(); const interpreting = s.toggle(); await flush();
    assert.equal(s.phase(), "transcribing"); assert.equal(s.calls.length, 2);
    await interrupt(s); resolve(job("encerrar")); await interpreting;
    assert.deepEqual(s.actions, []);
    if (s.inputs.length === 2) assert.equal(s.phase(), "recording");
    s.voice.dispose(); assert.equal(s.timers.size, 0);
  }
});
