# Verificación con documentos públicos

El conjunto de calificación descrito en la prueba contiene mandatos ficticios y un perfil propio. Los documentos públicos sirven para comprobar la lectura de archivos externos y observar casos que requieren revisión por sección.

## Visa Merchant Data Standards Manual

Se procesó localmente el PDF original de **octubre de 2026**, de 108 páginas, con el perfil de demostración. El programa reconoció la marca y el título, conservó la página 1 como origen de la cita y generó `pending / MEDIUM` con vigencia `null`. El archivo reúne varias reglas y el mes de edición no fija el día de entrada en vigor de cada cambio. La página 5 del PDF, numerada 2 en el documento, contiene el resumen de cambios y permite elegir una sección para revisión. [Manual oficial de Visa](https://usa.visa.com/dam/VCOM/download/merchants/visa-merchant-data-standards-manual.pdf)

## Visa Acquirer Monitoring Program

La ficha pública de dos páginas se probó como entrada adicional. En la copia descargada, la capa extraíble contenía cuatro viñetas y ningún texto alfabético. El analizador solicitó OCR antes de procesar el archivo y no generó un dictamen para esa corrida. [Ficha pública VAMP de Visa](https://corporate.visa.com/content/dam/VCOM/corporate/visa-perspectives/security-and-trust/documents/visa-acquirer-monitoring-program-facts-sheet-2025.pdf)

## Referencias de las marcas consultadas en línea

Los enlaces se abrieron el **10 de diciembre de 2026**. La fecha de cada manual corresponde a su portada. Las consultas de catálogos y portadas se realizaron aparte de las dos corridas locales de Visa.

| Referencia | Verificación y uso | Enlace |
| --- | --- | --- |
| Visa Rules and Policy | Catálogo oficial disponible. Visa indica que la versión pública omite cierta información propietaria y de seguridad. | [Reglas y políticas de Visa](https://www.visa.com/en-us/support/visa-rules) |
| Visa Merchant Resource Library | Biblioteca oficial disponible, con documentos de aceptación, fraude y seguridad para comercios. | [Biblioteca de Visa](https://usa.visa.com/support/merchant/library.html) |
| Mastercard Rules and compliance programs | Catálogo oficial disponible. Mastercard indica que sus estándares oficiales prevalecen si existe una diferencia con lo publicado en el sitio. | [Reglas y programas de Mastercard](https://www.mastercard.com/us/en/business/support/rules.html) |
| Mastercard Rules | Portada del 1 de diciembre de 2026 y 468 páginas. Consultado como referencia de estructura y alcance. | [Mastercard Rules](https://www.mastercard.com/content/dam/mccom/shared/business/support/rules-pdfs/mastercard-rules.pdf) |
| Mastercard Transaction Processing Rules | Portada del 9 de junio de 2026 y 436 páginas. El índice distingue variaciones por región y remite a la sección de América Latina y el Caribe. | [Transaction Processing Rules](https://www.mastercard.com/content/dam/mccom/shared/business/support/rules-pdfs/transaction-processing-rules.pdf) |

El enlace a *Visa Acceptance Risk Standards* del enunciado abre una edición de octubre de 2024 con marca **Visa Confidential**. La guía *Chargebacks Made Simple* enlazada desde el catálogo de Mastercard indica **Proprietary and Confidential**. Ambas quedaron excluidas del procesamiento y de los archivos del repositorio.

## Reproducción

Descarga los PDF desde los enlaces oficiales y ejecuta la misma interfaz de la Pista A. Si con el tiempo se publica otra edición, verifica la portada y el resultado contra esa versión.

```powershell
python run.py --input "ruta/al/manual.pdf" --profile examples/perfil_demostracion.json --output output_publico/manual --mode local --dataset public
python run.py --input "ruta/a/la-ficha-vamp.pdf" --profile examples/perfil_demostracion.json --output output_publico/vamp --mode local --dataset public
```

El repositorio conserva los enlaces y los resultados observados. Para el análisis de una sección se puede guardar un PDF de las páginas correspondientes, preservar el nombre y edición de la fuente y procesar el extracto como un documento individual. La aplicabilidad se debe revisar con la cláusula completa y el perfil autorizado.
