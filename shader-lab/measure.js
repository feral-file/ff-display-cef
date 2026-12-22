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
  const draw = (phase) => {
    const r = 2 * phase * Math.PI;
    o.rotation.y = r;
    for (const c of o.children)
      c.material.uniforms.divider.value = 4 + 1.5 * Math.cos(r);
    t.render(o, n);
  };
  const a = new Uint8Array(width * height * 4),
    b = new Uint8Array(a.length);
  const read = (buf) => {
    g.readPixels(0, 0, width, height, g.RGBA, g.UNSIGNED_BYTE, buf);
    if (g.isContextLost() || g.getError() || buf.every((v) => v === 0))
      throw Error("bad frame");
  };
  for (const phase of [0, 0.0713, 0.25, 0.371, 0.5, 0.602, 0.75, 0.956]) {
    use(original);
    draw(phase);
    read(a);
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
    await send({ phase, diff, max });
    if (diff) throw Error("pixel mismatch");
  }
  const seconds = Number(location.search.slice(1));
  const modes =
    seconds < 0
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
      use(mode === "base" || mode === "equalBase" ? original : variant);
      const tick = () =>
        new Promise((resolve) => raf(() => resolve(performance.now())));
      const warm = await tick();
      while (performance.now() - warm < 5000) {
        draw((performance.now() - warm) / 10000);
        await tick();
      }
      await send({ start: mode });
      const start = await tick();
      let now = start,
        frames = 0;
      while (now - start < Math.abs(seconds) * 1000) {
        draw(((now - start) % 10000) / 10000);
        frames++;
        const deadline = start + frames * (seconds < 0 ? 100 : 80);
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
        frames,
        elapsed: now - start,
        fps: (frames * 1000) / (now - start),
      });
    }
  await send({ done: true });
};
