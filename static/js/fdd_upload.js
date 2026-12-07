const dropzone = document.getElementById("dropzone");
const fileInput = document.getElementById("file-input");
const dropzoneLabel = document.getElementById("dropzone-label");
const runBtn = document.getElementById("run-btn");
const dealId = runBtn.dataset.dealId;

let selectedFile = null;

dropzone.addEventListener("click", () => fileInput.click());

["dragenter", "dragover"].forEach((evt) => {
  dropzone.addEventListener(evt, (e) => {
    e.preventDefault();
    dropzone.classList.add("dragover");
  });
});
["dragleave", "drop"].forEach((evt) => {
  dropzone.addEventListener(evt, (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
  });
});
dropzone.addEventListener("drop", (e) => {
  if (e.dataTransfer.files.length) setFile(e.dataTransfer.files[0]);
});
fileInput.addEventListener("change", () => {
  if (fileInput.files.length) setFile(fileInput.files[0]);
});

function setFile(file) {
  selectedFile = file;
  dropzoneLabel.textContent = `${file.name} selected`;
  runBtn.disabled = false;
}

runBtn.addEventListener("click", async () => {
  if (!selectedFile) return;
  runBtn.disabled = true;
  runBtn.textContent = "Starting…";

  const formData = new FormData();
  formData.append("file", selectedFile);
  const reportedEbitda = document.getElementById("reported-ebitda").value.trim();
  if (reportedEbitda) formData.append("reported_ebitda", reportedEbitda);

  try {
    const resp = await fetch(`/deals/${dealId}/fdd/run`, { method: "POST", body: formData });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.error || "Failed to start analysis");
    window.location.reload();
  } catch (err) {
    showToast(err.message, "error");
    runBtn.disabled = false;
    runBtn.textContent = "Run Analysis";
  }
});
