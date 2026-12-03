document.addEventListener("change", event => {
    const view = event.target;
    const form = view.closest("[data-calendar-period]");
    if (!form || view.name !== "view") return;
    const input = form.elements.namedItem("period");
    const selected = form.dataset.selected;
    const year = view.value === "year";
    const month = view.value === "month";
    input.type = year ? "number" : month ? "month" : "date";
    input.min = year ? "1900" : month ? "1900-01" : "1900-01-01";
    input.max = year ? "9998" : month ? "9998-12" : "9998-12-31";
    input.value = year ? selected.slice(0, 4) : month ? selected.slice(0, 7) : selected;
    input.labels[0].textContent = {year: "Year", month: "Month", week: "Date in week", day: "Date"}[view.value];
});

let workspaceRequest;

async function updateWorkspace(url, trigger) {
    const region = trigger.closest("[data-entry-refresh-region]");
    if (!region) {
        location.assign(url);
        return;
    }
    workspaceRequest?.abort();
    const controller = new AbortController();
    workspaceRequest = controller;
    try {
        const response = await fetch(url, {signal: controller.signal});
        if (!response.ok || response.redirected) throw new Error("Workspace unavailable");
        const html = new DOMParser().parseFromString(await response.text(), "text/html");
        const replacement = html.querySelector(`[data-entry-refresh-region="${region.dataset.entryRefreshRegion}"]`);
        if (!replacement) throw new Error("Missing workspace region");
        const previousHeight = region.getBoundingClientRect().height;
        const originalY = window.scrollY;
        replacement.style.minHeight = `${previousHeight}px`;
        region.replaceWith(replacement);
        history.pushState({workspaceRegion: true}, "", response.url);
        window.scrollTo(window.scrollX, originalY);
        replacement.style.minHeight = "";
        const name = trigger.getAttribute("aria-label");
        const siblings = [...replacement.querySelectorAll("[data-workspace-navigation]")];
        const focus = (name && siblings.find(item => item.getAttribute("aria-label") === name))
            || replacement.querySelector("[aria-current=page], #calendar-period");
        focus?.focus({preventScroll: true});
    } catch (error) {
        if (error.name !== "AbortError") location.assign(url);
    }
}

document.addEventListener("click", event => {
    const link = event.target.closest("a[data-workspace-navigation]");
    if (!link || event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    updateWorkspace(link.href, link);
});

document.addEventListener("submit", event => {
    const form = event.target;
    if (!form.hasAttribute("data-workspace-navigation")) return;
    event.preventDefault();
    const url = new URL(form.action);
    url.search = new URLSearchParams(new FormData(form, event.submitter));
    updateWorkspace(url, form);
});

window.addEventListener("popstate", () => {
    if (workspaceRequest) location.reload();
});
