const clock = document.querySelector("[data-study-seconds]");

if (clock) {
    const baseSeconds = Number(clock.dataset.studySeconds);
    const loadedAt = Date.now();

    function renderTime() {
        const elapsed = Math.max(0, Math.floor((Date.now() - loadedAt) / 1000));
        const total = baseSeconds + elapsed;
        const parts = [Math.floor(total / 3600), Math.floor(total / 60) % 60, total % 60];
        clock.textContent = parts.map(value => String(value).padStart(2, "0")).join(":");
    }

    if (clock.dataset.running === "yes") {
        window.setInterval(renderTime, 250);
    }

    window.addEventListener("pageshow", event => {
        if (event.persisted) window.location.reload();
    });
}
