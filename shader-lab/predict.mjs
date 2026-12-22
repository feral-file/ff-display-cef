// Online 3→6→1 tanh network. Learn the next increment of an observed uniform
// on the CPU. A wrong guess may cause an unused prefetch, never a skipped draw.
export function makePredictor() {
  const hidden = 6,
    weights = Array.from({ length: hidden }, (_, i) =>
      Array.from({ length: 4 }, (_, j) => Math.sin(7 * i + j + 1) * 0.45),
    );
  const output = new Float64Array(hidden);
  let last,
    previous = 0,
    example;
  const clamp = (x) => Math.max(-1, Math.min(1, x));
  return (value) => {
    if (!Number.isFinite(value)) return null;
    if (last === undefined) {
      last = value;
      return null;
    }
    const delta = value - last;
    if (example) {
      const { inputs, h, prediction } = example,
        error = clamp(delta * 10) - prediction;
      for (let i = 0; i < hidden; i++) {
        const grad = error * output[i] * (1 - h[i] * h[i]);
        for (let j = 0; j < 4; j++) weights[i][j] += 0.04 * grad * inputs[j];
        output[i] += 0.08 * error * h[i];
      }
    }
    const inputs = [
      clamp(delta * 10),
      clamp(previous * 10),
      Math.tanh(value * 0.2),
      1,
    ];
    const h = weights.map((row) =>
      Math.tanh(row.reduce((n, w, j) => n + w * inputs[j], 0)),
    );
    const prediction = clamp(h.reduce((n, v, i) => n + v * output[i], 0));
    example = { inputs, h, prediction };
    last = value;
    previous = delta;
    return {
      network: value + prediction / 10,
      linear: value + delta,
      hold: value,
    };
  };
}
