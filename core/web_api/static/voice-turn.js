/* Detecta turnos por energia e pausas localmente; não interpreta nem transmite áudio. */
(function (root) {
  "use strict";
  function create(sampleRate, {minSpeechMs = 320, silenceMs = 1250, maxSpeechMs = 60000} = {}) {
    let pre = [], preMs = 0, chunks = [], voicedMs = 0, quietMs = 0, elapsed = 0;
    let candidate = false, finished = false, limit = false, noise = .003;
    function push(samples, level) {
      if (finished) return {speech:voicedMs >= minSpeechMs, finished, limit};
      const ms = samples.length / sampleRate * 1000;
      const threshold = Math.max(.012, noise * 2.8);
      const voiced = level > threshold;
      if (!candidate && !voiced) {
        noise += (level - noise) * .05;
        pre.push(samples); preMs += ms;
        while (pre.length > 1 && preMs > 300) preMs -= pre.shift().length / sampleRate * 1000;
        return {speech:false, finished:false, limit:false};
      }
      if (!candidate) { candidate = true; chunks = pre; pre = []; preMs = 0; }
      chunks.push(samples); elapsed += ms;
      if (voiced) {voicedMs += ms; quietMs = 0;} else quietMs += ms;
      if (voicedMs < minSpeechMs && quietMs >= 220) {
        candidate = false; chunks = []; voicedMs = quietMs = elapsed = 0;
      } else if (voicedMs >= minSpeechMs && quietMs >= silenceMs) finished = true;
      if (elapsed >= maxSpeechMs) {finished = true; limit = true;}
      return {speech:voicedMs >= minSpeechMs, finished, limit};
    }
    return {
      push,
      finish() {return {chunks:voicedMs >= minSpeechMs ? chunks : [], speech:voicedMs >= minSpeechMs, limit};},
      stats() {return {bufferedSamples:[...pre, ...chunks].reduce((n, c) => n + c.length, 0), voicedMs};},
    };
  }

  // Reconhece voz sustentada sobre a saida de som, sem transcrever nem enviar audio.
  // O cancelamento de eco do navegador e combinado a um limiar relativo ao TTS.
  function createBargeIn(sampleRate, {minSpeechMs = 275} = {}) {
    let quietFloor = .004, voicedMs = 0, pre = [], preMs = 0;
    function push(samples, microphoneLevel, playbackLevel = 0) {
      const ms = samples.length / sampleRate * 1000;
      const mic = Number.isFinite(microphoneLevel) ? Math.max(0, microphoneLevel) : 0;
      const output = Number.isFinite(playbackLevel) ? Math.max(0, playbackLevel) : 0;
      const threshold = Math.max(.026, quietFloor * 3.2, Math.min(.085, output * .62 + .013));
      const voiced = mic > threshold;
      voicedMs = voiced ? voicedMs + ms : Math.max(0, voicedMs - ms * 2);
      if (!voiced && output < .01 && mic < .02) quietFloor += (mic - quietFloor) * .035;
      pre.push(samples);
      preMs += ms;
      while (pre.length > 1 && preMs > 700)
        preMs -= pre.shift().length / sampleRate * 1000;
      const interrupted = voicedMs >= minSpeechMs;
      return {interrupted, chunks:interrupted ? pre.slice() : []};
    }
    return {push};
  }
  root.CelsiusVoiceTurn = {create, createBargeIn};
})(typeof window === "undefined" ? globalThis : window);
