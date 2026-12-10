# Verificación con documentos públicos

El conjunto de calificación descrito en la prueba contiene mandatos ficticios y un perfil propio. Los documentos públicos sirven para comprobar la lectura de archivos externos y observar casos que requieren revisión por sección.

## Visa Merchant Data Standards Manual

Se descargó la edición de **octubre de 2026**, de 108 páginas, y se procesó el PDF original con el perfil de demostración. El programa reconoció la marca y el título. Generó `pending / MEDIUM` y dejó la vigencia en `null` porque el archivo es un manual con muchas reglas. El mes de edición tampoco establece el día de vigencia de cada cambio. La página 5 del PDF, numerada 2 en el documento, contiene el resumen de cambios de esa edición y sirve como punto de partida para elegir una sección. [Manual oficial de Visa](https://usa.visa.com/dam/VCOM/download/merchants/visa-merchant-data-standards-manual.pdf)

## Visa Acquirer Monitoring Program

La ficha pública de dos páginas se descargó y se probó como entrada adicional. En la edición descargada, la capa extraíble contenía cuatro viñetas y ningún texto alfabético. El analizador devolvió un error que solicita OCR antes de procesar el archivo. La comprobación confirma que una capa de texto decorativa no se convierte en un dictamen. [Ficha pública VAMP de Visa](https://corporate.visa.com/content/dam/VCOM/corporate/visa-perspectives/security-and-trust/documents/visa-acquirer-monitoring-program-facts-sheet-2025.pdf)

## Reproducción

Descarga los PDF desde los enlaces oficiales y ejecuta la misma interfaz de la Pista A. Si con el tiempo se publica otra edición, verifica la portada y el resultado contra esa versión.

```powershell
python run.py --input "ruta/al/manual.pdf" --profile examples/perfil_demostracion.json --output output_publico/manual
python run.py --input "ruta/a/la-ficha-vamp.pdf" --profile examples/perfil_demostracion.json --output output_publico/vamp
```

El repositorio conserva los enlaces y los resultados observados. Para el análisis de una sección se puede guardar un PDF de las páginas correspondientes, preservar el nombre y edición de la fuente y procesar el extracto como un documento individual. La aplicabilidad se debe revisar con la cláusula completa y el perfil autorizado.
