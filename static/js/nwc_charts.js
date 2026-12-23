const { series, flags, peg, seasonality } = window.__NWC__;
const BRASS = "#B8863B", FOREST = "#3F6B4F", RED = "#A13D3D", GRAPH = "#2B2B2B", GREY = "#9A948A";
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const label = (ym) => MONTHS[+ym.slice(5, 7) - 1] + " " + ym.slice(2, 4);
const labels = series.map((r) => label(r.month));
const money = (v) => (v < 0 ? "(" : "") + Math.abs(Math.round(v)).toLocaleString() + (v < 0 ? ")" : "");
const flagged = new Map(flags.map((f) => [f.i, f]));

new Chart(document.getElementById("nwcChart"), {
  data: {
    labels,
    datasets: [
      { type: "line", label: "NWC", data: series.map((r) => r.nwc), borderColor: GRAPH, backgroundColor: GRAPH, borderWidth: 2, tension: 0.2,
        pointRadius: series.map((_, i) => (flagged.has(i) ? 7 : 2)),
        pointBackgroundColor: series.map((_, i) => (flagged.has(i) ? RED : GRAPH)) },
      { type: "line", label: "Normalised NWC", data: series.map((r) => r.normalised), borderColor: BRASS, borderDash: [6, 4], borderWidth: 2, pointRadius: 0, tension: 0.2 },
      { type: "line", label: "12-month average", data: series.map((r) => r.rolling12), borderColor: FOREST, borderWidth: 2.5, pointRadius: 0, spanGaps: false },
      { type: "line", label: "Proposed peg", data: series.map(() => peg.value), borderColor: RED, borderWidth: 1.5, borderDash: [2, 3], pointRadius: 0 },
    ],
  },
  options: {
    responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
    plugins: { legend: { position: "bottom" }, tooltip: { callbacks: {
      label: (c) => c.dataset.label + ": " + money(c.raw),
      afterBody: (items) => { const f = flagged.get(items[0].dataIndex); return f ? "Flagged: " + f.reason : ""; } } } },
    scales: { y: { ticks: { callback: (v) => money(v) }, title: { display: true, text: "£'000" } } },
  },
});

const idx = (d) => MONTHS.map((_, i) => d.index[i + 1]);
new Chart(document.getElementById("seasonChart"), {
  type: "bar",
  data: { labels: MONTHS, datasets: [
    { label: "As reported", data: idx(seasonality.raw), backgroundColor: GREY },
    { label: "Distorted months removed", data: idx(seasonality.normalised), backgroundColor: BRASS },
  ] },
  options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: "bottom" },
    tooltip: { callbacks: { label: (c) => c.dataset.label + ": " + money(c.raw) } } },
    scales: { y: { ticks: { callback: (v) => money(v) }, title: { display: true, text: "£'000 vs trend" } } } },
});

new Chart(document.getElementById("daysChart"), {
  type: "line",
  data: { labels, datasets: [
    { label: "DSO", data: series.map((r) => r.dso), borderColor: BRASS, backgroundColor: BRASS, pointRadius: 2, borderWidth: 2 },
    { label: "DIO", data: series.map((r) => r.dio), borderColor: FOREST, backgroundColor: FOREST, pointRadius: 2, borderWidth: 2 },
    { label: "DPO", data: series.map((r) => r.dpo), borderColor: RED, backgroundColor: RED, pointRadius: 2, borderWidth: 2 },
  ] },
  options: { responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
    plugins: { legend: { position: "bottom" } }, scales: { y: { title: { display: true, text: "days" } } } },
});
