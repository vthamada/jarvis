import test from "node:test";
import assert from "node:assert/strict";
import { changedRegions, createWindowFocus } from "../live-window-focus.mjs";

const frame = () => new Uint8ClampedArray(48 * 27 * 4);

test("local frame changes map to regions and ignore isolated pixels", () => {
  const data = frame();
  data[0] = 255;
  assert.deepEqual(changedRegions(frame(), data), []);
  data.fill(255, -16 * 4);
  assert.deepEqual(changedRegions(frame(), data), [8]);
  data.fill(255);
  assert.deepEqual(changedRegions(frame(), data), [0,1,2,3,4,5,6,7,8]);
});

test("restart, focus, resize and stop discard local samples and stale callbacks", () => {
  let sample, tick, menu, label, change, read = 0;
  const ctx = {drawImage() {}, clearRect() {}, getImageData() {
    read++;
    return {data: sample};
  }};
  const doc = {createElement: () => ({
    setAttribute() {}, append() {}, getContext: () => ctx, addEventListener(_, fn) {change = fn;},
  })};
  const host = {ownerDocument: doc, replaceChildren(a, b) {menu = a; label = b;}};
  const video = {srcObject: {active: true}, readyState: 2, videoWidth: 480, videoHeight: 270};
  const f = createWindowFocus(video, host, {setInterval(fn) {tick = fn;}, clearInterval() {}});
  f.start();
  sample = frame();
  tick();
  sample = frame().fill(255, -64);
  tick();
  assert.match(label.textContent, /inferior direita/);
  menu.value = "1";
  change();
  assert.ok(sample.every(x => !x));
  sample = frame();
  tick();
  sample = frame().fill(255, -64);
  tick();
  assert.match(label.textContent, /Sem mudança/);
  video.videoWidth = 320;
  sample = frame().fill(100);
  tick();
  assert.equal(label.textContent, "");
  const late = tick;
  f.reset();
  assert.equal(host.hidden, true);
  assert.ok(sample.every(x => !x));
  f.start();
  late();
  assert.equal(read, 5);
  video.srcObject = {active: true};
  tick();
  assert.equal(host.hidden, true);
  assert.equal(read, 5);
});
