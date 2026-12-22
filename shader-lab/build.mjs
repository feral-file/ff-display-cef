import { readFileSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { specialize } from "./optimize.mjs";
const [src, dest, seed = "feral-frame-pacing-20261118"] = process.argv.slice(2);
const html = readFileSync(src, "utf8");
if (
  createHash("sha256").update(html).digest("hex") !==
    "cb3ee76d4343631d31430a29484999a6c5e2b681ae16837e8e9b38ed8bfbc602" ||
  !/^[\w-]+$/.test(seed)
)
  throw Error("Check fixture and seed");
const shader = JSON.parse(
  html.split("fragmentShader:r([").at(-1).split("])});return c.push")[0],
);
const variant = specialize(shader, {
  pure: true,
  highp: true,
  zeroAlphaIsNoOp: true,
  functions: { snoise: { maxAbs: 4, minInput: 1 / 128, input: "d" } },
});
if (variant === shader) throw Error("no specialization");
console.log(variant.slice(-420));
const harness = readFileSync(new URL("measure.js", import.meta.url), "utf8");
writeFileSync(
  dest,
  html
    .replace(
      "<body>",
      () =>
        "<body><script>const variant=" +
        JSON.stringify(variant) +
        ";" +
        harness +
        "</script>",
    )
    .replace(
      "i.setSeed(i.getRandomSeed())",
      "i.setSeed(" + JSON.stringify(seed) + ")",
    )
    .replace("a.update(),t.render(o,n)", "a.update(),window.benchmark(t,o,n)"),
);
