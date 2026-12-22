// Independent fixture for additive thresholds, signed gains and the native hook.
import { writeFileSync } from "node:fs";
import { specialize } from "./optimize.mjs";
const fragment = `precision highp float;
uniform float amplitudeDivisor;
uniform float cutoff;
uniform float offset;
float wave(float phase){return sin(phase);}
void main(){
 float weight=gl_FragCoord.x/512.0;
 float signal=wave(offset+gl_FragCoord.y*0.2)*weight/amplitudeDivisor;
 gl_FragColor=vec4(vec3(weight,0.3,0.2),weight+signal>cutoff?weight:0.0);
}`;
const optimized = specialize(fragment, {
  pure: true,
  highp: true,
  zeroAlphaIsNoOp: true,
  functions: { wave: { input: "weight", minInput: 0, maxAbs: 2 } },
});
if (optimized === fragment) throw Error("Missing annotation");
async function compare(sources) {
  const send = (data) =>
    fetch(location.href, { method: "POST", body: JSON.stringify(data) });
  try {
    const gl = document.querySelector("canvas").getContext("webgl");
    const programs = sources.map((fs) => {
      const p = gl.createProgram();
      for (const [type, src] of [
        [
          gl.VERTEX_SHADER,
          "attribute vec2 pos;void main(){gl_Position=vec4(pos,0.,1.);}",
        ],
        [gl.FRAGMENT_SHADER, fs],
      ]) {
        const s = gl.createShader(type);
        gl.shaderSource(s, src);
        gl.compileShader(s);
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS))
          throw Error(gl.getShaderInfoLog(s));
        gl.attachShader(p, s);
      }
      gl.bindAttribLocation(p, 0, "pos");
      gl.linkProgram(p);
      if (!gl.getProgramParameter(p, gl.LINK_STATUS))
        throw Error(gl.getProgramInfoLog(p));
      return p;
    });
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(
      gl.ARRAY_BUFFER,
      new Float32Array([-1, -1, 3, -1, -1, 3]),
      gl.STATIC_DRAW,
    );
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    gl.enable(gl.BLEND);
    gl.blendFuncSeparate(
      gl.SRC_ALPHA,
      gl.ONE_MINUS_SRC_ALPHA,
      gl.ONE,
      gl.ONE_MINUS_SRC_ALPHA,
    );
    for (let phase = 0; phase < 8; phase++) {
      const [a, b] = programs.map((p) => {
        gl.useProgram(p);
        gl.uniform1f(gl.getUniformLocation(p, "offset"), phase);
        gl.uniform1f(gl.getUniformLocation(p, "cutoff"), 0.15 + phase * 0.08);
        gl.uniform1f(
          gl.getUniformLocation(p, "amplitudeDivisor"),
          phase % 2 ? 2 : -3,
        );
        gl.clearColor(0, 0, 0, 1);
        gl.clear(gl.COLOR_BUFFER_BIT);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
        const buf = new Uint8Array(512 * 256 * 4);
        gl.readPixels(0, 0, 512, 256, gl.RGBA, gl.UNSIGNED_BYTE, buf);
        if (
          gl.getError() ||
          gl.isContextLost() ||
          !buf.some((v, i) => i % 4 === 0 && v > 0)
        )
          throw Error("bad read");
        return buf;
      });
      const diff = a.reduce((n, v, i) => n + Number(b[i] !== v), 0);
      await send({ phase, diff });
      if (diff) throw Error("mismatch");
    }
    await send({ done: true });
  } catch (e) {
    await send({ error: String(e) });
  }
}
writeFileSync(
  process.argv[2],
  "<canvas width=512 height=256></canvas><script>(" +
    compare.toString() +
    ")(" +
    JSON.stringify([fragment, optimized]) +
    ")</script>",
);
