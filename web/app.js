"use strict";

const byId = (id) => document.getElementById(id);
const levels = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"];
const levelLabels = {
    CRITICAL: "Crítica", HIGH: "Alta", MEDIUM: "Media", LOW: "Baja", INFO: "Informativa",
};
const applicability = {yes: "Aplica", no: "No aplica", partial: "Aplica parcialmente", pending: "Por confirmar"};
const statusBox = byId("form-status");
const profileHelp = byId("profile-help");
const filter = byId("alert-filter");
const search = byId("search");
let currentReport = null;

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
    if (typeof value === "object") return JSON.stringify(value);
    return String(value);
}

function highlight(text, color) {
    return element("span", text, `pill ${color}`);
}

function statistic(label, value, tone) {
    const figure = element("div", "", `metric ${tone}`);
    figure.append(element("span", label, "metric-label"), element("strong", value, "metric-value"));
    return figure;
}

function field(list, label, value) {
    const entry = element("div");
    entry.append(element("dt", label), element("dd", display(value)));
    list.append(entry);
}

function section(label, items, renderItem) {
    const block = element("section", "", "detail-section");
    block.append(element("h3", label));
    const list = element("ul");
    for (const item of items) list.append(renderItem(item));
    block.append(list);
    return block;
}

function mandateRow(record) {
    const row = element("details", "", "mandate");
    const preview = element("summary", "", "mandate-preview");
    const headline = element("span", "", "mandate-title");
    const level = String(record.alert_level ?? "").toUpperCase();
    const levelLabel = levelLabels[level] ?? display(record.alert_level);
    const applies = applicability[record.applies_to_company] ?? display(record.applies_to_company);
    headline.append(
        element("span", display(record.title), "row-title"),
        element("span", [record.brand, record.mandate_id].filter(Boolean).join(" · ") || "Identificación pendiente", "row-meta"),
    );
    preview.append(
        highlight(levelLabel, levels.includes(level) ? level.toLowerCase() : "unknown"),
        headline,
        element("span", applies, "row-applicability"),
        element("span", record.effective_date || "Vigencia pendiente", "row-date"),
        element("span", "", "chevron"),
    );
    row.append(preview);

    const body = element("div", "", "mandate-body");
    const fields = element("dl", "", "details-grid");
    field(fields, "Nivel de alerta", record.alert_reason);
    field(fields, "Aplicabilidad", record.applies_reason);
    field(fields, "Audiencia", record.audience);
    field(fields, "Obligatorio", record.is_mandated);
    field(fields, "Días para vigencia", record.days_to_effective);
    field(fields, "Países en operación", record.countries_in_footprint);
    field(fields, "Sistemas impactados", record.systems_impacted);
    field(fields, "Penalización", record.penalty?.text ?? (record.penalty?.stated === false ? "Sin importe documentado" : null));
    body.append(fields);

    if (record.evidence?.length) {
        body.append(section("Evidencia documental", record.evidence, (evidence) => {
            const item = element("li", "", "citation");
            item.append(element("strong", display(evidence.claim)), element("blockquote", display(evidence.quote)));
            return item;
        }));
    }
    if (record.recommended_actions?.length) {
        body.append(section("Acciones recomendadas", record.recommended_actions, (item) => element("li", display(item))));
    }
    if (record.discrepancies?.length) {
        body.append(section("Discrepancias", record.discrepancies, (item) => element("li", display(item))));
    }
    if (record.open_questions?.length) {
        body.append(section("Preguntas abiertas", record.open_questions, (question) => {
            const item = element("li", display(question.question));
            item.append(element("span", ` · Consultar a ${display(question.ask_to)}`, "muted"));
            return item;
        }));
    }
    row.append(body);
    return row;
}

function normalize(value) {
    return String(value ?? "").normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
}

function renderMandates() {
    if (!currentReport) return;
    const query = normalize(search.value.trim());
    const filtered = currentReport.records.filter((row) => {
        const matchLevel = !filter.value || String(row.alert_level).toUpperCase() === filter.value;
        return matchLevel && normalize([row.title, row.brand, row.mandate_id].join(" ")).includes(query);
    });
    byId("mandate-list").replaceChildren(...filtered.map(mandateRow));
    byId("result-count").textContent = `${filtered.length} de ${currentReport.records.length} registros`;
    byId("no-results").hidden = filtered.length > 0;
}

function renderReport(report) {
    currentReport = report;
    byId("empty-state").hidden = true;
    byId("results").hidden = false;
    byId("exports").hidden = false;
    byId("run-context").hidden = false;
    byId("source-label").textContent = report.source;
    const sourceFiles = byId("source-files");
    sourceFiles.replaceChildren(...report.files.map((name) => element("li", name)));
    sourceFiles.hidden = !report.files.length;
    byId("summary-text").textContent = report.summary;
    byId("report-summary").hidden = !report.summary;
    byId("download-summary").disabled = !report.summary;
    const counts = Object.fromEntries(levels.map((level) => [level, 0]));
    for (const row of report.records) {
        const level = String(row.alert_level).toUpperCase();
        if (levels.includes(level)) counts[level]++;
    }
    byId("metrics").replaceChildren(
        statistic("Total analizados", report.records.length, "total"),
        statistic("Críticas", counts.CRITICAL, "critical"),
        statistic("Altas", counts.HIGH, "high"),
        statistic("Pendientes de alcance", report.records.filter((row) => row.applies_to_company === "pending").length, "review"),
    );
    search.value = "";
    filter.value = "";
    renderMandates();
}

function showEmpty(title, description) {
    byId("empty-title").textContent = title;
    byId("empty-description").textContent = description;
}

function setStatus(message, tone = "") {
    statusBox.textContent = message;
    statusBox.className = `form-status ${tone}`;
    statusBox.hidden = !message;
}

async function fetchJson(url, options) {
    const response = await fetch(url, options);
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error ?? "Ocurrió un error al leer el informe.");
    return payload;
}

function download(name, content, type) {
    const url = URL.createObjectURL(new Blob([content], {type}));
    const link = element("a");
    link.href = url;
    link.download = name;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

for (const level of levels) {
    const option = element("option", levelLabels[level]);
    option.value = level;
    filter.append(option);
}
filter.addEventListener("change", renderMandates);
search.addEventListener("input", renderMandates);

byId("documents").addEventListener("change", (event) => {
    const files = [...event.target.files];
    const list = byId("selected-documents");
    list.replaceChildren(...files.map((file) => element("li", file.name)));
    list.hidden = !files.length;
    setStatus("");
});

byId("upload-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = byId("submit");
    button.disabled = true;
    setStatus("Leyendo documentos y calculando alertas…", "working");
    try {
        const report = await fetchJson("/api/analyze", {method: "POST", body: new FormData(event.target)});
        renderReport(report);
        setStatus("Análisis disponible para consulta y descarga.", "success");
    } catch (error) {
        setStatus(error.message, "error");
    } finally {
        button.disabled = false;
    }
});

byId("download-json").addEventListener("click", () => {
    download("mandatos.json", `${JSON.stringify(currentReport.records, null, 2)}\n`, "application/json");
});
byId("download-summary").addEventListener("click", () => {
    download("resumen.md", currentReport.summary, "text/markdown;charset=utf-8");
});
byId("download-xlsx").addEventListener("click", () => {
    const bytes = Uint8Array.from(atob(currentReport.xlsx), (char) => char.charCodeAt(0));
    download("mandatos.xlsx", bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet");
});

fetchJson("/api/report").then(({report, defaultProfile}) => {
    profileHelp.textContent = defaultProfile
        ? "Opcional. Si lo dejas vacío, se usa el perfil configurado al iniciar el panel."
        : "Necesario para calcular la aplicabilidad de los mandatos.";
    byId("profile").required = !defaultProfile;
    if (report && !currentReport) renderReport(report);
    else showEmpty("Carga documentos para comenzar", "Aquí aparecerán las alertas, las citas y las acciones recomendadas.");
}).catch((error) => {
    showEmpty("El informe guardado no se pudo cargar", error.message);
});
