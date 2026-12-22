// Offline fallback checks. Do not modify the original fixture tree.
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
const [root, output] = process.argv.slice(2);
const read = (f) => readFileSync(join(root, f), "utf8");
function install() {
  let state = 15371,
    frame = 0;
  Math.random = () =>
    (state = (Math.imul(1664525, state) + 1013904223) >>> 0) / 4294967296;
  const send = (o) =>
    fetch(location.href, { method: "POST", body: JSON.stringify(o) });
  addEventListener("error", (e) => send({ error: e.message }));
  addEventListener("unhandledrejection", (e) =>
    send({ error: String(e.reason) }),
  );
  let start;
  window.measureP5 = (n, g) => {
    if (n === 90) {
      start = performance.now();
      send({ start: "p5" });
    }
    if (n === 690) {
      const elapsed = performance.now() - start;
      send({ end: "p5", elapsed, fps: 600000 / elapsed });
    }
    if (n >= 690) window.takeSample(g);
  };
  const pending = [];
  window.takeSample = (g) => {
    if (frame >= 8) return;
    const w = g.drawingBufferWidth,
      h = g.drawingBufferHeight;
    const pixels = new Uint8Array(w * h * 4);
    g.readPixels(0, 0, w, h, g.RGBA, g.UNSIGNED_BYTE, pixels);
    if (
      g.isContextLost() ||
      g.getError() ||
      !pixels.some((v, i) => i % 4 !== 3 && v !== pixels[i % 4])
    )
      throw Error("invalid frame");
    const index = frame++;
    pending.push(
      crypto.subtle
        .digest("SHA-256", pixels)
        .then((buf) => ({
          index,
          w,
          h,
          hash: Array.from(new Uint8Array(buf), (x) =>
            x.toString(16).padStart(2, "0"),
          ).join(""),
        })),
    );
    if (frame === 8)
      Promise.all(pending).then((frames) => send({ frames, done: true }));
  };
}
const init = "<script>(" + install.toString() + ")()</script>";
const p5 = read("uneasy-dream/sketch.js")
  .replace(/post = loadShader[^;]+;/, "")
  .replace(
    "seed = random(9999999);",
    "randomSeed(314159); seed = random(9999999);post=createShader(" +
      JSON.stringify(read("uneasy-dream/shaders/post.vert")) +
      "," +
      JSON.stringify(read("uneasy-dream/shaders/post.frag")) +
      ");",
  )
  .replace("time = millis()*0.001", "time = frameCount / 30")
  .replace(
    "resetShader();",
    process.argv.includes("--time-p5")
      ? "resetShader();measureP5(frameCount,gl);"
      : "resetShader();if(frameCount>=90)takeSample(gl);",
  );
writeFileSync(
  join(output, "uneasy.html"),
  "<!doctype html>" +
    init +
    "<style>" +
    read("uneasy-dream/style.css") +
    "</style><script>" +
    read("uneasy-dream/p5.min.js") +
    "</script><body><script>" +
    p5 +
    "</script>",
);
const evo = read("evolved/main.js")
  .replace('import {Variator} from "./variator.js"', () =>
    read("evolved/variator.js"),
  )
  .replace("var tick = 0", "var tick = titling_t+1")
  .replace(
    'fetch("vertex.glslv")',
    "Promise.resolve(new Response(" +
      JSON.stringify(read("evolved/vertex.glslv")) +
      "))",
  )
  .replace(
    "fetch(shader_name)",
    () =>
      "Promise.resolve(new Response(" +
      JSON.stringify(read("evolved/x-zebradoorkijk.glslf")) +
      "))",
  )
  .replace(
    "gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4)",
    "gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);takeSample(gl)",
  );
writeFileSync(
  join(output, "evolved.html"),
  "<!doctype html>" +
    init +
    "<style>" +
    read("evolved/main.css") +
    '</style><canvas id="glcanvas"></canvas><div id="overlay"></div><script type="module">' +
    evo +
    "</script>",
);
