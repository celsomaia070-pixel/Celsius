"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const code = fs.readFileSync(
  path.join(__dirname, "../../core/web_api/static/app.js"), "utf8"
);
const from = code.indexOf("function voiceCommandRequiresReview(");
const to = code.indexOf("function voiceInputRms(", from);
assert.ok(from >= 0 && to > from, "Voice business review must be present");

function setup() {
  const elements = {
    voiceReview: { hidden: true },
    input: { value: "", focused: false, focus() { this.focused = true; } },
  };
  const statuses = [];
  let updates = 0;
  const context = {
    elements,
    setVoiceInputStatus(status) { statuses.push(status); },
    autoResizeInput() {},
    updateSendState() { updates += 1; },
  };
  vm.runInNewContext(code.slice(from, to), context);
  return { context, elements, statuses, getUpdates: () => updates };
}

test("business reads and exports require review, including accents", () => {
  const { context: c } = setup();
  for (const phrase of [
    "Acesse agenda e liste meus compromissos",
    "Acesse estoque e gere uma planilha do meu estoque",
    "Exporte o inventário para Excel",
    "Celsius, dê baixa de duas unidades no estoque",
    "Exclua esse cliente",
    "Envie um relatório financeiro",
    "Autorizar a saída do estoque",
  ]) {
    assert.equal(c.voiceCommandRequiresReview(phrase), true, phrase);
  }
});

test("new P3 commercial reports require explicit review before chat submit", () => {
  const { context: c } = setup();
  for (const phrase of [
    "Acesse clientes e gere um relatório de clientes em Excel",
    "Acesse orçamentos e gere o relatório das propostas comerciais em XLSX",
    "Acesse fornecedores e gere um relatório dos meus fornecedores em Excel",
    "Quero a relação dos contratos e dos processos com prazos",
    "Mostre o catálogo de produtos e serviços",
    "Quantos leads e pedidos de venda temos?",
    "Preciso da lista de contas a pagar e cobranças",
  ]) {
    assert.equal(c.voiceCommandRequiresReview(phrase), true, phrase);
  }
});

test("operational speech waits for manual approval even without a module name", () => {
  const { context: c } = setup();
  for (const phrase of [
    "Agende uma visita para segunda",
    "Reagende a reunião para amanhã",
    "Aprove esta proposta",
    "Pague o boleto",
    "Transfira o saldo",
    "Configure o aplicativo",
    "Desative esse recurso",
    "Formate o disco",
    "Compartilhe esse arquivo",
    "Cancele a operação",
  ]) {
    assert.equal(c.voiceCommandRequiresReview(phrase), true, phrase);
  }
});

test("normal voice conversation remains hands-free", () => {
  const { context: c } = setup();
  assert.equal(c.voiceCommandRequiresReview("Bom dia Celsius, tudo bem?"), false);
  assert.equal(c.voiceCommandRequiresReview("Me conte uma curiosidade sobre Marte"), false);
  assert.equal(c.voiceCommandRequiresReview(""), false);
});

test("review preserves spoken text until explicit click, discard deletes draft", () => {
  const h = setup();
  h.elements.input.value = "acesse estoque e gere uma planilha do meu estoque";
  h.context.showVoiceReview();
  assert.equal(h.elements.voiceReview.hidden, false);
  assert.equal(h.elements.input.focused, true);
  assert.equal(h.elements.input.value, "acesse estoque e gere uma planilha do meu estoque");
  h.context.hideVoiceReview({ discard: true });
  assert.equal(h.elements.voiceReview.hidden, true);
  assert.equal(h.elements.input.value, "");
  assert.equal(h.getUpdates(), 1);
  assert.match(h.statuses.at(-1), /Nada foi enviado/);
});

test("confirmed review hides the banner without changing the edited text", () => {
  const h = setup();
  h.elements.input.value = "Texto corrigido pelo operador";
  h.context.showVoiceReview();
  h.context.hideVoiceReview();
  assert.equal(h.elements.voiceReview.hidden, true);
  assert.equal(h.elements.input.value, "Texto corrigido pelo operador");
});
