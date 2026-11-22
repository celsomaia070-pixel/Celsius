"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(
  process.env.CELSIUS_WORK_REVOKE_JS || path.join(__dirname, "../../core/web_api/static/app.js"),
  "utf8"
);
const start = source.indexOf("async function revokeWorkAutonomy()");
const end = source.indexOf("function toggleWorkMode()", start);
assert.ok(start >= 0 && end > start, "revokeWorkAutonomy must exist");

function harness(reply, {fail = false, noTask = false, busy = false} = {}) {
  const seen = {requests: [], notices: [], removed: [], interrupted: 0};
  const state = {
    workApprovalMode: "full_access",
    workAccessModules: ["knowledge"],
    busy,
    conversationId: "conversation-synthetic",
    workTask: noTask ? null : {id: "task-synthetic", status: "running"},
  };
  const context = vm.createContext({
    state, elements: {workAutonomyModules: null},
    sessionStorage: {removeItem(key) { seen.removed.push(key); }},
    syncWorkAutonomy() {},
    async cancelResponse() { seen.interrupted++; },
    showToast(...args) { seen.notices.push(args); },
    async api(url, options) {
      seen.requests.push({url, options});
      if (fail) throw new Error("Falha sintética");
      return reply;
    },
  });
  vm.runInContext(source.slice(start, end), context);
  return {state, seen, revoke: () => context.revokeWorkAutonomy()};
}

test("late completion is not rewritten to cancelled after the API response", async () => {
  const h = harness({status: "completed", message: "Resultado preservado."});
  await h.revoke();
  assert.equal(h.state.workTask.status, "completed");
  assert.match(h.seen.notices[0][0], /Resultado preservado/);
  assert.equal(h.seen.requests.length, 1);
  assert.match(h.seen.requests[0].url, /task-synthetic\/cancel\?scope=conversation-synthetic/);
  assert.equal(h.seen.requests[0].options.method, "POST");
});

test("a concurrent task failure remains failed", async () => {
  const h = harness({status: "failed", message: "Resultado preservado."});
  await h.revoke();
  assert.equal(h.state.workTask.status, "failed");
});

test("cooperative cancellation says requested instead of falsely saying finished", async () => {
  const h = harness({
    status: "cancelled",
    cancel_requested: true,
    message: "Cancelamento solicitado. A etapa em execução pode terminar antes da parada.",
  }, {busy: true});
  await h.revoke();
  assert.equal(h.state.workTask.status, "cancelled");
  assert.equal(h.seen.interrupted, 1);
  assert.match(h.seen.notices[0][0], /Cancelamento solicitado/);
  assert.doesNotMatch(h.seen.notices[0][0], /Tarefa em andamento interrompida/);
});

test("an API response without a terminal status never fabricates cancellation", async () => {
  const h = harness({ok: true});
  await h.revoke();
  assert.equal(h.state.workTask.status, "running");
  assert.match(h.seen.notices[0][0], /Confira o estado atual/);
});

test("a failed cancellation request keeps displayed checkpoint and disables local autonomy", async () => {
  const h = harness(null, {fail: true});
  await h.revoke();
  assert.equal(h.state.workTask.status, "running");
  assert.equal(h.state.workApprovalMode, "ask");
  assert.equal(h.state.workAccessModules.length, 0);
  assert.deepEqual(h.seen.removed, ["celsius-work-approvals", "celsius-work-modules"]);
  assert.equal(h.seen.notices[0][1], "error");
});

test("revoking when no task exists does not claim a worker was interrupted", async () => {
  const h = harness(null, {noTask: true});
  await h.revoke();
  assert.equal(h.seen.requests.length, 0);
  assert.equal(h.seen.notices[0][0], "Autonomia revogada.");
});
