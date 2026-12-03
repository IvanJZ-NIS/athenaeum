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
        entryDialog.classList.toggle("entry-dialog-wide", fragment.hasAttribute("data-entry-wide"));
        if (target === content) {
            const state = history.state || {};
            if (fragment.dataset.entryResume && opener) {
                history.replaceState({...state, quizDialog: {url: fragment.dataset.entryResume, trigger: opener.href}}, "");
            } else if (state.quizDialog) {
                const {quizDialog, ...remaining} = state;
                history.replaceState(remaining, "");
            }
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
                if (!updated) continue;
                const focused = current.contains(document.activeElement) ? document.activeElement : null;
                const timer = current.querySelector(".planner-timer");
                const replacementTimer = updated.querySelector(".planner-timer");
                if (timer && replacementTimer) replacementTimer.replaceWith(timer);
                current.replaceWith(updated);
                if (focused?.hasAttribute("href")) {
                    [...updated.querySelectorAll("a")].find(link => link.href === focused.href)?.focus({preventScroll: true});
                }
            }
        } catch {
            // Keep the workspace usable if its background refresh fails.
        }
    }

    function prepareForm(form, action) {
        form.setAttribute("action", action);
        setupFolderColor(form);
        prepareQuiz(form);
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
        loadEntry(link.dataset.entryUrl || link.href, content);
    });
    document.addEventListener("submit", async event => {
        const form = event.target;
        if (!form.hasAttribute("data-workspace-action")) return;
        event.preventDefault();
        const region = form.closest("[data-entry-refresh-region]");
        const key = region.dataset.entryRefreshRegion;
        const message = () => document.querySelector(`[data-entry-refresh-region="${key}"] [data-workspace-status]`);
        const button = event.submitter;
        const data = new FormData(form, button);
        button.disabled = true;
        try {
            const response = await fetch(form.getAttribute("action"), {
                method: "POST", body: data, headers: {"X-Athenaeum-Dialog": "1"},
            });
            if (response.status !== 204) throw new Error("Save failed");
            await refreshWorkspace();
            message().textContent = "Task updated.";
            message().hidden = false;
        } catch {
            message().textContent = "The task update could not be confirmed. Refresh before trying again.";
            message().hidden = false;
        } finally {
            button.disabled = false;
        }
    });
    entryDialog.querySelectorAll("[data-entry-close]").forEach(button => {
        button.addEventListener("click", () => { if (canClose()) entryDialog.close(); });
    });
    entryDialog.addEventListener("cancel", event => { if (!canClose()) event.preventDefault(); });
    function canClose() {
        return !saving && (!content.querySelector("[data-quiz-steps]") || confirm("Leave this unfinished quiz?"));
    }
    entryDialog.addEventListener("close", () => {
        if (entryDialog.open) return;
        if (history.state?.quizDialog) {
            const {quizDialog, ...remaining} = history.state;
            history.replaceState(remaining, "");
        }
        loading?.abort();
        content.replaceChildren();
        status.textContent = "";
        opener?.focus();
        if (refreshOnClose) {
            refreshOnClose = false;
            refreshWorkspace();
        }
    });
    const resume = history.state?.quizDialog;
    if (resume) {
        opener = [...document.querySelectorAll("a[data-entry-dialog]")].find(link => link.href === resume.trigger);
        if (opener) {
            heading.textContent = opener.dataset.entryDialog;
            entryDialog.showModal();
            loadEntry(resume.url, content);
        }
    }
    entryDialog.addEventListener("submit", async event => {
        event.preventDefault();
        if (saving) return;
        const form = event.target;
        const data = new FormData(form, event.submitter);
        const action = event.submitter?.getAttribute("formaction") || form.getAttribute("action");
        if (form.method === "get") {
            const url = new URL(action, location.href);
            url.search = new URLSearchParams(data);
            loadEntry(url, content);
            return;
        }
        saving = true;
        const controls = [...entryDialog.querySelectorAll("button, [data-entry-picker]")];
        controls.forEach(control => { control.disabled = true; });
        status.textContent = "Saving…";
        try {
            const response = await fetch(action, {
                method: "POST", body: data, headers: {"X-Athenaeum-Dialog": "1"},
            });
            if (response.status === 204) {
                saving = false;
                if (opener.hasAttribute("data-entry-refresh")) {
                    refreshOnClose = true;
                    entryDialog.close();
                    return;
                }
                entryDialog.close();
                const destination = response.headers.get("X-Athenaeum-Location");
                if (destination) window.location.assign(destination);
                else window.location.reload();
                return;
            }
            const fragment = await readFragment(response);
            if (response.ok && fragment.dataset.entryTitle) {
                refreshOnClose = opener.hasAttribute("data-entry-refresh");
                showFragment(fragment, content, response.url);
                status.textContent = "";
                return;
            }
            const invalidForm = fragment.querySelector("form");
            prepareForm(invalidForm, action);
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

function setupFolderColor(form) {
    if (!form.hasAttribute("data-folder-color")) return;
    const preset = form.elements.namedItem("color");
    const hex = form.elements.namedItem("custom_color");
    const picker = form.querySelector("input[data-color-picker]");
    const swatches = [...form.querySelectorAll("[data-color-swatch]")];
    for (const element of form.querySelectorAll("[data-color-picker], .folder-swatches")) element.hidden = false;
    const sync = () => {
        const color = (hex.value || preset.value).toUpperCase();
        if (/^#[0-9A-F]{6}$/.test(color)) picker.value = color;
        for (const swatch of swatches) swatch.setAttribute("aria-pressed", String(swatch.dataset.colorSwatch === color));
    };
    preset.addEventListener("change", () => { hex.value = ""; sync(); });
    hex.addEventListener("input", sync);
    picker.addEventListener("input", () => { hex.value = picker.value; sync(); });
    for (const swatch of swatches) {
        swatch.addEventListener("click", () => { preset.value = swatch.dataset.colorSwatch; hex.value = ""; sync(); });
    }
    sync();
}

function prepareQuiz(form) {
    if (!form.hasAttribute("data-quiz-steps")) return;
    const questions = [...form.querySelectorAll("[data-quiz-question]")];
    const progress = form.querySelector("[data-quiz-progress]");
    const buttons = [...form.querySelectorAll("[data-quiz-step]")];
    let index = 0;
    function show() {
        questions.forEach((question, position) => { question.hidden = index !== position; });
        const answered = questions.filter(question => question.querySelector("input:checked")).length;
        progress.textContent = `Question ${index + 1} of ${questions.length} · ${answered} answered · ${questions.length - answered} unanswered`;
        buttons[0].disabled = index === 0;
        buttons[1].disabled = index === questions.length - 1;
    }
    for (const button of buttons) {
        button.addEventListener("click", () => {
            index += Number(button.dataset.quizStep);
            show();
        });
    }
    form.addEventListener("change", show);
    show();
}

document.querySelectorAll("form[data-folder-color]").forEach(setupFolderColor);

document.addEventListener("click", event => {
    const button = event.target.closest("[data-deck-choice]");
    if (!button) return;
    for (const box of button.closest("[data-deck-checklist]").querySelectorAll("input:enabled")) {
        box.checked = button.dataset.deckChoice === "all";
    }
});
