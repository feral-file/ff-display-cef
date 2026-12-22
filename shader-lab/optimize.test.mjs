import test from "node:test";
import assert from "node:assert/strict";
import { specialize } from "./optimize.mjs";
const contract = {
  pure: true,
  highp: true,
  zeroAlphaIsNoOp: true,
  functions: { wave: { input: "weight", maxAbs: 1, minInput: 0 } },
};
const source = `
precision highp float;
uniform float gain;
uniform float cutoff;
float wave(float phase) {return sin(phase);}
void main() {
 float weight = abs(gl_FragCoord.x);
 float value = wave(cos(weight)) * weight / gain;
 gl_FragColor = vec4(vec3(value),weight+value>cutoff ? weight : 0.0);
}`;
test("annotates a bounded sine function independent of symbol names", () => {
  const result = specialize(source, contract);
  assert.match(
    result,
    /FF_CEF_BOUNDED_ALPHA\(weight, gain, cutoff, 1\.000000000e\+0, 0\.000000000e\+0\);/,
  );
  assert.equal(specialize(result, contract), result);
});
test("unknown effects and missing contracts leave bytes untouched", () => {
  for (const key of Object.keys(contract))
    assert.equal(specialize(source, { ...contract, [key]: undefined }), source);
  for (const replacement of [
    "texture2D( tex, uv ).x",
    "dFdx(weight)",
    "wave(weight) + cos(weight)",
    "other(weight)",
    "wave(weight++)",
  ]) {
    const s = source.replace("wave(cos(weight))", replacement);
    assert.equal(specialize(s, contract), s);
  }
  for (const s of [
    source.replace(">cutoff", "<cutoff"),
    source.replace(": 0.0", ": 0.1"),
    source.replace("* weight", "* gain"),
    source.replace("float value", "if (gain > 0.) float value"),
  ])
    assert.equal(specialize(s, contract), s);
});

test("reject out-of-domain contracts and ambiguous calls", () => {
  for (const props of [
    { maxAbs: Infinity },
    { maxAbs: 0 },
    { minInput: -1 },
    { input: "other" },
    { maxAbs: 0.1 },
  ]) {
    const functions = { wave: { ...contract.functions.wave, ...props } };
    assert.equal(specialize(source, { ...contract, functions }), source);
  }
  for (const s of [
    source.replace("wave(cos(weight))", "wave(weight) * wave(weight)"),
    source.replace("value =", "value = 1.0 +"),
    source.replace("weight / gain", "weight / (gain + 1.0)"),
    source.replace("weight+value", "weight+value*2.0"),
    source.replace("float value", "discard; float value"),
  ])
    assert.equal(specialize(s, contract), s);
});
