const raf = requestAnimationFrame.bind(window);
window.requestAnimationFrame = () => 1;
const send = (data) =>
  fetch(location.href, { method: "POST", body: JSON.stringify(data) });
addEventListener("unhandledrejection", (e) =>
  send({ error: String(e.reason) }),
);
addEventListener("error", (e) => send({ error: e.message }));
window.benchmark = async (t, o, n) => {
  if (window.started) return;
  window.started = true;
  const g = t.getContext(),
    debug = g.getExtension("WEBGL_debug_renderer_info"),
    original = o.children[0].material.fragmentShader;
  const width = g.drawingBufferWidth,
    height = g.drawingBufferHeight;
  await send({
    width,
    height,
    samples: g.getParameter(g.SAMPLES),
    gpu: debug && g.getParameter(debug.UNMASKED_RENDERER_WEBGL),
    ua: navigator.userAgent,
  });
  if (
    width !== 3840 ||
    height !== 2160 ||
    !debug ||
    !g.getParameter(debug.UNMASKED_RENDERER_WEBGL).includes("AMD")
  )
    throw Error("Unexpected rendering setup");
  const use = (s) => {
    for (const child of o.children) {
      child.material.fragmentShader = s;
      child.material.needsUpdate = true;
    }
  };
  const cache = cpuLab ? attachCache(g, o, n, noiseBound) : null;
  const draw = (phase) => {
    const r = 2 * phase * Math.PI;
    o.rotation.y = r;
    for (const c of o.children)
      c.material.uniforms.divider.value = 4 + 1.5 * Math.cos(r);
    t.render(o, n);
    cache?.next(o.children[0].material.uniforms.divider.value);
  };
  const a = new Uint8Array(width * height * 4),
    b = new Uint8Array(a.length);
  const read = (buf) => {
    g.readPixels(0, 0, width, height, g.RGBA, g.UNSIGNED_BYTE, buf);
    if (g.isContextLost() || g.getError() || buf.every((v) => v === 0))
      throw Error("bad frame");
  };
  const phases = sweep
    ? Array.from({ length: 48 }, (_, i) => (i + 0.5) / 48)
    : [0, 0.0713, 0.25, 0.371, 0.5, 0.602, 0.75, 0.956];
  const originals = [];
  for (const phase of phases) {
    cache?.reset("base", warmCache);
    use(original);
    draw(phase);
    read(a);
    if (originalOnly && !sweep) continue;
    if (sweep) {
      const bytes = new Uint8Array(await crypto.subtle.digest("SHA-256", a));
      const hash = Array.from(bytes, (v) =>
        v.toString(16).padStart(2, "0"),
      ).join("");
      originals.push({ phase, hash });
      if (reference) continue;
    }
    const variants =
      soak || gaps ? ["cpu"] : cpuLab ? ["guard", "cpu", "neural"] : ["guard"];
    for (const mode of variants) {
      cache?.reset(mode, warmCache);
      if (mode === "neural") {
        // Warm the predictor and preserve speculative entries during readback.
        for (let lag = 8; lag > 0; lag--)
          cache.next(4 + 1.5 * Math.cos(2 * Math.PI * (phase - lag / 150)));
      }
      use(variant);
      draw(phase);
      read(b);
      let diff = 0,
        max = 0;
      for (let j = 0; j < a.length; j += 4) {
        let d = 0;
        for (let k = j; k < j + 4; k++) d = Math.max(d, Math.abs(a[k] - b[k]));
        if (d) {
          diff++;
          max = Math.max(max, d);
        }
      }
      await send({ phase, mode, diff, max, stats: cache?.summary() });
      if (diff) throw Error("pixel mismatch");
    }
  }
  if (sweep) return send({ done: true, originals });
  const seconds = Number(location.search.slice(1));
  if (gaps && Math.abs(seconds) < 2)
    throw Error("Use at least two seconds per gap");
  const sameRate = (soak || cpuLab) && seconds < 0;
  if (soak) {
    // One worker per condition. Warm up continuously before the 12 Hz or
    // uncapped window so the adaptive idle guard can observe sustained load.
    if (!seconds) throw Error("Specify soak duration");
    const mode = cpuLab ? "cpu" : "base";
    cache?.reset(mode);
    use(cpuLab ? variant : original);
    const tick = () =>
      new Promise((resolve) => raf(() => resolve(performance.now())));
    const warm = await tick();
    let now = warm;
    while (now - warm < 8000) {
      draw((now - warm) / 10000);
      now = await tick();
    }
    const start = now;
    const started = send({ start: mode, target: sameRate ? 12 : 0 });
    let frames = 0;
    while (now - start < Math.abs(seconds) * 1000) {
      draw(((now - start) % 10000) / 10000);
      frames++;
      const deadline = start + frames * (1000 / 12);
      do {
        now = await tick();
      } while (sameRate && now < deadline - 8);
    }
    if (g.getError() || g.isContextLost()) throw Error("GL error");
    await started;
    return send({
      end: mode,
      frames,
      elapsed: now - start,
      fps: (frames * 1000) / (now - start),
      stats: cache?.summary(),
      done: true,
    });
  }
  const modes =
    gaps && cpuLab
      ? ["cpu"]
      : originalOnly
        ? ["base"]
        : sameRate
          ? ["equalBase", "equalCPU", "equalCPU", "equalBase"]
          : cpuLab
            ? [
                "base",
                "guard",
                "cpu",
                "neural",
                "neural",
                "cpu",
                "guard",
                "base",
              ]
            : seconds < 0
              ? [
                  "guard",
                  "base",
                  "equalBase",
                  "equalGuard",
                  "equalGuard",
                  "equalBase",
                  "base",
                  "guard",
                ]
              : ["base", "guard", "paced", "paced", "guard", "base"];
  if (seconds)
    for (const mode of modes) {
      cache?.reset(mode === "equalCPU" ? "cpu" : mode);
      use(mode === "base" || mode === "equalBase" ? original : variant);
      const tick = () =>
        new Promise((resolve) => raf(() => resolve(performance.now())));
      const warm = await tick();
      while (performance.now() - warm < 5000) {
        draw((performance.now() - warm) / 10000);
        await tick();
      }
      if (gaps) {
        // Same process, shader, geometry and 4K targets. Vary only the
        // number of idle animation callbacks before each timed interval.
        const start = performance.now();
        const pending = [send({ start: mode, target: seconds < 0 ? 12 : 0 })];
        let frames = 0,
          now = start;
        const sequence = idleGaps
          ? [0, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 5, 5, 4, 6, 8]
          : [0, 1, 1, 2, 1, 3, 1, 0, 2, 1, 4, 1, 2, 0, 1, 1];
        for (const gap of sequence) {
          const before = performance.now();
          for (let i = 0; i < gap; i++) now = await tick();
          const since = performance.now();
          pending.push(send({ gap, delay: since - before, frames }));
          const first = frames;
          do {
            draw(((now - start) % 10000) / 10000);
            frames++;
            const next = since + (frames - first) * (1000 / 12);
            do {
              now = await tick();
            } while (seconds < 0 && now < next - 8);
          } while (now - since < Math.abs(seconds) * 1000);
        }
        if (g.getError() || g.isContextLost()) throw Error("GL error");
        await send({
          end: mode,
          stats: cache?.summary(),
          frames,
          elapsed: now - start,
          fps: (frames * 1000) / (now - start),
        });
        await Promise.all(pending);
        continue;
      }
      await send({ start: mode });
      const start = await tick();
      let now = start,
        frames = 0;
      while (now - start < Math.abs(seconds) * 1000) {
        draw(((now - start) % 10000) / 10000);
        frames++;
        const deadline =
          start + frames * (sameRate ? 1000 / 12 : seconds < 0 ? 100 : 80);
        do {
          now = await tick();
        } while (
          (mode === "paced" || mode.startsWith("equal")) &&
          now < deadline - 8
        );
      }
      if (g.getError() || g.isContextLost()) throw Error("GL error");
      await send({
        end: mode,
        stats: cache?.summary(),
        frames,
        elapsed: now - start,
        fps: (frames * 1000) / (now - start),
      });
    }
  await send({ done: true });
};
