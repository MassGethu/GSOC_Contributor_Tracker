/* Documentation upload on your own member page (D1, #39).
 *
 * Three steps, so big PDFs never pass through our server (Vercel caps request bodies
 * at 4.5 MB):
 *   1. POST the form fields (not the file) → a signed upload URL + a confirm URL
 *   2. PUT the file straight to that URL (XHR, for a real progress bar)
 *   3. POST confirm → the server checks the stored file, then we go to the new list
 * Errors from the server are written for students; show them as they come.
 */
(() => {
  const form = document.querySelector("[data-docs-upload]");

  // Delete buttons ask first, wherever they are.
  document.querySelectorAll("form[data-confirm]").forEach((f) => {
    f.addEventListener("submit", (e) => { if (!confirm(f.dataset.confirm)) e.preventDefault(); });
  });
  if (!form) return;

  const MAX_MB = Number(form.dataset.maxMb) || 10;
  const MAX = MAX_MB * 1024 * 1024;
  const pr = form.querySelector("#doc-pr");
  const title = form.querySelector("#doc-title");
  const file = form.querySelector("#doc-file");
  const zone = form.querySelector(".dropzone");
  const fileLabel = form.querySelector(".dz-file");
  const error = form.querySelector("#doc-error");
  const button = form.querySelector("button[type=submit]");
  const progress = form.querySelector(".doc-progress");
  const status = form.querySelector(".doc-status");
  const csrf = form.querySelector("[name=csrfmiddlewaretoken]").value;
  let chosen = null;
  let autoTitle = "";

  const mb = (n) => (n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} KB`
                                        : `${(n / 1024 / 1024).toFixed(1)} MB`);

  function suggestTitle() {
    const option = pr.selectedOptions[0];
    const next = option && option.value ? `Documentation: ${option.dataset.title}` : "";
    if (!title.value || title.value === autoTitle) title.value = next;
    autoTitle = next;
  }

  function showError(message) {
    error.textContent = message;
    error.hidden = !message;
    title.setAttribute("aria-invalid", String(Boolean(message) && !title.value.trim()));
  }

  function choose(f) {
    chosen = f || null;
    zone.classList.toggle("has-file", Boolean(chosen));
    fileLabel.textContent = chosen ? `${chosen.name} · ${mb(chosen.size)}` : "";
    showError(chosen && chosen.size > MAX ? `That file is ${mb(chosen.size)}; the limit is ${MAX_MB} MB.` : "");
  }

  function busy(on, text = "") {
    button.disabled = on;
    progress.hidden = !on;
    if (!on) progress.value = 0;
    status.textContent = text;
  }

  function put(target, body) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open(target.method, target.url);
      Object.entries(target.headers || {}).forEach(([k, v]) => xhr.setRequestHeader(k, v));
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable) progress.value = Math.round((e.loaded / e.total) * 100);
      };
      xhr.onload = () => (xhr.status < 300 ? resolve() : reject(new Error("upload")));
      xhr.onerror = () => reject(new Error("upload"));
      xhr.send(body);
    });
  }

  async function postJSON(url, body) {
    const response = await fetch(url, {
      method: "POST", body, credentials: "same-origin",
      headers: { "X-CSRFToken": csrf, Accept: "application/json" },
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || "Something went wrong. Try again.");
    return data;
  }

  pr.addEventListener("change", suggestTitle);
  file.addEventListener("change", () => choose(file.files[0]));
  ["dragenter", "dragover"].forEach((t) => zone.addEventListener(t, (e) => {
    e.preventDefault();
    zone.classList.add("over");
  }));
  ["dragleave", "drop"].forEach((t) => zone.addEventListener(t, () => zone.classList.remove("over")));
  zone.addEventListener("drop", (e) => {
    e.preventDefault();
    if (e.dataTransfer.files[0]) choose(e.dataTransfer.files[0]);
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!title.value.trim()) { showError("Give the document a title."); title.focus(); return; }
    if (!chosen) { showError("Choose a PDF to upload."); return; }
    if (chosen.size > MAX) { showError(`That file is ${mb(chosen.size)}; the limit is ${MAX_MB} MB.`); return; }
    showError("");

    busy(true, "Getting ready…");
    try {
      const fields = new FormData();
      fields.append("title", title.value);
      fields.append("pr", pr.value);
      fields.append("size", String(chosen.size));
      const slot = await postJSON(form.action, fields);

      status.textContent = "Uploading…";
      await put(slot.upload, chosen).catch(() => {
        throw new Error("The upload was interrupted. Check your connection and try again.");
      });

      status.textContent = "Checking the PDF…";
      progress.removeAttribute("value");          // indeterminate while the server checks
      const done = await postJSON(slot.confirm, new FormData());
      window.location.assign(done.redirect);
      window.location.reload();                    // same page, new hash: show the new list
    } catch (err) {
      busy(false);
      showError(err.message);
    }
  });

  suggestTitle();
})();
