// Instrument only the seeded portfolio fixture. Its p5 producer owns a
// persistent canvas. Its single consumer samples once, on the final quad.
import { readFileSync, writeFileSync } from "node:fs";
const [input, out] = process.argv.slice(2);
function install(mode) {
  const send = (data) =>
    fetch(location.href, { method: "POST", body: JSON.stringify(data) });
  const proto = WebGLRenderingContext.prototype;
  const states = new WeakMap();
  const metrics = { pointers: 0, reused: 0, uploads: 0, paired: 0 };
  const state = (gl) => {
    if (!states.has(gl))
      states.set(gl, { active: gl.TEXTURE0, layouts: new Map() });
    return states.get(gl);
  };
  function wrap(name, run) {
    const raw = proto[name];
    proto[name] = function (...args) {
      return run(this, state(this), raw, args);
    };
  }
  const fail = (why) => {
    throw Error("Unexpected fixture state " + why);
  };
  if (mode.includes("cache")) {
    // One WebGL1 default VAO per context. Remove only the repeated setup
    // commands. Every bufferData, shader, uniform and draw still executes.
    wrap("bindBuffer", (g, s, fn, args) => {
      const [target, b] = args;
      if (target === g.ARRAY_BUFFER) s.array = b;
      return fn.apply(g, args);
    });
    wrap("deleteBuffer", (g, s, fn, args) => {
      if (s.array === args[0]) s.array = null;
      s.layouts.clear();
      return fn.apply(g, args);
    });
    wrap("getExtension", (g, s, fn, args) => {
      const obj = fn.apply(g, args);
      if (obj && String(args[0]).toLowerCase().includes("vertex_array_object"))
        s.unsupported = true;
      return obj;
    });
    wrap("vertexAttribPointer", (g, s, fn, args) => {
      metrics.pointers++;
      const [index, size, type, normalized, stride, offset] = args;
      if (
        s.unsupported ||
        !s.array ||
        args.length !== 6 ||
        type !== g.FLOAT ||
        stride !== 0 ||
        offset !== 0 ||
        size < 1 ||
        size > 4 ||
        !Number.isInteger(size) ||
        !Number.isInteger(index) ||
        index < 0 ||
        index >= 8 ||
        typeof normalized !== "boolean"
      ) {
        s.layouts.clear();
        return fn.apply(g, args);
      }
      const old = s.layouts.get(index);
      if (
        old &&
        old.buffer === s.array &&
        old.size === size &&
        old.normalized === normalized
      ) {
        metrics.reused++;
        return;
      }
      fn.apply(g, args);
      s.layouts.set(index, { buffer: s.array, size, normalized });
    });
  }
  if (mode.includes("share")) {
    wrap("activeTexture", (g, s, fn, args) => {
      s.active = args[0];
      return fn.apply(g, args);
    });
    wrap("bindTexture", (g, s, fn, args) => {
      if (s.active === g.TEXTURE0 && args[0] === g.TEXTURE_2D)
        s.texture = args[1];
      return fn.apply(g, args);
    });
    wrap("texImage2D", (g, s, fn, args) => {
      if (
        window.frameCount < 10 ||
        !window.frameCount ||
        args.length !== 6 ||
        !(args[5] instanceof HTMLCanvasElement)
      )
        return fn.apply(g, args);
      if (
        s.pending ||
        s.active !== g.TEXTURE0 ||
        !s.texture ||
        args.slice(0, 5).join() !== "3553,0,6408,6408,5121"
      )
        fail("upload " + [!!s.pending, s.active, !!s.texture, ...args]);
      s.pending = { args, fn, texture: s.texture };
      metrics.uploads++;
    });
    wrap("drawElements", (g, s, fn, args) => {
      if (!s.pending) return fn.apply(g, args);
      if (
        s.active !== g.TEXTURE0 ||
        s.texture !== s.pending.texture ||
        args.join() !== "4,6,5123,0"
      )
        fail("quad " + args);
      if (!s.checked) {
        for (const [k, v] of [
          [g.TEXTURE_MIN_FILTER, g.LINEAR],
          [g.TEXTURE_MAG_FILTER, g.LINEAR],
          [g.TEXTURE_WRAP_S, g.CLAMP_TO_EDGE],
          [g.TEXTURE_WRAP_T, g.CLAMP_TO_EDGE],
        ])
          if (g.getTexParameter(g.TEXTURE_2D, k) !== v) fail("sampler " + k);
        if (g.getParameter(g.FRAMEBUFFER_BINDING)) fail("framebuffer");
        s.checked = true;
      }
      const id = g.canvas.id;
      try {
        g.canvas.id = "ff-lab-sample-once";
        s.pending.fn.apply(g, s.pending.args);
        metrics.paired++;
      } finally {
        g.canvas.id = id;
        s.pending = null;
      }
    });
  }
  const old = window.measureP5;
  window.measureP5 = (n, g) => {
    if (n === 690) send({ metrics });
    if (n === 697) window.noLoop();
    old(n, g);
  };
}
const source = readFileSync(input, "utf8");
if (
  !source.includes("measureP5(frameCount,gl)") ||
  !source.includes("</script>")
)
  throw Error("Need --time-p5");
for (const mode of ["normal", "cache", "share", "share-cache"]) {
  writeFileSync(
    out + "/p5-" + mode + ".html",
    source.replace(
      "</script>",
      () =>
        ";(" + install.toString() + ")(" + JSON.stringify(mode) + ")</script>",
    ),
  );
}
