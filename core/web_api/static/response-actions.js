/* Barra de ações por resposta do Celsius: nenhuma ação externa sem clique. */
(() => {
  "use strict";
  const icons = {
    copy: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/></svg>',
    share: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 16V3m-5 5 5-5 5 5"/><path d="M4 13v5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5"/></svg>',
    listen: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M11 5 6 9H3v6h3l5 4V5ZM15 9a4 4 0 0 1 0 6m3-9a8 8 0 0 1 0 12"/></svg>',
    retry: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 7v5h-5M4 17v-5h5"/><path d="M5.8 9a7 7 0 0 1 12.6-2L20 12M4 12l1.6 5a7 7 0 0 0 12.6-2"/></svg>',
    up: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 10v11H4a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2h3ZM7 10l5-7a2 2 0 0 1 3 2l-1 5h5a2 2 0 0 1 2 2l-1 8a2 2 0 0 1-2 2H7"/></svg>',
    down: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 14V3H4a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h3ZM7 14l5 7a2 2 0 0 0 3-2l-1-5h5a2 2 0 0 0 2-2l-1-8a2 2 0 0 0-2-2H7"/></svg>',
  };
  let reading = null;

  function text(view) {
    return String(view.rawContent || view.body?.innerText || "").trim();
  }

  function notify(message, kind) {
    if (typeof showToast === "function") showToast(message, kind);
  }

  async function copyAnswer(view, feedback = true) {
    const answer = text(view);
    if (!answer) return false;
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(answer);
      } else {
        const temp = document.createElement("textarea");
        temp.value = answer;
        temp.style.position = "fixed";
        temp.style.opacity = "0";
        document.body.append(temp);
        temp.select();
        const copied = document.execCommand("copy");
        temp.remove();
        if (!copied) throw new Error("Sem acesso ao copiar.");
      }
      if (feedback) notify("Resposta copiada.", "success");
      return true;
    } catch (_error) {
      notify("O navegador não permitiu copiar. Selecione o texto manualmente.", "error");
      return false;
    }
  }

  async function shareAnswer(view) {
    const answer = text(view);
    if (!answer) return;
    // Compartilha somente o texto escolhido, nunca um link autenticado da conversa.
    if (navigator.share) {
      try {
        await navigator.share({ title: "Resposta do Celsius", text: answer });
        notify("Compartilhamento aberto.", "success");
      } catch (error) {
        if (error.name !== "AbortError") notify("Não foi possível compartilhar.", "error");
      }
      return;
    }
    if (await copyAnswer(view, false)) notify("Resposta copiada. Cole no aplicativo em que deseja compartilhar.", "success");
  }

  function stopReading() {
    const active = reading;
    if (!active) return;
    reading = null;
    if (typeof stopJarvisOutputMeter === "function") stopJarvisOutputMeter();
    if (state.voiceInputBargeIn && typeof cancelVoiceInput === "function") cancelVoiceInput();
    active.controller.abort();
    active.audio?.pause();
    if (active.audio) active.audio.src = "";
    if (active.url) URL.revokeObjectURL(active.url);
    active.finish?.();
    if (active.button) delete active.button.dataset.audioState;
    active.button?.setAttribute("aria-pressed", "false");
    active.button?.setAttribute("title", "Ler resposta em voz alta");
    active.button?.setAttribute("aria-label", "Ler resposta em voz alta");
    if (typeof setJarvisMode === "function" && !state.busy) setJarvisMode("idle");
  }

  function spokenContent(answer) {
    return answer.replace(/```[\s\S]*?```/g, " Código omitido. ")
      .replace(/!\[([^\]]*)\]\([^)]+\)/g, "$1")
      .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
      .replace(/https?:\/\/\S+/g, " link ")
      .replace(/[#*_`>|]/g, " ")
      .replace(/\s+/g, " ").trim();
  }

  function speechParts(source, firstLimit = 125, restLimit = 250) {
    const parts = [];
    let remaining = String(source || "").trim();
    let limit = firstLimit;
    while (remaining) {
      if (remaining.length <= limit) {
        parts.push(remaining);
        break;
      }
      // Começar por uma oração curta. Nunca cortar letras no meio da palavra.
      const prefix = remaining.slice(0, limit + 1);
      const punctuation = [...prefix.matchAll(/[.!?;:](?=\s)/g)]
        .map(match => match.index + 1)
        .filter(index => index >= Math.max(40, Math.floor(limit * .35)));
      let split = punctuation.length ? punctuation[punctuation.length - 1] : 0;
      if (!split) split = remaining.lastIndexOf(" ", limit + 1);
      if (split <= 0) {
        split = remaining.indexOf(" ", limit);
        if (split < 0) { parts.push(remaining); break; }
      }
      let part = remaining.slice(0, split).trim();
      // A pontuação no fim do trecho ajuda o TTS a terminar a sílaba inteira.
      if (!/[.!?;:,]$/.test(part)) part += ",";
      parts.push(part);
      remaining = remaining.slice(split).trimStart();
      limit = restLimit;
    }
    return parts.filter(Boolean);
  }

  async function listen(view, button) {
    if (reading?.view === view) { stopReading(); return; }
    stopReading();
    stopSpeech(); // Não tocar a leitura automática e a manual ao mesmo tempo.
    const answer = spokenContent(text(view));
    if (!answer) return;
    if (answer.length > 60000) {
      notify("Resposta extensa demais para leitura contínua. Peça ao Celsius para dividi-la em partes.", "error");
      return;
    }
    const active = { view, button, controller: new AbortController(), audio: null, url: "", finish: null };
    reading = active;
    if (typeof syncJarvisConversation === "function") syncJarvisConversation();
    button.setAttribute("aria-pressed", "true");
    button.dataset.audioState = "loading";
    button.setAttribute("title", "Preparando áudio local... Clique para cancelar");
    button.setAttribute("aria-label", "Parar leitura");
    try {
      const parts = speechParts(answer);
      const fetchAudio = (part) => apiBinary("/voice/synthesize", {
        method: "POST", signal: active.controller.signal, json: { text: part },
      }).then(blob => ({blob}), error => ({error}));
      // Primeiro trecho breve (~125 caracteres): a fala começa antes.
      // Enquanto o navegador reproduz um trecho, o servidor prepara o próximo.
      let pending = fetchAudio(parts[0]);
      for (let index = 0; index < parts.length; index += 1) {
        if (reading !== active) break;
        const result = await pending;
        if (result.error) throw result.error;
        if (reading !== active) break;
        pending = index + 1 < parts.length ? fetchAudio(parts[index + 1]) : null;
        active.url = URL.createObjectURL(result.blob);
        active.audio = new Audio(active.url);
        button.dataset.audioState = "playing";
        if (typeof setJarvisMode === "function") setJarvisMode("speaking");
        if (typeof startJarvisOutputMeter === "function") startJarvisOutputMeter(active.audio);
        await new Promise((resolve, reject) => {
          active.finish = resolve;
          active.audio.onended = resolve;
          active.audio.onerror = () => reject(new Error("Áudio indisponível."));
          active.audio.play().catch(reject);
        });
        if (active.url) URL.revokeObjectURL(active.url);
        active.url = "";
        active.audio = null;
        active.finish = null;
      }
    } catch (error) {
      if (reading === active && error.name !== "AbortError") {
        notify("Não foi possível ler a resposta: " + (error.message || error), "error");
      }
    } finally {
      if (reading === active) stopReading();
    }
  }

  async function resolveMessageId(view) {
    if (view.messageId) return view.messageId;
    const conversationId = view.conversationId || state.conversationId;
    if (!conversationId || conversationId !== state.conversationId) return "";
    const data = await api("/chat/conversations/" + encodeURIComponent(conversationId));
    const match = [...(data.conversation?.messages || [])].reverse().find(
      (item) => item.role === "assistant" && item.content === text(view)
    );
    if (match) view.messageId = match.id;
    return view.messageId || "";
  }

  function updateRating(view) {
    for (const name of ["up", "down"]) {
      const btn = view.actions?.querySelector('[data-message-action="' + name + '"]');
      if (!btn) continue;
      const selected = view.rating === name;
      btn.setAttribute("aria-pressed", String(selected));
      btn.title = selected ? "Retirar avaliação" : name === "up" ? "Boa resposta" : "Resposta ruim";
    }
  }

  async function rate(view, rating) {
    if (view.ratingBusy) return;
    view.ratingBusy = true;
    try {
      const id = await resolveMessageId(view);
      const conversationId = view.conversationId || state.conversationId;
      if (!id || !conversationId) {
        notify("Aguarde a resposta ser salva no histórico para avaliá-la.", "error"); return;
      }
      const workspace = view.workspace === "education" ? "education" : "business";
      const next = view.rating === rating ? null : rating;
      await api("/chat/conversations/" + encodeURIComponent(conversationId)
        + "/messages/" + encodeURIComponent(id) + "/feedback?workspace=" + workspace, {
        method: "POST", json: { rating: next },
      });
      view.rating = next;
      updateRating(view);
      notify(next ? "Avaliação registrada neste computador." : "Avaliação retirada.", "success");
    } catch (error) {
      notify("Avaliação: " + (error.message || error), "error");
    } finally { view.ratingBusy = false; }
  }

  function tryAgain(view) {
    if (state.busy) { notify("Espere a resposta atual terminar.", "error"); return; }
    const last = elements.messages.querySelector(".message.assistant:last-of-type");
    if (last !== view.article) {
      notify("Para tentar novamente, use a última resposta da conversa."); return;
    }
    const previous = view.article.previousElementSibling;
    if (!previous?.classList.contains("user")) {
      notify("Não foi possível identificar a pergunta anterior.", "error"); return;
    }
    if (previous.querySelector(".message-attachments")) {
      notify("Esta pergunta tinha anexos. Reenvie os arquivos para tentar novamente.", "error"); return;
    }
    const question = previous.querySelector(".message-content")?.innerText?.trim() || "";
    if (!question) return;
    if (!window.confirm(
      "Isso enviará novamente a pergunta como uma nova mensagem. " +
      "Se ela solicitar ações (estoque, agenda, arquivos etc.), essas ações poderão ocorrer novamente. Continuar?"
    )) return;
    elements.input.value = question;
    autoResizeInput();
    sendMessage();
  }

  function actionButton(name, label, callback, pressed = null) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "message-action-button";
    button.dataset.messageAction = name;
    button.title = label;
    button.setAttribute("aria-label", label);
    if (pressed !== null) button.setAttribute("aria-pressed", String(pressed));
    button.innerHTML = icons[name];
    button.addEventListener("click", callback);
    return button;
  }

  function attach(view, content, options = {}) {
    if (!view || view.role !== "assistant") return;
    view.rawContent = String(content || "");
    if (options.messageId) view.messageId = options.messageId;
    if (options.conversationId) view.conversationId = options.conversationId;
    if (Object.prototype.hasOwnProperty.call(options, "rating")) view.rating = options.rating;
    if (!view.rawContent.trim()) return;
    if (view.actions) { updateRating(view); return; }
    const bar = document.createElement("div");
    bar.className = "message-actions";
    bar.setAttribute("role", "group");
    bar.setAttribute("aria-label", "Ações da resposta do Celsius");
    view.actions = bar;
    bar.append(
      actionButton("copy", "Copiar resposta", () => copyAnswer(view)),
      actionButton("share", "Compartilhar resposta", () => shareAnswer(view)),
      actionButton("listen", "Ler resposta em voz alta", (event) => listen(view, event.currentTarget), false),
      actionButton("retry", "Tentar novamente", () => tryAgain(view)),
      actionButton("up", "Boa resposta", () => rate(view, "up"), false),
      actionButton("down", "Resposta ruim", () => rate(view, "down"), false),
    );
    view.column.append(bar);
    updateRating(view);
  }

  window.CelsiusResponseActions = { attach, stopReading, activeAudio: () => reading?.audio || null, isReading: () => !!reading };
})();
