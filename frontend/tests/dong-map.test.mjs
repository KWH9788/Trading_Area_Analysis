import assert from "node:assert/strict";
import test from "node:test";
import { mapTransform, zoomMap } from "../src/dong-map.mjs";

const view = { width: 1200, height: 800, zoom: 1, x: 0, y: 0 };
const span = { width: 0.42, height: 0.28 };

function worldPoint(position, transform) {
  return {
    x: (position.x - transform.left) / transform.scale,
    y: (position.y - transform.top) / transform.scale,
  };
}

test("the initial view fits the Seoul outline inside the viewport", () => {
  const { left, top, scale } = mapTransform(view, span);
  assert.ok(left > 0 && top > 0);
  assert.ok(left + span.width * scale < view.width);
  assert.ok(top + span.height * scale < view.height);
});

test("zoom keeps the same map coordinate under the cursor after a pan", () => {
  const panned = { ...view, zoom: 2, x: 35, y: -80 };
  const cursor = { x: 890, y: 260 };
  const before = worldPoint(cursor, mapTransform(panned, span));
  const after = worldPoint(cursor, mapTransform(zoomMap(panned, 4, cursor), span));
  assert.ok(Math.abs(after.x - before.x) < 1e-10);
  assert.ok(Math.abs(after.y - before.y) < 1e-10);
});

test("wheeling past the zoom limits leaves the camera at its limit", () => {
  const cursor = { x: 110, y: 220 };
  assert.deepEqual(zoomMap(view, 0.5, cursor), view);
  const maximum = zoomMap(view, 100, cursor);
  assert.equal(maximum.zoom, 8);
  assert.deepEqual(zoomMap(maximum, 100, cursor), maximum);
});
