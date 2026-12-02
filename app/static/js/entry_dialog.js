const entryDialog = document.querySelector("#entry-dialog");

if (entryDialog && typeof entryDialog.showModal === "function") {
    const content = entryDialog.querySelector("[data-entry-content]");
    const status = entryDialog.querySelector("[role=status]");
    const heading = entryDialog.querySelector("#entry-dialog-title");
    let opener;
    let loading;
    let saving = false;
    let refreshOnClose = false;

    async function loadEntry(url, target) {
        loading?.abort();
        const controller = new AbortController();
        loading = controller;
        target.replaceChildren();
        status.textContent = "Loading form…";
        try {
            const response = await fetch(url, {
                headers: {"X-Athenaeum-Dialog": "1"}, signal: controller.signal,
            });
            const fragment = await readFragment(response);
            showFragment(fragment, target, response.url);
            const picker = target.querySelector("[data-entry-picker]");
            if (picker) {
                const choose = () => loadEntry(picker.value, target.querySelector("[data-entry-fields]"));
                picker.addEventListener("change", choose);
                picker.focus();
                choose();
            }
            status.textContent = "";
        } catch (error) {
            if (error.name !== "AbortError") status.textContent = "The form could not be loaded. Close this dialog and try again.";
        }
    }

    function showFragment(fragment, target, url) {
        for (const form of fragment.querySelectorAll("form")) {
            prepareForm(form, form.getAttribute("action") || url);
        }
        target.replaceChildren(fragment);
        if (fragment.dataset.entryTitle) heading.textContent = fragment.dataset.entryTitle;
        if (target === content) {
            fragment.querySelector("input:not([type=hidden]), select")?.focus();
        }
    }

    async function refreshWorkspace() {
        const regions = document.querySelectorAll("[data-entry-refresh-region]");
        try {
            const response = await fetch(window.location.href);
            if (!response.ok || response.redirected) return;
            const doc = new DOMParser().parseFromString(await response.text(), "text/html");
            for (const current of regions) {
                const updated = doc.querySelector(`[data-entry-refresh-region="${current.dataset.entryRefreshRegion}"]`);
                if (updated) current.replaceWith(updated);
            }
        } catch {
            // Keep the workspace usable if its background refresh fails.
        }
    }

    function prepareForm(form, action) {
        form.action = action;
        const allDay = form.elements.namedItem("is_all_day");
        if (!allDay) return;
        const dates = form.querySelector("[data-all-day-fields]");
        const times = form.querySelector("[data-timed-fields]");
        function sync() {
            dates.hidden = dates.disabled = !allDay.checked;
            times.hidden = times.disabled = allDay.checked;
            form.elements.namedItem("start_date").required = allDay.checked;
            form.elements.namedItem("start_at").required = !allDay.checked;
        }
        allDay.addEventListener("change", sync);
        sync();
    }

    async function readFragment(response) {
        if (response.redirected || ![200, 400].includes(response.status)) throw new Error("Unexpected response");
        const doc = new DOMParser().parseFromString(await response.text(), "text/html");
        const fragment = doc.querySelector("[data-entry-fragment]");
        if (!fragment) throw new Error("Missing form");
        for (const element of fragment.querySelectorAll("[id], [for], [aria-describedby]")) {
            if (element.id) element.id = "dialog-" + element.id;
            if (element.htmlFor) element.htmlFor = "dialog-" + element.htmlFor;
            if (element.hasAttribute("aria-describedby")) {
                const ids = element.getAttribute("aria-describedby").split(/\s+/);
                element.setAttribute("aria-describedby", ids.map(id => "dialog-" + id).join(" "));
            }
        }
        return fragment;
    }

    document.addEventListener("click", event => {
        const link = event.target.closest("a[data-entry-dialog], a[data-entry-step]");
        if (!link || event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        if (saving) return;
        if (link.hasAttribute("data-entry-step")) {
            loadEntry(link.href, content);
            return;
        }
        opener = link;
        heading.textContent = link.dataset.entryDialog;
        entryDialog.showModal();
        loadEntry(link.href, content);
    });
    entryDialog.querySelectorAll("[data-entry-close]").forEach(button => {
        button.addEventListener("click", () => { if (!saving) entryDialog.close(); });
    });
    entryDialog.addEventListener("cancel", event => { if (saving) event.preventDefault(); });
    entryDialog.addEventListener("close", () => {
        loading?.abort();
        content.replaceChildren();
        status.textContent = "";
        opener?.focus();
        if (refreshOnClose) {
            refreshOnClose = false;
            refreshWorkspace();
        }
    });
    entryDialog.addEventListener("submit", async event => {
        event.preventDefault();
        if (saving) return;
        const form = event.target;
        const data = new FormData(form);
        if (form.method === "get") {
            const url = new URL(form.action);
            url.search = new URLSearchParams(data);
            loadEntry(url, content);
            return;
        }
        saving = true;
        const controls = [...entryDialog.querySelectorAll("button, [data-entry-picker]")];
        controls.forEach(control => { control.disabled = true; });
        status.textContent = "Saving…";
        try {
            const response = await fetch(form.action, {
                method: "POST", body: data, headers: {"X-Athenaeum-Dialog": "1"},
            });
            if (response.status === 204) {
                saving = false;
                entryDialog.close();
                const destination = response.headers.get("X-Athenaeum-Location");
                if (destination) window.location.assign(destination);
                else window.location.reload();
                return;
            }
            const fragment = await readFragment(response);
            if (response.ok) {
                refreshOnClose = opener.hasAttribute("data-entry-refresh");
                showFragment(fragment, content, response.url);
                status.textContent = "";
                return;
            }
            const invalidForm = fragment.querySelector("form");
            prepareForm(invalidForm, form.action);
            form.closest("[data-entry-fragment]").replaceWith(fragment);
            const alert = fragment.querySelector("[role=alert]");
            const fields = [...invalidForm.elements].filter(field => field.id);
            const message = alert?.textContent.trim() || "";
            const reasons = {
                "name": /archive name|folder name|subject name|label name|same name|with (this|that) name/i,
                "title": /event title|study objective|task title|title is/i,
                "custom_color": /hex|folder color/i,
                "color": /color/i,
                "subject_id": /classification|active subjects/i,
                "archive_id": /active archive|of your archives|archive is/i,
                "ended_at": /finish|future|overlap|duration/i,
                "started_at": /local date/i,
                "start_at": /local date|start must/i,
                "end_at": /end must/i,
                "end_date": /end must/i,
                "due_date": /deadline/i,
            };
            const field = fields.find(input => !input.matches(":disabled") && reasons[input.name]?.test(message));
            if (field && alert) {
                alert.id = "dialog-entry-error";
                field.setAttribute("aria-invalid", "true");
                field.setAttribute("aria-describedby", alert.id);
                field.focus();
            } else if (alert) {
                alert.tabIndex = -1;
                alert.focus();
            }
            status.textContent = "";
        } catch {
            status.textContent = "The save could not be confirmed. Check the workspace before trying again.";
        } finally {
            saving = false;
            controls.forEach(control => { control.disabled = false; });
        }
    });
}
