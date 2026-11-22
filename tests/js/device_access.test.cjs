"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const source = fs.readFileSync(path.join(__dirname, "../../core/web_api/static/app.js"), "utf8");
const start = source.indexOf("function renderDevices(items)");
const end = source.indexOf("function profileRoleLabel(role)", start);
assert.ok(start > 0 && end > start);
class Element {
  constructor() { this.children = []; this.events = {}; this.textContent = ""; }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = items; }
  addEventListener(name, handler) { this.events[name] = handler; }
}
function setup(confirm = true) {
  const list = new Element(), status = new Element(), calls = [];
  let logout = 0, closed = 0;
  const context = vm.createContext({
    document: { createElement: () => new Element(), getElementById: (id) => id.endsWith("list") ? list : status },
    window: { confirm: () => confirm, prompt: () => "Celular sintético" },
    elements: { profileDialog: { close() { closed++; } } },
    async api(url, options) { calls.push({ url, options }); return { items: [] }; },
    showLoginScreen() { logout++; }, resetConversation() {}, showToast() {}, Date,
  });
  vm.runInContext(source.slice(start, end), context);
  const item = { id: "synthetic-device", label: "<img src=x onerror=alert(1)>", expires_at: 2000000000, active: true };
  return { context, list, calls, item, get logout() { return logout; }, get closed() { return closed; } };
}
test("device labels render as literal text", () => {
  const h = setup(); h.context.renderDevices([h.item]);
  assert.equal(h.list.children[0].children[0].textContent, h.item.label);
});
test("revoking another device preserves this login", async () => {
  const h = setup(); h.context.renderDevices([h.item]);
  await h.list.children[0].children[2].children[1].events.click();
  assert.equal(h.calls[0].url, "/auth/devices/synthetic-device");
  assert.equal(h.calls[0].options.method, "DELETE");
  assert.equal(h.logout, 0);
});
test("revoking this device closes the profile and signs out", async () => {
  const h = setup(); h.context.renderDevices([{ ...h.item, current: true }]);
  await h.list.children[0].children[2].children[1].events.click();
  assert.equal(h.logout, 1); assert.equal(h.closed, 1);
});
test("declined revocation sends no mutation and inactive devices have no controls", async () => {
  const h = setup(false); h.context.renderDevices([h.item]);
  await h.list.children[0].children[2].children[1].events.click();
  assert.equal(h.calls.length, 0);
  h.context.renderDevices([{ ...h.item, active: false }]);
  assert.equal(h.list.children[0].children.length, 2);
});
