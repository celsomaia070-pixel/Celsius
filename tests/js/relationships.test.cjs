"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "../../core/web_api/static/app.js"), "utf8");
function section(start, end) {
  const from = source.indexOf(start);
  const to = source.indexOf(end, from);
  assert.ok(from >= 0 && to > from, `Trecho real não encontrado: ${start}`);
  return source.slice(from, to);
}

class Element {
  constructor() {
    this.value = "";
    this.textContent = "";
    this.hidden = false;
    this.disabled = false;
    this.children = [];
    this.parts = new Map();
    this.events = new Map();
    this.attributes = {};
    this.classList = { toggle() {}, add() {}, remove() {} };
  }
  querySelector(key) {
    if (!this.parts.has(key)) this.parts.set(key, new Element());
    return this.parts.get(key);
  }
  querySelectorAll() { return this.children; }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = items; }
  setAttribute(key, value) { this.attributes[key] = value; }
  toggleAttribute(key, value) { if (value) this.attributes[key] = ""; else delete this.attributes[key]; }
  addEventListener(key, handler) { this.events.set(key, handler); }
  close() { this.open = false; }
  showModal() { this.open = true; }
  reset() {}
  focus() {}
}

function harness() {
  const nodes = new Map();
  const requests = [];
  const timers = new Map();
  const toasts = [];
  let timerId = 0;
  const context = vm.createContext({
    AbortController, Headers, URLSearchParams, console,
    localStorage: { getItem: () => null, removeItem() {} },
    sessionStorage: { getItem: () => null, setItem() {}, removeItem() {} },
    document: {
      body: new Element(),
      querySelector(key) {
        if (!nodes.has(key)) nodes.set(key, new Element());
        return nodes.get(key);
      },
      querySelectorAll: () => [], createElement: () => new Element(),
    },
    setTimeout(callback, delay) { const id = ++timerId; timers.set(id, { callback, delay }); return id; },
    clearTimeout(id) { timers.delete(id); },
    fetch(url, options) {
      return new Promise((resolve, reject) => requests.push({ url, options, resolve, reject }));
    },
    window: { confirm: () => true },
    svg: { edit: "", trash: "" },
    documentActionButton({ handler }) { const button = new Element(); button.handler = handler; return button; },
    showToast: (...args) => toasts.push(args),
    refreshAccessSession: async () => false,
    renderUserIdentity() {}, resetConversation() {}, closeSidebar() {}, resetAgendaView() {}, resetQuoteEditor() {},
    setJarvisEnabled() {}, cancelVoiceInput() {}, syncWorkAutonomy() {},
    loadAgenda() {}, loadDocuments() {}, loadInventory() {}, loadProducts() {},
    loadQuotes() {}, loadReports() {}, loadCases() {}, loadAdminDashboard() {},
  });
  vm.runInContext(section('"use strict";', "const svg ="), context);
  for (const [start, end] of [
    ["async function api(path", "function authHeaders"],
    ["function showView(view)", "async function loadNavigation"],
    ["function relationshipConfig(", "function inventoryHealthClass"],
    ["function showLoginScreen()", "function showAppScreen()"],
    ["async function handleLogout()", "async function enterApp()"],
  ]) vm.runInContext(section(start, end), context);
  vm.runInContext(section('  elements.relationshipsRefresh.addEventListener', '  elements.inventoryRefresh.addEventListener'), context);
  const api = vm.runInContext(`({ state, elements, loadRelationships, showView, scheduleRelationshipSearch,
    resetRelationshipView, cancelRelationshipRead, showLoginScreen, handleLogout,
    openRelationshipDialog, closeRelationshipDialog, saveRelationship, deleteRelationship,
    renderRelationships, refreshRelationshipsIfIdle })`, context);
  Object.assign(api.state, {
    activeView: "customers", relationshipKind: "customers", customersVisible: true,
    suppliersVisible: true, currentUser: { id: "synthetic-user", role: "operator" },
  });
  const respond = (index, data, status = 200) => requests[index].resolve({
    ok: status >= 200 && status < 300, status, json: async () => data,
  });
  const fire = (element, event = "click") => element.events.get(event)({ preventDefault() {}, target: element });
  const runTimer = (delay) => {
    const found = [...timers].find(([, value]) => value.delay === delay);
    assert.ok(found, `Timer ${delay} ausente`);
    timers.delete(found[0]);
    return found[1].callback();
  };
  return { ...api, requests, timers, toasts, respond, fire, runTimer };
}

const tick = () => new Promise((resolve) => setImmediate(resolve));
function view(items = [], { total = 101, hasMore = true, filteredCount = null } = {}) {
  return { items, has_more: hasMore, filtered_count: filteredCount,
    metrics: { total, active: total - 1, contactable: total - 2, profiled: total - 3 } };
}
const item = (id, extras = {}) => ({ id, name: `Cadastro ${id}`, status: "Ativo", ...extras });

test("página limitada mantém indicadores globais, busca literal e total filtrado desconhecido", async () => {
  const h = harness();
  h.elements.relationshipsFilter.value = "  ação %_ telefone  ";
  const pending = h.loadRelationships({ offset: 50 });
  const url = new URL(h.requests[0].url, "http://local");
  assert.equal(url.pathname, "/api/v1/customers/view");
  assert.equal(url.searchParams.get("search"), "ação %_ telefone");
  assert.equal(url.searchParams.get("limit"), "50");
  assert.equal(url.searchParams.get("offset"), "50");
  h.respond(0, view(Array.from({ length: 50 }, (_, n) => item(n)), { total: 10000 }));
  await pending;
  assert.equal(h.elements.relationshipsTotal.textContent, "10000");
  assert.equal(h.elements.relationshipsList.children.length, 50);
  assert.equal(h.elements.relationshipsPageLabel.textContent, "51–100");
  assert.equal(h.elements.relationshipsView.attributes["aria-busy"], "false");
});

test("resposta fora de ordem é descartada mesmo quando fetch ignora abort", async () => {
  const h = harness();
  const old = h.loadRelationships();
  const fresh = h.loadRelationships();
  assert.ok(h.requests[0].options.signal.aborted);
  h.respond(1, view([item("fresh")])); await fresh;
  h.respond(0, view([item("old")])); await old;
  assert.equal(h.state.relationshipItems[0].id, "fresh");
});

test("troca real de tela cancela consulta e não mistura cliente com fornecedor", async () => {
  const h = harness();
  const old = h.loadRelationships();
  h.showView("suppliers");
  assert.ok(h.requests[0].options.signal.aborted);
  h.respond(1, view([item("supplier")])); await tick();
  h.respond(0, view([item("customer")])); await old;
  assert.equal(h.state.relationshipKind, "suppliers");
  assert.equal(h.state.relationshipItems[0].id, "supplier");
  h.showView("chat");
  const count = h.requests.length;
  await h.loadRelationships();
  assert.equal(h.requests.length, count);
  assert.equal(h.state.relationshipItems.length, 0);
});

test("debounce envia apenas última busca, reinicia página e pode ser cancelado antes do envio", async () => {
  const h = harness();
  h.state.relationshipPage.offset = 150;
  h.elements.relationshipsFilter.value = "a"; h.fire(h.elements.relationshipsFilter, "input");
  h.elements.relationshipsFilter.value = "ação"; h.fire(h.elements.relationshipsFilter, "input");
  assert.equal([...h.timers.values()].filter((entry) => entry.delay === 200).length, 1);
  const pending = h.runTimer(200);
  assert.equal(h.requests.length, 1);
  assert.equal(new URL(h.requests[0].url, "http://local").searchParams.get("offset"), "0");
  h.respond(0, view()); await pending;
  h.scheduleRelationshipSearch(); h.cancelRelationshipRead();
  assert.equal(h.timers.size, 0);
});

test("navegação usa has_more, offset e contagem exata quando disponível", async () => {
  const h = harness();
  let pending = h.loadRelationships();
  h.respond(0, view([item("one")], { filteredCount: 51 })); await pending;
  h.fire(h.elements.relationshipsNext); await tick();
  assert.equal(new URL(h.requests[1].url, "http://local").searchParams.get("offset"), "50");
  h.respond(1, view([item("last")], { filteredCount: 51, hasMore: false })); await tick();
  assert.equal(h.elements.relationshipsPageLabel.textContent, "51–51 de 51");
  assert.ok(h.elements.relationshipsNext.disabled);
  h.fire(h.elements.relationshipsPrevious); await tick();
  assert.equal(new URL(h.requests[2].url, "http://local").searchParams.get("offset"), "0");
  h.respond(2, view()); await tick();
});

test("cancelamento e prazo descartam conteúdo privado tardio", async () => {
  for (const timeout of [false, true]) {
    const h = harness();
    const pending = h.loadRelationships();
    if (timeout) h.runTimer(31000); else h.fire(h.elements.relationshipsCancelRead);
    assert.ok(h.requests[0].options.signal.aborted);
    h.respond(0, view([item("private")])); await pending;
    assert.equal(h.state.relationshipItems.length, 0);
    assert.equal(h.state.relationshipPage.loading, false);
    assert.match(h.elements.relationshipsSummary.textContent, timeout ? /prazo/ : /cancelada/);
    assert.equal(h.timers.size, 0);
  }
});

test("logout limpa formulário, dados e espera sem reabrir conteúdo após resposta tardia", async () => {
  const h = harness();
  const pending = h.loadRelationships();
  h.openRelationshipDialog(item("private"));
  const logout = h.handleLogout();
  assert.ok(h.requests[0].options.signal.aborted);
  assert.equal(h.elements.relationshipDialog.open, false);
  assert.equal(h.state.relationshipItems.length, 0);
  h.respond(0, view([item("late")])); await pending;
  await h.loadRelationships();
  assert.equal(h.requests.length, 2);
  h.respond(1, {}); await logout;
  assert.equal(h.state.currentUser, null);
  assert.equal(h.elements.appShell.hidden, true);
});

test("mudança de conta ou revogação de disponibilidade descarta leitura em trânsito", async () => {
  for (const revoke of [false, true]) {
    const h = harness(); const pending = h.loadRelationships();
    if (revoke) h.state.customersVisible = false;
    else h.state.currentUser = { id: "other-user", role: "viewer" };
    h.respond(0, view([item("private")])); await pending;
    assert.equal(h.state.relationshipItems.length, 0);
  }
});

test("fallback 404/405 mantém busca em notas/telefone, status literal, métricas e 50 linhas", async () => {
  for (const status of [404, 405]) {
    const h = harness();
    h.elements.relationshipsFilter.value = "AÇÃO %_";
    h.elements.relationshipsStatusFilter.value = "Ativo";
    const pending = h.loadRelationships();
    h.respond(0, { detail: "Not Found" }, status); await tick();
    const items = Array.from({ length: 70 }, (_, n) => item(n, { notes: "ação %_", phone: "777" }));
    items.push(item("other-status", { notes: "ação %_", status: "ativo" }));
    h.respond(1, { items }); await pending;
    assert.equal(h.requests[1].url, "/api/v1/customers");
    assert.equal(h.elements.relationshipsTotal.textContent, "71");
    assert.equal(h.state.relationshipItems.length, 50);
    assert.equal(h.state.relationshipPage.filteredCount, 70);
    assert.ok(h.state.relationshipPage.hasMore);
  }
});

test("403 e falha não provocam fallback, não se apresentam como coleção vazia e limpam seleção", async () => {
  for (const status of [403, 408, 500]) {
    const h = harness(); h.state.relationshipPage.pin = item("private");
    const pending = h.loadRelationships();
    h.respond(0, { detail: "Consulta indisponível" }, status); await pending;
    assert.equal(h.requests.length, 1);
    assert.equal(h.state.relationshipPage.pin, null);
    assert.match(h.elements.relationshipsSummary.textContent, /indisponível/);
    assert.equal(h.elements.relationshipsTotal.textContent, "—");
  }
});

test("página vazia fora do fim conserva navegação e distingue banco vazio", async () => {
  const h = harness(); const pending = h.loadRelationships({ offset: 200 });
  h.respond(0, view([], { total: 80, hasMore: false, filteredCount: 80 })); await pending;
  assert.equal(h.elements.relationshipsPrevious.disabled, false);
  assert.match(h.elements.relationshipsEmpty.querySelector("span").textContent, /anterior/);
  assert.equal(h.elements.relationshipsTotal.textContent, "80");
});

test("resposta de salvamento cancelado não fecha novo formulário nem dispara consulta em outro módulo", async () => {
  const h = harness(); h.openRelationshipDialog(item("old"));
  const save = h.saveRelationship({ preventDefault() {} });
  assert.equal(h.requests[0].url, "/api/v1/customers/old");
  h.closeRelationshipDialog(); h.openRelationshipDialog(item("new"));
  h.respond(0, { item: item("old") }); await save;
  assert.ok(h.elements.relationshipDialog.open);
  assert.equal(h.elements.relationshipId.value, "new");
  assert.equal(h.requests.length, 1);
  assert.equal(h.elements.relationshipSave.disabled, false);
});

test("registro salvo fora da página permanece identificado sem falsificar contagem", async () => {
  const h = harness(); h.openRelationshipDialog(item("saved"));
  const save = h.saveRelationship({ preventDefault() {} });
  h.respond(0, { item: item("saved") }); await tick();
  h.respond(1, view([item("one")], { total: 500, filteredCount: 500 })); await save;
  assert.equal(h.elements.relationshipsList.children.length, 2);
  assert.equal(h.elements.relationshipsList.children[1].className, "relationship-pinned");
  assert.equal(h.elements.relationshipsTotal.textContent, "500");
  assert.equal(h.elements.relationshipsPageLabel.textContent, "1–1 de 500");
});

test("exclusão captura módulo original e não atualiza uma tela posterior", async () => {
  const h = harness(); const deletion = h.deleteRelationship(item("old"));
  h.showView("suppliers");
  h.respond(1, view()); await tick();
  h.respond(0, {}); await deletion;
  assert.equal(h.requests[0].url, "/api/v1/customers/old");
  assert.equal(h.requests[0].options.method, "DELETE");
  assert.equal(h.requests.length, 2);
});

test("papel de leitura não inicia mutações nem abre formulário", async () => {
  const h = harness(); h.state.currentUser.role = "viewer";
  h.openRelationshipDialog(item("one"));
  await h.saveRelationship({ preventDefault() {} }); await h.deleteRelationship(item("one"));
  assert.equal(h.requests.length, 0);
  assert.equal(h.elements.relationshipDialog.open, undefined);
});

test("polling preserva leitura longa e debounce em vez de reiniciá-los", async () => {
  const h = harness(); const pending = h.loadRelationships();
  h.refreshRelationshipsIfIdle(); h.refreshRelationshipsIfIdle();
  assert.equal(h.requests.length, 1);
  assert.equal(h.requests[0].options.signal.aborted, false);
  h.respond(0, view()); await pending;
  h.scheduleRelationshipSearch(); h.refreshRelationshipsIfIdle();
  assert.equal(h.requests.length, 1);
  h.cancelRelationshipRead();
});

test("401 fecha sessão e limpa cadastros sem tentar endpoint legado", async () => {
  const h = harness(); h.state.relationshipPage.pin = item("private");
  const pending = h.loadRelationships();
  h.respond(0, { detail: "Sessão encerrada" }, 401); await pending;
  assert.equal(h.requests.length, 1);
  assert.equal(h.state.currentUser, null);
  assert.equal(h.state.relationshipPage.pin, null);
  assert.equal(h.state.relationshipItems.length, 0);
  assert.equal(h.elements.appShell.hidden, true);
});

test("falha de transporte limpa busca e não é tratada como resultado vazio", async () => {
  const h = harness(); const pending = h.loadRelationships();
  h.requests[0].reject(new Error("Conexão interrompida")); await pending;
  assert.equal(h.requests.length, 1);
  assert.match(h.elements.relationshipsSummary.textContent, /Conexão interrompida/);
  assert.equal(h.state.relationshipPage.loaded, false);
  assert.equal(h.state.relationshipPage.loading, false);
});

test("segunda página do servidor legado não repete tentativa do endpoint novo", async () => {
  const h = harness(); const first = h.loadRelationships();
  h.respond(0, {}, 404); await tick();
  const items = Array.from({ length: 55 }, (_, n) => item(n));
  h.respond(1, { items }); await first;
  const second = h.loadRelationships({ offset: 50 });
  assert.equal(h.requests[2].url, "/api/v1/customers");
  h.respond(2, { items }); await second;
  assert.equal(h.state.relationshipItems.length, 5);
  assert.equal(h.elements.relationshipsPageLabel.textContent, "51–55 de 55");
  assert.equal(h.state.relationshipPage.hasMore, false);
});
