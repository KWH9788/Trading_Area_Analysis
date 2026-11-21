import { mountDongMap, previewPosition } from "./dong-map.mjs?v=cursor-preview";
import { industryMetricsTable, quarterLabel } from "./dong-industry-metrics.mjs";

const find = (selector) => document.querySelector(selector);
const form = find("#dong-filters");
const industry = find("#industry");
const dongSelect = find("#dong");
const frame = find("#dong-frame");
const detailPanel = find("#detail-panel");
const previewPanel = find("#dong-preview");
const previewContent = find("#dong-preview-content");
const previewDelay = 250;
const weekdays = ["월", "화", "수", "목", "금", "토", "일"];
const people = new Intl.NumberFormat("ko-KR", { maximumFractionDigits: 2 });
const percent = new Intl.NumberFormat("ko-KR", { style: "percent", maximumFractionDigits: 2 });
const colors = ["#c6e8d9", "#86ceb5", "#4aae92", "#217f69", "#0a5146"];
const statusColors = { zero: "#fff7d1", insufficient_weekdays: "#9b8cb2", missing: "#c9cdd1" };
const statusLabels = { zero: "0명", insufficient_weekdays: "선택 요일 자료 부족", missing: "자료 없음" };

let catalog;
let areas = new Map();
let industryDetail;
let features = [];
let hovered;
let hoverPoint;
let previewTimer;
let pinned;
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

function fillFor(code) {
  const area = areas.get(code);
  if (!area) return undefined;
  if (area.status !== "ok") return statusColors[area.status];
  if (area.targetMean === 0) return statusColors.zero;
  return colors[Math.min(colors.length - 1, Math.ceil(area.targetMean / step) - 1)];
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

function renderMetrics(panel, area) {
  const title = document.createElement("h3");
  title.textContent = [area.district, area.name ?? area.code].filter(Boolean).join(" ");
  const group = document.createElement("dl");
  row(group, "평균 타겟 인구", statusLabels[area.status] ?? populationText(area.targetMean));
  row(group, "내국인 생활인구 중 비율", area.targetShare == null ? "자료 없음" : percent.format(area.targetShare));
  row(group, "마지막 유효 관측일", area.lastObservedOn ?? "자료 없음");
  const observations = document.createElement("dl");
  observations.className = "population-observations";
  for (const day of area.weekdays) {
    row(observations, `${weekdays[day.weekday - 1]}요일`, `${populationText(day.targetMean)} (${day.validDays}/8회)`);
  }
  if (!features.some((feature) => feature.id === area.code)) row(observations, "지도", "연결된 참고 경계 없음");
  if (area.previous.length) {
    for (const day of area.previous) {
      row(observations, `이전 참고값 · ${weekdays[day.weekday - 1]}요일`,
        `${populationText(day.targetMean)} (${day.lastObservedOn})`);
    }
  }

  const business = document.createElement("section");
  business.className = "metric-group";
  const heading = document.createElement("h4");
  const quarter = industryDetail?.quarters.at(-1);
  const chosen = industry.selectedOptions[0]?.textContent;
  heading.textContent = quarter ? `${chosen} · ${quarterLabel(quarter)}` : "분기 업종 지표";
  business.append(heading);
  if (industryStatus || !quarter || !industryDetail.items.length) {
    const state = document.createElement("p");
    state.setAttribute("role", "status");
    state.textContent = industryStatus || "자료 없음";
    business.append(state);
  } else {
    const { items, quarters, dongs } = industryDetail;
    const entry = dongs.get(area.code);
    business.append(industryMetricsTable(items, quarters, entry));
    if (entry?.smallDenominator) {
      const warning = document.createElement("p");
      warning.className = "metric-warning";
      warning.textContent = "점포 수가 적어 변동이 큼";
      business.append(warning);
    }
  }
  const sources = document.createElement("p");
  sources.className = "meta sources";
  const storeSource = document.createElement("a");
  const salesSource = document.createElement("a");
  storeSource.href = "https://data.seoul.go.kr/dataList/OA-22172/S/1/datasetView.do";
  storeSource.textContent = "서울시 점포";
  salesSource.href = "https://data.seoul.go.kr/dataList/OA-22175/S/1/datasetView.do";
  salesSource.textContent = "서울시 추정매출";
  sources.append("출처 ", storeSource, " · ", salesSource);
  business.append(sources);
  panel.replaceChildren(title, group, observations, business);
}

function renderDetail() {
  const area = areas.get(pinned);
  const panel = find("#dong-detail");
  find("#detail-selection").hidden = !area;
  if (area) renderMetrics(panel, area);
  else panel.textContent = "지도에서 동을 클릭하거나 목록에서 선택하면 상세를 고정합니다.";
}

function positionPreview() {
  const detail = pinned && !detailPanel.querySelector(".panel-body").hidden ? {
    left: detailPanel.offsetLeft,
    top: detailPanel.offsetTop,
    right: detailPanel.offsetLeft + detailPanel.offsetWidth,
    bottom: detailPanel.offsetTop + detailPanel.offsetHeight,
  } : null;
  const { x, y } = previewPosition(hoverPoint,
    { width: previewPanel.offsetWidth, height: previewPanel.offsetHeight },
    { width: frame.clientWidth, height: frame.clientHeight }, detail);
  previewPanel.style.transform = `translate(${x}px, ${y}px)`;
}

function renderPreview() {
  renderMetrics(previewContent, areas.get(hovered));
  positionPreview();
}

function renderIndustry() {
  renderDetail();
  if (!previewPanel.hidden) renderPreview();
}

function refreshSelection() {
  dongSelect.value = pinned ?? "";
  map.select(pinned, previewPanel.hidden ? undefined : hovered);
  renderDetail();
}

function preview(code, point) {
  if (code === pinned) code = undefined;
  if (code === hovered) {
    if (code) {
      hoverPoint = point;
      if (!previewPanel.hidden) positionPreview();
    }
    return;
  }
  clearTimeout(previewTimer);
  hovered = code;
  hoverPoint = point;
  if (!previewPanel.hidden) {
    previewPanel.hidden = true;
    map.select(pinned, undefined);
  }
  if (code) {
    previewTimer = setTimeout(() => {
      previewPanel.hidden = false;
      renderPreview();
      map.select(pinned, hovered);
    }, previewDelay);
  }
}

function pin(code) {
  preview(undefined);
  pinned = code;
  if (code) {
    setPanelExpanded(detailPanel, true);
    raisePanel(detailPanel);
  }
  refreshSelection();
}

const map = mountDongMap(frame, { fillFor, preview, pin });
const panels = [...document.querySelectorAll(".map-panel")];

function raisePanel(panel) {
  for (const candidate of panels) candidate.classList.toggle("is-front", candidate === panel);
}

function setPanelExpanded(panel, expanded) {
  const button = panel.querySelector(".panel-toggle");
  const name = panel.querySelector("h2").textContent;
  button.setAttribute("aria-expanded", String(expanded));
  button.setAttribute("aria-label", `${name} ${expanded ? "접기" : "펼치기"}`);
  panel.querySelector(".panel-body").hidden = !expanded;
}

function movePanel(panel, x, y) {
  const padding = 8;
  const right = frame.clientWidth - panel.offsetWidth - padding;
  const bottom = frame.clientHeight - panel.offsetHeight - padding;
  panel.style.right = "auto";
  panel.style.left = `${Math.max(padding, Math.min(right, x))}px`;
  panel.style.top = `${Math.max(padding, Math.min(bottom, y))}px`;
}

for (const panel of panels) {
  const header = panel.querySelector(".panel-header");
  const grip = panel.querySelector(".panel-grip");
  const toggle = panel.querySelector(".panel-toggle");
  let drag;
  toggle.addEventListener("click", () => setPanelExpanded(panel, toggle.getAttribute("aria-expanded") !== "true"));
  panel.addEventListener("pointerdown", () => raisePanel(panel));
  panel.addEventListener("focusin", () => raisePanel(panel));
  header.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 || drag || event.target.closest(".panel-toggle")) return;
    drag = {
      id: event.pointerId, x: event.clientX - panel.offsetLeft, y: event.clientY - panel.offsetTop,
    };
    header.classList.add("is-dragging");
    header.setPointerCapture(event.pointerId);
  });
  header.addEventListener("pointermove", (event) => {
    if (drag?.id === event.pointerId) movePanel(panel, event.clientX - drag.x, event.clientY - drag.y);
  });
  header.addEventListener("lostpointercapture", (event) => {
    if (drag?.id !== event.pointerId) return;
    drag = undefined;
    header.classList.remove("is-dragging");
  });
  grip.addEventListener("keydown", (event) => {
    const offsets = { ArrowLeft: [-24, 0], ArrowRight: [24, 0], ArrowUp: [0, -24], ArrowDown: [0, 24] };
    const offset = offsets[event.key];
    if (!offset) return;
    event.preventDefault();
    movePanel(panel, panel.offsetLeft + offset[0], panel.offsetTop + offset[1]);
  });
  const keepVisible = new ResizeObserver(() => {
    if (panel.style.left) movePanel(panel, panel.offsetLeft, panel.offsetTop);
  });
  keepVisible.observe(panel);
  keepVisible.observe(frame);
  if (window.matchMedia("(max-width: 760px)").matches) setPanelExpanded(panel, false);
}

function updateCoverage() {
  const mapped = features.filter((feature) => areas.has(feature.id)).length;
  find("#coverage").textContent = areas.size
    ? `참고 경계 연결 ${mapped}/${areas.size}개 동 · 경계가 없는 동은 목록에서 조회` : "";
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
  preview(undefined);
  areas.clear();
  map.render();
  refreshSelection();
  find("#coverage").textContent = "";
  find("#dong-legend").replaceChildren();
  dongSelect.disabled = true;
  try {
    const result = await json(`/api/dongs/population?${params}`, request.signal);
    if (populationRequest !== request) return;
    find("#period").textContent = result.periodEnd
      ? `공통 8주 ${result.periodStart} ~ ${result.periodEnd} · 최신 자료 ${result.ageDays}일 전`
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
    if (!areas.has(pinned)) pinned = undefined;
    if (areas.size) renderLegend();
    map.render();
    updateCoverage();
    refreshSelection();
  } catch (error) {
    if (error.name !== "AbortError") find("#period").textContent = "생활인구를 조회하지 못했습니다. 조건을 다시 적용하세요.";
  }
}

async function loadIndustry() {
  const code = industry.value;
  if (!code) return;
  industryRequest?.abort();
  const request = new AbortController();
  industryRequest = request;
  industryDetail = undefined;
  industryStatus = "불러오는 중";
  renderIndustry();
  try {
    const params = new URLSearchParams({ industry: code });
    const result = await json(`/api/dongs/industry-detail?${params}`, request.signal);
    if (industryRequest !== request) return;
    industryDetail = { ...result, dongs: new Map(result.dongs.map((entry) => [entry.code, entry])) };
    industryStatus = "";
  } catch (error) {
    if (industryRequest !== request || error.name === "AbortError") return;
    industryStatus = "업종 지표 조회 실패";
  }
  renderIndustry();
}

form.addEventListener("submit", loadPopulation);
industry.addEventListener("change", loadIndustry);
dongSelect.addEventListener("change", () => pin(dongSelect.value || undefined));
find("#unpin").addEventListener("click", () => {
  pin(undefined);
  dongSelect.focus({ preventScroll: true });
});

function unavailableMap() {
  find("#map-message").textContent = "참고 경계를 불러오지 못했습니다. 목록에서 행정동을 확인할 수 있습니다.";
}

json("/api/dongs/boundaries").then((collection) => {
  const available = map.setBoundaries(collection.features);
  if (available) {
    features = collection.features;
    find("#map-message").hidden = true;
    updateCoverage();
    renderDetail();
  } else {
    unavailableMap();
  }
}).catch(unavailableMap);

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
