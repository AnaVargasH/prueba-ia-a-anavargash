# Resumen ejecutivo · Lumina Pay (perfil de demostración)

Fecha de referencia **2026-12-10**. Se analizaron **6** documentos.

**1 CRITICAL** · **1 HIGH** · **2 MEDIUM** · **1 LOW** · **1 INFO**

| Alerta | Mandato | Alcance | Fecha | Siguiente paso |
| --- | --- | --- | --- | --- |
| CRITICAL | DEMO-VIS-01 · Acquirer reference field in authorization messages | Aplica (CO) | 2026-12-20 (+10 días) | Asignar responsable y revisar el plan de cumplimiento para el alcance coincidente. |
| HIGH | DEMO-MC-02 · Dispute evidence receipt | Aplica (CO, MX) | 2027-01-19 (+40 días) | El mandato pide generar elementos de disputas y contracargos. Revisar la cláusula citada. |
| MEDIUM | DEMO-MC-03 · Terminal reconciliation export | Aplica en parte (CO) | 2027-02-20 (+72 días) | El mandato pide reportar elementos de archivos y reportes y conciliación. Revisar la cláusula citada. |
| MEDIUM | DEMO-MC-06 · Dispute log retention | Por confirmar | 2027-03-15 (+95 días) | Pedir a Schemes que confirme el alcance con la versión vigente del documento. |
| LOW | DEMO-VIS-04 · Fraud monitoring peer review | Aplica (CO) | 2027-01-05 (+26 días) | El aviso recomienda incorporar elementos de monitoreo de fraude. Revisar la cláusula citada. |
| INFO | DEMO-MC-05 · Statement opt-in confirmation | Fuera de alcance (CO) | 2026-12-12 (+2 días) | Registrar el dictamen y reevaluarlo si cambia la operación o el alcance. |

## Lectura por mandato

- **DEMO-VIS-01**. La marca, los roles y los mercados expresos coinciden con el perfil. La obligación entra en vigor en 10 días. El mandato pide incorporar elementos de campos y referencias y autorización de pagos. Revisar la cláusula citada. El archivo indica un importe de penalización. Ver la cláusula en el JSON.
- **DEMO-MC-02**. La marca, los roles y los mercados expresos coinciden con el perfil. La obligación entra en vigor en 40 días. Hay una discrepancia para verificar.
- **DEMO-MC-03**. Coincide parte de la operación. Mercados coincidentes: CO. Roles coincidentes: acquirer. En los roles o mercados coincidentes, la obligación entra en vigor en 72 días.
- **DEMO-MC-06**. Falta confirmar información de alcance entre el documento y el perfil. Se debe confirmar el alcance antes de escalar por vencimiento.
- **DEMO-VIS-04**. La marca, los roles y los mercados expresos coinciden con el perfil. El texto presenta el cambio como opcional o recomendado.
- **DEMO-MC-05**. Los roles explícitos del mandato no coinciden con los roles del perfil. El mandato está fuera del alcance declarado.

El detalle y las citas están en `mandatos.json`.
