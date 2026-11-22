"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const source = fs.readFileSync(process.env.CELSIUS_DOCUMENT_REQUESTS_JS || path.join(__dirname, "../../core/web_api/static/app.js"), "utf8");
const tick = () => new Promise(resolve => setImmediate(resolve));
function section(start, end) {
  const from = source.indexOf(start), to = source.indexOf(end, from);
  assert.ok(from >= 0 && to > from, start);
  return source.slice(from, to);
}
function harness(t) {
  const seen = {calls: [], renders: [], toasts: [], timers: new Map(), active: 0, peak: 0};
  let timerId = 0;
  const state = {documentsVisible: true, documentItems: [], currentUser: {id: "alpha"}};
  const elements = Object.fromEntries(["loginScreen", "appShell", "loginForm", "registerForm", "loginError", "registerError"].map(key => [key, {hidden: false}]));
  const context = vm.createContext({
    state, elements, AbortController,
    setTimeout(callback, milliseconds) { const id = ++timerId; seen.timers.set(id, {callback, milliseconds}); return id; },
    clearTimeout(id) { seen.timers.delete(id); },
    renderDocuments() { seen.renders.push(JSON.parse(JSON.stringify(state.documentItems))); },
    showToast(...args) { seen.toasts.push(args); },
    api(_url, {signal} = {}) {
      seen.active++; seen.peak = Math.max(seen.peak, seen.active);
      return new Promise((resolve, reject) => {
        const call = {signal, done: false};
        const finish = (method, value) => {
          if (call.done) return;
          call.done = true; seen.active--;
          signal?.removeEventListener("abort", abort);
          method(value);
        };
        const abort = () => finish(reject, Object.assign(new Error("aborted"), {name: "AbortError"}));
        call.resolve = value => finish(resolve, value);
        call.reject = error => finish(reject, error);
        signal?.addEventListener("abort", abort);
        seen.calls.push(call);
      });
    },
    setJarvisEnabled() {}, cancelVoiceInput() {}, syncWorkAutonomy() {},
    resetRelationshipView() {}, resetAgendaView() {}, resetQuoteEditor() {}, renderUserIdentity() {},
    sessionStorage: {removeItem() {}}, localStorage: {removeItem() {}},
  });
  vm.runInContext(section("function newestDocumentJob(", "function documentPageItems("), context);
  if (source.includes("function refreshDocumentsIfIdle(")) {
    vm.runInContext(section("function refreshDocumentsIfIdle(", "function openDocumentsDialog("), context);
  } else {
    vm.runInContext(section("async function loadDocuments(", "function openDocumentsDialog("), context);
  }
  vm.runInContext(section("function showLoginScreen(", "function showAppScreen("), context);
  t.after(async () => {
    state.documentsVisible = false;
    state.documentLoad = null;
    for (const call of seen.calls) call.resolve({items: []});
    await tick();
  });
  return {context, state, seen};
}

test("a burst of explicit refreshes has one request in flight and one fresh follow-up", async t => {
  const {context, seen, state} = harness(t);
  const pending = Array.from({length: 20}, () => context.loadDocuments());
  assert.equal(seen.calls.length, 1);
  seen.calls[0].resolve({items: [{id: "old"}]});
  await tick();
  assert.equal(seen.calls.length, 2);
  assert.equal(seen.renders.length, 0);
  seen.calls[1].resolve({items: [{id: "latest"}]});
  await Promise.all(pending);
  assert.equal(state.documentItems[0].id, "latest");
  assert.equal(seen.renders.length, 1);
  assert.equal(seen.peak, 1);
  assert.equal(state.documentLoad, null);
  assert.equal(seen.timers.size, 0);
});

test("an unconfirmed remote state never revives a stale local processing job", async t => {
  const {context, seen, state} = harness(t);
  state.documentItems = [{id: "doc", status: "Processando", processing: {id: "stale"}}];
  const pending = context.loadDocuments();
  seen.calls[0].resolve({items: [{
    id: "doc", status: "Processando", processing: null, processing_unconfirmed: true,
  }]});
  await pending;
  assert.equal(state.documentItems[0].processing, null);
  assert.equal(state.documentItems[0].processing_unconfirmed, true);
});

test("idle polling cannot supersede or multiply a slow valid request", async t => {
  const {context, seen, state} = harness(t);
  const first = context.loadDocuments();
  const polls = Array.from({length: 20}, () => context.loadDocuments({ifIdle: true}));
  assert.equal(seen.calls.length, 1);
  seen.calls[0].resolve({items: [{id: "visible"}]});
  await Promise.all([first, ...polls]);
  assert.equal(seen.calls.length, 1);
  assert.equal(state.documentItems[0].id, "visible");
  assert.equal(seen.renders.length, 1);
});

test("a new change during the follow-up queues only one further snapshot", async t => {
  const {context, seen} = harness(t);
  const pending = context.loadDocuments();
  context.loadDocuments();
  seen.calls[0].resolve({items: []});
  await tick();
  for (let index = 0; index < 20; index++) context.loadDocuments();
  assert.equal(seen.calls.length, 2);
  seen.calls[1].resolve({items: []});
  await tick();
  assert.equal(seen.calls.length, 3);
  seen.calls[2].resolve({items: [{id: "fresh"}]});
  await pending;
  assert.equal(seen.peak, 1);
  assert.equal(seen.renders.length, 1);
});

test("a stale request error does not hide the queued successful refresh", async t => {
  const {context, seen, state} = harness(t);
  const pending = context.loadDocuments();
  context.loadDocuments();
  seen.calls[0].reject(new Error("OLD_SYNTHETIC_FAILURE"));
  await tick();
  assert.equal(seen.calls.length, 2);
  seen.calls[1].resolve({items: [{id: "recovered"}]});
  await pending;
  assert.equal(state.documentItems[0].id, "recovered");
  assert.equal(seen.toasts.length, 0);
});

test("a request error releases the gate and permits a later manual retry", async t => {
  const {context, seen, state} = harness(t);
  const pending = context.loadDocuments();
  seen.calls[0].reject(new Error("SYNTHETIC_FAILURE"));
  await pending;
  assert.equal(seen.toasts.length, 1);
  assert.equal(state.documentLoad ?? null, null);
  const retry = context.loadDocuments();
  seen.calls[1].resolve({items: [{id: "retry"}]});
  await retry;
  assert.equal(state.documentItems[0].id, "retry");
});

test("a bounded timeout aborts the request, reports it and permits retry", async t => {
  const {context, seen, state} = harness(t);
  const pending = context.loadDocuments();
  assert.equal(seen.timers.size, 1);
  const timer = [...seen.timers.values()][0];
  assert.equal(timer.milliseconds, 30000);
  timer.callback();
  await pending;
  assert.equal(seen.calls[0].signal.aborted, true);
  assert.equal(seen.toasts.length, 1);
  assert.match(seen.toasts[0][0], /limite/);
  assert.equal(state.documentLoad, null);
  assert.equal(seen.timers.size, 0);
  const retry = context.loadDocuments();
  seen.calls[1].resolve({items: [{id: "retry"}]});
  await retry;
  assert.equal(state.documentItems[0].id, "retry");
});

test("a body timeout swallowed by JSON parsing cannot clear the previous catalog", async t => {
  const {context, seen, state} = harness(t);
  state.documentItems = [{id: "preserved"}];
  let finish;
  context.api = () => new Promise(resolve => { finish = resolve; });
  const pending = context.loadDocuments();
  [...seen.timers.values()][0].callback();
  finish({});
  await pending;
  assert.equal(state.documentItems[0]?.id, "preserved");
  assert.equal(seen.renders.length, 0);
  assert.equal(seen.toasts.length, 1);
  assert.match(seen.toasts[0][0], /limite/);
  assert.equal(state.documentLoad, null);
  assert.equal(seen.timers.size, 0);
});

test("logout aborts the old account and cannot clear a new accounts request", async t => {
  const {context, seen, state} = harness(t);
  const old = context.loadDocuments();
  context.loadDocuments();
  context.showLoginScreen();
  assert.equal(seen.calls[0].signal?.aborted, true);
  assert.equal(state.documentLoad, null);
  state.currentUser = {id: "beta"};
  const fresh = context.loadDocuments();
  const current = state.documentLoad;
  await old;
  assert.equal(state.documentLoad, current);
  assert.equal(seen.calls.length, 2);
  seen.calls[1].resolve({items: [{id: "beta"}]});
  await fresh;
  assert.equal(state.documentItems[0].id, "beta");
  assert.equal(seen.toasts.length, 0);
});

test("revoking document visibility during a pending request prevents rendering and follow-up", async t => {
  const {context, seen, state} = harness(t);
  const pending = context.loadDocuments();
  state.documentsVisible = false;
  seen.calls[0].resolve({items: [{id: "hidden"}]});
  await pending;
  assert.equal(seen.renders.length, 0);
  assert.equal(state.documentItems.length, 0);
  assert.equal(state.documentLoad, null);
  await context.loadDocuments();
  assert.equal(seen.calls.length, 1);
});

test("phase revisions received during an idle snapshot remain current", async t => {
  const {context, seen, state} = harness(t);
  state.documentItems = [{id: "document", processing: {id: "job", revision: 4, status: "cancelling"}}];
  const pending = context.loadDocuments();
  seen.calls[0].resolve({items: [{id: "document", processing: {id: "job", revision: 2, status: "processing"}}]});
  await pending;
  assert.equal(state.documentItems[0].processing.revision, 4);
  assert.equal(seen.renders.length, 1);
});
