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
  assert.ok(from >= 0 && to > from, `Trecho não encontrado: ${start}`);
  return source.slice(from, to);
}
class Element {
  constructor() {
    this.value = ""; this.textContent = ""; this.hidden = false;
    this.disabled = false; this.children = []; this.events = new Map();
    this.attributes = {}; this.open = false;
    this.classList = { toggle() {}, add() {}, remove() {} };
  }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = items; }
  addEventListener(name, callback) { this.events.set(name, callback); }
  setAttribute(name, value) { this.attributes[name] = value; }
  toggleAttribute(name, value) { if (value) this.attributes[name] = ""; else delete this.attributes[name]; }
  close() { this.open = false; }
  showModal() { this.open = true; }
  reset() {}
  focus() {}
}
function harness() {
  const nodes = new Map(), requests = [], timers = new Map(), toasts = [];
  let timerId = 0;
  const context = vm.createContext({
    AbortController, Headers, URLSearchParams, console,
    localStorage: { getItem: () => null, removeItem() {} },
    sessionStorage: { getItem: () => null, removeItem() {} },
    document: {
      body: new Element(),
      querySelector(selector) {
        if (!nodes.has(selector)) nodes.set(selector, new Element());
        return nodes.get(selector);
      },
      querySelectorAll() { return []; }, createElement() { return new Element(); },
    },
    setTimeout(callback, delay) { const id = ++timerId; timers.set(id, { callback, delay }); return id; },
    clearTimeout(id) { timers.delete(id); },
    fetch(url, options) {
      return new Promise((resolve, reject) => requests.push({ url, options, resolve, reject }));
    },
    window: { confirm: () => true },
    svg: { edit: "", trash: "" },
    showToast: (...args) => toasts.push(args),
    refreshAccessSession: async () => false,
    setJarvisEnabled() {}, cancelVoiceInput() {}, syncWorkAutonomy() {},
    renderUserIdentity() {}, resetRelationshipView() {}, resetQuoteEditor() {}, closeSidebar() {}, acknowledgeAgendaReminders() {}, renderAgendaReminder() {},
  });
  for (const [start, end] of [
    ['"use strict";', "const svg ="],
    ["async function api(path", "function authHeaders"],
    ["function showView(view)", "async function loadNavigation"],
    ["function agendaDateParts(", "function playReminderBeep"],
    ["function showLoginScreen()", "function showAppScreen()"],
  ]) vm.runInContext(section(start, end), context);
  vm.runInContext(section('  elements.agendaRefresh.addEventListener', '  elements.documentsRefresh.addEventListener'), context);
  const view = vm.runInContext(`({ state, elements, loadAgenda, renderAgenda,
    showView, showLoginScreen, scheduleAgendaSearch, resetAgendaView,
    cancelAgendaRead, refreshAgendaIfIdle, openAgendaDialog })`, context);
  Object.assign(view.state, {
    activeView: "agenda", agendaVisible: true,
    currentUser: { id: "user-a", role: "operator" },
  });
  const respond = (index, body, status = 200) => requests[index].resolve({
    ok: status >= 200 && status < 300, status, json: async () => body,
  });
  const fire = (element, event = "click") => {
    const handler = element.events.get(event);
    assert.ok(handler, `Listener ausente: ${event}`);
    return handler({ preventDefault() {}, target: element });
  };
  const runTimer = (delay) => {
    const found = [...timers].find(([, value]) => value.delay === delay);
    assert.ok(found, `Timer ${delay} ausente`);
    timers.delete(found[0]);
    return found[1].callback();
  };
  return { ...view, respond, fire, runTimer, requests, timers, toasts };
}
const tick = () => new Promise((resolve) => setImmediate(resolve));
const item = (id, extra = {}) => ({
  id, title: "Compromisso " + id, status: "Agendado",
  starts_at: "2026-10-11T14:00", customer: "", responsible: "", location: "", notes: "",
  ...extra,
});
function response(items, { total = 10000, more = true, matched = null } = {}) {
  return {
    items, has_more: more, filtered_count: matched,
    metrics: { total, active: total - 3 },
  };
}

test("página limitada exibe indicadores globais e navegação por offset", async () => {
  const h = harness();
  let pending = h.loadAgenda();
  assert.equal(new URL(h.requests[0].url, "http://local").pathname, "/api/v1/agenda/view");
  h.respond(0, response(Array.from({ length: 50 }, (_, n) => item(n))));
  await pending;
  assert.equal(h.elements.agendaList.children.length, 50);
  assert.match(h.elements.agendaSummary.textContent, /10000 no total/);
  h.fire(h.elements.agendaNext);
  assert.equal(new URL(h.requests[1].url, "http://local").searchParams.get("offset"), "50");
  h.respond(1, response([item(51)], { more: false, matched: 51 }));
  await tick();
  assert.equal(h.elements.agendaPageLabel.textContent, "Mostrando 51–51 de 51");
  assert.equal(h.elements.agendaNext.disabled, true);
});

test("debounce busca na coleção e descarta respostas obsoletas", async () => {
  const h = harness();
  const old = h.loadAgenda();
  h.elements.agendaSearch.value = "ação %_";
  h.fire(h.elements.agendaSearch, "input");
  assert.ok(h.requests[0].options.signal.aborted);
  const fresh = h.runTimer(200);
  assert.equal(new URL(h.requests[1].url, "http://local").searchParams.get("search"), "ação %_");
  h.respond(1, response([item("novo")])); await fresh;
  h.respond(0, response([item("antigo")])); await old;
  assert.equal(h.state.agendaItems[0].id, "novo");
});

test("cancelamento e prazo descartam resultados privados tardios", async () => {
  for (const timeout of [false, true]) {
    const h = harness();
    const old = h.loadAgenda();
    if (timeout) h.runTimer(31000); else h.fire(h.elements.agendaCancelRead);
    assert.ok(h.requests[0].options.signal.aborted);
    h.respond(0, response([item("private")])); await old;
    assert.equal(h.state.agendaItems.length, 0);
    assert.match(h.elements.agendaSummary.textContent, timeout ? /prazo/ : /cancelada/);
  }
});

test("logout cancela leitura, limpa dados e fecha formulário", async () => {
  const h = harness();
  const pending = h.loadAgenda();
  h.openAgendaDialog(item("private"));
  assert.equal(h.elements.agendaDialog.open, true);
  h.showLoginScreen();
  assert.equal(h.state.currentUser, null);
  assert.ok(h.requests[0].options.signal.aborted);
  assert.equal(h.elements.agendaDialog.open, false);
  h.respond(0, response([item("late")])); await pending;
  assert.equal(h.state.agendaItems.length, 0);
});

test("fallback somente 404/405 mantém busca e limita DOM a 50 registros", async () => {
  for (const code of [404, 405]) {
    const h = harness();
    h.elements.agendaSearch.value = "SALA";
    const pending = h.loadAgenda();
    h.respond(0, { detail: "legacy" }, code); await tick();
    const items = Array.from({ length: 75 }, (_, n) => item(n, { notes: "sala" }));
    items.push(item("other", { notes: "outro" }));
    h.respond(1, { items }); await pending;
    assert.equal(h.requests[1].url, "/api/v1/agenda");
    assert.equal(h.elements.agendaList.children.length, 50);
    assert.match(h.elements.agendaSummary.textContent, /76 no total/);
    assert.equal(h.state.agendaPage.hasMore, true);
  }
});

test("403 não inicia fallback e não finge resultado vazio", async () => {
  const h = harness();
  const pending = h.loadAgenda();
  h.respond(0, { detail: "Sem permissão" }, 403); await pending;
  assert.equal(h.requests.length, 1);
  assert.equal(h.state.agendaItems.length, 0);
  assert.equal(h.state.agendaPage.loaded, false);
  assert.match(h.elements.agendaSummary.textContent, /permissão/i);
});

test("viewer não abre formulário, nem altera status da agenda", async () => {
  const h = harness();
  h.state.currentUser.role = "viewer";
  const pending = h.loadAgenda();
  h.respond(0, response([item(1)], { more: false })); await pending;
  h.openAgendaDialog(item(1));
  assert.equal(h.elements.agendaDialog.open, false);
  const row = h.elements.agendaList.children[0];
  assert.equal(row.children[3].children[0].disabled, true);
});


test("salvamento antigo não fecha formulário novo nem atualiza tela nova", async () => {
  const h = harness();
  h.openAgendaDialog(item("primeiro"));
  const old = h.fire(h.elements.agendaForm, "submit");
  assert.equal(h.requests.length, 1);
  h.elements.agendaDialog.close();
  h.openAgendaDialog(item("segundo"));
  h.respond(0, { event: item("primeiro") });
  await old;
  assert.equal(h.elements.agendaDialog.open, true);
  assert.equal(h.elements.agendaId.value, "segundo");
  assert.equal(h.requests.length, 1);
});

test("logout apaga lembretes privados da conta anterior", () => {
  const h = harness();
  h.state.reminderItems.set("private", item("private"));
  h.showLoginScreen();
  assert.equal(h.state.reminderItems.size, 0);
});
