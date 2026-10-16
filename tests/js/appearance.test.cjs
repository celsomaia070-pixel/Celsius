"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const { PALETTES, normalize, legacy, resolve, contrast } = require("../../core/web_api/static/appearance.js");

test("sixteen distinct palettes have readable light and dark surfaces and links", () => {
  assert.equal(new Set(PALETTES.map((p) => p.id)).size, 16);
  for (const palette of PALETTES) {
    for (const mode of ["light", "dark"]) {
      const c = resolve({ palette: palette.id, mode });
      for (const background of [c.background, c.surface]) {
        for (const foreground of [c.text, c.muted, c.link]) {
          assert.ok(contrast(foreground, background) >= 4.5, `${palette.id}/${mode}/${foreground}`);
        }
      }
      assert.ok(contrast(c.onAccent, c.accent) >= 4.5);
    }
  }
});

test("missing, corrupt and injected settings use safe defaults", () => {
  for (const input of [null, 3, [], "bad", { palette: "__proto__", mode: "invalid", fontSize: "999" }]) {
    const p = normalize(input);
    assert.equal(p.layout, "clean");
    assert.equal(p.palette, "classic");
    assert.equal(p.fontSize, "16");
  }
  const p = normalize({ custom: { light: { background: "url(https://invalid)", text: "red", accent: "#ABCDEF" } } });
  assert.deepEqual(p.custom.light, { accent: "#abcdef" });
});

test("automatic mode follows OS appearance without overriding an explicit mode", () => {
  assert.equal(resolve({ mode: "system" }, true).mode, "dark");
  assert.equal(resolve({ mode: "system" }, false).mode, "light");
  assert.equal(resolve({ mode: "light" }, true).mode, "light");
});

test("legacy light, dark, orange and green choices migrate", () => {
  assert.equal(legacy("dark").mode, "dark");
  assert.equal(legacy("green").palette, "forest");
  assert.equal(legacy("orange").palette, "orange");
  assert.equal(legacy("light").palette, "classic");
});

test("custom text and surfaces cannot make text invisible", () => {
  const c = resolve({ custom: { light: {
    background: "#ffffff", text: "#ffffff", surface: "#000000", accent: "#ffffff",
  } } });
  assert.ok(contrast(c.text, c.background) >= 4.5);
  assert.ok(contrast(c.text, c.surface) >= 4.5);
  assert.ok(contrast(c.link, c.background) >= 4.5);
  assert.ok(contrast(c.onAccent, c.accent) >= 4.5);
});

test("custom colors are independent for each display mode", () => {
  const p = { mode: "system", custom: {
    light: { background: "#ffffee", accent: "#2233aa" },
    dark: { background: "#112233", accent: "#abcdee" },
  } };
  assert.equal(resolve(p, false).background, "#ffffee");
  assert.equal(resolve(p, true).background, "#112233");
  assert.equal(resolve(p, false).accent, "#2233aa");
  assert.equal(resolve(p, true).accent, "#abcdee");
});

test("custom backgrounds and accents remain readable across the entire gray range", () => {
  for (let i = 0; i < 256; i++) {
    const gray = "#" + i.toString(16).padStart(2, "0").repeat(3);
    const c = resolve({ custom: { light: { background: gray, accent: gray } } });
    for (const foreground of [c.text, c.link, c.muted]) {
      assert.ok(contrast(foreground, c.background) >= 4.5, gray);
      assert.ok(contrast(foreground, c.surface) >= 4.5, gray);
    }
    assert.ok(contrast(c.onAccent, c.accent) >= 4.5, gray);
  }
});

test("layout, density and reading width persist through normalization", () => {
  const input = { layout: "bubbles", density: "compact", width: "full", fontSize: "20", reducedMotion: true };
  const p = normalize(JSON.parse(JSON.stringify(input)));
  for (const [key, value] of Object.entries(input)) assert.equal(p[key], value);
  p.custom.light.accent = "#123456";
  assert.deepEqual(normalize(null).custom.light, {});
});
