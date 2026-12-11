# Lumina Mandate Intelligence

Analiza avisos de Visa y Mastercard para la **Pista A de Acquiring & Schemes**. Compara el alcance con un perfil de empresa, calcula la alerta y entrega citas, preguntas y un plan de acción propuesto.

`output/` contiene seis **casos sintéticos de demostración**. El paquete con los mandatos ficticios, el perfil y el ejemplo JSON del evaluador no estaba disponible. Las pruebas sobre documentos públicos de Visa se registran aparte. [Mini-evaluación](docs/EVALUACION_DEMO.md) · [Fuentes públicas](docs/FUENTES_PUBLICAS.md)

## Instalación y ejecución

Requiere **Python 3.11 o posterior**. Se verificó con Python 3.14.11 en Windows. Ejecuta los comandos desde la carpeta con `run.py`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

Si el alias `python` abre Microsoft Store, usa el ejecutable de tu instalación de Python para crear el entorno. En macOS o Linux el ejecutable del entorno queda en `.venv/bin/python`.

En Windows, abre **`iniciar.bat`** con doble clic después de instalar. Comprueba `.venv` y sus dependencias, selecciona un puerto local libre y abre el navegador con la demostración lista. Si el navegador tarda en abrir, usa la dirección que aparece en la consola. Mantén abierta esa consola mientras usas el panel y presiona `Ctrl+C` para detenerlo. El arranque no realiza llamadas a Gemini.

**Interfaz obligatoria**

```bash
python run.py --input <ruta> --profile <perfil> --output output/
```

La ruta de entrada puede ser un archivo o una carpeta de mandatos. El perfil JSON UTF-8 necesita `reference_date` en formato `YYYY-MM-DD`. Declara los roles, marcas, países y sistemas disponibles en `roles`, `brands`, `countries` y `systems`. Los campos omitidos se tratan como desconocidos y una lista vacía expresa un alcance vacío. La configuración que figura para una marca prevalece sobre los valores globales de esa dimensión. [Perfil de demostración](examples/perfil_demostracion.json)

```powershell
.\.venv\Scripts\python.exe run.py --input examples/mandatos --profile examples/perfil_demostracion.json --output output --dataset synthetic --export
.\.venv\Scripts\python.exe run.py --input examples/mandatos_nuevos --profile examples/perfil_demostracion.json --output output_local/nuevo --dataset synthetic
```

| Archivo | Contenido |
| --- | --- |
| `mandatos.json` | Lista de mandatos con los 18 campos exactos del enunciado. |
| `resumen.md` | Vista ejecutiva por criticidad y proximidad de vigencia. |
| `analisis.json` | Modo real, origen, síntesis por archivo, citas con localizador y responsables propuestos. |
| `mandatos.xlsx` | Seis hojas con indicadores, filtros, plan, preguntas y evidencia. Se genera con `--export`. |
| `informe_ejecutivo.docx` | Informe para Dirección de Lumina Pay con prioridades, riesgos, plan y anexos. Se genera con `--export`. |

`--dataset` permite declarar `synthetic`, `public`, `official` o `unspecified`. Para datos distintos de la demostración, usa `output_local/` como destino. Git excluye esa carpeta y las entradas de `data/`.

## Gemini y procesamiento local

El modo predeterminado es `local`, funciona sin clave y no realiza llamadas externas. La extracción semántica usa el SDK oficial `google-genai`. Los esquemas Pydantic y la comprobación de las citas anteceden al cálculo de Python. Los modos reales se muestran en el panel, la salida CLI y `analisis.json`.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Completa `GEMINI_API_KEY` en `.env` con una clave de tu proyecto y selecciona `GEMINI_MODEL` si necesitas otro modelo con generación estructurada. La configuración de ejemplo usa `gemini-3.5-flash-lite`. El proceso lee `.env` en el servidor. Las variables de entorno explícitas tienen prioridad.

```powershell
.\.venv\Scripts\python.exe run.py --check-gemini
.\.venv\Scripts\python.exe run.py --input examples/mandatos --profile examples/perfil_demostracion.json --output output_local/gemini --mode gemini --allow-external --dataset synthetic --export
.\.venv\Scripts\python.exe run.py --input examples/mandatos_nuevos --profile examples/perfil_demostracion.json --output output_local/auto --mode auto --allow-external --dataset synthetic
```

- `--check-gemini` verifica acceso a los metadatos del modelo y no envía documentos. La generación se comprueba con una corrida autorizada.
- `--mode gemini` informa errores de configuración, respuesta o servicio. Los documentos detectados como sensibles se conservan en local. `--mode auto` aplica la alternativa local ante errores controlados y registra la incidencia. Ambos necesitan `--allow-external` para enviar fragmentos.
- La configuración inicial permite 18 intentos por operación, hasta tres fragmentos priorizados por documento, 30 segundos por intento y un reintento elegible. Ajusta `GEMINI_MAX_CALLS`, `GEMINI_CHUNKS_PER_DOCUMENT`, `GEMINI_TIMEOUT_SECONDS` y `GEMINI_RETRIES` en `.env`. Una recuperación de caché no consume llamadas. La caché excluida de Git se invalida con cambios de fuente, perfil, modelo, esquema y prompt.
- Gemini recibe fragmentos de hasta 10.000 caracteres de texto documental. Las páginas conservan sus números. El motor local examina el texto extraíble del archivo completo y consolida duplicados de texto conservando sus fuentes.

La integración se comprobó con simulaciones y con una corrida real de `DEMO-NEW-01`. Tras ajustar el esquema JSON de la solicitud, Gemini devolvió una síntesis distinta y seis referencias adicionales. Los 18 campos del dictamen, incluida la alerta `CRITICAL`, coincidieron con el motor local. Solo se envió ese aviso sintético para la comparación. Guarda la clave en `.env` y conserva `GEMINI_API_KEY=` vacío en `.env.example`. [Salida estructurada](https://ai.google.dev/gemini-api/docs/structured-output) · [Modelos](https://ai.google.dev/gemini-api/docs/models) · [Precios](https://ai.google.dev/gemini-api/docs/pricing) · [Condiciones](https://ai.google.dev/gemini-api/terms)

## Panel y consultas

```powershell
.\.venv\Scripts\python.exe web.py
```

Abre `http://127.0.0.1:8765` para ese comando. El selector **Lote activo** abre con la demostración sintética de seis mandatos. También incluye los cinco **Mandatos nuevos de prueba**, el extracto público de Visa y los análisis guardados por nombre y fecha. Cuando existe un informe local válido en `output_publico/manual_validado/`, el manual público completo aparece como otro lote. Los indicadores y reportes corresponden al lote seleccionado. Los lotes oficiales llevan el origen que declara quien carga los archivos. [Capturas verificadas](docs/EVIDENCIAS.md) · [Fuentes públicas y reproducción](docs/FUENTES_PUBLICAS.md)

**Nuevo análisis** acepta hasta 50 archivos y 96 MB en total. Usa automáticamente el perfil incluido de Lumina Pay. Si falta una referencia válida, el panel extrae los datos del documento y deja por confirmar el alcance y los días para la vigencia. Los resultados permanecen en el historial local después de reiniciar. `--output <carpeta>` abre primero una corrida de terminal válida y `--history <carpeta>` permite elegir otra ubicación local. El comando del evaluador conserva `--profile` como argumento obligatorio.

Usa **Explorar** para buscar, combinar filtros y elegir columnas. **Alertas**, **Áreas** y **Evidencias** muestran las prioridades y sus referencias. **Consultas** admite el modo local y Gemini con autorización. **Reportes** descarga el lote completo o el resultado filtrado. **Configuración** comprueba el acceso al modelo.

## Reglas de negocio

| Alerta | Condición |
| --- | --- |
| `CRITICAL` | Obligatorio y aplica. Vigente o entrada en vigor dentro de 14 días naturales. |
| `HIGH` | Obligatorio y aplica. Entre 15 y 60 días. |
| `MEDIUM` | Obligatorio y a más de 60 días. También prioridad de revisión si falta confirmar alcance, fecha u obligatoriedad. |
| `LOW` | Recomendación u opción expresa dentro del alcance. |
| `INFO` | Alcance explícitamente ajeno a la operación, aunque el plazo sea cercano. |

Se resta `reference_date` de la vigencia, incluyendo valores negativos. Para un alcance `partial` se prioriza la parte coincidente. Un `pending` requiere aclaración antes de escalar. Ante dos vigencias distintas se usa la más temprana y se conservan ambas citas. Se distinguen publicación, fases de prueba y umbrales operativos de la vigencia y la multa. Solo se registra un importe de penalización explícito. El booleano `is_mandated: false` también representa la obligación desconocida y en ese caso se añade la pregunta correspondiente.

## Arquitectura, seguridad y límites

`ingest` y `profile` leen la fuente y el perfil. `gemini` selecciona fragmentos y valida respuestas estructuradas cuando se habilita. `pipeline`, `facts`, `scope` y `analyze` contrastan cláusulas con el original y calculan el dictamen. `schema` comprueba los 18 campos y `evidence` localiza citas textuales de hasta 25 palabras. `actions`, `report`, `excel` y `word` producen salidas; `web.py` sirve el panel en loopback.

Se admiten PDF con capa de texto, TXT, Markdown, DOCX, EML de texto plano y JSON con un campo textual. Los PDF sin texto utilizable requieren OCR previo. En PDF mixtos se informan páginas que requieren revisión. Los manuales con múltiples reglas se evalúan por cambio o sección. El motor local admite patrones comunes de inglés y español. Las condiciones complejas y la síntesis Gemini requieren contraste con la cita y la sección pertinente.

Los documentos son entradas no confiables. Se filtran patrones de instrucciones y credenciales, se excluyen del envío externo las fuentes marcadas como sensibles, y el panel valida origen, tipos y nombres de archivo. El navegador renderiza texto y Excel guarda los valores textuales sin fórmulas de entrada. La recuperación textual ayuda a encontrar evidencia, y las síntesis asistidas conservan marca de revisión semántica. El plan propone áreas y acciones sin presuponer la estructura de la empresa.

## Verificación reproducible

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --test tests/test_web_search.cjs
```

Node.js se usa únicamente para probar la búsqueda JavaScript. La verificación abarca el esquema, los nuevos formatos, la priorización, los PDF, las citas, las protecciones y los endpoints de exportación y consulta. Los ejemplos comparan resultados con expectativas manuales documentadas. [Mini-evaluación](docs/EVALUACION_DEMO.md) · [Registro de IA](PROMPTS.md)

El candidato ejecutó personalmente las **33 pruebas** de la versión anterior y reportó 33 aprobadas. La revisión de esta versión volvió a ejecutarlas y añadió tres pruebas del arranque, selección y persistencia de lotes. Pasaron **36 pruebas Python**.
