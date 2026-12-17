import test from "node:test";
import assert from "node:assert/strict";
import { createChatPresence } from "../live-chat-presence.mjs";

class Node {
  constructor(document, name, nodeType = 1) {
    this.ownerDocument = document; this.name = name; this.nodeType = nodeType;
    this.children = []; this.parentNode = null; this.insertions = 0; this.focusCalls = [];
  }
  get nextSibling() { return this.parentNode?.children[this.parentNode.children.indexOf(this) + 1] ?? null; }
  contains(target) { return this === target || this.children.some((child) => child.contains(target)); }
  append(child) { return this.insertBefore(child, null); }
  insertBefore(child, reference) {
    assert.ok(reference === null || reference?.parentNode === this);
    if (child === reference) return child;
    if (child.parentNode) child.parentNode.removeChild(child);
    const position = reference === null ? this.children.length : this.children.indexOf(reference);
    this.children.splice(position, 0, child); child.parentNode = this; this.insertions++; return child;
  }
  removeChild(child) {
    assert.equal(child.parentNode, this);
    if (child.contains(this.ownerDocument.activeElement)) this.ownerDocument.activeElement = this.ownerDocument.body;
    this.children.splice(this.children.indexOf(child), 1); child.parentNode = null; return child;
  }
  focus(options) { this.ownerDocument.activeElement = this; this.focusCalls.push(options); }
  cloneNode() { assert.fail("The real canvas/presence must not be cloned"); }
  set innerHTML(_source) { assert.fail("No HTML sink needed for moving presence"); }
}
function setup() {
  const document = { activeElement: null, createComment: (text) => new Node(document, text, 8) };
  const body = document.body = new Node(document, "body"); document.activeElement = body;
  const shell = new Node(document, "main"), stage = new Node(document, "stage");
  const before = new Node(document, "before"), core = new Node(document, "core"), after = new Node(document, "after");
  const canvas = new Node(document, "canvas"), motion = new Node(document, "button"), destination = new Node(document, "chat-presence");
  body.append(shell); shell.append(stage); shell.append(destination);
  stage.append(before); stage.append(core); stage.append(after); core.append(canvas); core.append(motion);
  document.getElementById = (id) => ({ "live-presence-core": core, "live-chat-presence": destination }[id] ?? null);
  return { document, body, stage, before, core, after, canvas, motion, destination };
}
test("incomplete and legacy fake DOMs stay inert without throwing", () => {
  for (const document of [undefined, {}, { getElementById() { return {}; } }, { createComment() {} }]) {
    const presence = createChatPresence({ document });
    presence.update(true); presence.update(false); presence.clear();
  }
});
test("initialization reserves the original home without moving the core or canvas", () => {
  const env = setup(); const presence = createChatPresence(env);
  assert.equal(env.core.parentNode, env.stage); assert.equal(env.canvas.parentNode, env.core);
  assert.deepEqual(env.stage.children.map((node) => node.nodeType === 8 ? "placeholder" : node.name),
    ["before", "placeholder", "core", "after"]);
  const stageWrites = env.stage.insertions;
  presence.update(false); presence.clear(); assert.equal(env.stage.insertions, stageWrites);
  assert.equal(env.destination.children.length, 0);
});
test("activation moves the exact subtree once and same-state updates are idempotent", () => {
  const env = setup(); const presence = createChatPresence(env);
  const handler = () => "motion"; env.motion.handler = handler;
  presence.update(true); const writes = env.destination.insertions;
  assert.equal(env.core.parentNode, env.destination); assert.deepEqual(env.core.children, [env.canvas, env.motion]);
  assert.equal(env.motion.handler, handler); assert.equal(env.destination.children.length, 1);
  presence.update(true); presence.update(true); assert.equal(env.destination.insertions, writes);
  assert.equal(env.motion.focusCalls.length, 0);
});
test("clear restores the same core at its exact home between original siblings", () => {
  const env = setup(); const presence = createChatPresence(env); presence.update(true); presence.clear();
  assert.equal(env.core.parentNode, env.stage); assert.equal(env.core.nextSibling, env.after);
  assert.equal(env.destination.children.length, 0); assert.deepEqual(env.core.children, [env.canvas, env.motion]);
  assert.ok(env.stage.children.indexOf(env.before) < env.stage.children.indexOf(env.core));
  const writes = env.stage.insertions; presence.clear(); assert.equal(env.stage.insertions, writes);
});
test("moving focused motion control restores focus without scrolling in both directions", () => {
  const env = setup(); const presence = createChatPresence(env); env.document.activeElement = env.motion;
  presence.update(true); assert.equal(env.document.activeElement, env.motion);
  assert.deepEqual(env.motion.focusCalls, [{ preventScroll: true }]);
  presence.update(true); assert.equal(env.motion.focusCalls.length, 1);
  presence.clear(); assert.equal(env.document.activeElement, env.motion);
  assert.deepEqual(env.motion.focusCalls, [{ preventScroll: true }, { preventScroll: true }]);
});
test("unrelated keyboard focus is never taken by the moved presence", () => {
  const env = setup(); const presence = createChatPresence(env); env.document.activeElement = env.after;
  presence.update(true); presence.clear(); assert.equal(env.document.activeElement, env.after);
  assert.equal(env.motion.focusCalls.length, 0);
});
test("only explicit booleans activate or return the optional presentation", () => {
  const env = setup(); const presence = createChatPresence(env);
  for (const value of ["active", "false", 1, null, {}, undefined]) presence.update(value);
  assert.equal(env.core.parentNode, env.stage);
  presence.update(true); presence.update("false"); assert.equal(env.core.parentNode, env.destination);
  presence.update(false); assert.equal(env.core.parentNode, env.stage);
});
test("missing home or a destination inside the core refuses composition safely", () => {
  for (const invalid of ["no_parent", "nested_destination"]) {
    const env = setup();
    if (invalid === "no_parent") env.stage.removeChild(env.core);
    else env.core.append(env.destination);
    const parent = env.core.parentNode; const presence = createChatPresence(env);
    presence.update(true); presence.clear(); assert.equal(env.core.parentNode, parent);
    assert.equal(env.motion.focusCalls.length, 0);
  }
});
