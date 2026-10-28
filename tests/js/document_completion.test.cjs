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
function harness({confirm = true, preview, post} = {}) {
  const seen = {requests: [], notices: [], confirmations: [], loads: 0};
  const checkpoint = {document_id: "source /?", sha256: "a".repeat(64),
    source_claim_id: "b".repeat(32), filename_claim_id: "c".repeat(32),
    ledger_revision: 3, index_digest: "d".repeat(64), pending: true};
  const state = {documentCompletionEnabled: true, currentUser: {id: "owner", role: "user",
    module_permissions_version: 1, module_permissions: {knowledge: ["read", "write"]}}};
  const context = vm.createContext({state, AbortController,
    setTimeout: (fn, ms) => { const timer = setTimeout(fn, ms); timer.unref(); return timer; }, clearTimeout,
    renderDocuments() {}, loadDocuments: async () => { seen.loads++; },
    showToast: (...args) => seen.notices.push(args),
    window: {confirm: message => { seen.confirmations.push(message); return confirm; }},
    api: async (url, options) => {
      seen.requests.push({url, options});
      if (options?.method === "POST") return post ? post() : {completion: {document_id: checkpoint.document_id, status: "completed", reindexed: false}};
      return preview ? preview() : {checkpoint};
    }});
  vm.runInContext(section("function canReconcileDocument(", "function canInterruptDocument("), context);
  vm.runInContext(section("async function reconcileDocumentCompletion(", "async function reindexDocument("), context);
  return {context, state, seen, checkpoint};
}
const item = () => ({id: "source /?", title: "Manual fictício", status: "Indexado",
  managed: true, file_available: true, processing: null});

test("completion confirms exact reviewed index and requires a completed response", async () => {
  const {context, seen, checkpoint} = harness();
  await context.reconcileDocumentCompletion(item());
  assert.equal(seen.requests.length, 2);
  assert.equal(seen.requests[0].url, "/documents/source%20%2F%3F/completion");
  assert.deepEqual(JSON.parse(JSON.stringify(seen.requests[1].options.json)), {
    expected_sha256: checkpoint.sha256, expected_source_claim_id: checkpoint.source_claim_id,
    expected_filename_claim_id: checkpoint.filename_claim_id, expected_ledger_revision: 3,
    expected_index_digest: checkpoint.index_digest, confirmed: true});
  assert.match(seen.confirmations[0], /análise não será repetida/);
  assert.match(seen.notices[0][0], /regularizada/);
  assert.equal(seen.loads, 1);
  assert.equal(context.state.documentRecoveryRequest, null);
});

test("completion uses JSON media type with the real API helper", async () => {
  const {context, checkpoint} = harness();
  const fetched = [];
  context.Headers = Headers;
  context.fetch = async (url, options) => {
    fetched.push({url, options});
    return {ok: true, json: async () => options.method === "POST"
      ? {completion: {document_id: checkpoint.document_id, status: "completed", reindexed: false}} : {checkpoint}};
  };
  vm.runInContext(section("async function api(", "function authHeaders("), context);
  await context.reconcileDocumentCompletion(item());
  const post = fetched.find(request => request.options.method === "POST");
  assert.equal(post.options.headers.get("Content-Type"), "application/json");
  assert.equal(JSON.parse(post.options.body).expected_ledger_revision, 3);
});

test("declining completion performs no mutation", async () => {
  const {context, seen} = harness({confirm: false});
  await context.reconcileDocumentCompletion(item());
  assert.equal(seen.requests.length, 1);
  assert.equal(seen.notices.length, 0);
});

test("already completed claims need neither confirmation nor POST", async () => {
  const h = harness();
  h.checkpoint.pending = false;
  await h.context.reconcileDocumentCompletion(item());
  assert.equal(h.seen.requests.length, 1);
  assert.equal(h.seen.confirmations.length, 0);
  assert.match(h.seen.notices[0][0], /já está regularizada/);
});

test("completion visibility requires enabled capability, an indexed source and current write grants", async () => {
  const {context, state, seen} = harness();
  state.documentCompletionEnabled = false;
  await context.reconcileDocumentCompletion(item());
  state.documentCompletionEnabled = true;
  for (const changes of [{managed: false}, {file_available: false}, {status: "Processando"}, {processing: {id: "live"}}]) {
    assert.equal(context.canReconcileDocument({...item(), ...changes}), false);
  }
  for (const user of [{id: "owner", role: "viewer"}, {id: "owner", role: "user"},
    {id: "owner", role: "user", module_permissions_version: 1, module_permissions: {knowledge: ["read"]}},
    {id: "owner", role: "user", module_permissions_version: 0, module_permissions: {knowledge: ["write"]}}]) {
    state.currentUser = user;
    await context.reconcileDocumentCompletion(item());
  }
  assert.equal(seen.requests.length, 0);
});

test("changed account invalidates the pending completion review", async () => {
  let resolve;
  const h = harness({preview: () => new Promise(done => {resolve = done;})});
  const pending = h.context.reconcileDocumentCompletion(item());
  h.state.currentUser = {...h.state.currentUser, id: "other"};
  resolve({checkpoint: h.checkpoint});
  await pending;
  assert.equal(h.seen.requests.length, 1);
  assert.equal(h.seen.confirmations.length, 0);
  assert.equal(h.seen.notices.length, 0);
});

test("logout invalidates completion even if the same account returns", async () => {
  let resolve;
  const h = harness({preview: () => new Promise(done => {resolve = done;})});
  const pending = h.context.reconcileDocumentCompletion(item());
  h.state.documentRecoveryRequest.controller.abort();
  h.state.documentRecoveryRequest = null;
  resolve({checkpoint: h.checkpoint});
  await pending;
  assert.equal(h.seen.requests.length, 1);
  assert.equal(h.seen.notices.length, 0);
});

test("repeated clicks and recovery share one review flight", async () => {
  let resolve;
  const h = harness({preview: () => new Promise(done => {resolve = done;})});
  const first = h.context.reconcileDocumentCompletion(item());
  await h.context.reconcileDocumentCompletion(item());
  assert.equal(h.seen.requests.length, 1);
  resolve({checkpoint: h.checkpoint});
  await first;
  assert.equal(h.seen.requests.length, 2);
});

test("an aborted preview cannot ask for completion", async () => {
  const h = harness({preview: () => {
    h.state.documentRecoveryRequest.controller.abort();
    return {checkpoint: h.checkpoint};
  }});
  await h.context.reconcileDocumentCompletion(item());
  assert.equal(h.seen.requests.length, 1);
  assert.equal(h.seen.confirmations.length, 0);
  assert.equal(h.seen.notices[0][1], "error");
});

test("malformed or wrong document review cannot mutate", async () => {
  for (const result of [{}, {checkpoint: {document_id: "other", pending: true}},
    {checkpoint: {document_id: item().id, pending: "true"}}]) {
    const h = harness({preview: () => result});
    await h.context.reconcileDocumentCompletion(item());
    assert.equal(h.seen.requests.length, 1);
    assert.equal(h.seen.notices[0][1], "error");
  }
});

test("an ambiguous or mismatched POST cannot claim completion", async () => {
  for (const result of [{}, {completion: {document_id: "other", status: "completed", reindexed: false}},
    {completion: {document_id: item().id, status: "queued", reindexed: false}},
    {completion: {document_id: item().id, status: "completed", reindexed: true}}]) {
    const h = harness({post: () => result});
    await h.context.reconcileDocumentCompletion(item());
    assert.equal(h.seen.notices[0][1], "error");
    assert.equal(h.seen.loads, 1);
  }
});

test("an aborted POST never reports completion", async () => {
  const h = harness({post: () => {
    h.state.documentRecoveryRequest.controller.abort();
    return {completion: {document_id: item().id, status: "completed", reindexed: false}};
  }});
  await h.context.reconcileDocumentCompletion(item());
  assert.equal(h.seen.notices[0][1], "error");
  assert.equal(h.seen.loads, 1);
});
