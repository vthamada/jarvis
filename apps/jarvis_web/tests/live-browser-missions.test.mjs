import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createLiveController } from "../live-controller.mjs";
import { createBrowserMissionsPanel } from "../live-browser-missions.mjs";

const markup = readFileSync(new URL("../live-index.html", import.meta.url), "utf8");
const session = {
  schema_version: "jarvis-local-session-v1", authenticated: true,
  session_ref: "session://web-live/" + "a".repeat(32), csrf_token: "b".repeat(64),
  expires_in_seconds: 120, last_ticket: null,
};
const queued = {
  mission_id: "browser-" + "a".repeat(32), order_id: "P-101", status: "queued", dispatches: 0,
  cancel_requested: false, artifact: null, gap: null, receipt: null,
};
const complete = { ...queued, status: "completed", dispatches: 1,
  receipt: "b".repeat(64), artifact: "P-101 | Separado | 17 unidades" };
const partial = { ...queued, mission_id: "browser-" + "c".repeat(32), order_id: "P-303",
  status: "partial", dispatches: 1, receipt: "d".repeat(64), gap: "order_not_found" };
const snapshot = (...missions) => ({
  schema_version: "jarvis-local-browser-missions-v1", session_ref: session.session_ref, missions,
});
class Element {
  constructor(name) { this.name = name; this.children = []; this.textContent = ""; }
  addEventListener(event, callback) { assert.equal(event, "click"); this.click = callback; }
  replaceChildren(...children) { this.children = children; }
  append(...children) { this.children.push(...children); }
  contains(child) { return child === this || this.children.some(node => node.contains(child)); }
  get text() { return [this.textContent, ...this.children.map(node => node.text)].join(" "); }
  focus() {}
}
async function setup(t) {
  const nodes = new Map([...markup.matchAll(/id="(live-browser-[^"]+)"/g)].map(([, id]) => [id, new Element(id)]));
  const calls = [], replies = [session];
  const client = createLiveController({ transport: async (path, init) => {
    calls.push({ path, ...init });
    const reply = await replies.shift();
    return new Response(JSON.stringify(reply), { headers: { "Content-Type": "application/json" } });
  } });
  t.after(() => client.pageHide());
  const panel = createBrowserMissionsPanel({
    document: { getElementById: id => nodes.get(id), createElement: tag => new Element(tag) },
    read: client.readBrowserMissions, cancel: client.cancelBrowserMission,
  });
  await assert.rejects(client.readBrowserMissions(), /not_paired/);
  await client.initialize();
  panel.setSession(session.session_ref);
  assert.equal(calls.length, 1);
  return { calls, replies, client, panel, list: nodes.get("live-browser-list"),
    refresh: nodes.get("live-browser-refresh"), status: nodes.get("live-browser-status"),
    details: nodes.get("live-browser-missions") };
}

test("manual host snapshot separates reviewed evidence from a gap; no launch or chat changes", async t => {
  const { replies, calls, client, list, refresh, details } = await setup(t);
  assert.match(markup, /<details id="live-browser-missions" hidden>/);
  assert.match(markup, /leitor.*revisor.*regra fixa.*sem modelo de IA/);
  assert.equal(details.open, false);
  const before = client.getState();
  replies.push(snapshot(complete, partial));
  await refresh.click();
  assert.equal(calls[1].path, "/api/browser-missions");
  assert.equal(calls[1].method, "GET");
  assert.equal(calls[1].headers["X-Jarvis-CSRF"], session.csrf_token);
  assert.ok(list.children[0].text.includes(complete.artifact));
  assert.ok(list.children[0].text.includes(complete.receipt));
  assert.match(list.children[1].text, /Parcial.*Lacuna: pedido não encontrado/);
  assert.ok(list.children[1].text.includes(partial.receipt));
  assert.doesNotMatch(list.text, /Cancelar missão/);
  assert.deepEqual(client.getState(), before);
  assert.equal(calls.length, 2);
});

test("only the current active item can be cancelled, once; pending is not final", async t => {
  const { replies, calls, client, list, refresh } = await setup(t);
  const running = { ...queued, status: "started", dispatches: 1 };
  replies.push(snapshot(running), snapshot({ ...running, cancel_requested: true }));
  await refresh.click();
  const stop = list.children[0].children.at(-1);
  await Promise.all([stop.click(), stop.click()]);
  assert.match(list.text, /Cancelamento solicitado/);
  assert.doesNotMatch(list.text, /Cancelada|Cancelar missão/);
  assert.equal(calls[2].path, "/api/browser-missions/" + queued.mission_id + "/cancel");
  assert.equal(calls[2].method, "POST");
  assert.equal(calls[2].body, "{}");
  assert.equal(calls[2].mode, "same-origin");
  assert.equal(calls[2].headers["X-Jarvis-CSRF"], session.csrf_token);
  await stop.click();
  await assert.rejects(client.cancelBrowserMission("../submit"), /invalid_response/);
  assert.equal(calls.length, 3);
  replies.push(snapshot({ ...running, status: "cancelled", cancel_requested: true }));
  await refresh.click();
  assert.match(list.text, /Cancelada/);
});

test("no false cancellation or reissue after missing acknowledgement", async t => {
  const { replies, calls, list, refresh, status } = await setup(t);
  replies.push(snapshot(queued), snapshot(partial));
  await refresh.click();
  await list.children[0].children.at(-1).click();
  assert.match(status.text, /Cancelamento não confirmado/);
  assert.equal(list.children.length, 0);
  assert.equal(calls.length, 3);
});

test("refuses stale, malformed or falsely completed snapshots without reflection", async t => {
  const { replies, refresh, list, status } = await setup(t);
  for (const bad of [
    { ...snapshot(complete), session_ref: "session://web-live/" + "f".repeat(32) },
    snapshot(complete, complete), snapshot({ ...complete, receipt: null }),
    snapshot({ ...complete, dispatches: 0 }), snapshot({ ...complete, cancel_requested: true }),
    snapshot({ ...partial, artifact: complete.artifact }), snapshot({ ...complete, order_id: "P-202" }),
    snapshot({ ...complete, artifact: "<img src='untrusted'>" }), snapshot({ ...queued, url: "untrusted" }),
    snapshot({ ...queued, status: "constructor" }), snapshot({ ...queued, image: "x".repeat(16384) }),
  ]) {
    replies.push(bad);
    await refresh.click();
    assert.match(status.text, /Não foi possível/);
    assert.equal(list.children.length, 0);
  }
});

test("late snapshot cannot restore data after unpairing", async t => {
  const { replies, panel, list, refresh, details, status } = await setup(t);
  let finish;
  replies.push(new Promise(resolve => { finish = resolve; }));
  const request = refresh.click();
  panel.setSession(null);
  finish(snapshot(complete));
  await request;
  assert.equal(details.hidden, true);
  assert.equal(refresh.disabled, true);
  assert.equal(status.textContent, "");
  assert.equal(list.children.length, 0);
});
