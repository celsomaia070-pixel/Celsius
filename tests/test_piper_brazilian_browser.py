"""Chrome check: Piper BR Cadu/Faber available without changing selected voice."""

from dataclasses import asdict
import pytest
from core.tts import TTS_VOICE_PROFILES

pytest_plugins = ("tests.test_web_appearance",)


@pytest.mark.integration
def test_piper_profiles_in_voice_dropdown(appearance_page):
    page, errors, _ = appearance_page
    profiles = [{**asdict(p), "available": not p.experimental} for p in TTS_VOICE_PROFILES]
    page.evaluate(
        """profiles => {
      populateVoiceProfiles(profiles, {provider:"supertonic3", profile:"supertonic3_f2", voice:"F2"});
      elements.settingsDialog.showModal();
    }""",
        profiles,
    )
    select = page.locator("#settings-voice-profile")
    assert select.input_value() == "supertonic3_f2"
    options = select.locator('option[data-provider="piper"]')
    assert options.count() == 4  # placeholder experimental + Cadu/Faber/Jeff
    assert select.locator('option[value="piper_br_cadu"]').is_enabled()
    assert select.locator('option[value="piper_br_faber"]').is_enabled()
    assert select.locator('option[value="piper_br_jeff"]').is_enabled()
    select.select_option("piper_br_cadu")
    assert page.locator("#settings-voice").input_value() == "cadu"
    assert page.locator("#settings-voice-pitch").is_disabled()
    assert page.locator("#settings-voice-rate").is_enabled()
    select.select_option("piper_br_faber")
    assert page.locator("#settings-voice").input_value() == "faber"
    select.select_option("piper_br_jeff")
    assert page.locator("#settings-voice").input_value() == "jeff"
    select.select_option("supertonic3_f2")
    assert page.locator("#settings-voice").input_value() == "F2"
    assert not errors
