"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const code = fs.readFileSync(path.join(__dirname, "../../core/web_api/static/app.js"), "utf8");
const start = code.indexOf("function spokenInventoryDecision(");
const end = code.indexOf("async function stopVoiceInput(", start);
assert.ok(start >= 0 && end > start);

function setup({ direction = "saida", tool = "saida_estoque", code = "AA7788", status = "awaiting_approval" } = {}) {
  const card = { dataset: { code, inventory: "true", direction } };
  const toasts = [];
  const state = {
    workMode: true, busy: false,
    workTask: { steps: [{ approval_code: code, tool, status }] },
  };
  const context = { state, document: {}, elements: {
    messages: { querySelectorAll() { return [card]; } },
  }, showToast(message) { toasts.push(message); } };
  vm.runInNewContext(codeSlice(), context);
  return { state, card, toasts, decide: context.spokenInventoryDecision };
}
function codeSlice() { return code.slice(start, end); }

test("explicit spoken stock exit creates a draft and keeps approval pending", () => {
  const h = setup();
  assert.equal(h.decide("Autorizo a saída do estoque."), "AUTORIZAR AA7788");
  assert.equal(h.card.dataset.resolved, undefined);
  assert.equal(h.decide("Autorizo a saída do estoque"), "AUTORIZAR AA7788");
});

test("spoken refusal cancels, never executes a movement", () => {
  const h = setup({ direction: "entrada", tool: "entrada_estoque" });
  assert.equal(h.decide("Recuso a entrada do estoque"), "CANCELAR AA7788");
});

test("wrong operation, non-inventory tool and inactive request fail closed", () => {
  assert.equal(setup().decide("Autorizo a entrada do estoque"), false);
  assert.equal(setup({ tool: "excluir_arquivo" }).decide("Autorizo a saída do estoque"), false);
  assert.equal(setup({ status: "succeeded" }).decide("Autorizo a saída do estoque"), false);
  assert.equal(setup({ code: "not valid" }).decide("Autorizo a saída do estoque"), false);
});

test("voice is never a blanket approval of arbitrary messages", () => {
  const h = setup();
  assert.equal(h.decide("confirmo"), null);
  assert.equal(h.decide("autorizo qualquer coisa"), null);
  assert.equal(h.decide("Celsius, saída de três unidades"), null);
  assert.equal(h.card.dataset.resolved, undefined);
});

test("busy UI and missing permission context cannot authorize", () => {
  const h = setup();
  h.state.busy = true;
  assert.equal(h.decide("Autorizo a saída do estoque"), false);
  h.state.busy = false;
  h.state.workTask = null;
  assert.equal(h.decide("Autorizo a saída do estoque"), false);
});
