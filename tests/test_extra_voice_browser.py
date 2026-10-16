"""Integração no seletor web das 14 vozes locais."""

from dataclasses import asdict
import pytest
from core.tts import TTS_VOICE_PROFILES
from tests.test_web_appearance import appearance_page as appearance_page


@pytest.mark.integration
def test_new_local_voices_visible_and_switchable(appearance_page):
    page, _, _ = appearance_page
    profiles = [{**asdict(p), "available": not p.experimental} for p in TTS_VOICE_PROFILES]
    page.evaluate(
        """profiles => {
            populateVoiceProfiles(profiles, {profile: 'kokoro_pm_alex', voice: 'pm_alex'});
            elements.settingsDialog.showModal();
        }""",
        profiles,
    )
    combo = page.locator("#settings-voice-profile")
    assert combo.locator("option[data-provider='supertonic3']").count() == 10
    assert combo.locator("option[data-provider='chatterbox-v3']").count() == 1
    assert combo.locator("option[data-provider='kokoro-onnx']").count() == 3
    assert combo.input_value() == "kokoro_pm_alex"

    combo.select_option("supertonic3_f4")
    assert page.locator("#settings-voice").input_value() == "F4"
    assert page.locator("#settings-voice-pitch").is_enabled()
    assert page.locator("#settings-voice-rate").is_enabled()

    combo.select_option("chatterbox_v3_pt")
    assert page.locator("#settings-voice").input_value() == "v3_pt"
    assert page.locator("#settings-voice-rate").is_enabled()
    assert page.locator("#settings-voice-pitch").is_enabled()
    assert "55 s" in page.locator("#settings-voice-description").inner_text()
    combo.select_option("kokoro_pm_alex")
    assert page.locator("#settings-voice").input_value() == "pm_alex"


@pytest.mark.integration
def test_voice_preview_sends_live_unsaved_adjustments(appearance_page):
    import io
    import wave

    page, _, _ = appearance_page
    profiles = [{**asdict(p), "available": not p.experimental} for p in TTS_VOICE_PROFILES]
    page.evaluate(
        """profiles => {
            populateVoiceProfiles(profiles, {profile: 'supertonic3_m3', voice: 'M3'});
            elements.settingsDialog.showModal();
        }""",
        profiles,
    )
    page.locator("#settings-voice-profile").select_option("supertonic3_m3")
    page.locator("#settings-voice-rate").fill("+30%")
    page.locator("#settings-voice-pitch").fill("+2st")
    page.locator("#settings-voice-volume").fill("-40%")
    received = []
    data = io.BytesIO()
    with wave.open(data, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(44100)
        wav.writeframes(b"\\x00\\x00" * 4410)

    def fulfill(route):
        received.append(route.request.post_data_json)
        route.fulfill(status=200, body=data.getvalue(), content_type="audio/wav")

    page.route("**/api/v1/voice/synthesize", fulfill)
    page.locator("#settings-voice-preview").click()
    page.wait_for_timeout(400)
    assert received
    assert {name: received[0][name] for name in ("profile", "rate", "pitch", "volume")} == {
        "profile": "supertonic3_m3",
        "rate": "+30%",
        "pitch": "+2st",
        "volume": "-40%",
    }
