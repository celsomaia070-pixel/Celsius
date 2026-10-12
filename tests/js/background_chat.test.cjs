"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "../../core/web_api/static/app.js"), "utf8");
const start = source.indexOf("function parkActiveChat()");
const end = source.indexOf("function renderSelectedFiles()", start);
assert.ok(start >= 0 && end > start, "background chat implementation missing");

function harness() {
  const timers = new Map();
  const calls = [];
  const toasts = [];
  let nextTimer = 0;
  const state = {
    busy: true, sendPending: false, conversationId: "chat-a",
    activeJobId: "job-a", pollTimer: 55, chatNavigationSequence: 0,
    backgroundJobs: new Map(), currentUser: { id: "account-1" },
    files: [], streamingText: "old", workActivity: [], workAgents: [],
  };
  const control = {
    classList: { add() {}, remove() {}, toggle() {} },
    replaceChildren() {}, querySelectorAll() { return []; },
    append() {}, focus() {}, setAttribute() {}, textContent: "", hidden: false,
  };
  const elements = {
    messages: control, emptyState: control, input: control,
    conversationTitle: control, workDetailsButton: control,
    workDetails: control, workActivity: control
  };
  const window = {
    clearInterval(id) { timers.delete(id); },
    setInterval(fn) { const id = ++nextTimer; timers.set(id, fn); return id; },
    confirm() { return true; }
  };
  const sandbox = {
    state, elements, window,
    document: { querySelectorAll: () => [] },
    showToast(text) { toasts.push(text); },
    stopSpeech() {}, updateSendState() {}, updateWorkIndicator() {},
    showView() {}, scrollToLatest() {}, renderMarkdown() {},
    createMessage(role, text) { calls.push(["createMessage", role, text]); return { role }; },
    setStreamStatus(text) { calls.push(["status", text]); },
    startPolling(id) { calls.push(["poll", id]); },
    renderConversationList() {},
    async api(url) {
      calls.push(["api", url]);
      if (url.endsWith("/chat-a")) return { conversation: {
        id: "chat-a", title: "Primeira conversa",
        messages: [{ role: "user", content: "Primeira pergunta" }]
      }};
      if (url.endsWith("/chat-b")) return { conversation: {
        id: "chat-b", title: "Segunda conversa",
        messages: []
      }};
      if (url.endsWith("/job-a")) return { job: { status: "completed" }};
      return { items: [] };
    },
    URL, Map, Array
  };
  vm.runInNewContext(source.slice(start, end), sandbox);
  return { sandbox, state, calls, toasts, timers, control };
}

test("switching conversation parks running job without cancelling it", () => {
  const h = harness();
  h.sandbox.resetConversation();
  assert.equal(h.state.busy, false);
  assert.equal(h.state.conversationId, "");
  assert.equal(h.state.backgroundJobs.get("chat-a").id, "job-a");
  assert.equal(h.timers.size, 1);
  assert.equal(h.calls.some(x => x[0] === "api" && x[1].includes("cancel")), false);
});

test("return to the original conversation resumes its pending job", async () => {
  const h = harness();
  h.sandbox.resetConversation();
  await h.sandbox.loadConversation("chat-a");
  assert.equal(h.state.busy, true);
  assert.equal(h.state.activeJobId, "job-a");
  assert.equal(h.state.backgroundJobs.size, 0);
  assert.ok(h.calls.some(x => x[0] === "poll" && x[1] === "job-a"));
});

test("completed background jobs refresh the conversation list", async () => {
  const h = harness();
  h.sandbox.resetConversation();
  const tick = [...h.timers.values()][0];
  await tick();
  assert.equal(h.state.backgroundJobs.size, 0);
  assert.equal(h.timers.size, 0);
  assert.ok(h.calls.some(x => x[0] === "api" && x[1] === "/chat/conversations"));
});

test("logout clears local timers and active conversation state", () => {
  const h = harness();
  h.sandbox.resetConversation();
  h.sandbox.clearBackgroundChats();
  assert.equal(h.timers.size, 0);
  assert.equal(h.state.backgroundJobs.size, 0);
  assert.equal(h.state.activeJobId, "");
});

test("the UI refuses to leave before the server accepts the request", () => {
  const h = harness();
  h.state.sendPending = true;
  assert.equal(h.sandbox.parkActiveChat(), false);
  assert.equal(h.state.busy, true);
  assert.match(h.toasts[0], /Aguarde/);
});
