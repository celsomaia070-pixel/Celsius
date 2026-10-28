"use strict";

/* Welcome-screen presentation adapter for the existing Celsius Web runtime.
 * This deliberately does not issue API calls, write files or bypass module
 * access. The app.js handlers continue to own chat/voice/tasks/permissions.
 */
(function initCelsiusHome() {
  const shell = document.getElementById("app-shell");
  const empty = document.getElementById("empty-state");
  const stage = document.getElementById("chat-stage");
  const input = document.getElementById("message-input");
  const body = document.body;
  if (!shell || !empty || !stage || !input) return;

  // Sugestoes locais: nenhuma requisicao a API, historico ou dados pessoais.
  const welcomes = [
    ["Como posso ajudar hoje?", "Vamos organizar suas ideias e transformar uma delas em algo concreto?"],
    ["Por onde come?amos?", "Conte o que voc? precisa resolver. Podemos pensar juntos no pr?ximo passo."],
    ["Qual ideia vamos desenvolver?", "Descreva seu projeto e eu ajudo a estruturar um plano de a??o."],
    ["Vamos organizar suas prioridades?", "Podemos dividir suas tarefas em etapas claras para come?ar."],
    ["Precisa de ajuda com um documento?", "Conte o que voc? quer escrever, revisar ou compreender."],
    ["O que voc? quer explorar hoje?", "Traga uma d?vida, um tema ou uma ideia que merece aten??o."],
    ["Vamos simplificar seu trabalho?", "Podemos revisar um processo e buscar um caminho mais pr?tico."],
    ["Quer analisar alguma informa??o?", "Descreva os dados ou a situa??o que voc? gostaria de entender."],
    ["Que tal tirar uma ideia do papel?", "Comece com poucas palavras. Vamos desenvolver o restante juntos."],
    ["Qual ? o seu pr?ximo desafio?", "Pode ser uma pergunta r?pida ou um projeto mais complexo."],
    ["Vamos preparar algo novo?", "Posso ajudar a planejar, escrever ou organizar o que voc? imaginar."],
    ["O que podemos resolver juntos?", "Escreva sua pergunta e vamos encontrar o melhor ponto de partida."],
  ];
  const heading = empty.querySelector("h2");
  const subtitle = document.getElementById("empty-subtitle");
  let lastGreeting = -1;
  try {
    const saved = Number(localStorage.getItem("celsius-welcome-last-v1"));
    if (Number.isInteger(saved) && saved >= 0 && saved < welcomes.length) lastGreeting = saved;
  } catch (_error) { /* Preferencias locais sao opcionais. */ }
  function nextGreeting() {
    const advance = 1 + Math.floor(Math.random() * (welcomes.length - 1));
    lastGreeting = (lastGreeting + advance + welcomes.length) % welcomes.length;
    heading.textContent = welcomes[lastGreeting][0];
    subtitle.textContent = welcomes[lastGreeting][1];
    try { localStorage.setItem("celsius-welcome-last-v1", String(lastGreeting)); }
    catch (_error) { /* A saudacao continua a funcionar sem armazenamento. */ }
  }
  window.CelsiusHomeGreeting = {next:nextGreeting};
  nextGreeting();

  const items = [...document.querySelectorAll("[data-home-destination]")];
  const actionButtons = [...document.querySelectorAll("[data-home-action]")];
  const waveSvg = empty.querySelector(".home-waves");
  const waves = waveSvg && window.CelsiusLakeWaves?.create(waveSvg, {
    sampleLevel: () => typeof jarvisAudioLevel === "function" ? jarvisAudioLevel() : 0,
  });
  window.CelsiusHomeWaves = waves;

  function syncHomeState() {
    const home = !shell.hidden && !empty.hidden && !stage.hidden;
    const changed = body.classList.contains("celsius-home") !== home;
    body.classList.toggle("celsius-design", !shell.hidden);
    body.classList.toggle("celsius-home", home);
    waves?.setActive(home);
    if (changed && typeof syncAudioVisualMeter === "function") syncAudioVisualMeter();
    const inChat = !stage.hidden && !home;
    const activeView = typeof state === "object" ? state.activeView : "chat";
    for (const item of items) {
      const target = item.dataset.homeDestination;
      const active = (
        (target === "home" && home) ||
        (target === "conversations" && inChat) ||
        (target === "documents" && activeView === "documents") ||
        (target === "agenda" && activeView === "agenda") ||
        (target === "tools" && body.classList.contains("celsius-modules-expanded"))
      );
      item.classList.toggle("active", active);
      if (active) item.setAttribute("aria-current", "page");
      else item.removeAttribute("aria-current");
    }
  }

  const observer = new MutationObserver(syncHomeState);
  for (const target of [shell, empty, stage]) {
    observer.observe(target, { attributes: true, attributeFilter: ["hidden"] });
  }
  observer.observe(document.getElementById("messages"), { childList: true });
  syncHomeState();

  function safeFocusInput(text) {
    if (typeof showView === "function") showView("chat");
    if (typeof text === "string") {
      // User chooses whether to submit; no write or execution occurs here.
      input.value = text;
      input.dispatchEvent(new Event("input", { bubbles: true }));
    }
    input.focus();
    syncHomeState();
  }

  function openLocalFiles() {
    if (typeof state !== "undefined" && state.documentsVisible) {
      showView("documents");
      const search = document.getElementById("knowledge-search-input");
      if (search) search.focus();
      syncHomeState();
      return;
    }
    if (typeof showToast === "function") {
      showToast("O módulo Documentos não está habilitado. Confira Ferramentas.");
    }
    body.classList.add("celsius-modules-expanded");
    document.getElementById("home-tools")?.setAttribute("aria-expanded", "true");
    syncHomeState();
  }

  function handleNav(destination) {
    switch (destination) {
      case "home":
        if (typeof resetConversation === "function") resetConversation();
        break;
      case "conversations":
        if (typeof showView === "function") showView("chat");
        document.getElementById("conversation-list")?.scrollIntoView({ block: "nearest" });
        break;
      case "documents":
        openLocalFiles();
        break;
      case "agenda":
        if (typeof state !== "undefined" && state.agendaVisible) {
          showView("agenda");
        } else {
          safeFocusInput("Quero criar uma tarefa: ");
        }
        break;
      case "tools": {
        const expanded = body.classList.toggle("celsius-modules-expanded");
        document.getElementById("home-tools")?.setAttribute("aria-expanded", String(expanded));
        break;
      }
      case "settings":
        if (typeof openSettingsDialog === "function") openSettingsDialog();
        break;
    }
    syncHomeState();
  }

  for (const item of items) {
    item.addEventListener("click", () => handleNav(item.dataset.homeDestination));
  }

  const handlers = {
    "open-file": () => document.getElementById("attach-button")?.click(),
    "organize-folder": () => safeFocusInput("Organize esta pasta (vou indicar os detalhes): "),
    "summarize": () => safeFocusInput("Resuma o texto ou documento que vou anexar: "),
    "create-task": () => safeFocusInput("Crie uma tarefa para mim: "),
    "search": openLocalFiles,
    "work": () => {
      if (typeof showView === "function") showView("chat");
      const toggle = document.getElementById("work-mode-toggle");
      if (toggle?.getAttribute("aria-pressed") !== "true") toggle?.click();
      input.focus();
    },
    "voice": () => document.getElementById("voice-input-button")?.click(),
    "shortcut": () => safeFocusInput(),
  };
  for (const button of actionButtons) {
    button.addEventListener("click", () => handlers[button.dataset.homeAction]?.());
  }
  // Work lives directly in the composer and is handled by app.js.
  const shortcutsToggle = document.getElementById("home-shortcuts-toggle");
  const shortcutsGrid = document.getElementById("home-shortcut-grid");
  function closeShortcuts() {
    if (!shortcutsGrid || !shortcutsToggle) return;
    shortcutsGrid.hidden = true;
    shortcutsToggle.setAttribute("aria-expanded", "false");
  }
  shortcutsToggle?.addEventListener("click", (event) => {
    event.stopPropagation();
    if (!shortcutsGrid) return;
    const expanded = shortcutsToggle.getAttribute("aria-expanded") !== "true";
    shortcutsToggle.setAttribute("aria-expanded", String(expanded));
    shortcutsGrid.hidden = !expanded;
  });
  document.addEventListener("pointerdown", (event) => {
    if (!shortcutsGrid?.hidden &&
        !shortcutsGrid.contains(event.target) &&
        !shortcutsToggle?.contains(event.target)) closeShortcuts();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !shortcutsGrid?.hidden) {
      closeShortcuts();
      shortcutsToggle?.focus();
    }
  });
  shortcutsGrid?.addEventListener("click", (event) => {
    if (event.target.closest("[data-home-action]")) closeShortcuts();
  });
  const optionsButton = document.getElementById("home-options-button");
  const optionsPanel = document.getElementById("celsius-composer-options");
  function closeOptions() {
    body.classList.remove("celsius-home-options-open");
    optionsButton?.setAttribute("aria-expanded", "false");
  }
  optionsButton?.addEventListener("click", () => {
    if (stage.hidden) {
      if (typeof showView === "function") showView("chat");
    }
    const expanded = body.classList.toggle("celsius-home-options-open");
    optionsButton.setAttribute("aria-expanded", String(expanded));
  });
  document.addEventListener("pointerdown", (event) => {
    if (body.classList.contains("celsius-home-options-open") &&
        !optionsButton?.contains(event.target) &&
        !optionsPanel?.contains(event.target)) {
      closeOptions();
    }
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeOptions();
  });

  // Secondary actions close the profile menu when their own panel opens.
  for (const id of ["settings-btn", "notification-bell"]) {
    document.getElementById(id)?.addEventListener("click", () => {
      const menu = document.getElementById("user-dropdown");
      if (menu) menu.hidden = true;
    });
  }


  document.addEventListener("keydown", (event) => {
    if (!shell.hidden && (event.ctrlKey || event.metaKey) &&
        event.key.toLowerCase() === "k" && !event.altKey) {
      event.preventDefault();
      safeFocusInput();
    }
  });

  window.addEventListener("resize", syncHomeState);
})();
