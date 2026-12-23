import { readFileSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { specialize } from "./optimize.mjs";
const args = process.argv.slice(2);
const [src, dest, seed = "feral-frame-pacing-20261118"] = args.filter(
  (arg) => !arg.startsWith("--"),
);
const cpu = args.includes("--cpu");
const soak = args.includes("--soak");
if (
  soak &&
  ["--idle-gaps", "--gaps", "--original-only", "--reference"].some((f) =>
    args.includes(f),
  )
)
  throw Error("Use --soak alone or with --cpu and/or --sweep");
const idle = args.includes("--idle-gaps");
const gaps = idle || args.includes("--gaps");
const originalOnly =
  ((soak || gaps) && !cpu) || args.includes("--original-only");
const sweep = args.includes("--sweep");
const warmCache = args.includes("--warm-cache");
if (warmCache && !(soak && sweep && cpu))
  throw Error("--warm-cache requires --soak --sweep --cpu");
if (gaps && sweep) throw Error("Gap mode requires timed input");
if (!soak && originalOnly && (sweep || cpu))
  throw Error("--original-only requires a plain timed fixture");
const reference =
  args.includes("--reference") || (soak && sweep && originalOnly);
if (reference && !sweep) throw Error("--reference requires --sweep");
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
// test_kernel_bounds.py checks the shared-displacement envelope. Keep the
// looser independent-corner bound as the default control.
const noiseBound = args.includes("--joint-bound") ? 2 : 4;
const variant = specialize(shader, {
  pure: true,
  highp: true,
  zeroAlphaIsNoOp: true,
  functions: { snoise: { maxAbs: noiseBound, minInput: 1 / 128, input: "d" } },
});
if (variant === shader) throw Error("no specialization");
console.log(variant.slice(-420));
const harness =
  `const noiseBound=${noiseBound}, warmCache=${warmCache}, soak=${soak}, originalOnly=${originalOnly}, gaps=${gaps}, idleGaps=${idle}, sweep=${sweep}, reference=${reference}, cpuLab=${cpu};\n` +
  (cpu ? ["cache.mjs", "predict.mjs", "cpu.js", "measure.js"] : ["measure.js"])
    .map((f) =>
      readFileSync(new URL(f, import.meta.url), "utf8").replace(
        /^export /gm,
        "",
      ),
    )
    .join("\n");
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
