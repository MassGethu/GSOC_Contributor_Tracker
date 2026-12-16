(() => {
  const key = "devforge-color-theme";
  const themes = new Set(["spider-man", "iron-man", "doctor-doom", "thor", "captain-america", "wanda"]);
  const root = document.documentElement;
  let theme = "devforge";

  try {
    const saved = localStorage.getItem(key);
    if (themes.has(saved)) theme = saved;
  } catch {
    // The current page can still change theme when storage is unavailable.
  }

  function applyTheme() {
    if (theme === "devforge") delete root.dataset.theme;
    else root.dataset.theme = theme;
  }

  applyTheme();

  document.addEventListener("DOMContentLoaded", () => {
    const picker = document.getElementById("color-theme");
    const chromeColor = document.querySelector('meta[name="theme-color"]');

    function updateChromeColor() {
      chromeColor.content = getComputedStyle(root).getPropertyValue("--night").trim();
    }

    picker.value = theme;
    picker.parentElement.hidden = false;
    updateChromeColor();

    picker.addEventListener("change", () => {
      theme = picker.value;
      applyTheme();
      updateChromeColor();
      try {
        localStorage.setItem(key, theme);
      } catch {
        // Keep the selected theme for the current page.
      }
    });
  });
})();
