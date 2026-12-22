import test from "node:test";
import assert from "node:assert/strict";
import { makePredictor } from "./predict.mjs";
test("online MLP learns without reading a future input", () => {
  const predict = makePredictor();
  const errors = { hold: 0, network: 0, linear: 0 };
  let guess;
  for (let i = 0; i < 500; i++) {
    const actual = 3 + Math.cos(i * 0.05);
    if (i >= 100)
      for (const key in errors) errors[key] += Math.abs(actual - guess[key]);
    guess = predict(actual);
  }
  assert.ok(errors.network < errors.hold);
  assert.ok(errors.linear < errors.hold);
});
