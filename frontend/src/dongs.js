const find = (selector) => document.querySelector(selector);
const form = find("#dong-filters");
const industry = find("#industry");
const dongSelect = find("#dong");
const canvas = find("#dong-map");
const context = canvas.getContext("2d");
const weekdays = ["월", "화", "수", "목", "금", "토", "일"];
const people = new Intl.NumberFormat("ko-KR", { maximumFractionDigits: 2 });
const units = new Intl.NumberFormat("ko-KR");
const percent = new Intl.NumberFormat("ko-KR", { style: "percent", maximumFractionDigits: 2 });
const colors = ["#c6e8d9", "#86ceb5", "#4aae92", "#217f69", "#0a5146"];
const statusColors = { zero: "#fff7d1", insufficient_weekdays: "#9b8cb2", missing: "#c9cdd1" };
const statusLabels = { zero: "0명", insufficient_weekdays: "선택 요일 자료 부족", missing: "자료 없음" };

let catalog;
let areas = new Map();
let metrics = new Map();
let features = [];
let paths = [];
let selected;
let step = 1;
let populationRequest;
let industryRequest;
let industryStatus = "";

function addChoices(id, name, choices, checked) {
  find(id).replaceChildren(...choices.map(([value, label]) => {
    const item = document.createElement("label");
    const input = document.createElement("input");
    Object.assign(input, { type: "checkbox", name, value, defaultChecked: checked.includes(value) });
    item.append(input, label);
    return item;
  }));
}

for (let hour = 0; hour <= 24; hour++) {
  const label = `${String(hour).padStart(2, "0")}:00`;
  if (hour < 24) find("#start").add(new Option(label, hour));
  if (hour > 0) find("#end").add(new Option(label, hour));
}
find("#start").value = "14";
find("#end").value = "17";
addChoices("#weekdays", "weekday", weekdays.map((day, index) => [index + 1, `${day}요일`]), [6]);

async function json(url, signal) {
  const response = await fetch(url, { signal });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

function scale(maximum) {
  const unit = 10 ** Math.floor(Math.log10(maximum / colors.length));
  return Math.max(0.01, Math.ceil(maximum / colors.length / unit) * unit);
}

function renderLegend() {
  const entries = Object.entries(statusColors).map(([status, color]) => [color, statusLabels[status]]);
  if (step > 0) {
    entries.unshift(...colors.map((color, index) => {
      const lower = people.format(index * step);
      const upper = people.format((index + 1) * step);
      return [color, `${lower} 초과 ~ ${upper}명`];
    }));
  }
  find("#dong-legend").replaceChildren(...entries.map(([color, label]) => {
    const item = document.createElement("li");
    const swatch = document.createElement("span");
    swatch.className = "swatch";
    swatch.style.background = color;
    item.append(swatch, label);
    return item;
  }));
}

function draw() {
  const bounds = canvas.getBoundingClientRect();
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.round(bounds.width * ratio);
  canvas.height = Math.round(bounds.height * ratio);
  if (!canvas.width || !canvas.height || !features.length) return;
  const polygons = features.filter((feature) => areas.has(feature.id)).map((feature) => ({
    code: feature.id,
    rings: feature.geometry.type === "Polygon" ? feature.geometry.coordinates : feature.geometry.coordinates.flat(),
  }));
  const coordinates = polygons.flatMap(({ rings }) => rings.flat());
  if (!coordinates.length) {
    paths = [];
    return;
  }
  let west = Infinity;
  let north = -Infinity;
  let east = -Infinity;
  let south = Infinity;
  for (const [x, y] of coordinates) {
    west = Math.min(west, x);
    east = Math.max(east, x);
    south = Math.min(south, y);
    north = Math.max(north, y);
  }
  const xFactor = Math.cos((north + south) * Math.PI / 360);
  const spanX = (east - west) * xFactor;
  const spanY = north - south;
  const fit = Math.min(canvas.width / spanX, canvas.height / spanY) * 0.92;
  const left = (canvas.width - spanX * fit) / 2;
  const top = (canvas.height - spanY * fit) / 2;
  paths = polygons.map(({ code, rings }) => {
    const path = new Path2D();
    for (const ring of rings) {
      ring.forEach(([x, y], index) => {
        path[index === 0 ? "moveTo" : "lineTo"](left + (x - west) * xFactor * fit, top + (north - y) * fit);
      });
      path.closePath();
    }
    return { code, path };
  });
  paint();
}

function paint() {
  context.clearRect(0, 0, canvas.width, canvas.height);
  context.lineWidth = 0.7 * (window.devicePixelRatio || 1);
  context.strokeStyle = "#fff";
  for (const { code, path } of paths) {
    const area = areas.get(code);
    context.fillStyle = area.status === "ok"
      ? area.targetMean === 0 ? statusColors.zero : colors[Math.min(colors.length - 1, Math.ceil(area.targetMean / step) - 1)]
      : statusColors[area.status];
    context.fill(path, "evenodd");
    context.stroke(path);
  }
  const active = paths.find(({ code }) => code === selected);
  if (active) {
    context.lineWidth = 2.5 * (window.devicePixelRatio || 1);
    context.strokeStyle = "#163349";
    context.stroke(active.path);
  }
}

function populationText(value) {
  if (value == null) return "자료 없음";
  return value > 0 && value < 0.01 ? "0.01명 미만" : `${people.format(value)}명`;
}

function row(list, label, value) {
  const item = document.createElement("div");
  const term = document.createElement("dt");
  const description = document.createElement("dd");
  term.textContent = label;
  description.textContent = value;
  item.append(term, description);
  list.append(item);
}

function renderDetail() {
  const area = areas.get(selected);
  const panel = find("#dong-detail");
  if (!area) {
    panel.textContent = "지도에 커서를 올리거나 목록에서 행정동을 선택하세요.";
    return;
  }
  const title = document.createElement("h3");
  title.textContent = [area.district, area.name ?? area.code].filter(Boolean).join(" ");
  const group = document.createElement("dl");
  row(group, "평균 타겟 인구", statusLabels[area.status] ?? populationText(area.targetMean));
  row(group, "내국인 생활인구 중 비율", area.targetShare == null ? "자료 없음" : percent.format(area.targetShare));
  row(group, "마지막 유효 관측일", area.lastObservedOn ?? "자료 없음");
  for (const day of area.weekdays) {
    row(group, `${weekdays[day.weekday - 1]}요일`, `${populationText(day.targetMean)} (${day.validDays}/8회)`);
  }
  if (!features.some((feature) => feature.id === area.code)) row(group, "지도", "연결된 참고 경계 없음");
  if (area.previous.length) {
    for (const day of area.previous) {
      row(group, `이전 참고값 · ${weekdays[day.weekday - 1]}요일`,
        `${populationText(day.targetMean)} (${day.lastObservedOn})`);
    }
  }

  const quarter = catalog?.quarter;
  const business = document.createElement("div");
  business.className = "metric-group";
  const heading = document.createElement("strong");
  const chosen = industry.selectedOptions[0]?.textContent;
  heading.textContent = quarter
    ? `${chosen} · ${quarter.slice(0, 4)}년 ${quarter.at(-1)}분기 참고 지표` : "업종 참고 지표";
  const values = document.createElement("dl");
  const entry = metrics.get(area.code);
  const stores = entry?.stores;
  const sales = entry?.sales;
  row(values, "전체 점포 수", industryStatus || (stores == null ? "자료 없음" : `${units.format(stores)}개`));
  row(values, "추정매출", industryStatus || (sales == null ? "자료 없음" : `${units.format(sales)}원`));
  const sources = document.createElement("p");
  sources.className = "meta sources";
  const storeSource = document.createElement("a");
  const salesSource = document.createElement("a");
  storeSource.href = "https://data.seoul.go.kr/dataList/OA-22172/S/1/datasetView.do";
  storeSource.textContent = "서울시 점포";
  salesSource.href = "https://data.seoul.go.kr/dataList/OA-22175/S/1/datasetView.do";
  salesSource.textContent = "서울시 추정매출";
  sources.append("출처 ", storeSource, " · ", salesSource);
  business.append(heading, values, sources);
  panel.replaceChildren(title, group, business);
}

function select(code) {
  if (code === selected) return;
  selected = code;
  dongSelect.value = code ?? "";
  paint();
  renderDetail();
}

function updateCoverage() {
  const mapped = features.filter((feature) => areas.has(feature.id)).length;
  find("#coverage").textContent = areas.size
    ? `참고 경계 연결 ${mapped}/${areas.size}개 동 · 경계가 없는 동은 행정동 선택 목록에서 확인하세요.` : "";
}

async function loadPopulation(event) {
  event?.preventDefault();
  const data = new FormData(form);
  const ages = data.getAll("age");
  const days = data.getAll("weekday");
  const start = Number(data.get("start"));
  const end = Number(data.get("end"));
  const message = find("#filter-error");
  message.textContent = "";
  if (!ages.length || !days.length || start >= end) {
    message.textContent = "연령층과 요일을 하나 이상 선택하고, 종료 시각을 시작 시각 뒤로 설정하세요.";
    return;
  }
  populationRequest?.abort();
  const request = new AbortController();
  populationRequest = request;
  const params = new URLSearchParams({
    age: ages.join(","), sex: data.get("sex"), weekday: days.join(","), start, end,
  });
  find("#period").textContent = "조건에 맞는 자료를 불러오는 중입니다.";
  find("#applied").textContent = "";
  areas.clear();
  paths = [];
  paint();
  renderDetail();
  find("#coverage").textContent = "";
  find("#dong-legend").replaceChildren();
  dongSelect.disabled = true;
  try {
    const result = await json(`/api/dongs/population?${params}`, request.signal);
    if (populationRequest !== request) return;
    find("#period").textContent = result.periodEnd
      ? `${result.periodStart} ~ ${result.periodEnd} · 최신 자료 ${result.ageDays}일 전`
      : "적재된 생활인구 자료가 없습니다.";
    const ageLabel = catalog.ages.filter((age) => ages.includes(String(age.from))).map((age) => age.label).join(", ");
    const sexLabel = { all: "전체", female: "여성", male: "남성" }[data.get("sex")];
    find("#applied").textContent = `${sexLabel} · ${ageLabel} · ${days.map((day) => weekdays[day - 1]).join("·")}요일 · ${start}~${end}시`;
    const sorted = result.dongs.sort((a, b) => `${a.district} ${a.name}`.localeCompare(`${b.district} ${b.name}`, "ko"));
    areas = new Map(sorted.map((area) => [area.code, area]));
    const maximum = Math.max(0, ...sorted.map((area) => area.targetMean ?? 0));
    step = maximum > 0 ? scale(maximum) : 0;
    dongSelect.replaceChildren(new Option("행정동 선택", ""), ...sorted.map((area) => (
      new Option([area.district, area.name ?? area.code].filter(Boolean).join(" "), area.code)
    )));
    dongSelect.disabled = !areas.size;
    if (!areas.has(selected)) selected = undefined;
    dongSelect.value = selected ?? "";
    if (areas.size) renderLegend();
    draw();
    updateCoverage();
    renderDetail();
  } catch (error) {
    if (error.name !== "AbortError") find("#period").textContent = "생활인구를 조회하지 못했습니다. 조건을 다시 적용하세요.";
  }
}

async function loadIndustry() {
  const code = industry.value;
  if (!catalog.quarter || !code) return;
  industryRequest?.abort();
  const request = new AbortController();
  industryRequest = request;
  metrics = new Map();
  industryStatus = "불러오는 중";
  renderDetail();
  try {
    const params = new URLSearchParams({ quarter: catalog.quarter, industry: code });
    const rows = await json(`/api/dongs/industry?${params}`, request.signal);
    if (industryRequest !== request) return;
    metrics = new Map(rows.map((entry) => [entry.code, entry]));
    industryStatus = "";
  } catch (error) {
    if (error.name === "AbortError") return;
    industryStatus = "조회 실패";
  }
  renderDetail();
}

form.addEventListener("submit", loadPopulation);
industry.addEventListener("change", loadIndustry);
dongSelect.addEventListener("change", () => select(dongSelect.value));
canvas.addEventListener("pointermove", (event) => {
  const bounds = canvas.getBoundingClientRect();
  const x = (event.clientX - bounds.left) * canvas.width / bounds.width;
  const y = (event.clientY - bounds.top) * canvas.height / bounds.height;
  const hit = paths.find(({ path }) => context.isPointInPath(path, x, y, "evenodd"));
  if (hit) select(hit.code);
});
new ResizeObserver(draw).observe(find("#dong-frame"));

json("/api/dongs/boundaries").then((collection) => {
  features = collection.features;
  canvas.hidden = false;
  find("#map-message").hidden = true;
  draw();
  updateCoverage();
  renderDetail();
}).catch(() => {
  find("#map-message").textContent = "참고 경계를 불러오지 못했습니다. 목록에서 행정동을 확인할 수 있습니다.";
});

json("/api/dongs/catalog").then((result) => {
  catalog = result;
  industry.replaceChildren(...result.industries.map(({ name, code }) => new Option(name, code)));
  if (result.industries.some(({ code }) => code === "CS100010")) industry.value = "CS100010";
  if (!result.industries.length) industry.add(new Option("자료 없음", ""));
  industry.disabled = !result.industries.length;
  addChoices("#ages", "age", result.ages.map(({ from, label }) => [from, label]), [20, 25, 30, 35]);
  find("#apply").disabled = false;
  loadPopulation();
  loadIndustry();
}).catch(() => {
  industry.replaceChildren(new Option("조회 실패", ""));
  find("#period").textContent = "비교 조건을 불러오지 못했습니다. 페이지를 새로고침하세요.";
});
