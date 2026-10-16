"""Valida barra de ações no Chrome, sem executar tarefas reais."""

import pytest

pytest_plugins = ("tests.test_web_appearance",)


@pytest.mark.integration
def test_assistant_action_bar_copy_share_and_feedback(appearance_page):
    page, errors, _ = appearance_page
    page.evaluate("""() => {
      state.conversationId = "convtest";
      window.__actions = {copied:"", shared:null, votes:[], retry:""};
      Object.defineProperty(navigator,"clipboard",{configurable:true, value:{
        writeText: async (content) => { window.__actions.copied = content; }
      }});
      Object.defineProperty(navigator,"share",{configurable:true, value:
        async (data) => { window.__actions.shared = data; }
      });
      api = async (path, options) => {
        if (path.includes("/feedback")) {
          window.__actions.votes.push({path, rating:options.json.rating});
          return {ok:true};
        }
        throw new Error("Rota inesperada " + path);
      };
      createMessage("user", "Me diga sobre o projeto.");
      createMessage("assistant", "Uma resposta simples.",[], {
        messageId:"resp123", conversationId:"convtest",rating:null
      });
    }""")
    reply = page.locator(".message.assistant").last
    bar = reply.locator(".message-actions")
    assert bar.locator("button").count() == 6
    assert all(btn.get_attribute("aria-label") for btn in bar.locator("button").all())
    assert page.locator(".message.user .message-actions").count() == 0
    bar.locator('[data-message-action="copy"]').click()
    page.wait_for_function("window.__actions.copied === 'Uma resposta simples.'")
    bar.locator('[data-message-action="share"]').click()
    page.wait_for_function("window.__actions.shared?.text === 'Uma resposta simples.'")
    assert page.evaluate("window.__actions.shared.title") == "Resposta do Celsius"

    bar.locator('[data-message-action="up"]').click()
    page.wait_for_function("window.__actions.votes.length === 1")
    assert bar.locator('[data-message-action="up"]').get_attribute("aria-pressed") == "true"
    bar.locator('[data-message-action="down"]').click()
    page.wait_for_function("window.__actions.votes.length === 2")
    assert bar.locator('[data-message-action="down"]').get_attribute("aria-pressed") == "true"
    assert bar.locator('[data-message-action="up"]').get_attribute("aria-pressed") == "false"
    bar.locator('[data-message-action="down"]').click()
    page.wait_for_function("window.__actions.votes.length === 3")
    assert page.evaluate("window.__actions.votes.map(v=>v.rating)") == ["up", "down", None]
    assert not errors


@pytest.mark.integration
def test_response_retry_requires_confirmation_and_reuses_latest_question(appearance_page):
    page, errors, _ = appearance_page
    page.evaluate("""() => {
      state.conversationId = "convtest";
      window.__retryCalls = [];
      sendMessage = async () => { window.__retryCalls.push(elements.input.value); };
      window.confirm = () => false;
      createMessage("user","Qual a previsão?");
      createMessage("assistant","Sem conexão",[],{messageId:"r1",conversationId:"convtest"});
    }""")
    reply = page.locator(".message.assistant").last
    reply.locator('[data-message-action="retry"]').click()
    assert page.evaluate("window.__retryCalls") == []
    page.evaluate("window.confirm = () => true")
    reply.locator('[data-message-action="retry"]').click()
    page.wait_for_function("window.__retryCalls.length === 1")
    assert page.evaluate("window.__retryCalls[0]") == "Qual a previsão?"
    assert not errors


@pytest.mark.integration
def test_manual_read_aloud_works_without_global_voice_toggle(appearance_page):
    page, errors, _ = appearance_page
    page.evaluate("""() => {
      state.voiceEnabled = false;
      state.conversationId = "convtest";
      window.__readRequests = [];
      apiBinary = async (_path, options) => {
        window.__readRequests.push(options.json.text);
        return new Blob(["fake-wav"],{type:"audio/wav"});
      };
      window.Audio = class {
        constructor(url){ this.src = url; }
        play() { setTimeout(() => this.onended?.(),50); return Promise.resolve(); }
        pause() {}
      };
      createMessage("assistant","Olá, sou o Celsius.",[], {
        messageId:"r3", conversationId:"convtest"
      });
    }""")
    reply = page.locator(".message.assistant").last
    control = reply.locator('[data-message-action="listen"]')
    control.click()
    page.wait_for_function("window.__readRequests.length === 1")
    assert page.evaluate("window.__readRequests[0]") == "Olá, sou o Celsius."
    page.wait_for_function("""() =>
      document.querySelector('.message.assistant:last-of-type [data-message-action="listen"]')
        ?.getAttribute('aria-pressed') === 'false'""")
    assert not errors


@pytest.mark.integration
def test_long_manual_read_starts_with_short_phrase_and_prefetches_while_playing(appearance_page):
    page, errors, _ = appearance_page
    page.evaluate("""() => {
      state.voiceEnabled = false;
      window.__spokenParts = [];
      window.__playedAudios = [];
      const sentence = "O Celsius pode melhorar a comunicação com clientes e ajudar as empresas a trabalhar melhor. ";
      window.__longAnswer = sentence.repeat(7);
      apiBinary = async (_path, options) => {
        window.__spokenParts.push(options.json.text);
        return new Blob(["dummy wav"],{type:"audio/wav"});
      };
      window.Audio = class {
        constructor(url) { this.src = url; window.__playedAudios.push(this); }
        play() { return Promise.resolve(); }
        pause() {}
      };
      createMessage("assistant",window.__longAnswer,[],{messageId:"audio-long"});
    }""")
    btn = page.locator(".message.assistant").last.locator('[data-message-action="listen"]')
    btn.click()
    page.wait_for_function("window.__playedAudios.length === 1 && window.__spokenParts.length >= 2")
    first = page.evaluate("window.__spokenParts[0]")
    assert len(first) <= 135
    assert first.endswith((".", ",", "!", "?"))
    assert btn.get_attribute("data-audio-state") == "playing"
    assert page.evaluate("window.__spokenParts.length") >= 2
    # Stop abandons queued chunks, no unnecessary continued playback.
    btn.click()
    assert btn.get_attribute("aria-pressed") == "false"
    assert btn.get_attribute("data-audio-state") is None
    assert not errors
