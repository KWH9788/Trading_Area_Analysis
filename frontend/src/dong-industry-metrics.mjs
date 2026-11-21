const integer = new Intl.NumberFormat("ko-KR");
const decimal = new Intl.NumberFormat("ko-KR", { maximumFractionDigits: 2 });
const percentileText = new Intl.NumberFormat("ko-KR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const missing = "자료 없음";

export function quarterLabel(code) {
  return `${Math.floor(code / 10)}년 ${code % 10}분기`;
}

export function trendPoints(series, width, height, padding) {
  const observed = series.filter(Number.isFinite);
  if (!observed.length) return series.map(() => null);
  const min = Math.min(...observed);
  const max = Math.max(...observed);
  const step = (width - padding * 2) / Math.max(1, series.length - 1);
  return series.map((value, index) => Number.isFinite(value) ? {
    x: padding + step * index,
    y: min === max ? height / 2 : height - padding - ((value - min) / (max - min)) * (height - padding * 2),
  } : null);
}

function formatValue(value, unit) {
  if (value == null) return missing;
  const formatter = unit === "%" ? decimal : integer;
  return `${formatter.format(value)}${unit}`;
}

function trendChart(item, series, quarters) {
  const canvas = document.createElement("canvas");
  const width = 68;
  const height = 25;
  const ratio = window.devicePixelRatio || 1;
  canvas.className = "metric-trend";
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  canvas.setAttribute("role", "img");
  const labels = quarters.map((quarter, index) =>
    `${quarterLabel(quarter)} ${formatValue(series[index], item.unit)}`);
  const description = `${item.name} 추세 · ${labels.join(", ")}`;
  canvas.setAttribute("aria-label", description);
  canvas.title = description;

  const ctx = canvas.getContext("2d");
  ctx.scale(ratio, ratio);
  ctx.lineWidth = 1;
  ctx.strokeStyle = "#d9e5e0";
  ctx.beginPath();
  ctx.moveTo(2, height - 1);
  ctx.lineTo(width - 2, height - 1);
  ctx.stroke();

  const points = trendPoints(series, width, height, 3);
  ctx.lineWidth = 1.5;
  ctx.strokeStyle = "#167566";
  ctx.fillStyle = "#167566";
  ctx.lineJoin = "round";
  ctx.beginPath();
  for (const [index, point] of points.entries()) {
    if (!point) continue;
    if (points[index - 1]) ctx.lineTo(point.x, point.y);
    else ctx.moveTo(point.x, point.y);
  }
  ctx.stroke();
  for (const point of points) {
    if (!point) continue;
    ctx.beginPath();
    ctx.arc(point.x, point.y, 1.6, 0, Math.PI * 2);
    ctx.fill();
  }
  return canvas;
}

function appendPercentile(cell, item, value) {
  const number = document.createElement("span");
  number.textContent = value == null ? missing : percentileText.format(value);
  cell.append(number);
  if (value == null) return;
  const meter = document.createElement("meter");
  meter.min = 0;
  meter.max = 100;
  meter.value = value;
  meter.setAttribute("aria-label", `${item.name} 서울 내 백분위`);
  cell.append(meter);
}

export function industryMetricsTable(items, quarters, dong) {
  const table = document.createElement("table");
  table.className = "industry-metrics";
  const columns = table.createTHead().insertRow();
  for (const label of ["지표", "서울 백분위", "8분기 추세"]) {
    const header = document.createElement("th");
    header.scope = "col";
    header.textContent = label;
    columns.append(header);
  }
  const body = table.createTBody();
  for (const item of items) {
    const metric = dong?.metrics[item.key];
    const row = body.insertRow();
    const label = document.createElement("th");
    label.scope = "row";
    label.textContent = item.name;
    const value = document.createElement("strong");
    value.textContent = formatValue(metric?.value, item.unit);
    const count = { opening_rate: dong?.openings, closing_rate: dong?.closings }[item.key];
    if (metric?.value != null && count != null && dong?.totalStores != null) {
      value.append(` (${integer.format(count)}건/${integer.format(dong.totalStores)}개)`);
    }
    label.append(value);
    row.append(label);
    appendPercentile(row.insertCell(), item, metric?.percentile);
    const series = metric?.trend ?? quarters.map(() => null);
    row.insertCell().append(trendChart(item, series, quarters));
  }
  return table;
}
