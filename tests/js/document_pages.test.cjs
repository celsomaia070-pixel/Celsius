"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const source = fs.readFileSync(process.env.CELSIUS_DOCUMENT_PAGES_JS || path.join(__dirname, "../../core/web_api/static/app.js"), "utf8");

function node() {
  return {children: [], textContent: "", hidden: false, disabled: false, value: "",
    append(...children) { this.children.push(...children); },
    replaceChildren(...children) { this.children = children; },
    setAttribute() {}, addEventListener() {},
  };
}
function harness(count = 1000) {
  const elements = {};
  for (const key of ["documentsList", "documentsEmpty", "documentsFilter", "documentsStatusFilter",
    "documentsTotal", "documentsIndexed", "documentsProcessing", "documentsChunks", "documentsSummary",
    "documentsPagination", "documentsPageLabel", "documentsPrevious", "documentsNext"]) elements[key] = node();
  const state = {documentItems: Array.from({length: count}, (_, index) => ({
    id: `id-${index}`, title: `documento_${String(index).padStart(5, "0")}`, status: index % 2 ? "Indexado" : "Processando",
    category: "Exemplo", size: 1024, chunk_count: 1,
  })), documentPage: 0, currentUser: {role: "user"}};
  const context = vm.createContext({state, elements, svg: {trash: ""}, document: {createElement: node}});
  const from = source.indexOf("function formatFileSize("), to = source.indexOf("async function loadDocuments(", from);
  assert.ok(from >= 0 && to > from);
  vm.runInContext(source.slice(from, to), context);
  const titles = () => elements.documentsList.children.map(row => row.children[0].children[0].textContent);
  return {context, elements, state, titles};
}

test("a thousand entries keep full metrics but mount at most fifty rows", () => {
  const {context, elements, titles} = harness();
  context.renderDocuments();
  assert.equal(titles().length, 50);
  assert.equal(elements.documentsTotal.textContent, "1000");
  assert.equal(elements.documentsPagination.hidden, false);
  assert.equal(elements.documentsPageLabel.textContent, "1–50 de 1.000 documentos");
  assert.equal(elements.documentsPrevious.disabled, true);
  assert.equal(elements.documentsNext.disabled, false);
});

test("every page is reachable without duplicates or omissions", () => {
  const {context, elements, titles} = harness(123);
  const all = [];
  context.renderDocuments();
  all.push(...titles());
  context.moveDocumentsPage(1); all.push(...titles());
  context.moveDocumentsPage(1); all.push(...titles());
  assert.equal(all.length, 123);
  assert.equal(new Set(all).size, 123);
  assert.equal(all[122], "documento_00122");
  assert.equal(elements.documentsNext.disabled, true);
  context.moveDocumentsPage(1);
  assert.equal(titles()[0], "documento_00100");
  context.moveDocumentsPage(-1);
  assert.equal(titles()[0], "documento_00050");
});

test("search finds the last entry from any page and clearing returns to page one", () => {
  const {context, elements, state, titles} = harness();
  state.documentPage = 8;
  context.renderDocuments();
  elements.documentsFilter.value = "documento_00999";
  context.filterDocuments();
  assert.equal(state.documentPage, 0);
  assert.deepEqual(titles(), ["documento_00999"]);
  elements.documentsFilter.value = "";
  context.filterDocuments();
  assert.equal(titles().length, 50);
  assert.equal(titles()[0], "documento_00000");
});

test("status filtering starts from page one and keeps global counters", () => {
  const {context, elements, state, titles} = harness(123);
  state.documentPage = 2;
  elements.documentsStatusFilter.value = "Indexado";
  context.filterDocuments();
  assert.equal(state.documentPage, 0);
  assert.equal(titles().length, 50);
  assert.equal(titles()[0], "documento_00001");
  assert.equal(elements.documentsIndexed.textContent, "61");
  assert.equal(elements.documentsPageLabel.textContent, "1–50 de 61 documentos");
});

test("updates preserve the current page and removing its last row clamps safely", () => {
  const {context, elements, state, titles} = harness(101);
  state.documentPage = 2;
  context.renderDocuments();
  assert.deepEqual(titles(), ["documento_00100"]);
  state.documentItems[0].status = "Indexado";
  context.renderDocuments();
  assert.equal(state.documentPage, 2);
  state.documentItems.pop();
  context.renderDocuments();
  assert.equal(state.documentPage, 1);
  assert.equal(titles().length, 50);
  assert.equal(elements.documentsNext.disabled, true);
});

test("no matches or a cleared account leaves no previous rows or page", () => {
  const {context, elements, state, titles} = harness();
  state.documentPage = 19;
  context.renderDocuments();
  state.documentItems = [];
  context.renderDocuments();
  assert.equal(state.documentPage, 0);
  assert.deepEqual(titles(), []);
  assert.equal(elements.documentsEmpty.hidden, false);
  assert.equal(elements.documentsPagination.hidden, true);
  assert.equal(elements.documentsPrevious.disabled, true);
  assert.equal(elements.documentsNext.disabled, true);
});
