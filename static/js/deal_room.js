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
