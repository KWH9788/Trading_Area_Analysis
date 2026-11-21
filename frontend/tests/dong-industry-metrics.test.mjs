import assert from "node:assert/strict";
import test from "node:test";
import { quarterLabel, trendPoints } from "../src/dong-industry-metrics.mjs";

test("trend positions keep the missing quarter empty and include a real zero", () => {
  assert.deepEqual(trendPoints([12, null, 0, 6], 65, 25, 2), [
    { x: 2, y: 2 }, null, { x: 2 + (61 / 3) * 2, y: 23 }, { x: 63, y: 12.5 },
  ]);
});

test("all missing values have no points, including when zero alone would have a point", () => {
  assert.deepEqual(trendPoints([null, null], 68, 25, 3), [null, null]);
  assert.deepEqual(trendPoints([null, 0], 68, 25, 3), [null, { x: 65, y: 12.5 }]);
  assert.equal(quarterLabel(20243), "2024년 3분기");
});
