const { bridge, monthly } = window.__TRENDS__;

new Chart(document.getElementById("bridge"), {
  type: "bar",
  data: {
    labels: bridge.map((s) => s.label),
    datasets: [{ data: bridge.map((s) => [s.from, s.to]), backgroundColor: bridge.map((s) => s.color) }],
  },
  options: {
    indexAxis: "y", responsive: true, maintainAspectRatio: false,
    plugins: {
      legend: { display: false },
      tooltip: { callbacks: { label: (c) => formatMoney(c.raw[1] - c.raw[0]) } },
    },
    scales: { x: { ticks: { callback: (v) => formatMoney(v) } } },
  },
});

new Chart(document.getElementById("trend"), {
  data: {
    labels: monthly.map((m) => m.month),
    datasets: [
      { type: "line", label: "Gross margin %", data: monthly.map((m) => m.gross_margin), borderColor: "#A13D3D", backgroundColor: "#A13D3D", yAxisID: "pct" },
      { type: "bar", label: "Revenue", data: monthly.map((m) => m.revenue), backgroundColor: "#B8863B" },
      { type: "bar", label: "Adjusted EBITDA", data: monthly.map((m) => m.ebitda), backgroundColor: "#3F6B4F" },
    ],
  },
  options: {
    responsive: true, maintainAspectRatio: false,
    plugins: { legend: { position: "bottom" } },
    scales: {
      y: { ticks: { callback: (v) => formatMoney(v) } },
      pct: { position: "right", min: 0, max: 100, grid: { display: false }, ticks: { callback: (v) => v + "%" } },
    },
  },
});
