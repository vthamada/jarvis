import test from "node:test";
import assert from "node:assert/strict";
import { createLiveController } from "../live-controller.mjs";

const session = {
  schema_version: "jarvis-local-session-v1", authenticated: true,
  session_ref: "session://web-live/" + "a".repeat(32),
  csrf_token: "b".repeat(64), expires_in_seconds: 120, last_ticket: null,
};
const caps = {
  schema_version: "jarvis-local-capabilities-v1", generative: false, conversation: false,
  dialogue: true, job_activity: false, voice: false, history: true, agent_profiles: true,
};
const json = value => new Response(JSON.stringify(value), {headers: {"Content-Type":"application/json"}});

test("paired capability discovery authenticates and rejects mixed modes, unexpected fields and stale reads", async () => {
  let answer = caps;
  const requests = [];
  const controller = createLiveController({
    now: () => 250,
    transport: async (path, init) => {
      requests.push([path, init.method, init.headers["X-Jarvis-CSRF"]]);
      return json(path === "/api/session" ? session : answer);
    },
  });
  try {
    assert.equal(controller.getExpiresAt(), 0);
    await assert.rejects(controller.readCapabilities(), /not_paired/);
    assert.equal(requests.length, 0);
    await controller.initialize();
    assert.equal(controller.getExpiresAt(), 120250);
    const value = await controller.readCapabilities();
    assert.ok(Object.isFrozen(value));
    assert.deepEqual(value, caps);
    assert.deepEqual(requests, [
      ["/api/session", "GET", undefined], ["/api/capabilities", "GET", session.csrf_token],
    ]);
    answer = { ...caps, browser_missions: true };
    assert.deepEqual(await controller.readCapabilities(), answer);
    for (const changed of [{conversation:true}, {voice:1}, {provider:"x"}, {schema_version:"v2"}, {browser_missions:1}]) {
      answer = {...caps, ...changed};
      await assert.rejects(controller.readCapabilities(), /invalid_response/);
    }
    answer = caps;
    const pending = controller.readCapabilities();
    controller.pageHide();
    await assert.rejects(pending);
    assert.equal(controller.getExpiresAt(), 0);
  } finally { controller.pageHide(); }
});
