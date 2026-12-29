(() => {
  const key = "everyware-theme";
  const root = document.documentElement;
  const system = matchMedia("(prefers-color-scheme: dark)");
  let choice;
  function read() {
    try {
      const stored = localStorage.getItem(key);
      choice = ["night", "day"].includes(stored) ? stored : null;
    } catch {
      /* Keep the in-memory choice when storage is blocked. */
    }
    paint();
  }
  function paint() {
    const night = choice ? choice === "night" : system.matches;
    root.dataset.mode = night ? "night" : "day";
    const toggle = document.getElementById("theme");
    if (!toggle) return;
    toggle.setAttribute(
      "aria-label",
      night ? "Use light mode" : "Use dark mode",
    );
    toggle.hidden = false;
  }
  function save(mode) {
    choice = mode;
    try {
      if (mode) localStorage.setItem(key, mode);
      else localStorage.removeItem(key);
    } catch {
      /* The toggle still works on this page. */
    }
    paint();
  }
  read();
  system.addEventListener("change", paint);
  addEventListener("pageshow", read);
  addEventListener("storage", read);
  addEventListener("DOMContentLoaded", () => {
    paint();
    const toggle = document.getElementById("theme");
    toggle.onclick = (event) => {
      if (event.shiftKey) save(null);
      else save(root.dataset.mode === "night" ? "day" : "night");
    };
  });
})();
