// node auto-smoke.mjs OUT.html [negative]. Run separately with fresh caches.
// Expect four FF_CEF_AUTO_PREDICATE messages per positive compilation, zero negative.
import { writeFileSync } from "node:fs";
const negative = process.argv[3] === "negative";
const tests = negative
  ? [
      ["x > lo && x >= hi", "x > lo ? x >= hi : false"],
      ["x > lo && x <= lo", "x > lo ? x <= lo : false"],
      ["x > lo || y >= lo", "x > lo ? true : y >= lo"],
      ["x > lo && bump(x) >= lo", "x > lo ? bump(x) >= lo : false"],
    ]
  : [
      ["x > lo && x >= lo", "x > lo"],
      ["x < lo || x <= lo", "x <= lo"],
      ["x >= 0.25 && x > 0.5", "x > 0.5"],
      ["x < 0.25 || x <= 0.75", "x <= 0.75"],
    ];
function fragment(index) {
  const masks = tests.map((pair) => `(${pair[index]}) ? 1.0 : 0.0`);
  return `precision highp float;
uniform float lo, hi;
float bump(inout float v){v+=0.25;return v;}
void main(){
 float x=(gl_FragCoord.x-0.5)/8.0;
 float y=gl_FragCoord.y;
 float r=${masks[0]};
 float g=${masks[1]};
 float b=${masks[2]};
 float a=${masks[3]};
 gl_FragColor=vec4(r,g,b,(x+a)*0.25);
}`;
}
async function compare(sources, negative) {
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
    for (const p of programs) {
      const names = Array.from(
        { length: gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS) },
        (_, i) => gl.getActiveUniform(p, i).name,
      )
        .sort()
        .join(",");
      if (names !== (negative ? "hi,lo" : "lo"))
        throw Error("uniforms " + names);
    }
    const values = [0, -0, 0.25, 0.5, 0.75, 1, NaN];
    for (const [phase, value] of values.entries()) {
      const [a, b] = programs.map((p) => {
        gl.useProgram(p);
        gl.uniform1f(gl.getUniformLocation(p, "lo"), value);
        if (negative) gl.uniform1f(gl.getUniformLocation(p, "hi"), 0.75);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
        const pixels = new Uint8Array(16 * 4);
        gl.readPixels(0, 0, 16, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
        if (gl.getError() || gl.isContextLost() || !pixels.some(Boolean))
          throw Error("bad read");
        return pixels;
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
  `<canvas width=16 height=1></canvas><script>(${compare})(${JSON.stringify([fragment(0), fragment(1)])},${negative})</script>`,
);
