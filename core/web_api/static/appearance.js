"use strict";

// Preferências apenas visuais: não consultam módulos, conversas ou serviços externos.
(function appearanceModule(root) {
  const STORAGE_KEY = "celsius-appearance-v1";
  const PALETTES = [
    { id: "classic", name: "Celsius", accent: "#6455fa", light: "#fafbff", dark: "#11131c" },
    { id: "graphite", name: "Grafite", accent: "#526072", light: "#fafafa", dark: "#171717" },
    { id: "blue", name: "Azul", accent: "#2563eb", light: "#f7faff", dark: "#101826" },
    { id: "ocean", name: "Oceano", accent: "#007c91", light: "#f4fbfc", dark: "#0e2028" },
    { id: "teal", name: "Turquesa", accent: "#008577", light: "#f4fbf9", dark: "#102320" },
    { id: "forest", name: "Floresta", accent: "#15803d", light: "#f7fcf8", dark: "#132119" },
    { id: "sage", name: "Sálvia", accent: "#507453", light: "#f8faf5", dark: "#1b231b" },
    { id: "lime", name: "Oliva", accent: "#537d0b", light: "#fafbf4", dark: "#202416" },
    { id: "amber", name: "Âmbar", accent: "#a16207", light: "#fffbf2", dark: "#272014" },
    { id: "orange", name: "Laranja", accent: "#c2410c", light: "#fffaf5", dark: "#281b16" },
    { id: "coral", name: "Coral", accent: "#c03943", light: "#fff8f6", dark: "#291a1b" },
    { id: "rose", name: "Rosa", accent: "#be185d", light: "#fff7fb", dark: "#281522" },
    { id: "plum", name: "Ameixa", accent: "#9333ea", light: "#fcf8ff", dark: "#20162b" },
    { id: "lavender", name: "Lavanda", accent: "#7055b8", light: "#faf8ff", dark: "#1c1929" },
    { id: "coffee", name: "Café", accent: "#865d45", light: "#fcf8f4", dark: "#241d19" },
    { id: "sand", name: "Areia", accent: "#846b40", light: "#fcfaf3", dark: "#252218" },
  ];
  const DEFAULTS = Object.freeze({
    palette: "classic", mode: "light", layout: "clean", density: "comfortable",
    width: "reading", fontSize: "16", reducedMotion: false,
  });
  const color = (value) => typeof value === "string" && /^#[0-9a-f]{6}$/i.test(value);
  function rgb(hex) { return [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)); }
  function mix(first, second, amount) {
    const other = rgb(second);
    return "#" + rgb(first).map((v, i) => Math.round(v * (1 - amount) + other[i] * amount)
      .toString(16).padStart(2, "0")).join("");
  }
  function luminance(hex) {
    const channels = rgb(hex).map((v) => {
      const x = v / 255;
      return x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4;
    });
    return channels[0] * 0.2126 + channels[1] * 0.7152 + channels[2] * 0.0722;
  }
  function contrast(a, b) {
    const values = [luminance(a), luminance(b)].sort((x, y) => y - x);
    return (values[0] + 0.05) / (values[1] + 0.05);
  }
  function readable(background) {
    const chosen = contrast(background, "#ffffff") > contrast(background, "#141414")
      ? "#ffffff" : "#141414";
    return contrast(chosen, background) >= 4.5 ? chosen : "#000000";
  }
  function normalize(raw) {
    const input = raw && typeof raw === "object" && !Array.isArray(raw) ? raw : {};
    const result = { ...DEFAULTS, custom: { light: {}, dark: {} } };
    const choices = {
      palette: PALETTES.map((p) => p.id), mode: ["light", "dark", "system"],
      layout: ["clean", "bubbles"], density: ["comfortable", "compact"],
      width: ["reading", "wide", "full"], fontSize: ["14", "16", "18", "20"],
    };
    for (const [key, allowed] of Object.entries(choices)) {
      if (allowed.includes(input[key])) result[key] = input[key];
    }
    result.reducedMotion = input.reducedMotion === true;
    for (const mode of ["light", "dark"]) {
      for (const key of ["accent", "background", "surface", "text"]) {
        if (color(input.custom?.[mode]?.[key])) {
          result.custom[mode][key] = input.custom[mode][key].toLowerCase();
        }
      }
    }
    return result;
  }
  function legacy(theme) {
    return normalize({
      palette: { dark: "graphite", green: "forest", orange: "orange" }[theme] || "classic",
      mode: theme === "dark" ? "dark" : "light",
    });
  }
  function resolve(preferences, systemDark = false) {
    const p = normalize(preferences);
    const mode = p.mode === "system" ? (systemDark ? "dark" : "light") : p.mode;
    const palette = PALETTES.find((item) => item.id === p.palette);
    const custom = p.custom[mode];
    const background = custom.background || palette[mode];
    const dark = luminance(background) < 0.18;
    const text = custom.text && contrast(custom.text, background) >= 4.5
      ? custom.text : readable(background);
    const candidateSurface = custom.surface || mix(background, "#ffffff", dark ? 0.045 : 0.6);
    const surface = contrast(text, candidateSurface) >= 4.5 ? candidateSurface : background;
    const accent = custom.accent || (dark ? mix(palette.accent, "#ffffff", 0.35) : palette.accent);
    // Os links precisam continuar legíveis mesmo com uma cor de destaque muito clara.
    let link = accent;
    for (let i = 0; i < 16 && Math.min(contrast(link, background), contrast(link, surface)) < 4.5; i++) {
      link = mix(link, text, 0.16);
    }
    if (Math.min(contrast(link, background), contrast(link, surface)) < 4.5) link = text;
    let muted = mix(text, background, 0.23);
    for (let i = 0; i < 16 && Math.min(contrast(muted, background), contrast(muted, surface)) < 4.5; i++) {
      muted = mix(muted, text, 0.2);
    }
    if (Math.min(contrast(muted, background), contrast(muted, surface)) < 4.5) muted = text;
    return { mode, dark, accent, background, surface, text, muted, link,
      line: mix(background, text, 0.2), soft: mix(surface, text, 0.055),
      active: mix(background, accent, 0.12), onAccent: readable(accent) };
  }
  const model = { STORAGE_KEY, PALETTES, DEFAULTS, normalize, legacy, resolve, contrast, mix };
  if (typeof module !== "undefined" && module.exports) module.exports = model;
  if (typeof document === "undefined") return;

  const dialog = document.getElementById("appearance-dialog");
  if (!dialog) return;
  const media = window.matchMedia("(prefers-color-scheme: dark)");
  const status = document.getElementById("appearance-status");
  const grid = document.getElementById("appearance-palettes");
  let preferences;
  let storageAvailable = true;
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    preferences = saved ? normalize(JSON.parse(saved))
      : legacy(localStorage.getItem("celsius-theme-v2") || localStorage.getItem("celsius-theme"));
  } catch (_error) {
    preferences = normalize(null);
  }

  const paletteButtons = PALETTES.map((palette) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "appearance-palette";
    button.dataset.palette = palette.id;
    button.style.setProperty("--swatch", palette.accent);
    const dot = document.createElement("span");
    dot.className = "appearance-swatch";
    dot.setAttribute("aria-hidden", "true");
    const label = document.createElement("span");
    label.textContent = palette.name;
    button.append(dot, label);
    button.addEventListener("click", () => {
      preferences.palette = palette.id;
      preferences.custom = { light: {}, dark: {} };
      apply(true);
    });
    grid.append(button);
    return button;
  });

  function syncControls(colors) {
    for (const node of dialog.querySelectorAll("[data-appearance]")) {
      const value = preferences[node.dataset.appearance];
      if (node.type === "checkbox") node.checked = value;
      else node.value = value;
    }
    for (const node of dialog.querySelectorAll("[data-appearance-color]")) {
      node.value = colors[node.dataset.appearanceColor];
      node.nextElementSibling.textContent = node.value.toUpperCase();
    }
    for (const button of paletteButtons) {
      button.setAttribute("aria-pressed", String(button.dataset.palette === preferences.palette));
    }
    document.getElementById("appearance-custom-mode").textContent =
      `Cores do modo ${colors.mode === "dark" ? "escuro" : "claro"}. Cada modo guarda suas próprias cores.`;
    document.getElementById("appearance-palette-name").textContent =
      PALETTES.find((p) => p.id === preferences.palette).name;
  }

  function apply(persist = false) {
    preferences = normalize(preferences);
    const c = resolve(preferences, media.matches);
    const style = document.body.style;
    const variables = {
      "page": c.background, "surface": c.surface, "surface-raised": c.surface,
      "surface-soft": c.soft, "ink": c.text, "muted": c.muted, "quiet": c.muted,
      "primary": c.link, "primary-strong": c.link, "primary-soft": c.active,
      "focus": c.link, "line": c.line, "line-soft": c.line,
      "c-accent": c.link, "c-ink": c.text, "c-secondary": c.muted,
      "c-shell": c.background, "c-sidebar": c.surface, "c-bg": c.background,
      "c-surface": c.surface, "c-stroke": c.line, "c-active": c.active,
      "c-wave-back": c.active, "c-wave-mid": c.active, "c-wave-front": c.soft,
      "c-orb": `radial-gradient(circle at 72% 22%, ${mix(c.accent, "#ffffff", 0.55)}, ${c.accent} 65%, ${c.link})`,
      "c-orb-shadow": "transparent", "appearance-accent": c.accent,
      "appearance-on-accent": c.onAccent,
      "appearance-on-primary": readable(c.link),
      "chat-font-size": `${preferences.fontSize}px`,
      "chat-width": { reading: "820px", wide: "1120px", full: "100%" }[preferences.width],
      "chat-gap": preferences.density === "compact" ? "22px" : "38px",
      "chat-leading": preferences.density === "compact" ? "1.55" : "1.8",
    };
    for (const [key, value] of Object.entries(variables)) style.setProperty(`--${key}`, value);
    style.colorScheme = c.dark ? "dark" : "light";
    Object.assign(document.body.dataset, {
      theme: c.dark ? "dark" : "light", chatLayout: preferences.layout,
      density: preferences.density, reducedMotion: String(preferences.reducedMotion),
    });
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", c.background);
    if (persist) {
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(preferences));
        storageAvailable = true;
      } catch (_error) { storageAvailable = false; }
    }
    status.textContent = storageAvailable ? "Alterações aplicadas e salvas neste navegador."
      : "Prévia aplicada. Este navegador não permitiu salvar suas preferências.";
    syncControls(c);
  }

  for (const node of dialog.querySelectorAll("[data-appearance]")) {
    node.addEventListener("change", () => {
      preferences[node.dataset.appearance] = node.type === "checkbox" ? node.checked : node.value;
      apply(true);
    });
  }
  for (const node of dialog.querySelectorAll("[data-appearance-color]")) {
    node.addEventListener("input", () => {
      const mode = resolve(preferences, media.matches).mode;
      preferences.custom[mode][node.dataset.appearanceColor] = node.value;
      apply(true);
      if (node.value.toLowerCase() !== preferences.custom[mode][node.dataset.appearanceColor]) {
        status.textContent = "Cor ajustada para manter o contraste e a leitura do texto.";
      }
    });
  }
  let openedFrom = null;
  for (const button of document.querySelectorAll("[data-open-appearance]")) {
    button.addEventListener("click", () => {
      openedFrom = button;
      document.getElementById("user-dropdown").hidden = true;
      apply();
      dialog.showModal();
    });
  }
  dialog.addEventListener("close", () => {
    const target = openedFrom?.closest("#user-dropdown")
      ? document.getElementById("user-avatar-btn") : openedFrom;
    target?.focus();
  });
  document.getElementById("appearance-close").addEventListener("click", () => dialog.close());
  document.getElementById("appearance-reset").addEventListener("click", () => {
    preferences = normalize(null);
    apply(true);
  });
  media.addEventListener("change", () => { if (preferences.mode === "system") apply(); });
  window.addEventListener("storage", (event) => {
    if (event.key !== STORAGE_KEY) return;
    try { preferences = normalize(JSON.parse(event.newValue)); apply(); } catch (_error) { /* Ignora dados inválidos de outra aba. */ }
  });
  root.CelsiusAppearance = {
    setLegacyTheme(theme) { preferences = legacy(theme); apply(true); },
  };
  apply();
})(globalThis);
