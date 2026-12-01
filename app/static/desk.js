const studyChart = document.querySelector("[data-heatmap]");

if (studyChart) {
    const cells = [...studyChart.querySelectorAll("a[data-heat-index]")];
    const positions = new Map(cells.map(cell => [Number(cell.dataset.heatIndex), cell]));
    const offsets = {ArrowUp: -1, ArrowDown: 1, ArrowLeft: -7, ArrowRight: 7};
    const selected = studyChart.querySelector("[aria-current='date']");
    if (selected) {
        const scroller = studyChart.parentElement;
        scroller.scrollLeft = Math.max(0, selected.offsetLeft - studyChart.offsetLeft - scroller.clientWidth + 38);
    }
    studyChart.addEventListener("keydown", event => {
        const origin = event.target.closest("a[data-heat-index]");
        if (!origin || !(event.key in offsets)) return;
        event.preventDefault();
        const next = positions.get(Number(origin.dataset.heatIndex) + offsets[event.key]);
        if (next) {
            origin.tabIndex = -1;
            next.tabIndex = 0;
            next.focus();
        }
    });
}
