"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const staticDir = path.resolve(__dirname, "../../core/web_api/static");
const html = fs.readFileSync(path.join(staticDir, "index.html"), "utf8");
const css = fs.readFileSync(path.join(staticDir, "celsius-home.css"), "utf8");
const adapter = fs.readFileSync(path.join(staticDir, "celsius-home.js"), "utf8");
const app = fs.readFileSync(path.join(staticDir, "app.js"), "utf8");

test("new Celsius skin loads after the original styles and runtime", () => {
  assert.match(html, /assets\/app\.css/);
  assert.match(html, /assets\/celsius-home\.css/);
  assert.ok(html.indexOf("assets/app.css") < html.indexOf("assets/celsius-home.css"));
  assert.ok(html.indexOf("assets/app.js") < html.indexOf("assets/celsius-home.js"));
});

test("skin is independent of welcome screen visibility", () => {
  assert.match(adapter, /classList\.toggle\("celsius-design", !shell\.hidden\)/);
  assert.match(adapter, /classList\.toggle\("celsius-home", home\)/);
  assert.match(css, /body\.celsius-design \.composer-band/);
  assert.match(css, /body\.celsius-design \.composer textarea/);
  assert.match(css, /body\.celsius-design:not\(\.celsius-home\) \.messages/);
  assert.match(css, /body\.celsius-home \.home-shortcut-grid/);
});

test("full viewport without a desktop window frame", () => {
  assert.match(css, /width:\s*100%;\s*height:\s*100dvh;/);
  assert.match(css, /margin:\s*0;\s*border:\s*0;\s*border-radius:\s*0;/);
  assert.match(css, /body\.celsius-design \.app-shell:not\(\[hidden\]\)/);
});

test("appearance panel replaces four shortcuts while preserving their saved preferences", () => {
  const appearance = require("../../core/web_api/static/appearance.js");
  for (const theme of ["light", "dark", "orange", "green"]) {
    assert.match(css, new RegExp('body\\[data-theme="' + theme + '"\\]'));
    assert.ok(appearance.PALETTES.some((p) => p.id === appearance.legacy(theme).palette));
  }
  assert.ok(appearance.PALETTES.length >= 16);
  assert.match(html, /data-open-appearance/);
  assert.match(app, /CelsiusAppearance/);
});

test("the original Work control is directly inside the composer, not in the header", () => {
  const composer = html.split('<div class="composer" id="composer">')[1]?.split("</div>")[0];
  assert.ok(composer);
  assert.match(composer, /id="work-mode-toggle"/);
  assert.doesNotMatch(html, /id="home-search-chip"/);
  const options = html.split('id="celsius-composer-options"')[1]?.split('<div class="composer"')[0];
  assert.ok(options);
  assert.doesNotMatch(options, /id="work-autonomy"/);
  const afterComposer = html.split('id="composer"')[1]?.split('id="composer-default-note"')[0];
  assert.match(afterComposer, /id="work-autonomy"/);
  assert.match(composer, /id="attach-button"/);
  assert.doesNotMatch(html, /id="home-work-button"/);
  assert.match(app, /workModeToggle\.addEventListener\("click", toggleWorkMode\)/);
});

test("header has only user identification on the right", () => {
  const header = html.split('<header class="topbar">')[1]?.split("</header>")[0];
  assert.ok(header);
  assert.match(header, /id="user-menu"/);
  for (const id of ["settings-btn", "notification-bell", "work-mode-toggle", "home-options-button"]) {
    assert.doesNotMatch(header.split('<div class="user-menu"')[0], new RegExp('id="' + id + '"'));
  }
  assert.ok(html.indexOf('id="notification-bell"') > html.indexOf('id="user-dropdown"'));
  assert.match(html, /id="settings-btn"/);
});

test("original model and voice options are accessible after messages", () => {
  assert.match(html, /id="home-options-button"/);
  assert.match(html, /id="celsius-composer-options"/);
  assert.match(html, /id="model-select"/);
  assert.match(html, /id="voice-toggle"/);
  assert.match(html, /id="jarvis-toggle"/);
  assert.match(css, /body\.celsius-design\.celsius-home-options-open \.composer-options/);
});

test("chat functionality retains its original input, send and voice handlers", () => {
  for (const id of ["message-input", "send-button", "voice-input-button",
                    "attach-button", "conversation-list"]) {
    assert.match(html, new RegExp('id="' + id + '"'));
  }
  assert.doesNotMatch(adapter, /home-search-chip/);
});
