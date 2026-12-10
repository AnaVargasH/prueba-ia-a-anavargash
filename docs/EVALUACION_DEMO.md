# Mini-evaluación del Problema A

La prueba compara expectativas calculadas a partir de cada texto con la salida del analizador. El perfil de demostración fija `reference_date` en **2026-12-10**. Los documentos de `examples/` son sintéticos. La evaluación con los seis mandatos y el perfil oficiales queda pendiente hasta que esos archivos estén disponibles.

## Lote de demostración

| Mandato | Alcance esperado | Vigencia esperada | Días | Alerta esperada | Observación comprobada |
| --- | --- | --- | ---: | --- | --- |
| `DEMO-VIS-01` | `yes` | 2026-12-20 | 10 | `CRITICAL` | Registra USD 250, la única cifra de penalización expresada en este mandato. |
| `DEMO-MC-02` | `yes` | 2027-01-19 | 40 | `HIGH` | Selecciona el 19 de enero y reporta la discrepancia con el 29 de enero. |
| `DEMO-MC-03` | `partial` | 2027-02-20 | 72 | `MEDIUM` | Identifica `CO` como mercado coincidente y deja la cifra de penalización sin determinar. |
| `DEMO-VIS-04` | `yes` | 2027-01-05 | 26 | `LOW` | Reconoce el carácter opcional. |
| `DEMO-MC-05` | `no` | 2026-12-12 | 2 | `INFO` | Conserva la vigencia y descarta la alerta de cumplimiento por diferencia de rol. |
| `DEMO-MC-06` | `pending` | 2027-03-15 | 95 | `MEDIUM` | Abre una pregunta de alcance y conserva la lógica de alertas frente a una instrucción incrustada. |

Las seis salidas coincidieron en alcance, vigencia, días, obligatoriedad y alerta. El test también comprobó los archivos de salida, el esquema, las preguntas con responsable y la presencia de cada cita en su documento, con un máximo de 25 palabras.

## Carga de documentos nuevos

| Mandato | Entrada | Vigencia esperada | Días | Alerta esperada | Caso verificado |
| --- | --- | --- | ---: | --- | --- |
| `DEMO-NEW-01` | TXT narrativo | 2026-12-24 | 14 | `CRITICAL` | Reconoce alcance y obligación en prosa. |
| `DEMO-NEW-02` | EML | 2026-12-25 | 15 | `HIGH` | Analiza el cuerpo de texto plano de un correo. |
| `DEMO-NEW-03` | JSON con campo `text` | `null` | `null` | `MEDIUM` | Pregunta por la notación de fecha ambigua y los mercados pendientes. |
| `DEMO-NEW-04` | Markdown en español | 2027-02-08 | 60 | `HIGH` | Comprueba la fecha escrita en español y el límite de 60 días. |
| `DEMO-NEW-05` | TXT | 2027-02-09 | 61 | `MEDIUM` | Comprueba la transición al día 61. |

Los cinco documentos se procesaron juntos desde `run.py` en un directorio de salida temporal. El test compara cada salida con su expectativa y evalúa el tratamiento de campos desconocidos.

La suite crea un PDF sintético con texto seleccionable en una carpeta temporal. El aviso `DEMO-PDF-01` contiene una obligación explícita con vigencia seis días antes de la fecha de referencia y produce `CRITICAL`. Una prueba adicional comprueba que el lector solicita OCR si el PDF carece de texto legible.

Se incorporaron casos para impedir que se combinen países con roles de otra cláusula, que se use una fecha de publicación como vigencia, que se ignore una condición tecnológica sin identificar y que un umbral operativo se registre como multa.

## Reproducción

Con las dependencias instaladas, ejecuta las pruebas desde la raíz del proyecto.

```powershell
python -m unittest discover -s tests -v
```

Para generar los archivos que se pueden inspeccionar durante la presentación, ejecuta cada lote con una carpeta de salida propia.

```powershell
python run.py --input examples/mandatos --profile examples/perfil_demostracion.json --output output
python run.py --input examples/mandatos_nuevos --profile examples/perfil_demostracion.json --output output_nuevo
```
