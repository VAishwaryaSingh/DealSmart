const modal = document.getElementById("new-deal-modal");
const trigger = document.getElementById("new-deal-trigger");
const cancelBtn = document.getElementById("new-deal-cancel");
const submitBtn = document.getElementById("new-deal-submit");

trigger.addEventListener("click", () => modal.classList.remove("hidden"));
cancelBtn.addEventListener("click", () => modal.classList.add("hidden"));

document.querySelectorAll(".delete-deal-btn").forEach((btn) => {
  btn.addEventListener("click", async (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (!confirm("Delete this deal and all its analysis? This cannot be undone.")) return;
    try {
      await fetch(`/api/deals/${btn.dataset.dealId}`, { method: "DELETE" });
      window.location.reload();
    } catch (err) {
      showToast("Failed to delete deal", "error");
    }
  });
});

submitBtn.addEventListener("click", async () => {
  const name = document.getElementById("deal-name").value.trim();
  if (!name) {
    showToast("Company name is required", "error");
    return;
  }
  const industry = document.getElementById("deal-industry").value.trim();
  const description = document.getElementById("deal-description").value.trim();

  submitBtn.disabled = true;
  try {
    const resp = await fetch("/api/deals", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, industry, description }),
    });
    if (!resp.ok) throw new Error("Failed to create deal");
    const data = await resp.json();
    window.location.href = `/deals/${data.id}`;
  } catch (err) {
    showToast(err.message, "error");
    submitBtn.disabled = false;
  }
});
