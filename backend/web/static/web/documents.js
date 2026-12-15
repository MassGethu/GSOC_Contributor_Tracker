/* Documentation links on your own member page (D1, #39).
 *
 * The form works without this script (plain POST + redirect). With it, the link is
 * checked without leaving the page, so a mistake ("that doc isn't shared yet") shows
 * next to the field and what you typed stays put. Server messages are written for
 * students; show them as they come.
 */
(() => {
  document.querySelectorAll("form[data-confirm]").forEach((f) => {
    f.addEventListener("submit", (e) => { if (!confirm(f.dataset.confirm)) e.preventDefault(); });
  });

  const form = document.querySelector("[data-docs-add]");
  if (!form) return;
  const pr = form.querySelector("#doc-pr");
  const title = form.querySelector("#doc-title");
  const link = form.querySelector("#doc-link");
  const error = form.querySelector("#doc-error");
  const button = form.querySelector("button[type=submit]");
  const status = form.querySelector(".doc-status");
  let autoTitle = "";

  function suggestTitle() {
    const option = pr.selectedOptions[0];
    const next = option && option.value ? `Documentation: ${option.dataset.title}` : "";
    if (!title.value || title.value === autoTitle) title.value = next;
    autoTitle = next;
  }

  function showError(message, field) {
    error.textContent = message;
    error.hidden = !message;
    [title, link].forEach((el) => el.removeAttribute("aria-invalid"));
    if (field) { field.setAttribute("aria-invalid", "true"); field.focus(); }
  }

  pr.addEventListener("change", suggestTitle);
  link.addEventListener("input", () => { if (!error.hidden) showError(""); });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!title.value.trim()) return showError("Give the document a title.", title);
    if (!link.value.trim()) return showError("Paste the link to your Google Doc or Google Drive item.", link);
    showError("");
    button.disabled = true;
    status.textContent = "Adding link…";
    try {
      const response = await fetch(form.action, {
        method: "POST", body: new FormData(form), credentials: "same-origin",
        headers: { Accept: "application/json" },
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || "Something went wrong. Try again.");
      window.location.assign(data.redirect);
      window.location.reload();                  // same page, new hash: show the new list
    } catch (err) {
      button.disabled = false;
      status.textContent = "";
      showError(err.message, err.message.includes("title") ? title : link);
    }
  });

  suggestTitle();
})();
