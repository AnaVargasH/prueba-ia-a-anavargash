# Lumina Mandate Intelligence

Herramienta local para la **Pista A de Acquiring & Schemes**. Lee avisos de Visa y Mastercard, contrasta su alcance con un perfil de empresa y genera un dictamen con prioridad, citas y preguntas para revisión.

`output/` contiene una corrida reproducible de seis casos sintéticos de demostración. El PDF de instrucciones menciona seis archivos oficiales, un perfil y un ejemplo de salida. Esos archivos no estaban incluidos con el PDF ni estaban disponibles en el entorno. La [mini-evaluación](docs/EVALUACION_DEMO.md) separa la demostración de la prueba con el conjunto oficial. También se comprobaron [documentos públicos de Visa](docs/FUENTES_PUBLICAS.md).

## Instalación

Requiere Python 3.10 o posterior. Se probó en Windows con Python 3.14.11. Desde la carpeta que contiene `run.py`, en PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Si `python` abre Microsoft Store, usa la ruta de tu instalación de Python para crear el entorno. En macOS o Linux, el ejecutable del entorno virtual suele estar en `.venv/bin/python`. Una vez instalada la dependencia de PDF, el análisis funciona sin conexión, cuentas ni claves de API.

## Reproducir la demostración

```powershell
.\.venv\Scripts\python.exe run.py --input examples/mandatos --profile examples/perfil_demostracion.json --output output
```

`mandatos.json` es la lista con los 18 campos del enunciado. `resumen.md` presenta la acción sugerida para cada mandato y ordena el lote de mayor a menor criticidad. Entre resultados de igual prioridad aparece primero la vigencia más cercana, incluidas las fechas vencidas.

## Evaluar un lote nuevo

La interfaz del enunciado es `python run.py --input <ruta> --profile <perfil> --output <carpeta>`. Los argumentos permiten usar un documento individual o una carpeta y cambiar el perfil en cada corrida. Este comando puede ejecutarse ahora para probar archivos distintos de los de la demostración:

```powershell
.\.venv\Scripts\python.exe run.py --input examples/mandatos_nuevos --profile examples/perfil_demostracion.json --output output_nuevo
```

Para la evaluación, sustituye `--input` y `--profile` por las rutas suministradas y selecciona una carpeta de salida. Usa comillas si una ruta tiene espacios. Se admiten `.txt`, `.md`, `.markdown`, `.pdf` con capa de texto, `.docx`, `.eml` con cuerpo de texto plano y `.json` con un campo textual. Cada archivo debe corresponder a un aviso. Los documentos de referencia extensos se revisan por sección. Los PDF digitalizados requieren OCR previo.

El perfil es un objeto JSON UTF-8. `reference_date` en formato `YYYY-MM-DD` es obligatorio. `brands`, `roles`, `countries` y `systems` declaran el alcance. Un valor omitido se considera desconocido. Una lista vacía declara que no hay elementos de ese tipo. El [perfil de demostración](examples/perfil_demostracion.json) muestra el formato y un alcance por marca. Para reproducir el resultado del evaluador usa exactamente su `reference_date`.

## Panel y exportación a Excel

```powershell
.\.venv\Scripts\python.exe web.py --output output --profile examples/perfil_demostracion.json
```

Abre `http://127.0.0.1:8765`. Puedes consultar la corrida de la terminal, filtrar por alerta, buscar por título, ID o marca y abrir el detalle con las citas. También puedes subir documentos nuevos con otro perfil. Cada carga usa una carpeta temporal y ofrece descargas en JSON, Markdown y Excel `.xlsx`. El panel escucha solo en este computador. La pantalla de carga admite hasta 50 documentos por análisis. `Ctrl+C` detiene el servidor.

## Reglas de decisión

| Resultado | Regla |
| --- | --- |
| `CRITICAL` | Obligatorio, alcance confirmado y 14 días o menos, incluida la vigencia ya iniciada. |
| `HIGH` | Obligatorio, alcance confirmado y entre 15 y 60 días. |
| `MEDIUM` | Obligatorio a más de 60 días. También funciona como prioridad de revisión para alcance, fecha u obligatoriedad por confirmar. |
| `LOW` | Recomendación explícita en el alcance de la empresa. |
| `INFO` | Fuera del alcance confirmado, aunque el aviso sea obligatorio y cercano. |

Los días son naturales y se calculan como `effective_date - reference_date`. Si el texto indica más de una fecha de cumplimiento, se conservan las citas, se registra la discrepancia y se usa la más temprana. En fechas como `04/05/2027`, se pide aclaración si ambas interpretaciones son posibles.

La coincidencia de marca, rol y mercados se evalúa con los valores declarados. Si solo coincide una parte del alcance operativo, `partial` prioriza la parte coincidente. Si el aviso supedita el alcance a una plataforma, se contrasta también ese requisito. Los nombres de sistemas se reportan a partir del documento. Sin un importe monetario expreso asociado a una penalización, `penalty.stated` queda en `false`. Una obligatoriedad sin confirmar se representa con `is_mandated: false` y su pregunta abierta porque el contrato exige un booleano.

## Trazabilidad y límites

- `lumina/ingest.py` y `lumina/profile.py` leen y validan entradas. `lumina/facts.py` y `lumina/scope.py` extraen hechos y cruzan el alcance. `lumina/analyze.py` aplica la política, y `lumina/report.py` escribe ambas salidas.
- Las citas contienen hasta 25 palabras del documento, con espacios normalizados. El texto español usa reglas de lenguaje y categorías de acción. Las cláusulas densas y los cambios sin una traducción reconocida se remiten a su cita.
- Los campos se extraen con reglas reproducibles para etiquetas y ciertos patrones narrativos en inglés y español. El alcance condicionado por umbrales, excepciones complejas, cruces por fase y vocabulario distinto al reconocido requiere revisión humana. Los PDF con tablas complejas o páginas mixtas pueden necesitar extracción o transcripción por sección.
- Los documentos se leen como datos. El motor no ejecuta su contenido y descarta patrones de instrucciones dirigidas al analizador. El procesamiento local tiene costo cero de API. En la interfaz, la entrada se muestra como texto y la hoja de cálculo guarda valores como texto o números.
- La herramienta apoya la revisión de Schemes, Tecnología y Finanzas-Pricing. La decisión operativa necesita revisión del documento vigente y del perfil aplicable. En esta prueba se usaron archivos sintéticos y fuentes públicas. Para una corrida de la entrevista, guarda la salida en `output_local/`, que está excluida por `.gitignore`.
- Se implementaron el panel, la exportación Excel y el lector de PDF con texto. El chat por mandato y el OCR automático quedan fuera de esta versión.

## Verificar

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Consulta la [mini-evaluación](docs/EVALUACION_DEMO.md), la [documentación de capturas](docs/EVIDENCIAS.md) y el [registro del uso de IA](PROMPTS.md). Las expectativas de la mini-evaluación se definieron sobre los casos de prueba y no equivalen al puntaje del evaluador.
