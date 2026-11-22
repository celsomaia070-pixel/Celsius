/* A água usa os SVGs e as cores existentes, sem capturar áudio ou consultar o modelo. */
(function (root) {
  "use strict";
  function create(svg, {sampleLevel = () => 0} = {}) {
    const paths = [...svg.querySelectorAll("path")];
    const reduced = root.matchMedia("(prefers-reduced-motion: reduce)");
    const lowMotion = () => reduced.matches || root.document.body.dataset.reducedMotion === "true";
    let active = false, frame = null, timer = null, previous = 0;
    let phase = 0, envelope = 0, draws = 0;
    function cancel() {
      if (timer !== null) root.clearTimeout(timer);
      if (frame !== null) root.cancelAnimationFrame(frame);
      timer = frame = null; previous = 0;
    }
    function draw(now) {
      const still = lowMotion();
      const observed = Number(sampleLevel());
      const level = Number.isFinite(observed) ? Math.max(0, Math.min(1, observed)) : 0;
      envelope += (level - envelope) * (level > envelope ? .6 : .12);
      const power = still ? 0 : Math.sqrt(envelope);
      const elapsed = previous ? Math.min(70, now - previous) : 0;
      previous = now;
      if (!still) phase += elapsed * .00023 * (1 + power * .7);
      paths.forEach((path, layer) => {
        const amplitude = [42, 32, 22][layer] + power * [35, 30, 24][layer];
        const baseline = [220, 260, 297][layer];
        const frequency = Math.PI * 2 / (620 + layer * 110);
        const drift = phase * (layer % 2 ? -.8 : 1) + layer * 1.7;
        const surface = x => {
          const angle = x * frequency + drift;
          return [baseline + amplitude * (Math.sin(angle) + .18 * Math.sin(angle * 1.7 - phase)),
            amplitude * frequency * (Math.cos(angle) + .306 * Math.cos(angle * 1.7 - phase))];
        };
        const round = value => Math.round(value * 100) / 100;
        let d = `M0 ${round(surface(0)[0])}`;
        for (let x = 0; x < 1100; x += 110) {
          const [y0, slope0] = surface(x);
          const [y1, slope1] = surface(x + 110);
          d += ` C${round(x + 110 / 3)} ${round(y0 + slope0 * 110 / 3)} ${round(x + 220 / 3)} ${round(y1 - slope1 * 110 / 3)} ${x + 110} ${round(y1)}`;
        }
        path.setAttribute("d", d + " L1100 370 L0 370Z");
      });
      draws++;
    }
    function tick(now) {
      frame = null;
      if (!active || root.document.hidden) return;
      draw(now);
      if (!lowMotion()) {
        timer = root.setTimeout(() => {timer = null; frame = root.requestAnimationFrame(tick);}, 34);
      }
    }
    function refresh() {
      cancel();
      if (active && !root.document.hidden) frame = root.requestAnimationFrame(tick);
    }
    root.document.addEventListener("visibilitychange", refresh);
    reduced.addEventListener("change", refresh);
    const observer = new MutationObserver(refresh);
    observer.observe(root.document.body, {attributes:true, attributeFilter:["data-reduced-motion"]});
    return {
      setActive(value) {if (active === Boolean(value)) return; active = Boolean(value); if (!active) envelope = 0; refresh();},
      stats() {return {active, running:frame !== null || timer !== null, draws, audioLevel:envelope};},
      destroy() {
        active = false; cancel(); observer.disconnect();
        reduced.removeEventListener("change", refresh); root.document.removeEventListener("visibilitychange", refresh);
      },
    };
  }
  root.CelsiusLakeWaves = {create};
})(window);
