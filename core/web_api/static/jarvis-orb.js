/* Esfera de partículas local, sem biblioteca, textura, rede ou aquisição de áudio. */
(function (root) {
  "use strict";
  function create(canvas, { sampleLevel = () => 0 } = {}) {
    const context = canvas.getContext("2d", { alpha: true });
    const stage = canvas.closest(".chat-stage") || canvas.parentElement;
    const skyCanvas = stage.querySelector("#jarvis-sky-canvas");
    const sky = skyCanvas?.getContext("2d", {alpha:true});
    const reduced = root.matchMedia("(prefers-reduced-motion: reduce)");
    const lowMotion = () => reduced.matches || root.document.body.dataset.reducedMotion === "true";
    const count = root.innerWidth < 600 ? 1800 : 3600;
    const positions = new Float32Array(count * 3);
    const offsets = new Float32Array(count * 2);
    const buckets = Array.from({length: 8}, () => []);
    const golden = Math.PI * (3 - Math.sqrt(5));
    for (let i = 0; i < count; i++) {
      const y = 1 - i / (count - 1) * 2;
      const r = Math.sqrt(1 - y * y);
      positions.set([Math.cos(golden * i) * r, y, Math.sin(golden * i) * r], i * 3);
    }
    let active = false, visible = true, mode = "idle", timer = null, frame = null;
    let previous = 0, phase = 0, envelope = 0, draws = 0, impulse = 0;
    let pointer = null, cursorInfluence = 0, displacement = 0, radius = 117;
    let palette = "idle";
    let meteors = [], nextMeteorAt = 0, meteorsSpawned = 0, impacts = 0;
    let impactPulse = 0, impactPoint = {x:160,y:160};
    // Os estados da voz mantem identidades distintas. A cor final acompanha
    // a aparencia atual, inclusive paletas e cores customizadas pelo usuario.
    const basePalettes = {
      dark: {
        idle: ["#197780", "#318d96", "#53adb2", "#88ced0"],
        listening: ["#009b70", "#14c99a", "#64efbb", "#bcffe1"],
        thinking: ["#496b9a", "#688ab3", "#8bacc9", "#bed9e3"],
        speaking: ["#813cce", "#b151ec", "#df87ff", "#f5c8ff"],
        error: ["#a66b71", "#bc8088", "#cf9aa2", "#e0b8c2"],
      },
      light: {
        idle: ["#174555", "#14556e", "#1b627a", "#28748e"],
        listening: ["#075842", "#086b54", "#0d785f", "#188668"],
        thinking: ["#243f66", "#285075", "#315c7e", "#40708b"],
        speaking: ["#51257b", "#632c91", "#723ba2", "#844bad"],
        error: ["#723344", "#873a4c", "#954b5c", "#a25666"],
      },
    };
    let renderedPalettes = basePalettes.dark;
    let hoverColors = ["#955b85", "#b76697", "#d183b0", "#e7b0cf"];
    let themeSignature = "", themeTone = "dark", tint = "#5f5aff";
    function mixHex(a, b, amount) {
      const rgb = hex => [1, 3, 5].map(i => parseInt(hex.slice(i,i+2),16));
      const ca = rgb(a), cb = rgb(b);
      return "#" + ca.map((v,i) => Math.round(v*(1-amount)+cb[i]*amount).toString(16).padStart(2,"0")).join("");
    }
    function relativeLuminance(hex) {
      const rgb = [1,3,5].map(i => parseInt(hex.slice(i,i+2),16)/255);
      const linear = rgb.map(x => x <= .04045 ? x / 12.92 : ((x+.055)/1.055)**2.4);
      return linear[0]*.2126+linear[1]*.7152+linear[2]*.0722;
    }
    function rgba(hex, opacity) {
      return "rgba(" + [1,3,5].map(i => parseInt(hex.slice(i,i+2),16)).join(",") + "," + opacity + ")";
    }
    function resolveTheme() {
      const dark = root.document.body.dataset.theme === "dark";
      const appearanceAccent = root.getComputedStyle(root.document.body).getPropertyValue("--c-accent").trim();
      let accent = /^#[0-9a-f]{6}$/i.test(appearanceAccent) ? appearanceAccent.toLowerCase() : "#6557cd";
      // Em superficies claras, inclusive paletas personalizadas, usar pigmentos
      // escuros em vez dos pontos pastel que desapareceriam no branco.
      if (!dark) {
        for (let i=0; i<8 && relativeLuminance(accent) > .21; i++)
          accent = mixHex(accent,"#17283a",.24);
      }
      const signature = (dark ? "dark" : "light") + ":" + accent;
      if (signature !== themeSignature) {
        themeSignature = signature;
        themeTone = dark ? "dark" : "light";
        tint = accent;
        renderedPalettes = Object.fromEntries(
          Object.entries(basePalettes[themeTone]).map(([name,colors]) => [
            name, colors.map(c => mixHex(c,accent,dark ? .13 : .34)),
          ])
        );
        hoverColors = dark ? ["#955b85", "#b76697", "#d183b0", "#e7b0cf"]
          : ["#543e77","#684889","#745798","#8567a5"].map(c=>mixHex(c,accent,.26));
      }
      return renderedPalettes;
    }
    function launchMeteor(forceImpact = false) {
      if (!active || !visible || lowMotion() || root.document.hidden || !sky) return false;
      const width = stage.clientWidth, height = stage.clientHeight;
      if (!width || !height) return false;
      const angle = Math.random() * Math.PI * 2;
      const dx = Math.cos(angle), dy = Math.sin(angle);
      const travel = Math.max(width, height) * .78 + 125;
      const orbSide = Math.min(width * .94, height * .94, 850);
      const willHit = forceImpact || Math.random() < .24;
      const x = width / 2 + dx * travel, y = height / 2 + dy * travel;
      const targetX = willHit ? width / 2 + dx * orbSide * .275 : width / 2 - dx * travel;
      const targetY = willHit ? height / 2 + dy * orbSide * .275 : height / 2 - dy * travel;
      const duration = 1350 + Math.random() * 720;
      meteors.push({x,y,vx:(targetX-x)/duration,vy:(targetY-y)/duration,
        age:0,duration,willHit,targetX,targetY,hue:Math.random()<.5 ? 184 : 264});
      meteorsSpawned++;
      return true;
    }
    function paintSky(now, elapsed, still) {
      if (!sky || !skyCanvas) return;
      const width = Math.max(1,stage.clientWidth), height = Math.max(1,stage.clientHeight);
      const scale = Math.min(1.5, root.devicePixelRatio || 1, 1600/width, 1100/height);
      const pixelWidth = Math.max(1,Math.round(width*scale));
      const pixelHeight = Math.max(1,Math.round(height*scale));
      if (skyCanvas.width !== pixelWidth || skyCanvas.height !== pixelHeight) {
        skyCanvas.width = pixelWidth; skyCanvas.height = pixelHeight;
      }
      sky.setTransform(pixelWidth / width,0,0,pixelHeight / height,0,0);
      sky.clearRect(0,0,width,height);
      resolveTheme();
      if (still) {meteors=[]; nextMeteorAt=0; return;}
      if (!nextMeteorAt) nextMeteorAt = now + 1800 + Math.random()*1800;
      if (now >= nextMeteorAt) {
        if (meteors.length < 3) launchMeteor();
        nextMeteorAt = now + 4300 + Math.random()*5500;
      }
      for (const meteor of meteors) {
        meteor.age += elapsed;
        meteor.x += meteor.vx * elapsed; meteor.y += meteor.vy * elapsed;
        if (meteor.age >= meteor.duration) {
          if (meteor.willHit) {
            impacts++;
            impactPulse = 1;
            const box = canvas.getBoundingClientRect(), host = stage.getBoundingClientRect();
            impactPoint = {
              x:(meteor.targetX - (box.left-host.left))/Math.max(1,box.width)*320,
              y:(meteor.targetY - (box.top-host.top))/Math.max(1,box.height)*320,
            };
          }
          continue;
        }
        const speed = Math.hypot(meteor.vx,meteor.vy)||1;
        const tail = 65 + speed*80, ux = meteor.vx/speed, uy = meteor.vy/speed;
        const gradient = sky.createLinearGradient(meteor.x-ux*tail,meteor.y-uy*tail,meteor.x,meteor.y);
        const meteorColor = meteor.hue === 184
          ? (themeTone === "dark" ? "#4ae7fa" : "#115f75")
          : (themeTone === "dark" ? "#ac8bff" : tint);
        gradient.addColorStop(0,rgba(meteorColor,0));
        gradient.addColorStop(.65,rgba(meteorColor,themeTone === "dark" ? .36 : .44));
        gradient.addColorStop(1,rgba(themeTone === "dark" ? "#f1fbff" : meteorColor,.96));
        sky.beginPath(); sky.moveTo(meteor.x-ux*tail,meteor.y-uy*tail);
        sky.lineTo(meteor.x,meteor.y);
        sky.lineWidth = 1.7; sky.strokeStyle = gradient;
        sky.shadowColor = meteorColor;
        sky.shadowBlur = themeTone === "dark" ? 12 : 5; sky.stroke();
        sky.shadowBlur = 0;
        sky.beginPath(); sky.arc(meteor.x,meteor.y,2.3,0,Math.PI*2);
        sky.fillStyle = themeTone === "dark" ? "#f1faff" : meteorColor; sky.fill();
      }
      meteors = meteors.filter(m => m.age < m.duration);
    }
    function cancel() {
      if (timer !== null) root.clearTimeout(timer);
      if (frame !== null) root.cancelAnimationFrame(frame);
      timer = frame = null; previous = 0;
    }
    function paint(now) {
      if (!context || !active || !visible || root.document.hidden) return;
      const cssSide = Math.max(1, Math.min(stage.clientWidth * .94, stage.clientHeight * .94, 850));
      canvas.style.width = canvas.style.height = `${cssSide}px`;
      const side = Math.round(Math.min(960, Math.max(320, cssSide * Math.min(1.5, root.devicePixelRatio || 1))));
      if (canvas.width !== side) canvas.width = canvas.height = side;
      context.setTransform(side / 320, 0, 0, side / 320, 0, 0);
      context.clearRect(0, 0, 320, 320);
      const still = lowMotion();
      const elapsed = previous ? Math.min(70, now - previous) : 0;
      paintSky(now, elapsed, still);
      previous = now;
      if (!still) phase += elapsed * (mode === "thinking" ? .00035 : .00013);
      const observed = Number(sampleLevel());
      const level = Number.isFinite(observed) ? Math.max(0, Math.min(1, observed)) : 0;
      envelope += (level - envelope) * (level > envelope ? .55 : .15);
      const power = still ? 0 : Math.sqrt(envelope);
      radius = 117 + power * 22;
      const cos = Math.cos(phase), sin = Math.sin(phase);
      const tilt = -.18 + (still ? 0 : ((pointer?.y ?? 160) - 160) / 400);
      const cx = Math.cos(tilt), sx = Math.sin(tilt);
      palette = mode === "idle" && level > .02 ? "listening" : mode;
      const palettes = resolveTheme();
      const colors = palettes[palette] || palettes.idle;
      buckets.forEach(bucket => { bucket.length = 0; });
      cursorInfluence = displacement = 0;
      for (let i = 0; i < count; i++) {
        const x0 = positions[i * 3], y0 = positions[i * 3 + 1], z0 = positions[i * 3 + 2];
        const x = x0 * cos - z0 * sin, z1 = x0 * sin + z0 * cos;
        const y = y0 * cx - z1 * sx, z = y0 * sx + z1 * cx;
        const wave = still ? 0 : (Math.sin(y * 11 + phase * 8) + Math.sin(x * 8 - phase * 5) * .5) * power * 15;
        const perspective = 3.8 / (3.8 - z * .7);
        let px = 160 + x * (radius + wave) * perspective;
        let py = 160 + y * (radius + wave) * perspective;
        let near = false;
        if (pointer && !still && z > -.15) {
          const dx = px - pointer.x, dy = py - pointer.y;
          const distance = Math.sqrt(dx * dx + dy * dy);
          if (distance < 100) {
            const force = (1 - distance / 100) * (54 + impulse * 48);
            const angle = Math.atan2(dy, dx);
            offsets[i * 2] += (Math.cos(angle) * force - offsets[i * 2]) * .38;
            offsets[i * 2 + 1] += (Math.sin(angle) * force - offsets[i * 2 + 1]) * .38;
            near = true; cursorInfluence++;
          }
        }
        if (!near || still) {
          offsets[i * 2] *= .92;
          offsets[i * 2 + 1] *= .92;
        }
        if (!still && impactPulse > .02 && z > -.3) {
          const hitDx = px - impactPoint.x, hitDy = py - impactPoint.y;
          const hitDistance = Math.hypot(hitDx,hitDy);
          if (hitDistance < 83 && hitDistance > 1) {
            const strength = (1-hitDistance/83)*impactPulse*2.8;
            offsets[i*2] += hitDx / hitDistance * strength;
            offsets[i*2+1] += hitDy / hitDistance * strength;
          }
        }
        if (!still) { px += offsets[i * 2]; py += offsets[i * 2 + 1]; }
        displacement = Math.max(displacement, Math.abs(offsets[i * 2]), Math.abs(offsets[i * 2 + 1]));
        const depth = Math.max(0, Math.min(3, Math.floor((z + 1) * 1.99)));
        buckets[depth + (near ? 4 : 0)].push(px, py, .28 + (z + 1) * .22 + power * .48);
      }
      for (let b = 0; b < buckets.length; b++) {
        context.fillStyle = b < 4 || palette === "listening" || palette === "speaking"
          ? colors[b % 4] : hoverColors[b - 4];
        context.globalAlpha = .45 + (b % 4) * .18;
        context.beginPath();
        const bucket = buckets[b];
        for (let i = 0; i < bucket.length; i += 3) {
          const size = bucket[i + 2];
          context.rect(bucket[i], bucket[i + 1], size, size);
        }
        context.fill();
      }
      context.globalAlpha = 1;
      if (impactPulse > .02 && !still) {
        context.beginPath();
        context.arc(impactPoint.x,impactPoint.y,13+(1-impactPulse)*55,0,Math.PI*2);
        context.strokeStyle = themeTone === "dark"
          ? (palette === "speaking" ? "#e4b6ff" : "#aaf8ff")
          : mixHex(tint, palette === "speaking" ? "#673097" : "#175e72", .45);
        context.globalAlpha = impactPulse*.65; context.lineWidth=1.8;
        context.stroke(); context.globalAlpha=1;
        impactPulse *= .92;
      }
      impulse *= .87;
      draws++;
    }
    function tick(now) {
      frame = null; paint(now);
      if (active && visible && !root.document.hidden && !lowMotion()) {
        timer = root.setTimeout(() => { timer = null; frame = root.requestAnimationFrame(tick); }, 34);
      }
    }
    function refresh() {
      cancel();
      if (active && visible && !root.document.hidden) frame = root.requestAnimationFrame(tick);
    }
    function move(event) {
      if (!active || !visible || lowMotion() || event.pointerType === "touch") return;
      const rect = canvas.getBoundingClientRect();
      pointer = {x: (event.clientX - rect.left) / rect.width * 320, y: (event.clientY - rect.top) / rect.height * 320};
    }
    function leave() { pointer = null; }
    function press(event) { move(event); if (active && !lowMotion()) impulse = 1; }
    // Escuta passiva: rolar, clicar em links e selecionar mensagens continuam normais.
    stage.addEventListener("pointermove", move, {passive:true});
    stage.addEventListener("pointerleave", leave, {passive:true});
    stage.addEventListener("pointerdown", press, {passive:true});
    root.document.addEventListener("visibilitychange", refresh);
    reduced.addEventListener("change", refresh);
    const preferenceObserver = new MutationObserver(refresh);
    preferenceObserver.observe(root.document.body, {
      attributes:true, attributeFilter:["data-reduced-motion","data-theme","style"],
    });
    const resizeObserver = new ResizeObserver(refresh);
    resizeObserver.observe(stage);
    const viewObserver = new IntersectionObserver(entries => {
      const next = entries[0]?.isIntersecting ?? true;
      if (next !== visible) { visible = next; refresh(); }
    });
    viewObserver.observe(stage);
    return {
      setActive(value) {
        active = Boolean(value);
        if (!active) { pointer = null; envelope = impulse = impactPulse = 0; meteors=[]; nextMeteorAt=0; }
        refresh();
      },
      launchMeteor: (impact = false) => launchMeteor(impact),
      setMode(value) { if (mode === value) return; mode = value; if (active && lowMotion()) refresh(); },
      stats() { return {active, running:timer !== null || frame !== null, draws, particles:count, cursorInfluence, audioLevel:envelope, displacement, radius, palette, themeTone, tint, colors:[...(renderedPalettes[palette] || renderedPalettes.idle)],
        meteorsSpawned, impacts, activeMeteors:meteors.length, impactPulse}; },
      destroy() {
        active = false; meteors=[]; cancel();
        if (sky) sky.clearRect(0,0,skyCanvas.width,skyCanvas.height);
        preferenceObserver.disconnect(); resizeObserver.disconnect(); viewObserver.disconnect();
        stage.removeEventListener("pointermove", move); stage.removeEventListener("pointerleave", leave); stage.removeEventListener("pointerdown", press);
        root.document.removeEventListener("visibilitychange", refresh); reduced.removeEventListener("change", refresh);
      },
    };
  }
  root.CelsiusJarvisOrb = {create};
})(window);
