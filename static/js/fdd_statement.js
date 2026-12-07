const BASE = `/deals/${document.getElementById("fdd-root").dataset.dealId}/fdd`;

async function send(method, path, body) {
  try {
    const resp = await fetch(BASE + path, {
      method,
      headers: { "Content-Type": "application/json" },
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!resp.ok) throw new Error();
    return true;
  } catch (err) {
    showToast("Could not save the change", "error");
    return false;
  }
}

const editForm = document.getElementById("edit-form");
if (editForm) {
  editForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const ok = await send("PATCH", `/adjustments/${editForm.dataset.id}`, {
      impact_amount: document.getElementById("f-amount").value,
      adjustment_type: document.getElementById("f-type").value,
      rationale: document.getElementById("f-rationale").value,
      included: document.getElementById("f-included").checked,
    });
    if (ok) window.location.reload();
  });
  const del = document.getElementById("delete-btn");
  if (del) del.addEventListener("click", async () => {
    if (!confirm("Delete this adjustment?")) return;
    if (await send("DELETE", `/adjustments/${editForm.dataset.id}`)) window.location.href = BASE;
  });
}

const addForm = document.getElementById("add-form");
if (addForm) {
  addForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const ok = await send("POST", "/adjustments", {
      label: document.getElementById("n-label").value,
      impact_amount: document.getElementById("n-amount").value,
      adjustment_type: document.getElementById("n-type").value,
      account_name: addForm.dataset.account,
    });
    if (ok) window.location.reload();
  });
}
