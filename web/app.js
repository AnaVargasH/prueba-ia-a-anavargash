"use strict";

const byId = (id) => document.getElementById(id);
const {levels, levelLabels, applicabilityLabels, countryName, indexReport, selectRecords, getOverview} = LuminaSearch;
const levelSymbols = {CRITICAL: "!", HIGH: "↑", MEDIUM: "≈", LOW: "↓", INFO: "i"};
const modeLabels = {local: "Local", gemini: "Gemini", mixed: "Gemini y local", auto: "Automático", unknown: "Sin registro"};
const datasetLabels = {synthetic: "Sintético", public: "Fuente pública", official: "Declarado del evaluador", unspecified: "Sin clasificar"};
const views = {
    inicio: ["Vista ejecutiva", "Prioridades de cumplimiento y próximas vigencias del lote activo."],
    explorar: ["Explorar mandatos", "Busca, combina filtros y abre cada mandato para verificar su alcance."],
    alertas: ["Alertas", "Revisa el nivel y la razón de prioridad de cada mandato."],
    areas: ["Áreas responsables", "Plan de acción con responsables propuestos para validación interna."],
    evidencias: ["Evidencias", "Consulta las citas y su ubicación en el documento de origen."],
    consultas: ["Consultas inteligentes", "Pregunta sobre los resultados y sus fuentes documentales."],
    reportes: ["Reportes", "Exporta el lote completo o los resultados de la búsqueda activa."],
    configuracion: ["Configuración", "Configura el perfil de empresa y consulta el estado del procesamiento."],
};
const claimLabels = {
    mandate_id: "Identificación", brand: "Marca", title: "Título", effective_date: "Fecha de vigencia",
    audience: "Audiencia", is_mandated: "Obligatoriedad", countries_in_footprint: "Países", systems_impacted: "Sistema impactado",
    penalty: "Penalización", required_action: "Obligación", discrepancy: "Discrepancia", conflicting_date: "Fecha en conflicto",
};
const evidencePriority = ["required_action", "effective_date", "conflicting_date", "penalty", "countries_in_footprint", "systems_impacted", "is_mandated"];
const filterLabels = {
    brand: "Marca", level: "Criticidad", country: "País", scope: "Aplicabilidad", area: "Área",
    mandatory: "Obligatorio", penalty: "Penalización", conflict: "Discrepancias", from: "Vigencia desde", to: "Vigencia hasta",
};
const columns = {
    brand: ["Marca", (record) => display(record.brand)],
    level: ["Alerta", (record) => alertBadge(record.alert_level)],
    scope: ["Aplicabilidad", (record) => applicabilityLabels[record.applies_to_company] ?? "Por confirmar"],
    date: ["Vigencia", (record) => display(record.effective_date)],
    countries: ["Países", (record) => display(record.countries_in_footprint?.map((country) => countryName(country)))],
    area: ["Áreas vinculadas", (_, row) => display(row.areas)],
    obligation: ["Obligatorio", (record) => display(record.is_mandated)],
    penalty: ["Penalización", (record) => record.penalty?.stated ? display(record.penalty.text) : "Sin mención"],
};
const visibleColumns = new Set(["brand", "level", "scope", "date"]);
const filterForm = byId("filters");
const search = byId("search");
const batchSelector = byId("batch-selector");
const batchDateFormat = new Intl.DateTimeFormat("es-CO", {dateStyle: "short", timeStyle: "medium", hour12: false});
const state = {
    report: null, batches: [], batchId: "", defaultBatchId: "", batchBusy: false,
    indexed: [], filtered: [], status: null, view: "inicio", loading: true, loadError: "",
    profile: null, profileBusy: false,
};
let profileRequest = 0;

function element(tag, text = "", className = "") {
    const result = document.createElement(tag);
    result.textContent = text;
    if (className) result.className = className;
    return result;
}

function display(value) {
    if (value === null || value === undefined || value === "") return "Sin confirmar";
    if (value === true) return "Sí";
    if (value === false) return "No";
    if (Array.isArray(value)) return value.length ? value.map(display).join(", ") : "Sin datos";
    return String(value);
}

function statusMessage(id, message, tone = "") {
    const target = byId(id);
    target.textContent = message;
    target.classList.remove("working", "success", "error");
    if (tone) target.classList.add(tone);
    target.hidden = !message;
}

function labelSelect(select, options) {
    select.replaceChildren(select.options[0]);
    for (const [value, text] of options) {
        const option = element("option", text);
        option.value = value;
        select.append(option);
    }
}

function distinct(values) {
    return [...new Set(values.filter(Boolean))].sort((first, second) => first.localeCompare(second, "es"));
}

function alertBadge(level) {
    if (!levels.includes(level)) return element("span", "Por confirmar", "badge");
    const badge = element("span", "", `badge alert-${level.toLowerCase()}`);
    const symbol = element("span", levelSymbols[level], "alert-symbol");
    symbol.setAttribute("aria-hidden", "true");
    badge.append(symbol, element("span", levelLabels[level]));
    return badge;
}

function field(list, label, value) {
    const entry = element("div");
    entry.append(element("dt", label), element("dd", display(value)));
    list.append(entry);
}

function bulletSection(title, items, mapper = (item) => element("li", display(item))) {
    const section = element("section", "", "detail-section");
    const list = element("ul");
    list.append(...items.map(mapper));
    section.append(element("h3", title), list);
    return section;
}

function originLabel(metadata, fallback) {
    const category = metadata.dataset ?? metadata.dataset_type ?? metadata.source;
    const label = datasetLabels[category];
    if (label && fallback && fallback !== category) return `${label} · ${fallback}`;
    return label ?? fallback ?? "Sin clasificar";
}

function showView(nextView, {focus = false, updateHash = false} = {}) {
    const name = Object.hasOwn(views, nextView) ? nextView : "inicio";
    if (updateHash && location.hash !== `#${name}`) history.replaceState(null, "", `#${name}`);
    state.view = name;
    const [title, description] = views[name];
    const heading = byId("view-title");
    heading.textContent = title;
    byId("view-description").textContent = description;
    document.querySelectorAll("[data-view]").forEach((link) => {
        if (link.dataset.view === name) link.setAttribute("aria-current", "page");
        else link.removeAttribute("aria-current");
    });
    for (const panel of document.querySelectorAll("[data-panel]")) {
        panel.hidden = panel.dataset.panel !== name || (!state.report && name !== "configuracion");
    }
    byId("review-reports").hidden = name !== "inicio" || !state.report;
    byId("empty-state").hidden = Boolean(state.report) || name === "configuracion";
    if (state.loading) setEmpty("Cargando informe", "Consultando el análisis disponible.");
    else if (state.loadError) setEmpty("El informe guardado no se pudo cargar", state.loadError, true);
    else setEmpty("Carga documentos para comenzar", "Selecciona los documentos del lote para analizarlos con el perfil de empresa activo.", true);
    if (focus) {
        window.scrollTo(0, 0);
        heading.focus({preventScroll: true});
    }
}

function setEmpty(title, description, allowUpload = false) {
    byId("empty-title").textContent = title;
    byId("empty-description").textContent = description;
    byId("empty-upload").hidden = !allowUpload;
}

function showGeminiStatus() {
    const status = state.status;
    const connectionLabels = {
        connected: "Conexión verificada", ok: "Conexión verificada", ready: "Conexión verificada",
        error: "Error de conexión", failed: "Error de conexión", unavailable: "Sin conexión verificada",
        not_checked: "Configurado, sin comprobar", disabled: "Sin configurar",
    };
    const label = status?.configured ? (connectionLabels[status.connection] ?? "Configurado, sin comprobar") : (status ? "Sin configurar" : "Estado no disponible");
    byId("gemini-label").textContent = label;
    byId("config-chip").textContent = label;
    byId("check-gemini").disabled = !status?.configured;
    const details = byId("config-details");
    details.replaceChildren();
    field(details, "Gemini", label);
    field(details, "Modelo configurado", status?.model);
    field(details, "Último modo utilizado", modeLabels[state.report?.metadata?.mode] ?? "Sin registro");
    byId("chat-mode-help").textContent = status?.configured
        ? "La consulta local está disponible. Gemini requiere tu autorización para compartir la pregunta y los fragmentos necesarios."
        : "La consulta local está disponible. La consulta semántica con Gemini requiere configurar la API en el entorno.";
}

async function fetchJson(url, options) {
    const response = await fetch(url, options);
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error ?? payload.message ?? "La solicitud no se pudo completar.");
    return payload;
}

function jsonPost(payload) {
    return {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)};
}

function updateUploadSubmit() {
    byId("submit").disabled = state.batchBusy || state.profileBusy || state.profile?.valid !== true;
}

function renderProfile() {
    const profile = state.profile;
    const sourceLabels = {default: "Predeterminado", custom: "Personalizado"};
    const active = profile?.valid === true;
    const details = byId("profile-details");
    details.replaceChildren();
    field(details, "Empresa", profile?.company);
    field(details, "Fecha de referencia", profile?.reference_date);
    field(details, "Origen del perfil", sourceLabels[profile?.source]);
    byId("profile-chip").textContent = active ? "Activo" : profile ? "Sin perfil válido" : "Consultando";
    const message = byId("active-profile-message");
    message.textContent = profile?.message ?? "";
    message.hidden = !message.textContent;
    byId("profile-save").disabled = state.profileBusy;
    byId("profile-file").disabled = state.profileBusy;
    byId("profile-reset").disabled = state.profileBusy || !profile || profile.source === "default";
    const uploadSummary = byId("upload-profile-summary");
    uploadSummary.textContent = active
        ? ["Perfil activo", profile.company, profile.reference_date].filter(Boolean).join(" · ")
        : "Consultando el perfil de empresa…";
    uploadSummary.hidden = Boolean(profile && !active);
    byId("upload-profile-problem").textContent = profile?.message || "Configura un perfil de empresa válido para analizar documentos.";
    byId("upload-profile-warning").hidden = !profile || active;
    updateUploadSubmit();
}

async function refreshProfile() {
    if (state.profileBusy) return;
    const request = ++profileRequest;
    try {
        const profile = await fetchJson("/api/profile");
        if (request === profileRequest) state.profile = profile;
    } catch (error) {
        if (request === profileRequest) state.profile = {valid: false, message: error.message};
    }
    if (request === profileRequest) renderProfile();
}

async function changeProfile(options, loading) {
    if (state.profileBusy) return;
    ++profileRequest;
    state.profileBusy = true;
    renderProfile();
    statusMessage("profile-status", loading, "working");
    try {
        state.profile = await fetchJson("/api/profile", options);
        byId("profile-form").reset();
        statusMessage("profile-status", state.profile.message || "Perfil actualizado.", state.profile.valid ? "success" : "error");
    } catch (error) {
        statusMessage("profile-status", error.message, "error");
    } finally {
        state.profileBusy = false;
        renderProfile();
    }
}

function selectFilterOptions() {
    const records = state.report.records;
    const allAreas = distinct(state.indexed.flatMap((row) => row.areas));
    const owners = distinct((state.report.actions ?? []).map((action) => action.owner));
    const countries = distinct(records.flatMap((record) => record.countries_in_footprint ?? []));
    labelSelect(byId("filter-brand"), distinct(records.map((record) => record.brand)).map((brand) => [brand, brand]));
    labelSelect(byId("alert-filter"), levels.map((level) => [level, levelLabels[level]]));
    labelSelect(byId("filter-scope"), Object.entries(applicabilityLabels));
    labelSelect(byId("filter-country"), countries.map((country) => [country, `${countryName(country)} (${country})`]));
    labelSelect(byId("filter-area"), allAreas.map((area) => [area, area]));
    labelSelect(byId("owner-filter"), owners.map((owner) => [owner, owner]));
}

function filters() {
    return Object.fromEntries(new FormData(filterForm));
}

function clearFilters() {
    filterForm.reset();
    search.value = "";
    updateExplorer();
}

function openFilter(name, value) {
    filterForm.reset();
    search.value = "";
    if (name) filterForm.elements.namedItem(name).value = value;
    updateExplorer();
    showView("explorar", {focus: true, updateHash: true});
}

function statTile(label, value, tone, action) {
    const tile = element("button", "", `metric ${tone}`);
    tile.type = "button";
    tile.append(element("span", label, "metric-label"), element("strong", value, "metric-value"));
    tile.addEventListener("click", action);
    return tile;
}

function renderChart(id, items, total) {
    const chart = byId(id);
    chart.replaceChildren();
    if (!items.length) chart.append(element("p", "Sin registros", "muted"));
    for (const [label, value, tone] of items) {
        const row = element("div", "", "chart-row");
        const heading = element("div", "", "chart-label");
        heading.append(element("span", label), element("strong", value));
        const fill = element("progress");
        fill.max = Math.max(1, total);
        fill.value = value;
        fill.dataset.tone = tone;
        fill.setAttribute("aria-label", `${label}: ${value} de ${total}`);
        row.append(heading, fill);
        chart.append(row);
    }
}

function renderOverview() {
    const overview = getOverview(state.report.records);
    byId("metrics").replaceChildren(
        statTile("Mandatos", overview.total, "total", () => openFilter()),
        statTile("Alertas críticas", overview.byLevel.get("CRITICAL") ?? 0, "critical", () => openFilter("level", "CRITICAL")),
        statTile("Alertas altas", overview.byLevel.get("HIGH") ?? 0, "high", () => openFilter("level", "HIGH")),
        statTile("Alcance por confirmar", overview.byScope.get("pending") ?? 0, "review", () => openFilter("scope", "pending")),
    );
    renderChart("severity-chart", levels.map((level) => [levelLabels[level], overview.byLevel.get(level) ?? 0, level.toLowerCase()]), overview.total);
    renderChart("brand-chart", Array.from(overview.byBrand, ([label, value]) => [label, value, "brand"]), overview.total);
    renderChart("scope-chart", Object.entries(applicabilityLabels).map(([key, label]) => [label, overview.byScope.get(key) ?? 0, "scope"]), overview.total);
    const upcoming = byId("upcoming-list");
    upcoming.replaceChildren();
    if (!overview.upcoming.length) upcoming.append(element("p", "Sin vigencias documentadas en los próximos 60 días.", "muted"));
    for (const {record, index} of overview.upcoming.slice(0, 5)) {
        const button = element("button", "", "due-item");
        button.type = "button";
        const name = element("span", "", "due-name");
        name.append(element("strong", display(record.title)), element("small", `${display(record.effective_date)} · ${display(record.brand)}`));
        button.append(name, element("span", `${record.days_to_effective} d`, "badge date-badge"));
        button.addEventListener("click", () => openDetail(index));
        upcoming.append(button);
    }
    byId("signals").replaceChildren(
        statTile("Con discrepancias", overview.conflicts, "review", () => openFilter("conflict", "yes")),
        statTile("Con penalización documentada", overview.penalties, "review", () => openFilter("penalty", "yes")),
    );
}

function renderFilterChips(currentFilters) {
    const active = Object.entries(currentFilters).filter(([, value]) => value);
    if (search.value.trim()) active.unshift(["query", search.value.trim()]);
    byId("active-filters").hidden = !active.length;
    byId("filter-chips").replaceChildren(...active.map(([key, value]) => {
        const control = filterForm.elements.namedItem(key);
        const label = key === "query" ? "Búsqueda" : filterLabels[key];
        const optionText = control?.selectedOptions?.[0]?.textContent ?? value;
        const chip = element("button", `${label}: ${optionText} ×`, "filter-chip");
        chip.type = "button";
        chip.setAttribute("aria-label", `Quitar filtro ${label}: ${optionText}`);
        chip.addEventListener("click", () => {
            if (key === "query") search.value = "";
            else control.value = "";
            updateExplorer();
            byId("clear-filters").hidden ? search.focus() : byId("toggle-filters").focus();
        });
        return chip;
    }));
}

function recordButton(index, text) {
    const button = element("button", display(text), "record-link");
    button.type = "button";
    button.addEventListener("click", () => openDetail(index));
    return button;
}

function renderTable(rows) {
    const list = byId("mandate-list");
    list.replaceChildren();
    list.hidden = !rows.length;
    byId("no-results").hidden = Boolean(rows.length);
    if (!rows.length) return;
    const activeColumns = Object.entries(columns).filter(([key]) => visibleColumns.has(key));
    const table = element("table", "", "mandate-table");
    table.setAttribute("aria-label", "Mandatos que coinciden con la búsqueda");
    const headings = element("tr");
    headings.append(element("th", "Mandato"), ...activeColumns.map(([, [label]]) => element("th", label)));
    for (const heading of headings.children) heading.scope = "col";
    table.createTHead().append(headings);
    const body = table.createTBody();
    for (const row of rows) {
        const tr = body.insertRow();
        const name = tr.insertCell();
        name.append(recordButton(row.index, row.record.title), element("small", display(row.record.mandate_id), "record-code"));
        for (const [, [, formatter]] of activeColumns) {
            const value = formatter(row.record, row);
            tr.insertCell().append(value);
        }
    }
    list.append(table);
}

function updateExplorer() {
    if (!state.report) return;
    const currentFilters = filters();
    const invalidRange = currentFilters.from && currentFilters.to && currentFilters.from > currentFilters.to;
    statusMessage("filter-error", invalidRange ? "La fecha inicial debe ser anterior o igual a la fecha final." : "", "error");
    state.filtered = invalidRange ? [] : selectRecords(state.indexed, search.value, currentFilters);
    byId("result-count").textContent = `${state.filtered.length} de ${state.indexed.length} mandatos`;
    renderFilterChips(currentFilters);
    renderTable(state.filtered);
    updateExportCount();
}

function renderAlerts() {
    const list = byId("alert-list");
    list.replaceChildren();
    for (const level of levels) {
        const rows = state.indexed.filter(({record}) => record.alert_level === level);
        if (!rows.length) continue;
        const group = element("section", "", "card grouped");
        const header = element("div", "", "card-head group-heading");
        const title = element("h2");
        title.append(alertBadge(level));
        header.append(title, element("span", `${rows.length} ${rows.length === 1 ? "mandato" : "mandatos"}`, "badge"));
        group.append(header);
        for (const {record, index} of rows) {
            const row = element("div", "", "record-line");
            const description = element("div");
            description.append(recordButton(index, record.title), element("p", display(record.alert_reason), "muted"));
            row.append(description, element("span", display(record.effective_date), "badge"));
            group.append(row);
        }
        list.append(group);
    }
    if (!list.children.length) list.append(element("p", "No hay alertas documentadas en este lote.", "card view-empty"));
}

function citationsFor(index) {
    const detail = state.report.details?.[index];
    const evidence = detail?.evidence ?? state.report.records[index]?.evidence ?? [];
    const priority = (claim) => evidencePriority.includes(claim) ? evidencePriority.indexOf(claim) : evidencePriority.length;
    return evidence.slice().sort((first, second) => priority(first.claim) - priority(second.claim));
}

function citationItem(evidence) {
    const item = element("li", "", "citation");
    const claim = claimLabels[evidence.claim] ?? String(evidence.claim ?? "Cita").replaceAll("_", " ");
    const title = element("div", "", "citation-heading");
    title.append(element("strong", claim));
    if (evidence.review) title.append(element("span", "Revisar respaldo", "badge alert-medium"));
    item.append(title, element("blockquote", display(evidence.quote)));
    const location = [evidence.mandate_id, evidence.file, evidence.page ? `p. ${evidence.page}` : "", evidence.section].filter(Boolean).join(" · ");
    item.append(element("span", location || "Ubicación no registrada", "muted citation-location"));
    return item;
}

function questionItem(question) {
    const item = element("li", display(question.question));
    if (question.ask_to) item.append(element("span", ` · Consultar a ${question.ask_to}`, "muted"));
    return item;
}

function renderEvidence() {
    const list = byId("evidence-list");
    list.replaceChildren();
    for (const {record, index} of state.indexed) {
        const evidence = citationsFor(index);
        if (!evidence.length && !record.discrepancies?.length) continue;
        const block = element("details", "", "card evidence-group");
        const title = element("summary", "", "card-head");
        title.append(element("span", display(record.title)), element("span", `${evidence.length} citas`, "badge"));
        const body = element("div", "", "group-body");
        const file = state.report.details?.[index]?.file;
        if (file) body.append(element("p", file, "muted"));
        if (evidence.length) body.append(bulletSection("Citas del mandato", evidence, citationItem));
        if (record.discrepancies?.length) body.append(bulletSection("Discrepancias", record.discrepancies));
        block.append(title, body);
        list.append(block);
    }
    if (!list.children.length) list.append(element("p", "El lote no contiene citas o discrepancias verificadas.", "card view-empty"));
}

function renderAreas() {
    const list = byId("area-list");
    const selectedOwner = byId("owner-filter").value;
    const actions = (state.report.actions ?? []).filter((action) => !selectedOwner || action.owner === selectedOwner);
    list.replaceChildren();
    byId("owner-count").textContent = `${actions.length} acciones`;
    const groups = new Map();
    for (const action of actions) {
        const entries = groups.get(action.owner) ?? [];
        entries.push(action);
        groups.set(action.owner, entries);
    }
    for (const [owner, items] of groups) {
        const group = element("section", "", "card grouped");
        const heading = element("div", "", "card-head group-heading");
        heading.append(element("h2", display(owner)), element("span", `${items.length} acciones`, "badge"));
        group.append(heading);
        for (const action of items) {
            const item = element("details", "", "area-action");
            const preview = element("summary", "", "card-head");
            preview.append(element("span", display(action.action)), alertBadge(action.priority));
            const body = element("div", "", "group-body");
            body.append(recordButton(action.record_index, action.mandate_title ?? action.mandate_id));
            const facts = element("dl", "", "details-grid");
            field(facts, "Responsable principal propuesto", action.owner);
            field(facts, "Áreas de apoyo", action.support);
            field(facts, "Fecha documentada", action.date);
            field(facts, "Justificación", action.reason);
            body.append(facts);
            if (action.evidence?.length) body.append(bulletSection("Evidencia", action.evidence, citationItem));
            if (action.pending?.length) body.append(bulletSection("Información pendiente", action.pending, questionItem));
            item.append(preview, body);
            group.append(item);
        }
        list.append(group);
    }
    if (!list.children.length) list.append(element("p", "No hay acciones registradas para el alcance seleccionado.", "card view-empty"));
}

function openDetail(index) {
    const record = state.report?.records[index];
    if (!record) return;
    const detail = state.report.details?.[index] ?? {};
    byId("detail-title").textContent = display(record.title);
    const body = byId("detail-content");
    body.replaceChildren();
    const tagList = element("div", "", "detail-tags");
    tagList.append(alertBadge(record.alert_level), element("span", display(record.brand), "badge"), element("span", display(record.mandate_id), "badge"));
    body.append(tagList);
    if (detail.file) body.append(element("p", detail.file, "muted detail-file"));
    if (detail.summary) body.append(element("p", detail.summary, "detail-summary"));
    const facts = element("dl", "", "details-grid");
    field(facts, "Fecha de vigencia", record.effective_date);
    field(facts, "Días para vigencia", record.days_to_effective);
    field(facts, "Motivo de alerta", record.alert_reason);
    field(facts, applicabilityLabels[record.applies_to_company] ?? "Aplicabilidad", record.applies_reason);
    field(facts, "Audiencia", record.audience);
    field(facts, "Obligatorio", record.is_mandated);
    field(facts, "Países en operación", record.countries_in_footprint?.map((country) => countryName(country)));
    field(facts, "Sistemas impactados", record.systems_impacted);
    field(facts, "Penalización", record.penalty?.stated === false ? "Sin mención explícita" : record.penalty?.text);
    if (detail.sources?.length > 1) field(facts, "Fuentes del mandato consolidado", detail.sources);
    if (detail.unreadable_pages?.length) field(facts, "Páginas sin texto legible", detail.unreadable_pages);
    body.append(facts);
    const evidence = citationsFor(index);
    if (record.discrepancies?.length) body.append(bulletSection("Discrepancias", record.discrepancies));
    if (evidence.length) body.append(bulletSection("Evidencia documental", evidence, citationItem));
    if (record.recommended_actions?.length) body.append(bulletSection("Acciones recomendadas", record.recommended_actions));
    if (record.open_questions?.length) body.append(bulletSection("Preguntas abiertas", record.open_questions, questionItem));
    if (detail.warnings?.length) body.append(bulletSection("Observaciones", detail.warnings));
    byId("detail-dialog").showModal();
}

function renderBatchSelector() {
    const batches = state.batches.slice();
    if (state.batchId && state.report && !batches.some((batch) => batch.id === state.batchId)) {
        batches.push({id: state.batchId, label: state.report.source, record_count: state.report.records.length});
    }
    const options = batches.map(({id, label, record_count: count, created_at: createdAt}) => {
        const date = createdAt ? new Date(createdAt) : null;
        const timestamp = date && !Number.isNaN(date.valueOf()) ? `${batchDateFormat.format(date)} · ` : "";
        return [id, `${timestamp}${label} · ${count} ${count === 1 ? "mandato" : "mandatos"}`];
    });
    labelSelect(batchSelector, options);
    batchSelector.value = state.batchId;
    batchSelector.title = batchSelector.selectedOptions[0]?.textContent ?? "";
    batchSelector.disabled = state.loading || state.batchBusy;
    byId("batch-picker").hidden = !batches.length;
    byId("open-upload").disabled = state.batchBusy;
    byId("empty-upload").disabled = state.batchBusy;
    updateUploadSubmit();
}

async function refreshBatches() {
    const {batches, default_batch_id: defaultBatchId} = await fetchJson("/api/batches");
    state.batches = batches;
    state.defaultBatchId = defaultBatchId ?? "";
    renderBatchSelector();
}

async function switchBatch(batchId) {
    if (!batchId || batchId === state.batchId || state.batchBusy) return;
    state.batchBusy = true;
    renderBatchSelector();
    statusMessage("batch-status", "Cargando lote…", "working");
    try {
        const {report, status} = await fetchJson(`/api/report?${new URLSearchParams({batch: batchId})}`);
        if (!report) throw new Error("El lote seleccionado no tiene un informe disponible.");
        state.status = status ?? state.status;
        state.loadError = "";
        statusMessage("run-status", "");
        setReport(report, batchId);
        statusMessage("batch-status", "");
    } catch (error) {
        statusMessage("batch-status", error.message, "error");
    } finally {
        state.batchBusy = false;
        renderBatchSelector();
    }
}

function setReport(report, batchId = "") {
    state.report = report;
    state.batchId = report.batch_id ?? batchId;
    renderBatchSelector();
    state.indexed = indexReport(report);
    search.disabled = false;
    const metadata = report.metadata ?? {};
    const modeLabel = modeLabels[metadata.mode] ?? "Sin registro";
    byId("run-context").hidden = false;
    byId("source-label").textContent = originLabel(metadata, report.source);
    byId("reference-label").textContent = display(metadata.reference_date);
    byId("mode-label").textContent = modeLabel;
    byId("processor-chip").textContent = `Procesamiento ${modeLabel.toLowerCase()}`;
    byId("processor-chip").hidden = false;
    byId("lot-info").hidden = false;
    const facts = byId("lot-details");
    facts.replaceChildren();
    field(facts, "Empresa del perfil", metadata.company);
    field(facts, "Fecha de referencia", metadata.reference_date);
    field(facts, "Modo solicitado", modeLabels[metadata.requested_mode]);
    field(facts, "Modo utilizado", modeLabel);
    byId("lot-files").hidden = !report.files?.length;
    byId("lot-file-list").replaceChildren(...(report.files ?? []).map((name) => element("li", name)));
    const warnings = metadata.warnings ?? [];
    byId("warnings-list").replaceChildren(...warnings.map((message) => element("li", message)));
    byId("run-warnings").hidden = !warnings.length;
    byId("summary-text").textContent = report.summary ?? "";
    byId("report-summary").hidden = !report.summary;
    byId("transcript").replaceChildren();
    statusMessage("chat-status", "");
    statusMessage("export-status", "");
    selectFilterOptions();
    clearFilters();
    renderOverview();
    renderAlerts();
    renderAreas();
    renderEvidence();
    showGeminiStatus();
    showView(state.view);
}

function openUpload() {
    byId("upload-dialog").showModal();
    refreshProfile();
}

function refreshConsent(mode, consent, check) {
    const isLocal = mode.value === "local";
    consent.hidden = isLocal;
    if (isLocal) check.checked = false;
    check.required = mode.value === "gemini";
}

const uploadMode = byId("analysis-mode");
const uploadCheck = byId("allow-external");
uploadMode.addEventListener("change", () => {
    refreshConsent(uploadMode, byId("upload-consent"), uploadCheck);
    const help = {
        local: "El procesamiento local conserva los documentos en este equipo.",
        auto: "Puede usar Gemini con tu autorización. El motor local queda disponible como alternativa.",
        gemini: "Envía los fragmentos necesarios al servicio Gemini configurado en el equipo.",
    };
    byId("analysis-mode-help").textContent = help[uploadMode.value];
});

byId("documents").addEventListener("change", (event) => {
    const files = [...event.target.files];
    const list = byId("selected-documents");
    list.replaceChildren(...files.map((file) => element("li", file.name)));
    list.hidden = !files.length;
    statusMessage("form-status", "");
});

byId("upload-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    if (state.profile?.valid !== true || state.profileBusy || state.batchBusy) return;
    const data = new FormData(event.target);
    data.set("allow_external", String(uploadCheck.checked && uploadMode.value !== "local"));
    state.batchBusy = true;
    renderBatchSelector();
    statusMessage("form-status", "Leyendo documentos y calculando alertas…", "working");
    try {
        const report = await fetchJson("/api/analyze", {method: "POST", body: data});
        setReport(report);
        statusMessage("form-status", `Análisis disponible: ${report.records.length} mandatos.`, "success");
        byId("upload-dialog").close();
        showView("inicio", {focus: true, updateHash: true});
        statusMessage("run-status", `Análisis completado. ${report.records.length} mandatos disponibles.`, "success");
        statusMessage("batch-status", "");
        await refreshBatches().catch(() => statusMessage("batch-status", "No se pudo actualizar la lista de lotes guardados.", "error"));
    } catch (error) {
        statusMessage("form-status", error.message, "error");
    } finally {
        state.batchBusy = false;
        renderBatchSelector();
    }
});

function updateExportCount() {
    const report = state.report;
    if (!report) return;
    const count = byId("export-scope").value === "filtered" ? state.filtered.length : report.records.length;
    byId("export-count").textContent = `${count} mandatos en la exportación.`;
    byId("export-submit").disabled = count === 0;
}

function download(filename, blob) {
    const url = URL.createObjectURL(blob);
    const link = element("a");
    link.href = url;
    link.download = filename;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

byId("export-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = byId("export-submit");
    const format = byId("export-format").value;
    const filtered = byId("export-scope").value === "filtered";
    const payload = {report_id: state.report.id, format};
    if (filtered) payload.indices = state.filtered.map((row) => row.index);
    button.disabled = true;
    statusMessage("export-status", "Preparando descarga…", "working");
    try {
        const response = await fetch("/api/export", jsonPost(payload));
        if (!response.ok) throw new Error((await response.json()).error ?? "No se pudo generar el archivo.");
        const base = ["md", "docx"].includes(format) ? "resumen" : "mandatos";
        download(`${base}${filtered ? "-filtrado" : ""}.${format}`, await response.blob());
        statusMessage("export-status", "Archivo generado.", "success");
    } catch (error) {
        statusMessage("export-status", error.message, "error");
    } finally {
        updateExportCount();
    }
});

const chatMode = byId("chat-mode");
const chatAllow = byId("chat-allow");
chatMode.addEventListener("change", () => refreshConsent(chatMode, byId("chat-consent"), chatAllow));
for (const suggestion of document.querySelectorAll("[data-question]")) {
    suggestion.addEventListener("click", () => {
        byId("chat-question").value = suggestion.dataset.question;
        byId("chat-question").focus();
    });
}

byId("chat-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const questionInput = byId("chat-question");
    const question = questionInput.value.trim();
    if (!question) return;
    const report = state.report;
    const button = byId("chat-submit");
    button.disabled = true;
    statusMessage("chat-status", "Buscando referencias en el lote…", "working");
    try {
        const answer = await fetchJson("/api/chat", jsonPost({
            report_id: report.id, question, mode: chatMode.value, allow_external: chatAllow.checked && chatMode.value !== "local",
        }));
        if (state.report !== report) return;
        const entry = element("article", "", "chat-turn");
        const heading = element("div", "", "card-head");
        heading.append(element("h3", question), element("span", modeLabels[answer.mode] ?? display(answer.mode), "badge mode"));
        entry.append(heading, element("p", display(answer.answer), "chat-answer"));
        if (answer.references?.length) entry.append(bulletSection("Referencias", answer.references, citationItem));
        if (answer.warnings?.length) entry.append(bulletSection("Observaciones", answer.warnings));
        byId("transcript").append(entry);
        questionInput.value = "";
        statusMessage("chat-status", "");
    } catch (error) {
        if (state.report === report) statusMessage("chat-status", error.message, "error");
    } finally {
        button.disabled = false;
    }
});

byId("check-gemini").addEventListener("click", async () => {
    const button = byId("check-gemini");
    button.disabled = true;
    statusMessage("config-status", "Comprobando conexión sin documentos…", "working");
    try {
        state.status = await fetchJson("/api/check", jsonPost({}));
        showGeminiStatus();
        const verified = ["connected", "ok", "ready"].includes(state.status.connection);
        statusMessage("config-status", state.status.message ?? byId("config-chip").textContent, verified ? "success" : "error");
    } catch (error) {
        statusMessage("config-status", error.message, "error");
    } finally {
        button.disabled = !state.status?.configured;
    }
});

for (const [key, [label]] of Object.entries(columns)) {
    const option = element("label");
    const input = element("input");
    input.type = "checkbox";
    input.checked = visibleColumns.has(key);
    input.addEventListener("change", () => {
        if (input.checked) visibleColumns.add(key);
        else visibleColumns.delete(key);
        renderTable(state.filtered);
    });
    option.append(input, element("span", label));
    byId("column-options").append(option);
}

for (const button of document.querySelectorAll("[data-close]")) {
    button.addEventListener("click", () => byId(button.dataset.close).close());
}
byId("open-upload").addEventListener("click", openUpload);
byId("empty-upload").addEventListener("click", openUpload);
byId("upload-profile-settings").addEventListener("click", (event) => {
    event.preventDefault();
    byId("upload-dialog").close();
    showView("configuracion", {focus: true, updateHash: true});
});
byId("profile-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const body = new FormData(event.target);
    changeProfile({method: "POST", body}, "Guardando perfil…");
});
byId("profile-reset").addEventListener("click", () => {
    changeProfile(jsonPost({reset: true}), "Restaurando perfil…");
});
byId("search-form").addEventListener("submit", (event) => event.preventDefault());
search.addEventListener("input", () => {
    if (state.view !== "explorar") showView("explorar", {updateHash: true});
    updateExplorer();
});
byId("toggle-filters").addEventListener("click", (event) => {
    filterForm.hidden = !filterForm.hidden;
    event.currentTarget.setAttribute("aria-expanded", String(!filterForm.hidden));
});
filterForm.addEventListener("submit", (event) => event.preventDefault());
filterForm.addEventListener("input", updateExplorer);
byId("clear-filters").addEventListener("click", clearFilters);
byId("owner-filter").addEventListener("change", renderAreas);
byId("export-scope").addEventListener("change", updateExportCount);
batchSelector.addEventListener("change", () => switchBatch(batchSelector.value));
window.addEventListener("hashchange", () => {
    const name = location.hash.slice(1);
    if (Object.hasOwn(views, name)) showView(name, {focus: true});
});

showView(location.hash.slice(1));
renderProfile();
refreshBatches().catch(() => statusMessage("batch-status", "No se pudo cargar la lista de lotes guardados.", "error"));
fetchJson("/api/report").then(({report, profile, status}) => {
    state.status = status;
    if (profile && profileRequest === 0) {
        state.profile = profile;
        renderProfile();
    }
    if (report && !state.report) setReport(report, state.defaultBatchId);
    if (!status) return fetchJson("/api/status").then((available) => { state.status = available; }).catch(() => {});
}).catch((error) => {
    state.loadError = error.message;
}).finally(() => {
    state.loading = false;
    if (!state.profile && profileRequest === 0) refreshProfile();
    renderBatchSelector();
    showGeminiStatus();
    showView(state.view);
});
