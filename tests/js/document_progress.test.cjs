"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(
  process.env.CELSIUS_DOCUMENT_JS || path.join(__dirname, "../../core/web_api/static/app.js"),
  "utf8",
);
function section(start, end) {
  const from = source.indexOf(start);
  const to = source.indexOf(end, from);
  assert.ok(from >= 0 && to > from, `Missing source section: ${start}`);
  return source.slice(from, to);
}

function harness() {
  const observed = { renders: 0, loads: 0 };
  const context = vm.createContext({
    state: { documentItems: [] },
    renderDocuments() { observed.renders += 1; },
    loadDocuments() { observed.loads += 1; },
  });
  vm.runInContext(section("function documentProcessingText(", "function renderDocuments("), context);
  vm.runInContext(section("function handleServerEvent(", "function connectEvents("), context);
  return { context, observed };
}

test("queued and active labels use their measured durations without a percent", () => {
  const { context } = harness();
  assert.equal(context.documentProcessingText({status: "Processando", processing: {
    phase: "queued", status: "queued", timings: {queue_ms: 4500, processing_ms: 0},
  }}), "Na fila · 4 s de espera");
  const text = context.documentProcessingText({status: "Processando", processing: {
    phase: "indexing", status: "processing", timings: {queue_ms: 9000, processing_ms: 2300},
  }});
  assert.equal(text, "Criando índice de pesquisa · 2 s de processamento");
  assert.ok(!text.includes("%"));
});

test("missing or terminal metadata has no fabricated processing duration", () => {
  const { context } = harness();
  assert.equal(context.documentProcessingText({status: "Processando"}), "");
  assert.equal(context.documentProcessingText({status: "Indexado", processing: {status: "completed"}}), "");
  assert.equal(context.documentProcessingText({status: "Processando", processing: {
    status: "processing", phase: "extracting", timings: {processing_ms: "invalid"},
  }}), "Extraindo texto");
});

test("unconfirmed processing warns without claiming a crash or granting retry", () => {
  const { context } = harness();
  const unconfirmed = context.documentProcessingText({
    status: "Processando", processing: null, processing_unconfirmed: true,
  });
  assert.match(unconfirmed, /não confirmada nesta instância/);
  assert.match(unconfirmed, /verifique o servidor/);
  assert.equal(context.documentProcessingText({status: "Processando", processing: null}), "");
  assert.ok(source.includes('disabled: item.status === "Processando"'));
  assert.ok(source.includes('item.processing_unconfirmed ? "review"'));
});

test("phase events update the row without reloading the entire catalog", () => {
  const { context, observed } = harness();
  const item = {id: "document", processing: {id: "job", created_at: "2026-10-20T10:00:00Z"}};
  context.state.documentItems.push(item);
  context.handleServerEvent({type: "documents.job", payload: {job: {
    id: "job", document_id: "document", phase: "indexing", created_at: "2026-10-20T10:00:00Z",
  }}});
  assert.equal(item.processing.phase, "indexing");
  assert.deepEqual(observed, {renders: 1, loads: 0});
  context.handleServerEvent({type: "documents.changed", payload: {}});
  assert.equal(observed.loads, 1);
});

test("a job event cannot claim an unconfirmed process without a fresh server snapshot", () => {
  const {context, observed} = harness();
  const item = {id: "document", status: "Processando", processing: null, processing_unconfirmed: true};
  context.state.documentItems.push(item);
  context.handleServerEvent({type: "documents.job", payload: {job: {
    id: "job", document_id: "document", phase: "indexing", created_at: "2026-10-21T10:00:00Z",
  }}});
  assert.equal(item.processing, null);
  assert.equal(item.processing_unconfirmed, true);
  assert.deepEqual(observed, {renders: 0, loads: 1});
});

test("a delayed older job cannot replace the latest reindex phase", () => {
  const { context, observed } = harness();
  const item = {id: "document", processing: {id: "new", created_at: "2026-10-20T10:01:00Z"}};
  context.state.documentItems.push(item);
  context.handleServerEvent({type: "documents.job", payload: {job: {
    id: "old", document_id: "document", phase: "completed", created_at: "2026-10-20T10:00:00Z",
  }}});
  assert.equal(item.processing.id, "new");
  assert.deepEqual(observed, {renders: 0, loads: 0});
});
