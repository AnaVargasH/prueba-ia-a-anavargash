"use strict";

const LuminaSearch = (() => {
    const levels = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"];
    const levelLabels = {CRITICAL: "Crítica", HIGH: "Alta", MEDIUM: "Media", LOW: "Baja", INFO: "Informativa"};
    const applicabilityLabels = {yes: "Aplica", no: "No aplica", partial: "Aplica parcialmente", pending: "Por confirmar"};
    const spanishCountries = new Intl.DisplayNames(["es"], {type: "region"});
    const englishCountries = new Intl.DisplayNames(["en"], {type: "region"});

    function normalize(value) {
        return String(value ?? "").normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase()
            .replace(/[^\p{L}\p{N}]+/gu, " ").trim();
    }

    function countryName(value, language = "es") {
        if (!/^[A-Z]{2}$/i.test(value)) return value;
        return (language === "es" ? spanishCountries : englishCountries).of(value.toUpperCase());
    }

    function countriesFor(record) {
        return record.countries_in_footprint ?? [];
    }

    function isUpcoming(record) {
        const days = record.days_to_effective;
        return Number.isInteger(days) && days >= 0 && days <= 60;
    }

    function isDateConflict(record) {
        return (record.discrepancies ?? []).some((item) => /\b(?:fechas?|dates?|vigencia|effective)\b/.test(normalize(item)));
    }

    const rules = [
        [/\b(?:fechas? contradictorias?|conflictos? de fechas?|contradictory dates?|date conflicts?)\b/g, isDateConflict],
        [/\b(?:proximos? vencimientos?|proximas? vigencias?|upcoming deadlines?|due soon|upcoming)\b/g, isUpcoming],
        [/\b(?:pendientes? de confirmar|por confirmar|pending confirmation|pending)\b/g, (record) => record.applies_to_company === "pending"],
        [/\b(?:no aplica|not applicable)\b/g, (record) => record.applies_to_company === "no"],
        [/\b(?:aplica parcialmente|partial(?:ly applicable)?)\b/g, (record) => record.applies_to_company === "partial"],
        [/\b(?:no obligatori[oa]s?|non mandatory|opcional(?:es)?|optional|recommended)\b/g, (record) => record.is_mandated === false],
        [/\b(?:contradicciones?|discrepancias?|contradictions?|discrepancies)\b/g, (record) => Boolean(record.discrepancies?.length)],
        [/\b(?:penalizacion(?:es)?|sancion(?:es)?|penalt(?:y|ies)|fines?)\b/g, (record) => record.penalty?.stated === true],
        [/\b(?:mandatos? obligatorios?|obligatori[oa]s?|mandatory mandates?|mandatory|required)\b/g, (record) => record.is_mandated === true],
        [/\b(?:alertas? criticas?|prioridad critica|critical alerts?|critical|critic[oa]s?)\b/g, (record) => record.alert_level === "CRITICAL"],
        [/\b(?:prioridad alta|alertas? altas?|high priority|high alerts?|high)\b/g, (record) => record.alert_level === "HIGH"],
        [/\b(?:prioridad media|alertas? medias?|medium priority|medium)\b/g, (record) => record.alert_level === "MEDIUM"],
        [/\b(?:prioridad baja|alertas? bajas?|low priority|low)\b/g, (record) => record.alert_level === "LOW"],
        [/\b(?:alertas? informativas?|informational alerts?|informational|info)\b/g, (record) => record.alert_level === "INFO"],
    ];

    function queryParts(query) {
        const predicates = [];
        let remaining = normalize(query);
        for (const [pattern, predicate] of rules) {
            remaining = remaining.replace(pattern, () => {
                predicates.push(predicate);
                return " ";
            });
        }
        const synonyms = {technology: "tecnologia", tech: "tecnologia", operations: "operaciones", risk: "riesgos", finance: "finanzas"};
        const words = remaining.split(/\s+/).filter(Boolean).map((word) => synonyms[word] ?? word);
        return {predicates, words};
    }

    function rowContext(record, index, areas, detail) {
        const locations = countriesFor(record).flatMap((country) => [country, countryName(country), countryName(country, "en")]);
        const searchable = normalize([
            record.mandate_id, record.title, record.brand, record.effective_date, record.alert_level,
            levelLabels[record.alert_level], applicabilityLabels[record.applies_to_company],
            ...locations, ...areas, ...(record.systems_impacted ?? []), ...(record.audience ?? []), detail?.file,
        ].join(" "));
        return {record, index, areas, words: new Set(searchable.split(" "))};
    }

    function indexReport(report) {
        const areasByRecord = new Map();
        for (const action of report.actions ?? []) {
            const areas = areasByRecord.get(action.record_index) ?? new Set();
            for (const area of [action.owner, ...(action.support ?? [])]) {
                if (area) areas.add(area);
            }
            areasByRecord.set(action.record_index, areas);
        }
        return report.records.map((record, index) => rowContext(record, index, Array.from(areasByRecord.get(index) ?? []), report.details?.[index]));
    }

    function selectRecords(indexedReport, query = "", filters = {}) {
        const {predicates, words} = queryParts(query);
        return indexedReport.filter((row) => {
            const {record, areas} = row;
            return (!filters.brand || record.brand === filters.brand)
                && (!filters.level || record.alert_level === filters.level)
                && (!filters.country || countriesFor(record).includes(filters.country))
                && (!filters.scope || record.applies_to_company === filters.scope)
                && (!filters.area || areas.includes(filters.area))
                && (!filters.mandatory || record.is_mandated === (filters.mandatory === "yes"))
                && (!filters.penalty || (record.penalty?.stated === true) === (filters.penalty === "yes"))
                && (!filters.conflict || Boolean(record.discrepancies?.length) === (filters.conflict === "yes"))
                && (!filters.from || Boolean(record.effective_date && record.effective_date >= filters.from))
                && (!filters.to || Boolean(record.effective_date && record.effective_date <= filters.to))
                && predicates.every((predicate) => predicate(record))
                && words.every((word) => row.words.has(word) || (word.length >= 3 && [...row.words].some((value) => value.startsWith(word))));
        });
    }

    function countBy(records, getValue) {
        const counts = new Map();
        for (const record of records) {
            const value = getValue(record);
            counts.set(value, (counts.get(value) ?? 0) + 1);
        }
        return counts;
    }

    function getOverview(records) {
        return {
            total: records.length,
            byLevel: countBy(records, (record) => record.alert_level),
            byBrand: countBy(records, (record) => record.brand ?? "Sin confirmar"),
            byScope: countBy(records, (record) => record.applies_to_company),
            upcoming: records.map((record, index) => ({record, index})).filter(({record}) => isUpcoming(record))
                .sort((a, b) => a.record.days_to_effective - b.record.days_to_effective),
            conflicts: records.filter((record) => record.discrepancies?.length).length,
            penalties: records.filter((record) => record.penalty?.stated === true).length,
        };
    }

    return {levels, levelLabels, applicabilityLabels, normalize, countryName, indexReport, selectRecords, getOverview};
})();

if (typeof module === "object" && module.exports) module.exports = LuminaSearch;
