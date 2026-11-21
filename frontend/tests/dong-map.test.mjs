import assert from "node:assert/strict";
import test from "node:test";
import { mapTransform, previewPosition, zoomMap } from "../src/dong-map.mjs";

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

test("the cursor preview stays inside the bottom-right edge", () => {
  const size = { width: 330, height: 430 };
  const point = { x: 1180, y: 770 };
  const { x, y } = previewPosition(point, size, view);
  assert.ok(x >= 8 && x + size.width <= view.width - 8);
  assert.ok(y >= 8 && y + size.height <= view.height - 8);
  assert.ok(y + size.height < point.y);
});

test("the cursor preview goes to the other side of a moved detail panel", () => {
  const point = { x: 590, y: 290 };
  const size = { width: 330, height: 430 };
  const right = { left: 810, top: 60, right: 1120, bottom: 660 };
  const left = { left: 100, top: 60, right: 410, bottom: 660 };
  assert.equal(previewPosition(point, size, view, right).x, 244);
  assert.equal(previewPosition(point, size, view, left).x, 606);
});
