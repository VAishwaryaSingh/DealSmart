const panel = document.getElementById("processing-panel");
const dealId = panel.dataset.dealId;
const stepLabelEl = document.getElementById("step-label");
const stepListEl = document.getElementById("step-list");

const STEPS = [
  ["parsing", "Parsing ledger"],
  ["classifying_accounts", "Classifying accounts"],
  ["detecting_anomalies", "Detecting anomalies (local embeddings + Isolation Forest)"],
  ["explaining", "Classifying flags with Claude"],
  ["concentration", "Analyzing revenue quality"],
  ["bridging", "Building EBITDA bridge"],
];

function renderSteps(currentStep) {
  const currentIdx = STEPS.findIndex(([key]) => key === currentStep);
  stepListEl.innerHTML = STEPS.map(([key, label], i) => {
    let icon = "&#9675;"; // pending
    let color = "var(--text-muted)";
    if (i < currentIdx || currentStep === "complete") { icon = "&#10003;"; color = "var(--forest)"; }
    else if (i === currentIdx) { icon = "&#8226;"; color = "var(--brass)"; }
    return `<div style="display:flex; gap:10px; align-items:center; color:${color};">
      <span style="width:16px;">${icon}</span><span style="font-size:13.5px;">${label}</span>
    </div>`;
  }).join("");
}

async function poll() {
  try {
    const resp = await fetch(`/deals/${dealId}/fdd/status`);
    const data = await resp.json();
    if (data.status === "complete") {
      stepLabelEl.textContent = "Complete — loading results…";
      renderSteps("complete");
      window.location.reload();
      return;
    }
    if (data.status === "error") {
      stepLabelEl.textContent = "Analysis failed: " + (data.error_message || "unknown error");
      stepLabelEl.style.color = "var(--redline)";
      window.location.reload();
      return;
    }
    stepLabelEl.textContent = (data.step || "processing").replaceAll("_", " ");
    renderSteps(data.step);
    setTimeout(poll, 2000);
  } catch (err) {
    setTimeout(poll, 3000);
  }
}

renderSteps(panel.dataset.step);
poll();
