"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const test = require("node:test");

const source = fs.readFileSync(path.join(__dirname, "../../core/web_api/static/app.js"), "utf8");
const start = source.indexOf("function quotePriceCents(");
const end = source.indexOf("function openQuoteDialog(", start);
assert.ok(start >= 0 && end > start, "Quote editor helpers absent");

class Element {
  constructor() {
    this.children = []; this.value = ""; this.hidden = false;
    this.checked = false; this.disabled = false; this.readOnly = false;
    this.listeners = new Map(); this.open = false;
  }
  addEventListener(name, callback) { this.listeners.set(name, callback); }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = items; }
  remove() { this.removed = true; }
  close() { this.open = false; }
}
function harness() {
  const elements = {
    quoteCalculatedTotal: new Element(), quoteValue: new Element(),
    quoteLinesError: new Element(), quoteLinesList: new Element(),
    quoteStructured: new Element(), quoteLinesPanel: new Element(),
    quoteSave: new Element(), quoteDialog: new Element(),
  };
  const state = {
    quoteEditor: { rows: [], revision: null, user: null, previousValue: "" },
    quoteDialogSequence: 0,
  };
  const context = vm.createContext({
    state, elements, document: { createElement: () => new Element() },
    BigInt,
  });
  vm.runInContext(source.slice(start, end), context);
  return { state, elements, context };
}

test("centavos e quantidade fracionada reconciliam com Python Decimal", () => {
  const { context } = harness();
  assert.equal(vm.runInContext('quotePriceCents("1.200,45")', context), 120045n);
  assert.equal(vm.runInContext('quoteQuantityUnits("0,125")', context), 125n);
  assert.equal(vm.runInContext('quoteFormatCents(360261n)', context), "R$ 3.602,61");
  const quote = vm.runInContext('quoteFormatCents((125n * 1010n + 500n) / 1000n)', context);
  assert.equal(quote, "R$ 1,26");
});

test("100 centavos em três unidades, sem Number para soma", () => {
  const h = harness();
  h.context.state.quoteEditor.rows = [
    { description: {value:"A"}, quantity:{value:"3"}, price:{value:"1.200,45"} },
    { description: {value:"B"}, quantity:{value:"0,125"}, price:{value:"10,10"} },
  ];
  const calculated = vm.runInContext("quoteCollectLines()", h.context);
  assert.equal(calculated.cents, 360261n);
  assert.equal(calculated.lines[1].unit_price, "10.10");
  assert.equal(vm.runInContext("quoteUpdateTotal()", h.context).cents, 360261n);
  assert.equal(h.elements.quoteValue.value, "3602.61");
});

test("valores inválidos não resultam em totais inventados", () => {
  for (const value of ["NaN", "-1.00", "0.0001", "1e3", "1000000001"]) {
    const h = harness();
    h.state.quoteEditor.rows = [
      { description:{value:"A"}, quantity:{value:"1"}, price:{value} },
    ];
    assert.equal(vm.runInContext("quoteUpdateTotal()", h.context), null);
    assert.equal(h.elements.quoteLinesError.hidden, false);
    assert.equal(h.elements.quoteValue.value, "");
  }
});

test("modo legado não converte texto livre e restaura valor original", () => {
  const h = harness();
  h.elements.quoteValue.value = "1.250,50";
  h.state.quoteEditor.previousValue = "1.250,50";
  h.elements.quoteStructured.checked = true;
  vm.runInContext("quoteToggleStructured()", h.context);
  assert.equal(h.elements.quoteValue.readOnly, true);
  assert.equal(h.state.quoteEditor.rows.length, 1);
  h.elements.quoteStructured.checked = false;
  vm.runInContext("quoteToggleStructured()", h.context);
  assert.equal(h.elements.quoteValue.value, "1.250,50");
  assert.equal(h.state.quoteEditor.rows.length, 0);
  assert.equal(h.elements.quoteLinesPanel.hidden, true);
});

test("remover última linha torna orçamento estruturado inválido", () => {
  const h = harness();
  vm.runInContext("quoteAddRow({description:'Linha',quantity:'1',unit_price:'20.10'})",h.context);
  assert.equal(h.elements.quoteValue.value,"20.10");
  const row = h.state.quoteEditor.rows[0];
  row.container.children[3].listeners.get("click")();
  assert.equal(h.state.quoteEditor.rows.length,0);
  assert.equal(h.elements.quoteValue.value,"");
});
