// Cache only view-independent candidate lists. A prediction may warm this
// cache but cannot select the actual draw or suppress a visibility test.
export function makePlans(uv, indices, capacity = 128) {
  const plans = new Map(),
    bins = 32;
  const low = new Float32Array(indices.length / 3),
    high = low.slice();
  for (let j = 0; j < indices.length; j += 3) {
    const a = uv[2 * indices[j] + 1],
      b = uv[2 * indices[j + 1] + 1],
      c = uv[2 * indices[j + 2] + 1];
    low[j / 3] = Math.min(a, b, c);
    high[j / 3] = Math.max(a, b, c);
  }
  function band(power, threshold, divisor, bound, min) {
    if (!(power > 0 && threshold > 0 && divisor > 0 && bound > 0 && min >= 0))
      return -1;
    const start = Math.ceil(bins * min ** (1 / power)) + 1;
    const end = Math.min(
      bins,
      Math.floor(bins * (threshold / (1 + bound / divisor)) ** (1 / power)) - 1,
    );
    return start < end ? start * (bins + 1) + end : -1;
  }
  function get(key) {
    if (key === -1) return null;
    if (plans.has(key)) return plans.get(key);
    const a = Math.floor(key / (bins + 1)) / bins,
      b = (key % (bins + 1)) / bins;
    const ranges = [];
    for (let i = 0; i < low.length; i++) {
      if (low[i] < a || high[i] > b) continue;
      if (ranges.at(-1) === i * 3) ranges[ranges.length - 1] += 3;
      else ranges.push(i * 3, i * 3 + 3);
    }
    if (plans.size >= capacity) plans.delete(plans.keys().next().value);
    plans.set(key, ranges);
    return ranges;
  }
  return { band, get, has: (key) => plans.has(key), size: () => plans.size };
}

export function projectedFilter(vertices, indices) {
  const x = new Float64Array(vertices.length / 3),
    y = x.slice(),
    out = indices.slice();
  return function filter(matrix, projection, width, height, ranges) {
    if (
      !ranges?.length ||
      projection[3] ||
      projection[7] ||
      projection[11] ||
      projection[15] !== 1
    )
      return indices;
    const m = matrix,
      sx = (projection[0] * width) / 2,
      sy = (projection[5] * height) / 2;
    if (
      projection[1] ||
      projection[2] ||
      projection[4] ||
      projection[6] ||
      projection[8] ||
      projection[9]
    )
      return indices;
    for (let i = 0; i < x.length; i++) {
      const j = i * 3,
        a = vertices[j],
        b = vertices[j + 1],
        c = vertices[j + 2];
      x[i] = (m[0] * a + m[4] * b + m[8] * c) * sx;
      y[i] = (m[1] * a + m[5] * b + m[9] * c) * sy;
    }
    let cursor = 0,
      count = 0;
    for (let k = 0; k < ranges.length; k += 2) {
      const begin = ranges[k],
        end = ranges[k + 1];
      out.set(indices.subarray(cursor, begin), count);
      count += begin - cursor;
      for (let j = begin; j < end; j += 3) {
        const a = indices[j],
          b = indices[j + 1],
          c = indices[j + 2];
        const u = x[b] - x[a],
          v = y[b] - y[a],
          r = x[c] - x[a],
          s = y[c] - y[a];
        const area = u * s - v * r;
        // For this fixture the UV span per triangle is at most one bin.
        // Retain uncertain silhouettes where MSAA extrapolates outside the triangle.
        if (
          !(
            area * area >
            Math.max(u * u + v * v, r * r + s * s, (r - u) ** 2 + (s - v) ** 2)
          )
        ) {
          out[count++] = a;
          out[count++] = b;
          out[count++] = c;
        }
      }
      cursor = end;
    }
    out.set(indices.subarray(cursor), count);
    return out.subarray(0, count + indices.length - cursor);
  };
}
