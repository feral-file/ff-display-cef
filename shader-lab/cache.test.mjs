import test from "node:test";
import assert from "node:assert/strict";
import { makePlans, projectedFilter } from "./cache.mjs";
test("wrong forecasts and evictions never change the requested range", () => {
  const uv = [0, 0.25, 0, 0.26, 0, 0.27, 0, 0.8, 0, 0.81, 0, 0.82],
    idx = [0, 1, 2, 3, 4, 5];
  const p = makePlans(uv, idx, 1);
  const key = p.band(1, 0.55, 5, 2, 0.01);
  assert.deepEqual(p.get(key), [0, 3]);
  p.get(p.band(1, 1, 100, 1, 0));
  assert.equal(p.has(key), false);
  assert.deepEqual(p.get(key), [0, 3]);
  assert.equal(p.get(p.band(1, 1, -1, 1, 0)), null);
});
test("keep slivers and fall back for perspective", () => {
  const idx = new Uint16Array([0, 1, 2, 0, 2, 3]);
  const f = projectedFilter([0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0.9, 0], idx);
  const m = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
  assert.deepEqual([...f(m, m, 100, 100, [0, 6])], [0, 2, 3]);
  const projection = m.slice();
  projection[11] = -1;
  assert.equal(f(m, projection, 100, 100, [0, 6]), idx);
});
