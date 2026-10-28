"""Orb web em Chrome com API e áudio sintéticos, sem acessar o microfone real."""

from pathlib import Path

import pytest

pytest_plugins = ("tests.test_web_appearance",)


@pytest.fixture
def orb_page(appearance_page):
    page, errors, _ = appearance_page
    # O bootstrap da fixture tem uma conta sintética sem sessão.
    page.wait_for_timeout(400)
    page.evaluate("""() => {
      showAppScreen(); resetConversation();
      // Estes casos isolam o visual; os casos de conversa restauram a ativação completa.
      window.__enableJarvis = setJarvisEnabled;
      setJarvisEnabled = enabled => window.__enableJarvis(enabled, {listen:false});
      window.__micCalls = 0;
      window.__apiPaths = [];
      api = async (path) => {
        window.__apiPaths.push(path);
        if (path === '/voice') return {requires_internet:false,jarvis:{default_enabled:true}};
        return {items:[],enabled:false};
      };
      Object.defineProperty(navigator, 'mediaDevices', {configurable:true, value:{
        getUserMedia: async () => { window.__micCalls++; throw new Error('Permissão de teste negada'); }
      }});
    }""")
    yield page
    assert not errors


@pytest.mark.integration
@pytest.mark.parametrize("width", [390, 1440])
def test_orb_explicit_activation_controls_and_viewport(orb_page, tmp_path, width):
    page = orb_page
    page.set_viewport_size({"width": width, "height": 900})
    page.evaluate("""async () => {
      localStorage.setItem('celsius-jarvis-enabled','true');
      await loadVoiceCapabilities();
    }""")
    assert page.locator("#jarvis-visual").is_hidden()
    page.evaluate("setJarvisEnabled(true)")
    page.wait_for_function("state.jarvisRenderer.stats().draws > 0")
    assert page.locator("#jarvis-visual").is_visible()
    assert page.evaluate("window.__micCalls") == 0
    assert not page.evaluate("state.voiceEnabled")
    assert page.locator("#jarvis-status").inner_text() == "Pronto para conversar"
    page.locator("#jarvis-speaker").click()
    assert page.evaluate("state.voiceEnabled")
    page.locator("#jarvis-speaker").click()
    page.evaluate("""() => {
      createMessage('user', 'Como o Celsius pode ajudar?');
      createMessage('assistant', 'Posso organizar informações e preparar documentos.');
    }""")
    page.wait_for_selector("body:not(.celsius-home)")
    assert page.locator("#jarvis-visual").evaluate("n => n.parentElement.id") == "chat-stage"
    assert (
        page.locator("#jarvis-visual").evaluate("n => getComputedStyle(n).pointerEvents") == "none"
    )
    assert (
        page.locator("#jarvis-visual").evaluate("n => getComputedStyle(n).position") == "absolute"
    )
    assert (
        page.locator("#messages").evaluate("n => getComputedStyle(n).backgroundColor")
        == "rgba(0, 0, 0, 0)"
    )
    bounds = page.locator("#jarvis-canvas").bounding_box()
    assert bounds["x"] >= 0 and bounds["y"] >= 0
    assert bounds["x"] + bounds["width"] <= width
    assert bounds["y"] + bounds["height"] <= 900
    assert abs(bounds["width"] - bounds["height"]) < 1
    page.mouse.move(bounds["x"] + bounds["width"] * 0.7, bounds["y"] + bounds["height"] * 0.5)
    page.wait_for_function("state.jarvisRenderer.stats().cursorInfluence > 0")
    assert page.locator("#jarvis-visual button").count() == 0
    page.locator(".message-content").first.evaluate("""node => {
      const range = document.createRange(); range.selectNodeContents(node);
      getSelection().removeAllRanges(); getSelection().addRange(range);
    }""")
    assert page.evaluate("getSelection().toString()") == "Como o Celsius pode ajudar?"
    page.evaluate("getSelection().removeAllRanges()")
    page.screenshot(path=str(tmp_path / f"jarvis-orb-{width}.png"), animations="disabled")
    if width == 1440:
        page.evaluate("setTheme('dark')")
        page.screenshot(path=str(tmp_path / "jarvis-orb-dark.png"), animations="disabled")
    page.locator("#jarvis-close").click()
    assert page.locator("#jarvis-visual").is_hidden()
    assert not page.evaluate("state.jarvisRenderer.stats().running")
    count = page.evaluate("state.jarvisRenderer.stats().draws")
    page.wait_for_timeout(150)
    assert page.evaluate("state.jarvisRenderer.stats().draws") == count
    assert page.evaluate("window.__micCalls") == 0


@pytest.mark.integration
def test_orb_permission_denial_and_invisible_page_stop_animation(orb_page):
    page = orb_page
    page.evaluate("setJarvisEnabled(true)")
    page.locator("#jarvis-microphone").click()
    page.wait_for_function("window.__micCalls === 1 && !state.voiceInputRequestPending")
    assert not page.evaluate("state.voiceInputRecording")
    assert page.locator("#jarvis-visual").get_attribute("data-state") == "error"
    page.evaluate("""() => {
      Object.defineProperty(document,'hidden',{configurable:true,value:true});
      document.dispatchEvent(new Event('visibilitychange'));
    }""")
    assert not page.evaluate("state.jarvisRenderer.stats().running")
    count = page.evaluate("state.jarvisRenderer.stats().draws")
    page.wait_for_timeout(150)
    assert page.evaluate("state.jarvisRenderer.stats().draws") == count
    page.evaluate("""() => {
      Object.defineProperty(document,'hidden',{configurable:true,value:false});
      document.dispatchEvent(new Event('visibilitychange'));
    }""")
    page.wait_for_function(f"state.jarvisRenderer.stats().draws > {count}")
    page.emulate_media(reduced_motion="reduce")
    page.wait_for_function("!state.jarvisRenderer.stats().running")
    count = page.evaluate("state.jarvisRenderer.stats().draws")
    page.wait_for_timeout(150)
    assert page.evaluate("state.jarvisRenderer.stats().draws") == count


@pytest.mark.integration
def test_closing_during_microphone_permission_discards_late_stream(orb_page):
    page = orb_page
    page.evaluate("""() => {
      window.__stops = 0;
      navigator.mediaDevices.getUserMedia = () => new Promise(resolve => window.__allowMic = resolve);
    }""")
    page.evaluate("setJarvisEnabled(true)")
    page.locator("#jarvis-microphone").click()
    page.wait_for_function("state.voiceInputRequestPending")
    page.locator("#jarvis-close").click()
    page.evaluate("window.__allowMic({getTracks:()=>[{stop:()=>window.__stops++}]})")
    page.wait_for_function("window.__stops === 1")
    assert not page.evaluate("state.voiceInputRecording || state.voiceInputRequestPending")
    assert page.evaluate("state.voiceInputStream") is None
    assert "/voice/transcribe" not in page.evaluate("window.__apiPaths")


@pytest.mark.integration
def test_recording_amplitude_and_close_abort_transcription(orb_page):
    page = orb_page
    page.evaluate("""() => {
      window.__stops=0; window.__transcribeStarted=false; window.__aborted=false;
      navigator.mediaDevices.getUserMedia = async () => ({getTracks:()=>[{stop:()=>window.__stops++}]});
      window.AudioContext = class {
        state='running'; sampleRate=48000; destination={};
        createMediaStreamSource() { return {connect(){},disconnect(){}}; }
        createScriptProcessor() { return {connect(){},disconnect(){}}; }
        close() {return Promise.resolve();}
      };
      api = (path,options) => {
        if(path !== '/voice/transcribe') throw new Error('Envio de mensagem inesperado');
        window.__transcribeStarted=true;
        return new Promise((resolve,reject) => options.signal.addEventListener('abort',()=>{
          window.__aborted=true; reject(new DOMException('cancelado','AbortError'));
        }));
      };
    }""")
    page.evaluate("setJarvisEnabled(true)")
    page.evaluate("startVoiceInput({jarvis:true})")
    page.wait_for_function("state.voiceInputRecording")
    assert page.locator("#jarvis-status").inner_text() == "Ouvindo você"
    page.evaluate(
        "state.voiceInputProcessor.onaudioprocess({inputBuffer:{getChannelData:()=>new Float32Array(4096).fill(.08)}})"
    )
    assert page.evaluate("state.jarvisAudioLevel") > 0.5
    page.evaluate("void stopVoiceInput()")
    page.wait_for_function("window.__transcribeStarted")
    page.locator("#jarvis-close").click()
    page.wait_for_function("window.__aborted")
    assert page.evaluate("window.__stops") == 1
    assert not page.evaluate("state.voiceInputBusy || state.voiceInputRecording")
    assert page.locator("#jarvis-visual").is_hidden()


def test_orb_is_local_and_has_no_acquisition_or_network_side_effects():
    root = Path(__file__).resolve().parents[1] / "core/web_api/static"
    source = (root / "jarvis-orb.js").read_text(encoding="utf-8")
    assert "getUserMedia" not in source and "fetch(" not in source
    assert "visibilitychange" in source and "prefers-reduced-motion" in source


@pytest.mark.integration
def test_output_meter_observes_copy_without_muting_or_stopping_playback(orb_page):
    page = orb_page
    page.evaluate("setJarvisEnabled(true)")
    page.evaluate("createMessage('user', 'Conversa sintética')")
    page.wait_for_selector("body:not(.celsius-home)")
    result = page.evaluate("""() => {
      window.__meterClosed=0;
      window.__audioPaused=0;
      window.AudioContext = class {
        state='running'; destination={};
        createAnalyser() {return {fftSize:256, connect(){},getFloatTimeDomainData:data=>data.fill(.08)}}
        createGain() {return {gain:{value:1},connect(){}}}
        createMediaStreamSource() {return {connect(){}}}
        close() {window.__meterClosed++; return Promise.resolve()}
      };
      const audio = {paused:false, captureStream:()=>({getAudioTracks:()=>[{}]}),
                     pause:()=>window.__audioPaused++};
      state.currentAudio=audio;
      setJarvisMode('speaking');
      startJarvisOutputMeter(audio);
      return {level:jarvisAudioLevel(), analyser:!!state.jarvisOutputAnalyser};
    }""")
    assert result["analyser"] and result["level"] > 0.5
    page.locator("#jarvis-close").click()
    assert page.evaluate("window.__meterClosed") == 1
    assert page.evaluate("window.__audioPaused") == 0
    assert page.evaluate("state.jarvisOutputContext") is None


@pytest.mark.integration
def test_appearance_motion_preference_stops_canvas_loop(orb_page):
    page = orb_page
    page.evaluate("setJarvisEnabled(true)")
    page.wait_for_function("state.jarvisRenderer.stats().draws > 0")
    page.evaluate("document.body.dataset.reducedMotion='true'")
    page.wait_for_function("!state.jarvisRenderer.stats().running")
    count = page.evaluate("state.jarvisRenderer.stats().draws")
    page.wait_for_timeout(150)
    assert page.evaluate("state.jarvisRenderer.stats().draws") == count
    page.evaluate("document.body.dataset.reducedMotion='false'")
    page.wait_for_function(f"state.jarvisRenderer.stats().draws > {count}")


@pytest.mark.integration
def test_interrupt_uses_existing_chat_cancellation_and_preserves_access(orb_page):
    page = orb_page
    page.evaluate("setJarvisEnabled(true)")
    page.evaluate("""() => {
      window.__cancelled=0;
      state.busy=true;
      cancelResponse=async()=>{ window.__cancelled++; state.busy=false; updateSendState(); };
      updateSendState();
    }""")
    assert page.locator("#jarvis-status").inner_text() == "Processando"
    page.locator("#jarvis-interrupt").click()
    page.wait_for_function("window.__cancelled === 1")
    assert page.locator("#jarvis-interrupt").is_disabled()
    assert not page.evaluate("state.voiceInputRecording")


@pytest.mark.integration
def test_ambient_sound_drives_particles_without_recording_or_sending(orb_page):
    page = orb_page
    page.evaluate("""() => {
      window.__stops=0; window.__closed=0;
      navigator.mediaDevices.getUserMedia = async () => {
        window.__micCalls++;
        return {getTracks:()=>[{stop:()=>window.__stops++, addEventListener(){}}]};
      };
      window.AudioContext = class {
        state='running'; destination={};
        createAnalyser() {return {fftSize:256,connect(){},getFloatTimeDomainData:data=>data.fill(.08)}}
        createGain() {return {gain:{value:1},connect(){}}}
        createMediaStreamSource() {return {connect(){}}}
        close() {window.__closed++; return Promise.resolve()}
      };
    }""")
    page.evaluate("setJarvisEnabled(true)")
    assert page.evaluate("window.__micCalls") == 0
    page.locator("#jarvis-sound").click()
    page.wait_for_function("state.jarvisRenderer.stats().audioLevel > .5")
    assert page.locator("#jarvis-sound").get_attribute("aria-pressed") == "true"
    assert page.locator("#jarvis-interrupt").is_enabled()
    assert page.locator("#jarvis-status").inner_text() == "Reagindo ao som ambiente"
    assert not page.evaluate("state.voiceInputRecording")
    assert "/voice/transcribe" not in page.evaluate("window.__apiPaths")
    assert not page.evaluate("window.__apiPaths.some(p=>p.includes('message'))")
    page.evaluate("""() => {
      Object.defineProperty(document,'hidden',{configurable:true,value:true});
      document.dispatchEvent(new Event('visibilitychange'));
    }""")
    assert page.evaluate("window.__stops") == 1
    assert page.evaluate("window.__closed") == 1
    assert page.evaluate("state.jarvisAmbientStream") is None
    assert not page.evaluate("state.jarvisRenderer.stats().running")
    page.evaluate("""() => {
      Object.defineProperty(document,'hidden',{configurable:true,value:false});
      document.dispatchEvent(new Event('visibilitychange'));
    }""")
    page.locator("#jarvis-sound").click()
    page.wait_for_function("!!state.jarvisAmbientStream && !state.jarvisAmbientPending")
    page.locator("#jarvis-interrupt").click()
    assert page.evaluate("window.__stops") == 2
    assert page.evaluate("state.jarvisAmbientStream") is None
    assert page.locator("#jarvis-status").inner_text() == "Pronto para conversar"


@pytest.mark.integration
def test_ambient_late_permission_and_denial_do_not_leave_capture(orb_page):
    page = orb_page
    page.evaluate("""() => {
      window.__stops=0;
      navigator.mediaDevices.getUserMedia=()=>new Promise(resolve=>window.__allowAmbient=resolve);
    }""")
    page.evaluate("setJarvisEnabled(true)")
    page.locator("#jarvis-sound").click()
    page.wait_for_function("state.jarvisAmbientPending")
    page.locator("#jarvis-close").click()
    page.evaluate("window.__allowAmbient({getTracks:()=>[{stop:()=>window.__stops++}]})")
    page.wait_for_function("window.__stops === 1")
    assert page.evaluate("state.jarvisAmbientStream") is None
    assert not page.evaluate("state.jarvisAmbientPending")
    page.evaluate("setJarvisEnabled(true)")
    page.evaluate(
        "() => { navigator.mediaDevices.getUserMedia=async()=>{throw new Error('negado')}; }"
    )
    page.locator("#jarvis-sound").click()
    page.wait_for_function("!state.jarvisAmbientPending")
    assert page.evaluate("state.jarvisAmbientStream") is None
    assert page.locator("#jarvis-sound").get_attribute("aria-pressed") == "false"


@pytest.mark.integration
def test_background_is_disabled_when_opening_business_view(orb_page):
    page = orb_page
    page.evaluate("setJarvisEnabled(true)")
    page.evaluate("state.agendaVisible=true; showView('agenda')")
    assert page.locator("#jarvis-visual").is_hidden()
    assert page.locator("#jarvis-controls").is_hidden()
    assert not page.evaluate("state.jarvisRenderer.stats().running")


@pytest.mark.integration
def test_orb_strong_mouse_audio_and_distinct_listening_speaking_colors(orb_page, tmp_path):
    page = orb_page
    page.evaluate("setJarvisEnabled(true)")
    page.wait_for_function("state.jarvisRenderer.stats().draws > 0")
    bounds = page.locator("#jarvis-canvas").bounding_box()
    page.mouse.move(bounds["x"] + bounds["width"] * 0.65, bounds["y"] + bounds["height"] * 0.5)
    page.wait_for_function("state.jarvisRenderer.stats().displacement > 25")
    page.evaluate(
        "state.voiceInputRecording=true; state.jarvisAudioLevel=.8; setJarvisMode('listening')"
    )
    page.wait_for_function("state.jarvisRenderer.stats().radius > 133")
    assert page.evaluate("state.jarvisRenderer.stats().palette") == "listening"
    page.screenshot(path=str(tmp_path / "orb-listening.png"))
    page.evaluate("setJarvisMode('speaking')")
    page.wait_for_function("state.jarvisRenderer.stats().palette === 'speaking'")
    page.screenshot(path=str(tmp_path / "orb-speaking.png"))
    source = (Path(__file__).resolve().parents[1] / "core/web_api/static/jarvis-orb.js").read_text(
        encoding="utf-8"
    )
    assert "fillText(" not in source
    page.evaluate(
        "state.voiceInputRecording=false; state.jarvisAudioLevel=0; setJarvisMode('idle')"
    )


@pytest.mark.integration
def test_lake_waves_remain_with_orb_and_react_without_new_capture(orb_page, tmp_path):
    page = orb_page
    page.wait_for_function("window.CelsiusHomeWaves?.stats().draws > 1")
    waves = page.locator(".home-waves path").first
    before = waves.get_attribute("d")
    page.wait_for_function(
        "d => document.querySelector('.home-waves path').getAttribute('d') !== d", arg=before
    )
    page.evaluate("setJarvisEnabled(true)")
    assert page.locator(".home-waves").is_visible()
    assert page.locator(".home-waves").evaluate("n => getComputedStyle(n).visibility") == "visible"
    page.evaluate(
        "state.voiceInputRecording=true; state.jarvisAudioLevel=.8; setJarvisMode('listening')"
    )
    page.wait_for_function("CelsiusHomeWaves.stats().audioLevel > .6")
    assert page.evaluate("window.__micCalls") == 0
    page.screenshot(path=str(tmp_path / "lake-waves-voice.png"))
    page.evaluate(
        "state.voiceInputRecording=false; state.jarvisAudioLevel=0; setJarvisMode('idle')"
    )
    page.emulate_media(reduced_motion="reduce")
    page.wait_for_function("!CelsiusHomeWaves.stats().running")
    count = page.evaluate("CelsiusHomeWaves.stats().draws")
    page.wait_for_timeout(100)
    assert page.evaluate("CelsiusHomeWaves.stats().draws") == count
    page.emulate_media(reduced_motion="no-preference")
    page.wait_for_function("CelsiusHomeWaves.stats().running")
    page.evaluate("createMessage('user', 'Iniciar conversa')")
    page.wait_for_function("!CelsiusHomeWaves.stats().running")


@pytest.mark.integration
def test_lake_output_audio_works_without_activating_orb(orb_page):
    page = orb_page
    page.evaluate("""() => {
      window.__closed=0;
      window.AudioContext=class {
        state='running'; destination={};
        createAnalyser(){return {fftSize:256,connect(){},getFloatTimeDomainData:data=>data.fill(.08)}}
        createGain(){return {gain:{value:1},connect(){}}}
        createMediaStreamSource(){return {connect(){}}}
        close(){window.__closed++; return Promise.resolve()}
      };
      state.currentAudio={paused:false,captureStream:()=>({getAudioTracks:()=>[{}]})};
      startJarvisOutputMeter(state.currentAudio);
    }""")
    page.wait_for_function("CelsiusHomeWaves.stats().audioLevel > .5")
    assert not page.evaluate("state.jarvisEnabled")
    assert page.evaluate("window.__micCalls") == 0
    page.evaluate("createMessage('user', 'Iniciar conversa')")
    page.wait_for_function("state.jarvisOutputContext === null")
    assert page.evaluate("window.__closed") == 1


@pytest.mark.integration
def test_jarvis_meteor_hits_orb_and_stops_when_disabled(orb_page):
    page = orb_page
    page.evaluate("setJarvisEnabled(true)")
    page.wait_for_function("state.jarvisRenderer.stats().draws > 0")
    assert page.locator("#jarvis-sky-canvas").count() == 1
    assert page.evaluate("state.jarvisRenderer.launchMeteor(true)")
    page.wait_for_function("state.jarvisRenderer.stats().impacts > 0", timeout=6000)
    stats = page.evaluate("state.jarvisRenderer.stats()")
    assert stats["meteorsSpawned"] >= 1
    assert stats["impacts"] >= 1
    page.locator("#jarvis-close").click()
    assert not page.evaluate("state.jarvisRenderer.stats().activeMeteors")
    assert not page.evaluate("state.jarvisRenderer.stats().running")


@pytest.mark.integration
def test_jarvis_voice_barge_in_interrupts_audio_and_keeps_microphone(orb_page):
    page = orb_page
    page.evaluate("""() => {
      window.__micStops = 0;
      navigator.mediaDevices.getUserMedia = async () => ({
        getTracks: () => [{stop: () => window.__micStops++, addEventListener(){}}]
      });
      window.AudioContext = class {
        state = 'running'; sampleRate = 32000; destination = {};
        createMediaStreamSource() {return {connect(){}, disconnect(){}}}
        createScriptProcessor() {return {connect(){}, disconnect(){}}}
        close() {return Promise.resolve()}
      };
      setJarvisEnabled(true, {listen:false});
      state.jarvisConversation = true;
      state.voiceEnabled = true;
      state.currentAudio = {pause(){window.__paused = true}, src:'',captureStream:null};
      setJarvisMode('speaking');
    }""")
    page.wait_for_function("state.voiceInputRecording && state.voiceInputBargeIn")
    for value in (0.004, 0.08):
        for _ in range(5):
            page.evaluate(
                """value => {
              state.voiceInputProcessor.onaudioprocess({
                inputBuffer: {getChannelData: () => new Float32Array(4096).fill(value)}
              });
            }""",
                value,
            )
        if value == 0.004:
            assert page.evaluate("state.voiceInputBargeIn && !state.voiceInputInterrupted")
    assert page.evaluate("state.voiceInputInterrupted")
    assert page.evaluate("!state.voiceInputBargeIn && state.voiceInputRecording")
    assert page.evaluate("state.jarvisMode") == "listening"
    assert page.evaluate("window.__paused") is True
    assert page.evaluate("state.jarvisSuppressSpeechUntilNextTurn") is True
    # O Jarvis fica silencioso ate a pausa natural, sem cortar o inicio da pergunta.
    page.evaluate("""() => {
      window.__sentQuestion = "";
      api = async path => {
        if (path === "/voice/transcribe") return {transcript:"Quero reformular a pergunta"};
        throw new Error("Caminho inesperado: " + path);
      };
      sendMessage = async () => {
        window.__sentQuestion = elements.input.value;
        pauseJarvisConversation();
      };
      for (let i=0;i<5;i++) {
        state.voiceInputProcessor.onaudioprocess({
          inputBuffer:{getChannelData:()=>new Float32Array(4096).fill(.08)}
        });
      }
      if (!state.voiceInputRecording) throw new Error("Fala encerrada antes do silencio");
      for (let i=0;i<15;i++) {
        if (!state.voiceInputProcessor) break;
        state.voiceInputProcessor.onaudioprocess({
          inputBuffer:{getChannelData:()=>new Float32Array(4096).fill(0)}
        });
      }
    }""")
    page.wait_for_function("!!window.__sentQuestion")
    assert page.evaluate("window.__sentQuestion") == "Quero reformular a pergunta"
    assert page.evaluate("window.__micStops") == 1
    assert not page.evaluate("state.voiceInputRecording")


@pytest.mark.integration
def test_jarvis_automatically_listens_sends_after_pause_and_resumes(orb_page):
    page = orb_page
    page.evaluate("""() => {
      setJarvisEnabled = window.__enableJarvis;
      window.__micStarts = 0;
      window.__micStops = 0;
      window.__transcripts = 0;
      window.__sent = [];
      navigator.mediaDevices.getUserMedia = async () => {
        window.__micStarts++;
        return {getTracks: () => [{stop: () => window.__micStops++, addEventListener(){}}]};
      };
      window.AudioContext = class {
        state = 'running'; sampleRate = 32000; destination = {};
        createMediaStreamSource() {return {connect(){}, disconnect(){}}}
        createScriptProcessor() {return {connect(){}, disconnect(){}}}
        close() {return Promise.resolve()}
      };
      api = async path => {
        if (path === '/voice/transcribe') {
          window.__transcripts++;
          return {transcript:'Quem é você?'};
        }
        throw new Error('Caminho inesperado: ' + path);
      };
      sendMessage = async () => {
        window.__sent.push(elements.input.value);
        state.busy = true;
        updateSendState();
      };
      setJarvisEnabled(true);
    }""")
    page.wait_for_function("state.voiceInputRecording && window.__micStarts === 1")
    assert page.evaluate("state.jarvisConversation && state.voiceEnabled")
    page.evaluate("""() => {
      const feed = value => state.voiceInputProcessor.onaudioprocess({
        inputBuffer:{getChannelData:()=>new Float32Array(4096).fill(value)}
      });
      for (let i=0;i<4;i++) feed(.08);
      for (let i=0;i<12 && state.voiceInputProcessor;i++) feed(0);
    }""")
    page.wait_for_function("window.__sent.length === 1")
    assert page.evaluate("window.__sent[0]") == "Quem é você?"
    assert page.evaluate("window.__transcripts") == 1
    assert page.evaluate("window.__micStops") == 1
    assert not page.evaluate("state.voiceInputRecording")
    page.wait_for_timeout(750)
    assert page.evaluate("window.__micStarts") == 1
    page.evaluate("""() => {state.busy = false; updateSendState();}""")
    page.wait_for_function("state.voiceInputRecording && window.__micStarts === 2")
    page.locator("#jarvis-microphone").click()
    assert not page.evaluate("state.jarvisConversation || state.voiceInputRecording")
    assert page.evaluate("window.__micStops") == 2
    page.wait_for_timeout(750)
    assert page.evaluate("window.__micStarts") == 2


@pytest.mark.integration
def test_jarvis_does_not_transcribe_short_noise_or_retry_denied_microphone(orb_page):
    page = orb_page
    page.evaluate("""() => {
      setJarvisEnabled = window.__enableJarvis;
      window.__micStarts = 0;
      window.__transcripts = 0;
      navigator.mediaDevices.getUserMedia = async () => {
        window.__micStarts++;
        return {getTracks:()=>[{stop(){},addEventListener(){}}]};
      };
      window.AudioContext = class {
        state='running'; sampleRate=32000; destination={};
        createMediaStreamSource(){return {connect(){},disconnect(){}}}
        createScriptProcessor(){return {connect(){},disconnect(){}}}
        close(){return Promise.resolve()}
      };
      api = async path => {if (path === '/voice/transcribe') window.__transcripts++; return {transcript:''}};
      setJarvisEnabled(true);
    }""")
    page.wait_for_function("state.voiceInputRecording")
    page.evaluate("""() => {
      const feed = value => state.voiceInputProcessor.onaudioprocess({
        inputBuffer:{getChannelData:()=>new Float32Array(4096).fill(value)}
      });
      feed(.08);
      for (let i=0;i<12;i++) feed(0);
    }""")
    page.wait_for_timeout(200)
    assert page.evaluate("window.__transcripts") == 0
    assert page.evaluate("state.voiceInputRecording")
    page.locator("#jarvis-close").click()
    page.evaluate("""() => {
      navigator.mediaDevices.getUserMedia = async () => {
        window.__micStarts++;
        throw new Error('permissão negada');
      };
      setJarvisEnabled(true);
    }""")
    page.wait_for_function("!state.voiceInputRequestPending && !state.jarvisConversation")
    starts = page.evaluate("window.__micStarts")
    page.wait_for_timeout(750)
    assert page.evaluate("window.__micStarts") == starts


def test_jarvis_home_has_no_redundant_identity():
    root = Path(__file__).resolve().parents[1] / "core/web_api/static"
    html = (root / "index.html").read_text(encoding="utf-8")
    assert '<strong class="home-identity">' not in html
    assert '<p class="home-identity-subtitle">' not in html
    assert 'id="home-jarvis-orb"' not in html


@pytest.mark.integration
def test_jarvis_still_activates_from_composer_options(orb_page):
    page = orb_page
    assert page.locator("#home-jarvis-orb").count() == 0
    page.locator("#home-options-button").click()
    page.locator("label.mode-toggle:has(#jarvis-toggle)").click()
    page.wait_for_function("state.jarvisEnabled && !!state.jarvisRenderer")
    assert page.locator("#jarvis-visual").is_visible()
    page.locator("#jarvis-close").click()
    assert page.locator("#jarvis-visual").is_hidden()


@pytest.mark.integration
def test_orb_palette_adapts_to_light_dark_and_custom_accent(orb_page):
    page = orb_page
    page.evaluate("setJarvisEnabled(true)")
    page.wait_for_function("state.jarvisRenderer.stats().draws > 1")
    page.evaluate("setTheme('dark')")
    page.wait_for_function("state.jarvisRenderer.stats().themeTone === 'dark'")
    dark = page.evaluate("""() => ({
      ...state.jarvisRenderer.stats(),
      opacity:getComputedStyle(document.querySelector("#jarvis-visual")).opacity
    })""")
    assert len(dark["colors"]) == 4
    page.evaluate("setTheme('light')")
    page.wait_for_function("state.jarvisRenderer.stats().themeTone === 'light'")
    light = page.evaluate("""() => ({
      ...state.jarvisRenderer.stats(),
      opacity:getComputedStyle(document.querySelector("#jarvis-visual")).opacity
    })""")
    assert light["colors"] != dark["colors"]
    assert float(light["opacity"]) < float(dark["opacity"])
    page.evaluate("""() => {
      document.body.style.setProperty("--c-accent","#d97706");
    }""")
    page.wait_for_function(
        "state.jarvisRenderer.stats().tint !== '#6557cd' && state.jarvisRenderer.stats().tint !== '#6455fa'"
    )
    custom = page.evaluate("state.jarvisRenderer.stats()")
    assert custom["colors"] != light["colors"]
    assert custom["themeTone"] == "light"
    assert (
        page.locator("#jarvis-visual").evaluate("n => getComputedStyle(n).pointerEvents") == "none"
    )
    page.evaluate("createMessage('user','Texto de teste sobre a esfera')")
    assert page.locator(".message.user").is_visible()
    assert page.locator("#messages").evaluate("n => getComputedStyle(n).zIndex") == "1"
    assert (
        page.locator("#messages").evaluate("n => getComputedStyle(n).backgroundColor")
        == "rgba(0, 0, 0, 0)"
    )
    page.evaluate("document.body.dataset.reducedMotion='true'")
    page.wait_for_function("!state.jarvisRenderer.stats().running")
    page.evaluate("setTheme('dark')")
    page.wait_for_function("state.jarvisRenderer.stats().themeTone === 'dark'")
