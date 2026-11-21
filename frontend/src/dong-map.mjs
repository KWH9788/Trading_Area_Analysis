const minZoom = 1;
const maxZoom = 8;
const dragThreshold = 5;
const clamp = (value, low, high) => Math.min(high, Math.max(low, value));

export function mapTransform(view, span) {
  const scale = Math.min(view.width / span.width, view.height / span.height) * 0.88 * view.zoom;
  return {
    scale,
    left: (view.width - span.width * scale) / 2 + view.x,
    top: (view.height - span.height * scale) / 2 + view.y,
  };
}

export function zoomMap(view, zoom, point) {
  const nextZoom = clamp(zoom, minZoom, maxZoom);
  const ratio = nextZoom / view.zoom;
  const x = point.x - view.width / 2;
  const y = point.y - view.height / 2;
  return { ...view, zoom: nextZoom, x: x - (x - view.x) * ratio, y: y - (y - view.y) * ratio };
}

export function previewPosition(point, size, viewport, detail) {
  const margin = 8;
  const gap = 16;
  let best;
  let bestOverlap = Infinity;
  for (const preferredX of [point.x + gap, point.x - size.width - gap]) {
    for (const preferredY of [point.y + gap, point.y - size.height - gap]) {
      const x = clamp(preferredX, margin, Math.max(margin, viewport.width - size.width - margin));
      const y = clamp(preferredY, margin, Math.max(margin, viewport.height - size.height - margin));
      const right = x + size.width;
      const bottom = y + size.height;
      if (x <= point.x && point.x <= right && y <= point.y && point.y <= bottom) continue;
      const overlap = detail
        ? Math.max(0, Math.min(detail.right, right) - Math.max(detail.left, x))
          * Math.max(0, Math.min(detail.bottom, bottom) - Math.max(detail.top, y))
        : 0;
      if (overlap < bestOverlap) {
        best = { x, y };
        bestOverlap = overlap;
      }
    }
  }
  return best ?? { x: margin, y: margin };
}

function constrain(view, span) {
  const { scale } = mapTransform(view, span);
  const width = span.width * scale;
  const height = span.height * scale;
  const maxX = (view.width + width) / 2 - Math.min(96, width / 2, view.width / 2);
  const maxY = (view.height + height) / 2 - Math.min(96, height / 2, view.height / 2);
  return { ...view, x: clamp(view.x, -maxX, maxX), y: clamp(view.y, -maxY, maxY) };
}

function prepare(features) {
  const polygons = features.map(({ id, geometry }) => ({
    code: id,
    rings: geometry.type === "Polygon" ? geometry.coordinates : geometry.coordinates.flat(),
  }));
  let west = Infinity;
  let south = Infinity;
  let east = -Infinity;
  let north = -Infinity;
  for (const { rings } of polygons) {
    for (const ring of rings) {
      for (const [x, y] of ring) {
        west = Math.min(x, west);
        south = Math.min(y, south);
        east = Math.max(x, east);
        north = Math.max(y, north);
      }
    }
  }
  if (!(east > west && north > south)) return null;
  const longitudeScale = Math.cos((north + south) * Math.PI / 360);
  const paths = new Map(polygons.map(({ code, rings }) => {
    const path = new Path2D();
    let left = Infinity;
    let top = Infinity;
    let right = -Infinity;
    let bottom = -Infinity;
    for (const ring of rings) {
      ring.forEach(([longitude, latitude], index) => {
        const x = (longitude - west) * longitudeScale;
        const y = north - latitude;
        if (index === 0) path.moveTo(x, y);
        else path.lineTo(x, y);
        left = Math.min(left, x);
        top = Math.min(top, y);
        right = Math.max(right, x);
        bottom = Math.max(bottom, y);
      });
      path.closePath();
    }
    return [code, { path, left, top, right, bottom }];
  }));
  return { paths, span: { width: (east - west) * longitudeScale, height: north - south } };
}

export function mountDongMap(frame, { fillFor, preview, pin }) {
  const canvas = frame.querySelector("#dong-map");
  const outline = frame.querySelector("#dong-highlight");
  const context = canvas.getContext("2d");
  const highlight = outline.getContext("2d");
  const zoomIn = document.querySelector("#zoom-in");
  const zoomOut = document.querySelector("#zoom-out");
  const reset = document.querySelector("#reset-view");
  let view = { width: 0, height: 0, x: 0, y: 0, zoom: minZoom };
  let pixelRatio = 1;
  let geography;
  let gesture;
  let pinnedCode;
  let previewCode;
  let frameRequest = 0;

  function clear(ctx) {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
  }

  function project(ctx) {
    const transform = mapTransform(view, geography.span);
    const { scale, left, top } = transform;
    ctx.setTransform(scale * pixelRatio, 0, 0, scale * pixelRatio, left * pixelRatio, top * pixelRatio);
    return transform;
  }

  function drawHighlight() {
    clear(highlight);
    if (!geography || !view.width || !view.height || (!pinnedCode && !previewCode)) return;
    const { scale } = project(highlight);
    highlight.lineJoin = "round";
    for (const code of [previewCode, pinnedCode]) {
      const selected = geography.paths.get(code);
      if (!selected || !fillFor(code)) continue;
      const fixed = code === pinnedCode;
      highlight.lineWidth = (fixed ? 5 : 3.5) / scale;
      highlight.strokeStyle = "#fff";
      highlight.stroke(selected.path);
      highlight.lineWidth = (fixed ? 2.5 : 1.6) / scale;
      highlight.strokeStyle = fixed ? "#133d36" : "#167566";
      highlight.stroke(selected.path);
    }
  }

  function draw() {
    frameRequest = 0;
    clear(context);
    if (!geography || !view.width || !view.height) return;
    const { scale, left, top } = project(context);
    context.lineWidth = 0.8 / scale;
    context.strokeStyle = "#f8faf9";
    context.lineJoin = "round";
    for (const [code, shape] of geography.paths) {
      const color = fillFor(code);
      if (!color || shape.right * scale + left < 0 || shape.left * scale + left > view.width
        || shape.bottom * scale + top < 0 || shape.top * scale + top > view.height) continue;
      context.fillStyle = color;
      context.fill(shape.path, "evenodd");
      context.stroke(shape.path);
    }
    context.setTransform(1, 0, 0, 1, 0, 0);
    drawHighlight();
  }

  function render() {
    if (!frameRequest) frameRequest = requestAnimationFrame(draw);
  }

  function updateView(next) {
    view = geography ? constrain(next, geography.span) : next;
    zoomIn.disabled = !geography || view.zoom === maxZoom;
    zoomOut.disabled = !geography || view.zoom === minZoom;
    reset.disabled = !geography || (view.zoom === minZoom && view.x === 0 && view.y === 0);
    render();
  }

  function center() {
    return { x: view.width / 2, y: view.height / 2 };
  }

  function zoom(factor, point = center()) {
    if (!geography) return;
    preview(undefined);
    updateView(zoomMap(view, view.zoom * factor, point));
  }

  function pointAt(event) {
    const { left, top } = frame.getBoundingClientRect();
    return { x: event.clientX - left, y: event.clientY - top };
  }

  function hit(point) {
    if (!geography || !view.width || !view.height) return undefined;
    const { scale, left, top } = mapTransform(view, geography.span);
    const x = (point.x - left) / scale;
    const y = (point.y - top) / scale;
    for (const [code, shape] of geography.paths) {
      if (x < shape.left || x > shape.right || y < shape.top || y > shape.bottom || !fillFor(code)) continue;
      if (context.isPointInPath(shape.path, x, y, "evenodd")) return code;
    }
    return undefined;
  }

  canvas.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 || gesture || !geography) return;
    preview(undefined);
    gesture = { id: event.pointerId, start: pointAt(event), x: view.x, y: view.y, panning: false };
    canvas.setPointerCapture(event.pointerId);
  });
  canvas.addEventListener("pointermove", (event) => {
    const point = pointAt(event);
    if (!gesture) {
      if (event.pointerType !== "touch") preview(hit(point), point);
      return;
    }
    if (event.pointerId !== gesture.id) return;
    const dx = point.x - gesture.start.x;
    const dy = point.y - gesture.start.y;
    if (!gesture.panning && Math.hypot(dx, dy) < dragThreshold) return;
    gesture.panning = true;
    canvas.classList.add("is-panning");
    updateView({ ...view, x: gesture.x + dx, y: gesture.y + dy });
  });
  canvas.addEventListener("pointerup", (event) => {
    if (gesture?.id !== event.pointerId) return;
    if (!gesture.panning) {
      const code = hit(pointAt(event));
      if (code) pin(code);
    }
    finishGesture(event);
  });
  function finishGesture(event) {
    if (gesture?.id !== event.pointerId) return;
    gesture = undefined;
    canvas.classList.remove("is-panning");
  }
  canvas.addEventListener("lostpointercapture", finishGesture);
  canvas.addEventListener("pointercancel", finishGesture);
  canvas.addEventListener("pointerleave", () => preview(undefined));
  window.addEventListener("blur", () => preview(undefined));
  canvas.addEventListener("wheel", (event) => {
    if (!geography || gesture) return;
    event.preventDefault();
    const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? view.height : 1;
    zoom(Math.exp(-event.deltaY * unit * 0.0025), pointAt(event));
  }, { passive: false });
  canvas.addEventListener("keydown", (event) => {
    const offsets = { ArrowLeft: [48, 0], ArrowRight: [-48, 0], ArrowUp: [0, 48], ArrowDown: [0, -48] };
    const offset = offsets[event.key];
    if (!geography || (!offset && !["+", "=", "-"].includes(event.key))) return;
    event.preventDefault();
    if (offset) {
      preview(undefined);
      updateView({ ...view, x: view.x + offset[0], y: view.y + offset[1] });
    } else {
      zoom(event.key === "-" ? 1 / 1.4 : 1.4);
    }
  });

  zoomIn.addEventListener("click", () => zoom(1.4));
  zoomOut.addEventListener("click", () => zoom(1 / 1.4));
  reset.addEventListener("click", () => {
    preview(undefined);
    updateView({ ...view, x: 0, y: 0, zoom: minZoom });
  });

  new ResizeObserver(() => {
    const { width, height } = frame.getBoundingClientRect();
    pixelRatio = window.devicePixelRatio || 1;
    canvas.width = outline.width = Math.round(width * pixelRatio);
    canvas.height = outline.height = Math.round(height * pixelRatio);
    preview(undefined);
    updateView({ ...view, width, height });
  }).observe(frame);

  return {
    setBoundaries(features) {
      geography = prepare(features);
      canvas.hidden = outline.hidden = !geography;
      updateView(view);
      return Boolean(geography);
    },
    select(pinned, hovered) {
      pinnedCode = pinned;
      previewCode = hovered;
      drawHighlight();
    },
    render,
  };
}
