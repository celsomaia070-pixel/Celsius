"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const source = fs.readFileSync(path.join(__dirname, "../../core/web_api/static/app.js"), "utf8");
function section(start, end) {
  const from = source.indexOf(start), to = source.indexOf(end, from);
  assert.ok(from >= 0 && to > from, `Missing function ${start}`);
  return source.slice(from, to);
}
function harness({confirm = true, preview} = {}) {
  const seen = {requests: [], notices: [], confirmations: [], loads: 0};
  const checkpoint = {document_id: "source /?", sha256: "a".repeat(64),
    source_claim_id: "b".repeat(32), filename_claim_id: "c".repeat(32)};
  const state = {documentRecoveryEnabled: true, currentUser: {id: "owner", role: "user",
    module_permissions_version: 1, module_permissions: {knowledge: ["read", "write"]}}};
  const context = vm.createContext({state, AbortController,
    setTimeout: (fn, ms) => { const timer = setTimeout(fn, ms); timer.unref(); return timer; }, clearTimeout,
    renderDocuments() {}, loadDocuments: async () => { seen.loads++; },
    showToast: (...args) => seen.notices.push(args),
    window: {confirm: message => { seen.confirmations.push(message); return confirm; }},
    api: async (url, options) => {
      seen.requests.push({url, options});
      if (options?.method === "POST") return {job: {status: "queued"}};
      return preview ? preview() : {checkpoint};
    }});
  vm.runInContext(section("function canRecoverDocument(", "function canInterruptDocument("), context);
  vm.runInContext(section("async function recoverDocument(", "async function reindexDocument("), context);
  return {context, state, seen, checkpoint};
}
const orphan = () => ({id: "source /?", title: "Manual fictício", status: "Processando",
  managed: true, file_available: true, processing: null, processing_unconfirmed: true});

test("recovery previews before asking and posts exact checkpoints only after confirmation", async () => {
  const {context, seen, checkpoint} = harness();
  await context.recoverDocument(orphan());
  assert.equal(seen.requests.length, 2);
  assert.equal(seen.requests[0].url, "/documents/source%20%2F%3F/recovery");
  assert.equal(seen.confirmations.length, 1);
  assert.match(seen.confirmations[0], /Manual fictício/);
  const body = seen.requests[1].options.json;
  assert.deepEqual(JSON.parse(JSON.stringify(body)), {expected_sha256: checkpoint.sha256,
    expected_source_claim_id: checkpoint.source_claim_id,
    expected_filename_claim_id: checkpoint.filename_claim_id, confirmed: true});
  assert.equal(seen.loads, 1);
  assert.match(seen.notices[0][0], /solicitada/);
  assert.equal(context.state.documentRecoveryRequest, null);
});

test("the real API helper sends recovery with the JSON media type", async () => {
  const {context, checkpoint} = harness();
  const fetched = [];
  context.Headers = Headers;
  context.fetch = async (url, options) => {
    fetched.push({url, options});
    return {ok: true, json: async () => options.method === "POST" ? {job: {status: "queued"}} : {checkpoint}};
  };
  vm.runInContext(section("async function api(", "function authHeaders("), context);
  await context.recoverDocument(orphan());
  const post = fetched.find(request => request.options.method === "POST");
  assert.ok(post);
  assert.equal(post.options.headers.get("Content-Type"), "application/json");
  assert.equal(JSON.parse(post.options.body).confirmed, true);
});

test("declining the review starts no job", async () => {
  const {context, seen} = harness({confirm: false});
  await context.recoverDocument(orphan());
  assert.equal(seen.requests.length, 1);
  assert.equal(seen.loads, 0);
  assert.equal(seen.notices.length, 0);
});

test("disabled capability, active work and untrusted or read-only grants cannot offer recovery", async () => {
  const {context, state, seen} = harness();
  state.documentRecoveryEnabled = false;
  assert.equal(context.canRecoverDocument(orphan()), false);
  await context.recoverDocument(orphan());
  state.documentRecoveryEnabled = true;
  for (const changes of [{managed: false}, {file_available: false}, {status: "Indexado"},
    {processing_unconfirmed: false}, {processing: {id: "active"}}]) {
    assert.equal(context.canRecoverDocument({...orphan(), ...changes}), false);
  }
  for (const user of [{id: "owner", role: "viewer"}, {id: "owner", role: "user"},
    {id: "owner", role: "user", module_permissions_version: 1, module_permissions: {knowledge: ["read"]}},
    {id: "owner", role: "user", module_permissions_version: 0, module_permissions: {knowledge: ["read", "write"]}}]) {
    state.currentUser = user;
    await context.recoverDocument(orphan());
  }
  assert.equal(seen.requests.length, 0);
});

test("failure during review cannot enqueue work or claim success", async () => {
  const {context, seen} = harness({preview() { throw new Error("Origem alterada"); }});
  await context.recoverDocument(orphan());
  assert.equal(seen.requests.length, 1);
  assert.equal(seen.confirmations.length, 0);
  assert.equal(seen.notices[0][1], "error");
  assert.equal(seen.loads, 1);
});

test("account change during review cannot ask or submit using old checkpoints", async () => {
  let resolve;
  const {context, state, seen, checkpoint} = harness({preview: () => new Promise(done => { resolve = done; })});
  const pending = context.recoverDocument(orphan());
  state.currentUser = {...state.currentUser, id: "other"};
  resolve({checkpoint});
  await pending;
  assert.equal(seen.requests.length, 1);
  assert.equal(seen.confirmations.length, 0);
  assert.equal(seen.notices.length, 0);
});

test("two clicks share one review and enqueue at most once", async () => {
  let resolve;
  const {context, seen, checkpoint} = harness({preview: () => new Promise(done => { resolve = done; })});
  const first = context.recoverDocument(orphan());
  const second = context.recoverDocument(orphan());
  assert.equal(seen.requests.length, 1);
  resolve({checkpoint});
  await Promise.all([first, second]);
  assert.equal(seen.requests.length, 2);
  assert.equal(seen.confirmations.length, 1);
});

test("logout invalidates the review even when the same account logs back in", async () => {
  let resolve;
  const {context, state, seen, checkpoint} = harness({preview: () => new Promise(done => { resolve = done; })});
  const pending = context.recoverDocument(orphan());
  state.documentRecoveryRequest.controller.abort();
  state.documentRecoveryRequest = null;
  resolve({checkpoint});
  await pending;
  assert.equal(seen.requests.length, 1);
  assert.equal(seen.confirmations.length, 0);
});

test("an aborted review body cannot trigger confirmation or enqueue work", async () => {
  let resolve;
  const {context, state, seen, checkpoint} = harness({preview: () => new Promise(done => { resolve = done; })});
  const pending = context.recoverDocument(orphan());
  state.documentRecoveryRequest.controller.abort();
  resolve({checkpoint});
  await pending;
  assert.equal(seen.requests.length, 1);
  assert.equal(seen.confirmations.length, 0);
  assert.equal(seen.notices[0][1], "error");
});

test("an aborted confirmation body never claims the job was accepted", async () => {
  const {context, state, seen, checkpoint} = harness();
  context.api = async (_url, options) => {
    if (options.method !== "POST") return {checkpoint};
    state.documentRecoveryRequest.controller.abort();
    return {};
  };
  await context.recoverDocument(orphan());
  assert.equal(seen.confirmations.length, 1);
  assert.equal(seen.notices[0][1], "error");
  assert.doesNotMatch(seen.notices[0][0], /solicitada/);
  assert.equal(seen.loads, 1);
});
