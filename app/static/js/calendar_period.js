document.querySelectorAll("[data-calendar-period]").forEach(form => {
    const view = form.elements.namedItem("view");
    if (!view) return;
    const input = form.elements.namedItem("period");
    view.addEventListener("change", () => {
        const selected = form.dataset.selected;
        const year = view.value === "year";
        const month = view.value === "month";
        input.type = year ? "number" : month ? "month" : "date";
        input.min = year ? "1900" : month ? "1900-01" : "1900-01-01";
        input.max = year ? "9998" : month ? "9998-12" : "9998-12-31";
        input.value = year ? selected.slice(0, 4) : month ? selected.slice(0, 7) : selected;
        input.labels[0].textContent = {year: "Year", month: "Month", week: "Date in week", day: "Date"}[view.value];
    });
});
