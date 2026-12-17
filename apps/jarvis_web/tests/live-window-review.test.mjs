import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createWindowReview } from "../live-window-review.mjs";

const markup = readFileSync(new URL("../live-index.html", import.meta.url), "utf8");
class Element {
  dataset = {};
  listeners = new Map();
  addEventListener(event, callback) { this.listeners.set(event, callback); }
  fire(type, changes) { return this.listeners.get(type)?.({ type, preventDefault() {}, ...changes }); }
  click(isTrusted = true) { return this.fire("click", { isTrusted }); }
  focus() { this.focused = true; }
  querySelector() { return null; }
  showModal() { this.open = true; }
  close() { this.open = false; this.fire("close"); }
}
function track(surface = "window", kind = "video") {
  return Object.assign(new Element(), { kind, readyState: "live", enabled: true,
    getSettings: () => ({ displaySurface: surface }),
    stop() { this.readyState = "ended"; } });
}
const source = (...tracks) => Object.assign(new Element(), { getTracks: () => tracks });
function setup({ pick = async () => source(track()), play = async () => {}, capturing = false } = {}) {
  const elements = new Map([...markup.matchAll(/\bid="([^"]+)"/g)].map(m => [m[1], new Element()]));
  const document = Object.assign(new Element(), { getElementById(id) {
    assert.ok(elements.has(id), id);
    return elements.get(id);
  } });
  const node = suffix => document.getElementById("live-window-" + suffix);
  const { open, start, stop, takeover, pause, video, dialog } = Object.fromEntries(
    ["open", "start", "stop", "takeover", "pause", "video", "dialog"].map(id => [id, node(id)]));
  const state = { interruptions: 0, selections: [], played: [], focusing: false, resets: 0 };
  video.play = () => { state.played.push(video.srcObject); return play(); };
  const host = { navigator: { mediaDevices: { getDisplayMedia(options) {
    state.selections.push(options);
    return pick();
  } } } };
  const review = createWindowReview({
    document, host, request() { assert.fail("no transport for preview"); },
    interruptVoice() { state.interruptions++; },
    conversationCapturing: () => capturing,
    createWindowFocus() { return {
      start() { state.focusing = true; }, reset() { state.focusing = false; },
    }; },
    createLiveWindowVoice(options) {
      state.voice = options;
      return {
        toggle(event) { state.gesture = event; }, reset() { state.resets++; },
        dispose() { state.disposed = true; },
      };
    },
  });
  const begin = () => { review.setSession("session"); open.click(); return start.click(); };
  return { review, document, state, node, open, start, stop, takeover, pause, video, dialog, begin };
}

test("only explicit paired selection opens the picker, never with system audio", async () => {
  const { review, open, start, state, video } = setup();
  open.click();
  assert.ok(!state.voice.isActive());
  await start.click();
  review.setSession("session");
  open.click(false);
  await start.click();
  open.click();
  await start.click(false);
  assert.equal(state.selections.length, 0);
  await start.click();
  await start.click();
  assert.deepEqual(state.selections, [{
    video: { displaySurface: "window" }, audio: false,
    monitorTypeSurfaces: "exclude", selfBrowserSurface: "exclude", surfaceSwitching: "exclude",
  }]);
  assert.equal(video.muted, true);
  assert.equal(state.voice.isActive(), true);
  assert.equal(state.gesture, undefined);
  assert.ok(state.focusing);
});

for (const [name, tracks] of Object.entries({
  monitor: [track("monitor")], tab: [track("browser")], unknown: [track(null)],
  audio: [track(), track("window", "audio")], multiple: [track(), track()], empty: [],
  ended: [Object.assign(track(), { readyState: "ended" })],
})) {
  test("reject and stop without presenting: " + name, async () => {
    const { begin, state, dialog, video } = setup({ pick: () => source(...tracks) });
    await begin();
    assert.deepEqual(state.played, []);
    assert.equal(dialog.dataset.phase, "idle");
    assert.ok(video.hidden);
    assert.ok(!state.focusing);
    assert.ok(tracks.every(item => item.readyState === "ended"));
  });
}

test("pause physically disables the track, clears focus and hides frames; resume checks surface", async () => {
  const selected = track(), stream = source(selected);
  const { begin, pause, video, state, dialog } = setup({ pick: () => stream });
  await begin();
  pause.click();
  assert.equal(selected.enabled, false);
  assert.equal(video.srcObject, null);
  assert.equal(state.focusing, false);
  assert.equal(state.resets, 1);
  await pause.click(false);
  assert.equal(selected.enabled, false);
  await pause.click();
  assert.equal(selected.enabled, true);
  assert.equal(video.srcObject, stream);
  state.voice.onCommand("pause");
  state.voice.onCommand("pause");
  assert.equal(selected.enabled, false);
  selected.getSettings = () => ({ displaySurface: "monitor" });
  await pause.click();
  assert.equal(dialog.dataset.phase, "idle");
  assert.equal(selected.readyState, "ended");
});

for (const action of ["takeover", "stop", "escape", "hidden", "session", "dispose"]) {
  test("late selection cannot resurrect after " + action, async () => {
    const selected = track();
    const pending = Promise.withResolvers();
    const { begin, dialog, state, review, document, stop, takeover } = setup({ pick: () => pending.promise });
    const result = begin();
    if (action === "takeover") takeover.click();
    if (action === "stop") stop.click();
    if (action === "escape") dialog.fire("cancel");
    if (action === "hidden") { document.hidden = true; document.fire("visibilitychange"); }
    if (action === "session") review.setSession("foreign");
    if (action === "dispose") review.dispose();
    pending.resolve(source(selected));
    await result;
    assert.equal(state.interruptions, ["escape", "takeover"].includes(action) ? 1 : 0);
    assert.equal(dialog.open, action === "takeover");
    assert.equal(selected.readyState, "ended");
    assert.deepEqual(state.played, []);
    assert.equal(state.focusing, false);
  });
}

test("late playback or ended event cannot displace a new selection", async () => {
  const pending = Promise.withResolvers();
  const first = track(), second = track(), streams = [source(first), source(second)];
  let n = 0;
  const { begin, state, start, takeover, dialog, video } = setup({
    pick: () => streams[n++], play: () => n === 1 ? pending.promise : Promise.resolve(),
  });
  const result = begin();
  await Promise.resolve();
  takeover.click();
  await start.click();
  pending.reject(new Error("late failure"));
  await result;
  first.fire("ended");
  assert.equal(video.srcObject, streams[1]);
  assert.equal(dialog.dataset.phase, "playing");
  second.fire("ended");
  assert.equal(video.srcObject, null);
  assert.equal(state.focusing, false);
});

for (const action of ["stop", "escape", "session", "hidden", "track-added"]) {
  test("active " + action + " stops tracks, clears focus and discards voice", async () => {
    const selected = track(), stream = source(selected);
    const { begin, document, review, video, state, stop, dialog } = setup({ pick: () => stream });
    await begin();
    state.voice.onStatus({ phase: "recording", label: "Stop", message: "Recording" });
    if (action === "stop") stop.click();
    if (action === "escape") dialog.fire("cancel");
    if (action === "session") review.setSession(null);
    if (action === "hidden") { document.hidden = true; document.fire("visibilitychange"); }
    if (action === "track-added") {
      const audio = track("window", "audio");
      stream.getTracks().push(audio);
      stream.fire("addtrack", { track: audio });
      assert.equal(audio.readyState, "ended");
    }
    assert.equal(selected.readyState, "ended");
    assert.equal(video.srcObject, null);
    assert.equal(state.focusing, false);
    assert.equal(state.voice.isActive(), false);
    assert.equal(state.resets, 1);
    assert.equal(state.interruptions, action === "escape" ? 1 : 0);
  });
}

test("denial and playback failure use fixed messages and stop the source", async () => {
  const selected = track();
  const fail = () => { throw new Error("sensitive browser info"); };
  for (const config of [{ pick: fail }, { pick: () => source(selected), play: fail }]) {
    const { begin, dialog, node } = setup(config);
    await begin();
    assert.equal(dialog.dataset.phase, "idle");
    assert.doesNotMatch(node("status").textContent, /sensitive/);
  }
  assert.equal(selected.readyState, "ended");
});

test("review does not compete with an existing microphone capture", async () => {
  const { begin, document, state } = setup({ capturing: true });
  await begin();
  assert.equal(state.selections.length, 0);
  assert.ok(document.getElementById("live-voice-cancel").focused);
});

test("voice control is separate and can only reduce access", async () => {
  const { begin, node, state, dialog, video } = setup();
  await begin();
  node("voice").click();
  assert.equal(state.gesture.type, "click");
  state.voice.onStatus({ phase: "recording", label: "Finish", message: "Recording" });
  assert.equal(node("discard").hidden, false);
  node("discard").click();
  assert.equal(state.resets, 1);
  state.voice.onCommand("pause");
  state.voice.onCommand("resume");
  assert.equal(video.srcObject, null);
  state.voice.onCommand("takeover");
  assert.equal(state.interruptions, 1);
  assert.equal(state.voice.isActive(), false);
  await begin();
  state.voice.onCommand("stop");
  assert.equal(dialog.open, false);
  assert.equal(video.srcObject, null);
});
