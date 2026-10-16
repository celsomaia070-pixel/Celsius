"""Seleção e prévia no navegador real, com áudio e API sintéticos."""

from dataclasses import asdict

import pytest

from core.tts import TTS_VOICE_PROFILES
from tests.test_kokoro_tts import wav_bytes
from tests.test_web_appearance import appearance_page as appearance_page


@pytest.mark.integration
def test_voice_preview_selection_and_stop(appearance_page):
    page, _, _ = appearance_page
    profiles = [{**asdict(p), "available": not p.experimental} for p in TTS_VOICE_PROFILES]
    requests = []

    def synthesize(route):
        requests.append(route.request.post_data_json)
        route.fulfill(body=wav_bytes(), content_type="audio/wav")

    page.route("**/api/v1/voice/synthesize", synthesize)
    page.evaluate(
        """profiles => {
      window.Audio = class {
        constructor(src) { this.src = src; }
        async play() { window.previewPlayed = true; }
        pause() { window.previewPaused = true; }
      };
      populateVoiceProfiles(profiles, { profile: 'natural_male_br' });
      elements.settingsDialog.showModal();
    }""",
        profiles,
    )
    select = page.locator("#settings-voice-profile")
    select.select_option("kokoro_pf_dora")
    assert page.locator("#settings-voice").input_value() == "pf_dora"
    assert page.locator("#settings-voice-pitch").is_disabled()
    assert page.locator("#settings-voice option:enabled").count() == 3
    page.locator("#settings-voice-preview").click()
    page.wait_for_function("window.previewPlayed === true")
    assert requests[0]["profile"] == "kokoro_pf_dora"
    assert page.locator("#settings-voice-preview-status").inner_text() == "Reproduzindo prévia"
    page.locator("#settings-voice-preview").click()
    assert page.evaluate("window.previewPaused")
    assert page.locator("#settings-voice-preview-status").inner_text() == "Prévia interrompida."
    select.select_option("natural_male_br")
    assert page.locator("#settings-voice").input_value() == "pt-BR-AntonioNeural"
    assert page.locator("#settings-voice-pitch").is_enabled()
    page.keyboard.press("Escape")
    assert len(requests) == 1, "Trocar o perfil não deve sintetizar ou salvar automaticamente"
