// Fixture adapter. The buffer belongs only to this frozen benchmark mesh.
function attachCache(gl, scene, camera, noiseBound) {
  const mesh = scene.children[0].geometry;
  if (!scene.children.every((c) => c.geometry === mesh))
    throw Error("expected immutable shared mesh");
  const indices = mesh.index.array,
    uv = mesh.attributes.uv.array;
  for (let j = 0; j < indices.length; j += 3) {
    const values = [0, 1, 2].map((k) => uv[2 * indices[j + k] + 1]);
    if (Math.max(...values) - Math.min(...values) > 1 / 32)
      throw Error("UV range exceeded");
  }
  const filter = projectedFilter(mesh.attributes.position.array, indices);
  const draw = gl.drawElements.bind(gl),
    buffer = gl.createBuffer();
  const m = new Float32Array(16),
    p = new Float32Array(16);
  let current, mode, plans, predict, prior, stats, seen;
  function key(c, d) {
    const u = c.material.uniforms;
    return plans.band(
      Math.fround(u.power.value),
      Math.fround(u.vv.value),
      Math.fround(d),
      noiseBound,
      1 / 128,
    );
  }
  for (const child of scene.children)
    child.onBeforeRender = () => {
      current = child;
    };
  gl.drawElements = (type, count, format, offset) => {
    if (!mode) return draw(type, count, format, offset);
    if (
      !current ||
      count !== indices.length ||
      offset !== 0 ||
      type !== gl.TRIANGLES ||
      format !== gl.UNSIGNED_SHORT
    )
      throw Error("unexpected topology");
    const start = performance.now();
    const actual = key(current, current.material.uniforms.divider.value);
    stats.draws++;
    if (plans.has(actual)) {
      stats.hits++;
      if (seen && !seen.has(actual)) stats.reused++;
    }
    seen?.add(actual);
    if (prior) {
      stats.forecasts++;
      for (const method of ["hold", "linear", "network"])
        if (key(current, prior[method]) === actual) stats[method]++;
    }
    m.set(current.modelViewMatrix.elements);
    p.set(camera.projectionMatrix.elements);
    const kept = filter(
      m,
      p,
      gl.drawingBufferWidth,
      gl.drawingBufferHeight,
      plans.get(actual),
    );
    stats.removed += indices.length - kept.length;
    const old = gl.getParameter(gl.ELEMENT_ARRAY_BUFFER_BINDING);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, kept, gl.STREAM_DRAW);
    draw(type, kept.length, format, 0);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, old);
    stats.ms += performance.now() - start;
  };
  return {
    reset(name, retainPlans = false) {
      mode = name === "cpu" || name === "neural" ? name : null;
      predict = makePredictor();
      prior = null;
      if (!retainPlans || !plans) plans = makePlans(uv, indices);
      // In a warm sweep, count first hits on keys cached before this pose.
      seen = retainPlans ? new Set() : null;
      stats = {
        draws: 0,
        hits: 0,
        reused: 0,
        forecasts: 0,
        hold: 0,
        linear: 0,
        network: 0,
        removed: 0,
        ms: 0,
        prefetched: 0,
      };
    },
    next(d) {
      if (mode !== "neural") return;
      const start = performance.now();
      prior = predict(d);
      if (prior)
        for (const c of scene.children) {
          const entry = key(c, prior.network);
          if (entry !== -1 && !plans.has(entry)) {
            plans.get(entry);
            stats.prefetched++;
          }
        }
      stats.ms += performance.now() - start;
    },
    summary() {
      return { ...stats, entries: plans.size() };
    },
  };
}
