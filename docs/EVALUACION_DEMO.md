# Mini-evaluación del Problema A

Se ejecutaron dos lotes sintéticos, de seis y cinco documentos, en modo local con el perfil de demostración y su fecha de referencia **2026-12-10**. Las expectativas se fijaron leyendo los avisos y aplicando las reglas de alcance y alertas antes de comparar con la corrida. La muestra oficial y la puntuación del evaluador quedan por verificar con sus archivos.

## Resultados esperados y observados

En las dos tablas, el resultado de la corrida coincidió con la expectativa de cada celda. **Por confirmar** en penalización corresponde a `penalty.stated: false` y `text: null`.

### Lote de demostración

| Mandato | Marca | Obligatorio | Fecha · días | Aplica | Alerta | Penalización |
| --- | --- | --- | --- | --- | --- | --- |
| `DEMO-VIS-01` | Visa | Sí | 2026-12-20 · 10 | `yes` | `CRITICAL` | USD 250 por lote en incumplimiento. |
| `DEMO-MC-02` | Mastercard | Sí | 2027-01-19 · 40 | `yes` | `HIGH` | Por confirmar. |
| `DEMO-MC-03` | Mastercard | Sí | 2027-02-20 · 72 | `partial` | `MEDIUM` | Por confirmar. La fuente indica que el importe se publicará por separado. |
| `DEMO-VIS-04` | Visa | No | 2027-01-05 · 26 | `yes` | `LOW` | Por confirmar. |
| `DEMO-MC-05` | Mastercard | Sí | 2026-12-12 · 2 | `no` | `INFO` | Por confirmar. |
| `DEMO-MC-06` | Mastercard | Sí | 2027-03-15 · 95 | `pending` | `MEDIUM` | Por confirmar. |

`DEMO-MC-02` conserva las fechas del 19 y 29 de enero, con cita de la comunicación principal y de **Deployment appendix** en `02_fechas_contradictorias.md`. El cálculo usa la del 19. En `DEMO-MC-03`, Colombia coincide y México queda fuera del alcance confirmado. `DEMO-MC-05` se dirige a emisores y mantiene `INFO` a dos días de la vigencia. `DEMO-MC-06` abre una pregunta de alcance y otra de procedencia para SecOps tras detectar una instrucción incrustada.

### Lote de documentos nuevos

| Mandato | Marca | Obligatorio | Fecha · días | Aplica | Alerta | Penalización |
| --- | --- | --- | --- | --- | --- | --- |
| `DEMO-NEW-01` | Visa | Sí | 2026-12-24 · 14 | `yes` | `CRITICAL` | Por confirmar. |
| `DEMO-NEW-02` | Mastercard | Sí | 2026-12-25 · 15 | `yes` | `HIGH` | Por confirmar. |
| `DEMO-NEW-03` | Mastercard | Sí | `null` · `null` | `pending` | `MEDIUM` | Por confirmar. |
| `DEMO-NEW-04` | Visa | Sí | 2027-02-08 · 60 | `yes` | `HIGH` | Por confirmar. |
| `DEMO-NEW-05` | Visa | Sí | 2027-02-09 · 61 | `yes` | `MEDIUM` | Por confirmar. |

El lote incluye un aviso narrativo TXT, un correo EML con cuerpo en texto plano, un objeto JSON, un Markdown en español y un TXT con fecha de orden día–mes–año. El caso `DEMO-NEW-03` conserva el fragmento `04/05/2027` y pregunta por la fecha ISO y el alcance geográfico.

## Conteos y trazabilidad

| Verificación | Base | Nuevos | Total |
| --- | ---: | ---: | ---: |
| Marca | 6/6 | 5/5 | 11/11 |
| Fecha de vigencia | 6/6 | 5/5 | 11/11 |
| Días a la vigencia | 6/6 | 5/5 | 11/11 |
| Obligatoriedad | 6/6 | 5/5 | 11/11 |
| Aplicabilidad | 6/6 | 5/5 | 11/11 |
| Nivel de alerta | 6/6 | 5/5 | 11/11 |
| Penalización documentada | 6/6 | 5/5 | 11/11 |
| Citas textuales de hasta 25 palabras con archivo de origen localizado | 58/58 | 44/44 | 102/102 |

Se obtuvieron **77/77 comprobaciones de campos**, con cero diferencias en esta muestra. También se contrastó el texto del único importe documentado y el valor `null` del resto. El sidecar `analisis.json` conserva el nombre de archivo de las 102 citas. En los avisos Markdown quedaron 67 referencias con sección. Los formatos del lote sin paginación conservan el archivo y dejan la página en `null`.

La comprobación literal de citas valida el fragmento y su localización. La revisión de la cláusula completa sigue siendo necesaria para evaluar excepciones y alcance en fuentes complejas. El PDF sintético de las pruebas de integración conserva la página física 2 de su cláusula tras una primera página vacía.

## Escenarios adicionales y simulaciones

- La prueba de avisos sintéticos en PDF cubre una obligación ya vigente, y el lector pide OCR para un PDF sin texto alfabético extraíble.
- Los casos de alcance comprueban roles y países por cláusula, una condición tecnológica sin confirmar, una fecha de publicación distinta de la vigencia y la diferencia entre un umbral y un monto de multa.
- Diez pruebas usan un SDK de Gemini simulado. Cubren la clave ausente, la comprobación del modelo, la estructura de salida, las citas y páginas, el límite de palabras, errores de red y cuota, el máximo de llamadas, la invalidación de caché y las referencias del chat. La integración simulada conserva los 18 campos obligatorios en un PDF con página vacía y reproduce un resultado calculado desde la fecha de referencia.
- Los casos simulados verifican el comportamiento de integración sin llamadas a Gemini. La comprobación de una cuenta y modelo reales se ejecuta aparte con la configuración del candidato.

## Reproducción

Desde la raíz del proyecto y con sus dependencias instaladas, ejecuta la suite y genera una carpeta por lote.

```powershell
python -m unittest discover -s tests -v
python run.py --input examples/mandatos --profile examples/perfil_demostracion.json --output output --mode local --dataset synthetic --export
python run.py --input examples/mandatos_nuevos --profile examples/perfil_demostracion.json --output output_nuevo --mode local --dataset synthetic --export
```

Busca el dictamen en `mandatos.json` y las referencias en `analisis.json`. `resumen.md`, el libro Excel y el informe Word usan la misma corrida.
