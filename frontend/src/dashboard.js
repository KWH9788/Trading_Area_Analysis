const areas = { "3110002": "독립문역 1번", "3110003": "세검정초등학교" };
const colors = ["#254fbd", "#08796d"];
const colorsBySlot = ["blue", "teal"];
const fields = [
  ["추정매출액", "sales", "amountWon", "원"],
  ["거래 건수", "sales", "transactions", "건"],
  ["전체 점포", "stores", "total", "개"],
  ["일반점포", "stores", "general", "개"],
  ["프랜차이즈 점포", "stores", "franchise", "개"],
];
const $ = (id) => document.getElementById(id);
const form = document.querySelector(".filters");
const number = new Intl.NumberFormat("ko-KR");
const datetime = new Intl.DateTimeFormat("ko-KR", {
  timeZone: "Asia/Seoul", dateStyle: "medium", timeStyle: "short",
});
let activeComparison;
let appliedAreas = [$("area-a").value, $("area-b").value];
let boundaries;

function element(tag, content, className) {
  const node = document.createElement(tag);
  if (content !== undefined) node.textContent = content;
  if (className) node.className = className;
  return node;
}

function badge(id, state, message) {
  const target = $(id);
  target.dataset.state = state;
  target.textContent = message;
}

async function request(path, options) {
  const response = await fetch(path, { cache: "no-store", ...options });
  if (!response.ok) throw new Error(String(response.status));
  return response.json();
}

function setAlternatives(changed, other) {
  if (changed.value === other.value) {
    other.value = Object.keys(areas).find((area) => area !== changed.value);
  }
}

$("area-a").addEventListener("change", () => setAlternatives($("area-a"), $("area-b")));
$("area-b").addEventListener("change", () => setAlternatives($("area-b"), $("area-a")));
form.addEventListener("submit", (event) => {
  event.preventDefault();
  loadComparison();
});

async function loadComparison() {
  activeComparison?.abort();
  const controller = new AbortController();
  activeComparison = controller;
  const quarter = $("quarter").value;
  const selectedAreas = [$("area-a").value, $("area-b").value];
  appliedAreas = selectedAreas;
  renderMap();
  $("comparison-period").textContent = $("quarter").selectedOptions[0].textContent;
  $("comparison-message").hidden = true;
  $("metrics").replaceChildren();
  badge("comparison-status", "loading", "불러오는 중");
  const query = new URLSearchParams({ quarter, industry: "CS100010" });
  selectedAreas.forEach((area) => query.append("area", area));
  try {
    const comparison = await request("/api/comparison?" + query, { signal: controller.signal });
    if (controller.signal.aborted) return;
    badge("comparison-status", comparison.status, {
      ok: "조회 완료", partial: "일부 결측", missing: "데이터 없음",
    }[comparison.status]);
    if (comparison.status !== "missing") renderMetrics(comparison.candidates);
    const message = $("comparison-message");
    message.hidden = comparison.status === "ok";
    message.textContent = comparison.status === "missing" ? "이 조건의 분기 통계를 찾을 수 없습니다." : "누락된 지표는 결측으로 표시합니다.";
  } catch (error) {
    if (controller.signal.aborted) return;
    badge("comparison-status", "error", "조회 오류");
    const message = $("comparison-message");
    message.textContent = error.message === "503" ? "분기 통계 DB에 연결할 수 없습니다." : "분기 통계를 불러오지 못했습니다.";
    message.hidden = false;
  }
}

function renderMetrics(candidates) {
  const table = element("table", undefined, "metrics-table");
  const head = table.createTHead().insertRow();
  const titles = ["지표", ...candidates.map(({ areaCode }) => areas[areaCode])];
  titles.forEach((title) => {
    const column = element("th", title);
    column.scope = "col";
    head.append(column);
  });
  const body = table.createTBody();
  for (const [label, group, key, unit] of fields) {
    const row = body.insertRow();
    const metric = element("th", label);
    metric.scope = "row";
    row.append(metric);
    const values = candidates.map((candidate) => candidate[group]?.[key]);
    const max = Math.max(0, ...values.filter(Number.isFinite));
    values.forEach((value, i) => {
      const cell = row.insertCell();
      if (!Number.isFinite(value)) {
        cell.append(element("small", "결측"));
        return;
      }
      cell.textContent = number.format(value) + " " + unit;
      const bar = element("span", undefined, "bar");
      bar.setAttribute("aria-hidden", "true");
      const fill = element("i", undefined, colorsBySlot[i]);
      fill.style.width = (max === 0 ? 0 : value / max * 100) + "%";
      bar.append(fill);
      cell.append(bar);
    });
  }
  $("metrics").replaceChildren(table);
}

function setTime(id, date) {
  const container = $(id);
  if (!date) {
    container.textContent = "—";
    return;
  }
  const time = element("time", datetime.format(new Date(date)) + " KST");
  time.dateTime = date;
  container.replaceChildren(time);
}

async function loadPopulation() {
  const refresh = $("population-refresh");
  refresh.disabled = true;
  badge("population-status", "loading", "불러오는 중");
  $("population-range").textContent = "—";
  setTime("population-observed", null);
  setTime("population-collected", null);
  try {
    const result = await request("/api/population?place=POI009");
    badge("population-status", result.status, {
      within_window: "최근 관측", stale: "오래된 관측", future_time: "관측 시각 오류", missing: "관측 없음",
    }[result.status]);
    const observation = result.observation;
    if (observation && result.status !== "future_time") {
      $("population-range").textContent = number.format(observation.min) + " ~ " + number.format(observation.max) + "명";
    }
    setTime("population-observed", observation?.observedAt);
    setTime("population-collected", result.latestImportedResponse?.collectedAt);
    const approximate = result.latestImportedResponse?.timeBasis === "run_start_approx" ? " 수집 시각은 실행 시작으로 근사했습니다." : "";
    $("population-note").textContent = ({
      within_window: "관측 후 " + result.maxAgeSeconds / 60 + "분 이내입니다.",
      stale: "최근 관측이 오래되어 과거 관측값을 표시합니다.",
      future_time: "관측 시각이 미래여서 인구 범위를 표시하지 않습니다.",
      missing: "저장된 관측이 없습니다.",
    })[result.status] + approximate;
  } catch (error) {
    badge("population-status", "error", "조회 오류");
    $("population-note").textContent = error.message === "503" ? "인구 DB에 연결할 수 없습니다." : "인구 현황을 불러오지 못했습니다.";
  } finally {
    refresh.disabled = false;
  }
}

function renderMap() {
  if (!boundaries) return;
  const features = appliedAreas.map((area) => boundaries.features.find((item) => item.id === area));
  const map = $("map");
  const frame = $("map-frame");
  const width = frame.clientWidth;
  const height = frame.clientHeight;
  const dpr = window.devicePixelRatio || 1;
  map.width = Math.round(width * dpr);
  map.height = Math.round(height * dpr);
  const context = map.getContext("2d");
  context.scale(dpr, dpr);
  const points = features.flatMap((feature) => feature.geometry.coordinates.flat());
  const lonScale = Math.cos(points[0][1] * Math.PI / 180);
  const west = Math.min(...points.map(([lon]) => lon));
  const east = Math.max(...points.map(([lon]) => lon));
  const south = Math.min(...points.map(([, lat]) => lat));
  const north = Math.max(...points.map(([, lat]) => lat));
  const scale = Math.min((width - 110) / ((east - west) * lonScale), (height - 92) / (north - south));
  const project = ([lon, lat]) => [
    width / 2 + (lon - (west + east) / 2) * scale * lonScale,
    height / 2 - (lat - (south + north) / 2) * scale,
  ];

  context.strokeStyle = "#d6e3ef";
  context.fillStyle = "#4d637d";
  context.font = "11px system-ui";
  for (let lon = Math.ceil(west / 0.005) * 0.005; lon <= east; lon += 0.005) {
    const [x] = project([lon, south]);
    context.beginPath();
    context.moveTo(x, 0);
    context.lineTo(x, height - 28);
    context.stroke();
    context.fillText(lon.toFixed(3) + "°E", x + 4, height - 13);
  }
  for (let lat = Math.ceil(south / 0.005) * 0.005; lat <= north; lat += 0.005) {
    const [, y] = project([west, lat]);
    context.beginPath();
    context.moveTo(0, y);
    context.lineTo(width, y);
    context.stroke();
    context.fillText(lat.toFixed(3) + "°N", 8, y - 5);
  }

  features.forEach((feature, i) => {
    context.beginPath();
    for (const ring of feature.geometry.coordinates) {
      ring.forEach((point, j) => {
        const [x, y] = project(point);
        if (j === 0) context.moveTo(x, y);
        else context.lineTo(x, y);
      });
      context.closePath();
    }
    context.fillStyle = colors[i] + "35";
    context.strokeStyle = colors[i];
    context.lineWidth = 2;
    context.fill("evenodd");
    context.stroke();
    const [x, y] = project(feature.properties.label);
    const label = i === 0 ? "A" : "B";
    context.beginPath();
    context.arc(x, y, 10, 0, 2 * Math.PI);
    context.fillStyle = colors[i];
    context.fill();
    context.fillStyle = "#fff";
    context.font = "bold 11px system-ui";
    context.textAlign = "center";
    context.textBaseline = "middle";
    context.fillText(label, x, y);
  });

  const legend = features.map(({ properties }, i) => {
    const entry = element("li");
    const swatch = element("span", undefined, "swatch " + colorsBySlot[i]);
    swatch.setAttribute("aria-hidden", "true");
    entry.append(swatch, (i === 0 ? "A " : "B ") + properties.name + " · " + properties.neighborhood);
    return entry;
  });
  $("map-legend").replaceChildren(...legend);
}

async function loadMap() {
  try {
    const data = await request("/api/boundaries");
    if (data.type !== "FeatureCollection" || !Object.keys(areas).every((area) =>
      data.features.some((feature) => feature.id === area && feature.geometry.type === "Polygon"))) {
      throw new Error("boundary format");
    }
    boundaries = data;
    $("map-status").hidden = true;
    $("map").hidden = false;
    $("map-source").append(" · " + data.source.fileUpdatedOn + " 공개 파일 · 2025년 통계 집계 경계와의 일치 여부는 미확인");
    renderMap();
  } catch (error) {
    $("map").hidden = true;
    $("map-status").hidden = false;
    $("map-status").textContent = error.message === "404" ? "준비된 상권 경계 파일이 없습니다." : "상권 경계를 불러오지 못했습니다.";
  }
}

$("population-refresh").addEventListener("click", loadPopulation);
new ResizeObserver(renderMap).observe($("map-frame"));
loadComparison();
loadPopulation();
loadMap();
