"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(
  process.env.CELSIUS_DOCUMENT_QUEUE_JS || path.join(__dirname, "../../core/web_api/static/app.js"), "utf8",
);
function section(start, end) {
  const from = source.indexOf(start);
  const to = source.indexOf(end, from);
  assert.ok(from >= 0 && to > from, `Missing source section: ${start}`);
  return source.slice(from, to);
}
function harness(response = {job: {status: "cancelled"}}) {
  const observed = { requests: [], loads: 0, toasts: [] };
  const context = vm.createContext({
    state: {currentUser: {role: "user", module_permissions_version: 1, module_permissions: {knowledge: ["read", "write"]}}},
    api: async (url, options) => {
      observed.requests.push({url, options});
      if (response instanceof Error) throw response;
      return response;
    },
    loadDocuments: async () => { observed.loads += 1; },
    showToast: (...args) => observed.toasts.push(args),
  });
  vm.runInContext(section("function canWithdrawDocument(", "function documentProcessingText("), context);
  vm.runInContext(section("async function cancelDocumentProcessing(", "async function deleteDocument("), context);
  return { context, observed };
}
const queued = () => ({processing: {id: "job /?", can_cancel: true}});

test("withdrawal targets the queued job and confirms original preservation", async () => {
  const { context, observed } = harness();
  await context.cancelDocumentProcessing(queued());
  assert.equal(observed.requests[0].url, "/documents/jobs/job%20%2F%3F/cancel");
  assert.equal(observed.requests[0].options.method, "POST");
  assert.equal(observed.loads, 1);
  assert.match(observed.toasts[0][0], /original foi preservado/);
});

test("active work, viewer and read-only knowledge grants cannot offer withdrawal", async () => {
  const { context, observed } = harness();
  for (const item of [{}, {processing: {can_cancel: false}}]) {
    assert.equal(context.canWithdrawDocument(item), false);
    await context.cancelDocumentProcessing(item);
  }
  for (const user of [{role: "viewer"}, {role: "user"}, {role: "user", module_permissions: {}}, {role: "user", module_permissions_version: 1, module_permissions: {knowledge: ["read"]}}, {role: "user", module_permissions_version: 0, module_permissions: {knowledge: ["read", "write"]}}]) {
    context.state.currentUser = user;
    assert.equal(context.canWithdrawDocument(queued()), false);
    await context.cancelDocumentProcessing(queued());
  }
  assert.equal(observed.requests.length, 0);
});

test("a completed job is not presented as newly cancelled", async () => {
  const { context, observed } = harness({job: {status: "completed"}});
  await context.cancelDocumentProcessing(queued());
  assert.match(observed.toasts[0][0], /já terminou/);
  assert.ok(!observed.toasts[0][0].includes("Retirado"));
});

test("a start conflict is shown and the current catalog is reloaded", async () => {
  const { context, observed } = harness(new Error("Já começou a ser processado"));
  await context.cancelDocumentProcessing(queued());
  assert.equal(observed.loads, 1);
  assert.equal(observed.toasts[0][1], "error");
  assert.match(observed.toasts[0][0], /Já começou/);
});
