"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const script = fs.readFileSync(path.join(__dirname, "../../core/web_api/static/app.js"), "utf8");
const start = script.indexOf("function renderMemories(items)");
const end = script.indexOf("function showView(view)", start);
assert.ok(start >= 0 && end > start, "real memory UI section not found");

class Node {
  constructor() {
    this.children = [];
    this.events = new Map();
    this.attributes = {};
    this.value = "";
    this.textContent = "";
    this.disabled = false;
  }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = [...items]; }
  addEventListener(name, handler) { this.events.set(name, handler); }
  setAttribute(name, value) { this.attributes[name] = value; }
  focus() {}
}

function harness(confirmed = true) {
  const calls = [];
  const toasts = [];
  const data = [{ id: 7, text: "<b>Preferencia original</b>", date: "11/10/2026" }];
  const list = new Node();
  const count = new Node();
  const context = vm.createContext({
    document: { createElement: () => new Node() },
    elements: { memoryList: list, memoryCount: count },
    window: { confirm: () => confirmed },
    showToast: (...args) => toasts.push(args),
    closeSidebar() {},
    async api(url, options) {
      calls.push({ url, options });
      if (!options) return { items: data.map((item) => ({ ...item })) };
      if (options.method === "PATCH") {
        assert.equal(options.json.expected_text, data[0].text);
        data[0].text = options.json.text;
        return { ok: true };
      }
      if (options.method === "DELETE") {
        assert.equal(options.json.expected_text, data[0].text);
        data.splice(0, 1);
        return { ok: true };
      }
      return { ok: true };
    }
  });
  vm.runInContext(script.slice(start, end), context);
  return { context, data, list, count, calls, toasts };
}

test("memory review renders literal text without HTML injection", () => {
  const h = harness();
  h.context.renderMemories(h.data);
  assert.equal(h.list.children[0].children[0].textContent, "<b>Preferencia original</b>");
  assert.equal(h.list.children[0].children[2].children.length, 2);
  assert.match(h.count.textContent, /1 memoria/);
});

test("inline correction sends expected original and reloads list", async () => {
  const h = harness();
  h.context.renderMemories(h.data);
  let row = h.list.children[0];
  const actions = row.children[2];
  await actions.children[0].events.get("click")();
  const form = actions.children[0];
  assert.equal(form.children[0].value, "<b>Preferencia original</b>");
  form.children[0].value = "Preferencia corrigida";
  await form.events.get("submit")({ preventDefault() {} });
  assert.equal(h.data[0].text, "Preferencia corrigida");
  assert.equal(h.list.children[0].children[0].textContent, "Preferencia corrigida");
  assert.equal(h.calls.filter(({ options }) => options?.method === "PATCH").length, 1);
});

test("read-only personal or company memories have no mutation controls", () => {
  const h = harness();
  h.context.renderMemories([{ id: 7, text: "Politica da empresa", date: "", editable: false }]);
  assert.equal(h.list.children[0].children.length, 2);
  assert.equal(h.list.children[0].children[0].textContent, "Politica da empresa");
});

test("delete obeys user confirmation and refreshes", async () => {
  const declined = harness(false);
  declined.context.renderMemories(declined.data);
  await declined.list.children[0].children[2].children[1].events.get("click")();
  assert.equal(declined.data.length, 1);
  assert.equal(declined.calls.length, 0);

  const confirmed = harness(true);
  confirmed.context.renderMemories(confirmed.data);
  await confirmed.list.children[0].children[2].children[1].events.get("click")();
  assert.equal(confirmed.data.length, 0);
  assert.match(confirmed.list.children[0].textContent, /Nenhuma memoria/);
});

test("memory layout has narrow-screen wrapping", () => {
  const css = fs.readFileSync(path.join(__dirname, "../../core/web_api/static/app.css"), "utf8");
  assert.match(css, /\.memory-actions\s*\{[^}]*flex-wrap:\s*wrap/s);
  assert.match(css, /\.memory-inline-editor textarea\s*\{[^}]*min-width:\s*0/s);
});
