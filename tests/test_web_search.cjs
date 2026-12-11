const assert = require("node:assert/strict");
const {test} = require("node:test");
const {indexReport, selectRecords, getOverview} = require("../web/search.js");

const fixture = {
    records: [
        {brand: "Visa", mandate_id: "V-99", title: "Autorización", countries_in_footprint: ["CO"], alert_level: "CRITICAL", is_mandated: true, applies_to_company: "yes", days_to_effective: 9, effective_date: "2027-01-10", penalty: {stated: true}},
        {brand: "Mastercard", mandate_id: "MC-01", title: "Evidence Receipt", countries_in_footprint: ["CO", "MX"], alert_level: "HIGH", is_mandated: true, applies_to_company: "partial", days_to_effective: 40, effective_date: "2027-02-10", discrepancies: ["Fechas de vigencia distintas"]},
        {brand: "Visa", mandate_id: "V-90", title: "Review", countries_in_footprint: [], alert_level: "MEDIUM", is_mandated: true, applies_to_company: "pending", days_to_effective: null},
        {brand: "Visa", mandate_id: "V-89", title: "Agreement", countries_in_footprint: ["PE"], alert_level: "LOW", is_mandated: false, applies_to_company: "yes", discrepancies: ["Versiones distintas del documento"]},
    ],
    actions: [{record_index: 0, owner: "Tecnología", support: ["Riesgos"]}, {record_index: 1, owner: "Operaciones"}],
};
const index = indexReport(fixture);
const find = (query, filters) => selectRecords(index, query, filters).map(({index}) => index);

test("búsqueda bilingüe, con acentos y frases de negocio", () => {
    assert.deepEqual(find("prioridad alta"), [1]);
    assert.deepEqual(find("ALERTAS CRÍTICAS"), [0]);
    assert.deepEqual(find("high priority mastercard"), [1]);
    assert.deepEqual(find("tecnologia"), [0]);
    assert.deepEqual(find("technology"), [0]);
    assert.deepEqual(find("colombia"), [0, 1]);
    assert.deepEqual(find("México"), [1]);
    assert.deepEqual(find("mandatos obligatorios"), [0, 1, 2]);
    assert.deepEqual(find("penalizaciones"), [0]);
    assert.deepEqual(find("fechas contradictorias"), [1]);
    assert.deepEqual(find("próximos vencimientos"), [0, 1]);
    assert.deepEqual(find("pendientes de confirmar"), [2]);
    assert.deepEqual(find("V-99"), [0]);
});

test("filtros combinables, fechas ausentes y alcance", () => {
    assert.deepEqual(find("Colombia", {area: "Operaciones", level: "HIGH", from: "2027-02-01", to: "2027-02-28"}), [1]);
    assert.deepEqual(find("", {area: "Riesgos", mandatory: "yes", penalty: "yes", country: "CO", brand: "Visa"}), [0]);
    assert.deepEqual(find("", {conflict: "yes", scope: "partial"}), [1]);
    assert.deepEqual(find("", {mandatory: "no", scope: "yes"}), [3]);
    assert.deepEqual(find("pendientes de confirmar", {from: "2027-01-01"}), []);
    assert.deepEqual(find("", {}), [0, 1, 2, 3]);
});

test("métricas derivadas del lote y próximas vigencias ordenadas", () => {
    const values = getOverview(fixture.records.slice().reverse());
    assert.equal(values.total, 4);
    assert.equal(values.byLevel.get("CRITICAL"), 1);
    assert.equal(values.byBrand.get("Visa"), 3);
    assert.equal(values.byScope.get("pending"), 1);
    assert.equal(values.penalties, 1);
    assert.equal(values.conflicts, 2);
    assert.deepEqual(values.upcoming.map(({record}) => record.days_to_effective), [9, 40]);
    assert.equal(getOverview([]).total, 0);
});
