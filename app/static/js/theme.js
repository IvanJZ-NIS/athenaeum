(() => {
    const root = document.documentElement;
    const key = "athenaeum-theme";
    const normalize = value => value === "noctis" ? "noctis" : "lumen";
    let saved;
    try {
        saved = localStorage.getItem(key);
    } catch {
        // A blocked preference store still allows theming on this page.
    }
    root.dataset.theme = normalize(saved);

    document.addEventListener("DOMContentLoaded", () => {
        const candle = document.querySelector("[data-theme-toggle]");
        const label = candle?.querySelector(".candle-mode");
        let smokeTimer;

        function apply(theme, animate = false) {
            root.toggleAttribute("data-theme-changing", animate);
            root.dataset.theme = theme;
            if (!candle) return;
            const dark = theme === "noctis";
            candle.setAttribute("aria-pressed", String(dark));
            label.textContent = dark ? "Noctis" : "Lumen";
            clearTimeout(smokeTimer);
            candle.removeAttribute("data-extinguishing");
            if (animate && dark && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
                // Restart the single smoke effect even when clicks arrive in quick succession.
                void candle.offsetWidth;
                candle.setAttribute("data-extinguishing", "");
                smokeTimer = setTimeout(() => candle.removeAttribute("data-extinguishing"), 850);
            }
        }

        apply(root.dataset.theme);
        if (candle) {
            candle.hidden = false;
            candle.addEventListener("click", () => {
                const theme = root.dataset.theme === "lumen" ? "noctis" : "lumen";
                apply(theme, true);
                try {
                    localStorage.setItem(key, theme);
                } catch {
                    // The selected theme still applies to the current document.
                }
            });
        }
        window.addEventListener("storage", event => {
            if (event.key === key || event.key === null) apply(normalize(event.newValue));
        });
    });
})();
