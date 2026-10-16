"""Testes reais de integridade da reprodução de respostas Web."""

import pytest

pytest_plugins = ("tests.test_web_appearance",)


@pytest.mark.integration
def test_auto_voice_recovers_suffix_missing_from_websocket_stream(appearance_page):
    page, errors, _ = appearance_page
    result = page.evaluate("""async () => {
      stopSpeech();
      state.voiceEnabled = true;
      state.busy = true;
      state.conversationId = "voice_integrity_test";
      state.streamingText = "";
      state.speechBuffer = "";
      state.speechReceivedText = "";
      state.speechReceivedChunks = false;
      state.streamMessage = createMessage("assistant");
      window.__spokenSegments = [];
      apiBinary = async (path, options) => {
        if (path !== "/voice/synthesize") throw new Error(path);
        window.__spokenSegments.push(options.json.text);
        return new Blob(["wav"],{type:"audio/wav"});
      };
      playSpeechBlob = async () => {
        state.speechPendingPlayback = Math.max(0, state.speechPendingPlayback - 1);
      };
      const first = "O Celsius processa a mensagem e transmite a primeira parte completa. ";
      const second = "Esta segunda frase não foi enviada pelo WebSocket, mas está na resposta final. ";
      const last = "A última frase precisa ser lida até o seu ponto final.";
      const whole = first + second + last;
      appendStream(first);
      finishStream(whole, "completed");
      await state.speechSynthesisChain;
      await state.speechPlaybackChain;
      return {spoken:window.__spokenSegments, whole, received:state.speechReceivedText, content:state.streamingText};
    }""")
    assert len(result["spoken"]) >= 2
    assert result["content"] == result["whole"]
    # A frase ausente durante o streaming aparece na reprodução.
    assert any("Esta segunda frase não foi enviada" in s for s in result["spoken"])
    assert any("A última frase precisa ser lida" in s for s in result["spoken"])
    spoken = " ".join(result["spoken"])
    assert spoken.replace("  ", " ").strip() == result["whole"].strip()
    assert not errors


@pytest.mark.integration
def test_manually_read_answer_over_old_12000_character_limit_is_complete(appearance_page):
    page, errors, _ = appearance_page
    page.evaluate("""() => {
      stopSpeech();
      state.voiceEnabled = false;
      window.__manualSpoken = [];
      window.__manualAnswer = ("Esta frase longa testa a reprodução integral do assistente Celsius. ").repeat(215)
        + "A frase de encerramento absolutamente exclusiva foi pronunciada por último.";
      apiBinary = async (_path, options) => {
        window.__manualSpoken.push(options.json.text);
        return new Blob(["wav"],{type:"audio/wav"});
      };
      window.Audio = class {
        constructor(url) { this.src = url; }
        play() { queueMicrotask(() => this.onended?.()); return Promise.resolve(); }
        pause() {}
      };
      createMessage("assistant", window.__manualAnswer, [], {messageId: "long-audio"});
    }""")
    assert page.evaluate("window.__manualAnswer.length") > 12000
    button = page.locator(".message.assistant").last.locator('[data-message-action="listen"]')
    button.click()
    page.wait_for_function(
        """() =>
        window.__manualSpoken.some(s => s.includes("absolutamente exclusiva"))""",
        timeout=20000,
    )
    page.wait_for_function(
        """() =>
        document.querySelector(".message.assistant:last-of-type [data-message-action='listen']")
          ?.getAttribute("aria-pressed") === "false" """,
        timeout=20000,
    )
    spoken = page.evaluate("window.__manualSpoken.join(' ')")
    assert "A frase de encerramento absolutamente exclusiva foi pronunciada por último." in spoken
    assert len(spoken) > 12000
    assert not errors
