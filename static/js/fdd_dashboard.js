const DATA = window.__FDD_DATA__;
const DEAL_ID = DATA.deal_id;
let adjustments = DATA.adjustments.map((a) => ({ ...a }));

const CATEGORY_COLORS = {
  new: "#B8863B", growth: "#3F6B4F", contraction: "#C08A2E", churned: "#A13D3D", flat: "#6B4F1E",
};

function truncate(s, n) {
  if (!s) return "";
  return s.length > n ? s.slice(0, n) + "…" : s;
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

// ── EBITDA bridge (waterfall) ─────────────────────────────────

function computeBridge() {
  const reported = DATA.summary.reported_ebitda;
  const mgmt = adjustments.filter((a) => a.tier === "management" && a.included);
  const diligence = adjustments.filter((a) => a.tier === "diligence" && a.included);
  const mgmtSum = mgmt.reduce((s, a) => s + a.impact_amount, 0);
  const diligenceSum = diligence.reduce((s, a) => s + a.impact_amount, 0);
  const mgmtAdjusted = reported + mgmtSum;
  const normalized = mgmtAdjusted + diligenceSum;
  return { reported, mgmt, diligence, mgmtAdjusted, normalized };
}

let bridgeChart = null;

function renderBridgeChart() {
  const { reported, mgmt, diligence, mgmtAdjusted, normalized } = computeBridge();
  const labels = ["Reported EBITDA"];
  const data = [[0, reported]];
  const colors = ["#24262B"];
  let cursor = reported;

  mgmt.forEach((a) => {
    const start = cursor;
    cursor += a.impact_amount;
    labels.push(truncate(a.label, 26));
    data.push([Math.min(start, cursor), Math.max(start, cursor)]);
    colors.push(a.impact_amount >= 0 ? "#3F6B4F" : "#A13D3D");
  });

  labels.push("Mgmt-Adjusted EBITDA");
  data.push([0, mgmtAdjusted]);
  colors.push("#6B5423");
  cursor = mgmtAdjusted;

  diligence.forEach((a) => {
    const start = cursor;
    cursor += a.impact_amount;
    labels.push(truncate(a.label, 26));
    data.push([Math.min(start, cursor), Math.max(start, cursor)]);
    colors.push(a.impact_amount >= 0 ? "#3F6B4F" : "#A13D3D");
  });

  labels.push("Normalized EBITDA");
  data.push([0, normalized]);
  colors.push("#B8863B");

  if (bridgeChart) bridgeChart.destroy();
  const ctx = document.getElementById("bridge-chart").getContext("2d");
  bridgeChart = new Chart(ctx, {
    type: "bar",
    data: { labels, datasets: [{ data, backgroundColor: colors, borderRadius: 3 }] },
    options: {
      indexAxis: "y",
      responsive: true, maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: (c) => formatMoney(c.raw[1] - c.raw[0]) } },
      },
      scales: { x: { ticks: { callback: (v) => formatMoney(v) } } },
    },
  });

  document.getElementById("mgmt-adjusted-ebitda-value").textContent = formatMoney(mgmtAdjusted);
  document.getElementById("normalized-ebitda-value").textContent = formatMoney(normalized);
}

// ── Adjustment table ───────────────────────────────────────────

function renderAdjustmentsTable() {
  const tbody = document.getElementById("adjustments-tbody");
  tbody.innerHTML = adjustments.map((a) => `
    <tr>
      <td><input type="checkbox" class="adj-toggle" data-id="${a.id}" ${a.included ? "checked" : ""}></td>
      <td><span class="pill ${a.tier === "management" ? "pill-brass" : "pill-forest"}">${a.tier}</span></td>
      <td>${DATA.adjustment_type_labels[a.adjustment_type] || a.adjustment_type}</td>
      <td>${escapeHtml(a.label)}</td>
      <td class="amount">${formatMoney(a.impact_amount)}</td>
      <td>${a.confidence !== null && a.confidence !== undefined ? Math.round(a.confidence * 100) + "%" : "—"}</td>
      <td style="max-width: 280px; font-size:12.5px; color:var(--text-muted);">${escapeHtml(a.rationale || "")}</td>
      <td>${a.source === "manual" ? `<button class="btn btn-ghost delete-adj" data-id="${a.id}">Remove</button>` : ""}</td>
    </tr>
  `).join("");

  tbody.querySelectorAll(".adj-toggle").forEach((cb) => {
    cb.addEventListener("change", async (e) => {
      const id = parseInt(e.target.dataset.id, 10);
      const adj = adjustments.find((a) => a.id === id);
      adj.included = e.target.checked;
      renderBridgeChart();
      try {
        await fetch(`/deals/${DEAL_ID}/fdd/adjustments/${id}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ included: e.target.checked }),
        });
      } catch (err) {
        showToast("Failed to save toggle", "error");
      }
    });
  });

  tbody.querySelectorAll(".delete-adj").forEach((btn) => {
    btn.addEventListener("click", async (e) => {
      const id = parseInt(e.target.dataset.id, 10);
      try {
        await fetch(`/deals/${DEAL_ID}/fdd/adjustments/${id}`, { method: "DELETE" });
        window.location.reload();
      } catch (err) {
        showToast("Failed to remove adjustment", "error");
      }
    });
  });
}

// ── Manual adjustment modal ───────────────────────────────────

const manualModal = document.getElementById("manual-adj-modal");
document.getElementById("add-manual-btn").addEventListener("click", () => manualModal.classList.remove("hidden"));
document.getElementById("manual-adj-cancel").addEventListener("click", () => manualModal.classList.add("hidden"));
document.getElementById("manual-adj-submit").addEventListener("click", async () => {
  const label = document.getElementById("manual-label").value.trim();
  const amountRaw = document.getElementById("manual-amount").value.trim();
  const rationale = document.getElementById("manual-rationale").value.trim();
  const amount = parseFloat(amountRaw.replace(/[£$,]/g, ""));
  if (!label || Number.isNaN(amount)) {
    showToast("Description and a numeric amount are required", "error");
    return;
  }
  try {
    const resp = await fetch(`/deals/${DEAL_ID}/fdd/adjustments`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ label, impact_amount: amount, rationale }),
    });
    if (!resp.ok) throw new Error("Failed to add adjustment");
    window.location.reload();
  } catch (err) {
    showToast(err.message, "error");
  }
});

// ── Revenue quality charts ────────────────────────────────────

function renderConcentrationChart() {
  const el = document.getElementById("concentration-chart");
  if (!el || !DATA.concentration.length) return;
  new Chart(el.getContext("2d"), {
    type: "bar",
    data: {
      labels: DATA.concentration.map((c) => truncate(c.customer, 18)),
      datasets: [{ data: DATA.concentration.map((c) => c.pct_of_total), backgroundColor: "#B8863B", borderRadius: 3 }],
    },
    options: {
      indexAxis: "y", responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => formatPct(c.raw) } } },
      scales: { x: { ticks: { callback: (v) => v + "%" } } },
    },
  });
}

function renderCustomerBridgeChart() {
  const el = document.getElementById("bridge-customer-chart");
  if (!el || !DATA.revenue_bridge.length) return;
  new Chart(el.getContext("2d"), {
    type: "bar",
    data: {
      labels: DATA.revenue_bridge.map((r) => truncate(r.customer, 18)),
      datasets: [{
        data: DATA.revenue_bridge.map((r) => r.amount),
        backgroundColor: DATA.revenue_bridge.map((r) => CATEGORY_COLORS[r.category] || "#6B6459"),
        borderRadius: 3,
      }],
    },
    options: {
      indexAxis: "y", responsive: true, maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: (c) => `${DATA.revenue_bridge[c.dataIndex].category}: ${formatMoney(c.raw)}` } },
      },
      scales: { x: { ticks: { callback: (v) => formatMoney(v) } }, y: { ticks: { autoSkip: false, font: { size: 10 } } } },
    },
  });
}

function renderPriceVolumeChart() {
  const el = document.getElementById("price-volume-chart");
  if (!el || !DATA.price_volume.length) return;
  new Chart(el.getContext("2d"), {
    type: "bar",
    data: {
      labels: DATA.price_volume.map((p) => p.period),
      datasets: [
        { label: "Price Effect", data: DATA.price_volume.map((p) => p.price_effect), backgroundColor: "#B8863B" },
        { label: "Volume Effect", data: DATA.price_volume.map((p) => p.volume_effect), backgroundColor: "#3F6B4F" },
      ],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      scales: { x: { stacked: true }, y: { stacked: true, ticks: { callback: (v) => formatMoney(v) } } },
      plugins: { legend: { position: "bottom" } },
    },
  });
}

function renderCohortTable() {
  const wrap = document.getElementById("cohort-table-wrap");
  if (!wrap || !DATA.cohort_retention.length) return;

  const cohorts = [...new Set(DATA.cohort_retention.map((r) => r.cohort_period))].sort();
  const maxOffset = Math.max(...DATA.cohort_retention.map((r) => r.period_offset));
  const byKey = {};
  DATA.cohort_retention.forEach((r) => { byKey[`${r.cohort_period}_${r.period_offset}`] = r; });

  let html = '<table class="data-table" style="font-size:11.5px;"><thead><tr><th>Cohort</th>';
  for (let o = 0; o <= maxOffset; o++) html += `<th>M${o}</th>`;
  html += "</tr></thead><tbody>";
  cohorts.forEach((cohort) => {
    html += `<tr><td class="mono">${cohort}</td>`;
    for (let o = 0; o <= maxOffset; o++) {
      const cell = byKey[`${cohort}_${o}`];
      if (!cell) { html += "<td></td>"; continue; }
      const pct = cell.retention_pct;
      const alpha = pct !== null ? Math.max(0.08, Math.min(1, pct / 100)) : 0;
      html += `<td class="mono" style="background: rgba(63,107,79,${alpha}); text-align:center;">${pct !== null ? pct + "%" : "—"}</td>`;
    }
    html += "</tr>";
  });
  html += "</tbody></table>";
  wrap.innerHTML = html;
}

renderBridgeChart();
renderAdjustmentsTable();
renderConcentrationChart();
renderCustomerBridgeChart();
renderPriceVolumeChart();
renderCohortTable();
