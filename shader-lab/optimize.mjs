// Offline specialization for an audited, pure, highp fragment shader.
// The caller supplies bounds and state guarantees. Never infer purity from a name.
export function specialize(source, contract) {
  const clean = source.replace(/\/\*[\s\S]*?\*\/|\/\/[^\n]*/g, (m) =>
    " ".repeat(m.length),
  );
  if (
    !contract?.zeroAlphaIsNoOp ||
    !contract.pure ||
    !contract.highp ||
    /#(?!define GLSLIFY[ \t]+1[ \t]*[\r\n])|\b(?:discard|gl_FragDepth\w*|dFdx|dFdy|fwidth|inout)\b|\btexture\w*\s*\(/.test(
      clean,
    )
  )
    return source;
  const main = /void\s+main\s*\(\s*(?:void)?\s*\)\s*\{([^{}]*)\}\s*$/.exec(
    clean,
  );
  if (!main) return source;
  const body = main[1],
    start = main.index + main[0].indexOf("{") + 1;
  const tail =
    /gl_FragColor\s*=\s*vec4\s*\(([^;]*),\s*(\w+)\s*([+-])\s*(\w+)\s*(>=|>)\s*(\w+)\s*\?\s*\w+\s*:\s*0\.0+\s*\)\s*;\s*$/.exec(
      body,
    );
  if (!tail) return source;
  const [, rgb, x, , y, , threshold] = tail;
  if (/[=;?]/.test(rgb)) return source;
  const decl =
    /float\s+(\w+)\s*=\s*(\w+)\s*\(([^;]*)\)\s*(?:\*\s*(\w+)\s*)?(?:\/\s*(\w+)\s*)?;\s*$/.exec(
      body.slice(0, tail.index),
    );
  if (!decl || decl[1] !== y || /[=;?]|\+\+|--/.test(decl[3])) return source;
  const [, , fn, , scale, divisor] = decl;
  const spec =
    contract.functions &&
    Object.hasOwn(contract.functions, fn) &&
    contract.functions[fn];
  if (
    !spec ||
    !Number.isFinite(spec.maxAbs) ||
    spec.maxAbs <= 0 ||
    !Number.isFinite(spec.minInput) ||
    spec.minInput < 0 ||
    spec.input !== x
  )
    return source;
  if (!scale || !divisor || scale !== x || source.includes("ffPureBound"))
    return source;
  // Reject extra arithmetic captured between the call and its scaling factors.
  let depth = 0;
  for (const ch of decl[3]) {
    if (ch === "(") depth++;
    if (ch === ")" && --depth < 0) return source;
  }
  if (depth !== 0 || /\+\+|--|\b(?:out|inout)\b/.test(clean)) return source;
  if (![spec.minInput, spec.maxAbs].every((v) => Math.fround(v) === v))
    return source;
  const prefix = body.slice(0, decl.index);
  if (
    !new RegExp("\\bfloat\\s+" + x + "\\s*=").test(prefix) ||
    /\b(if|for|while|return)\b/.test(prefix)
  )
    return source;
  for (const name of [threshold, divisor].filter(Boolean)) {
    if (
      !new RegExp("\\buniform\\s+float\\s+" + name + "\\s*;").test(clean) ||
      new RegExp("\\bfloat\\s+" + name + "\\b").test(prefix)
    )
      return source;
  }
  const at = start + decl.index;
  // Pass only the range contract. ANGLE independently resolves the scale,
  // divisor, target and condition by typed AST node and variable identity.
  const hook =
    "highp float ffPureBound(highp float x, highp float b, highp float lo){return x;}\n";
  const call = at + decl[0].indexOf(fn, decl[0].indexOf("=") + 1);
  const end = call + decl[0].slice(call - at).lastIndexOf(")") + 1;
  return (
    hook +
    source.slice(0, call) +
    "ffPureBound(" +
    source.slice(call, end) +
    ", " +
    spec.maxAbs.toExponential(9) +
    ", " +
    spec.minInput.toExponential(9) +
    ")" +
    source.slice(end)
  );
}
