# Demostración con fuentes públicas de Visa y Mastercard

Se verificaron los ocho enlaces exactos del enunciado el **10 de diciembre de 2026**. La demostración usa una página de un manual público de Visa y el perfil sintético de Lumina Pay. El evaluador aporta los boletines y el perfil de su prueba por separado.

## Enlaces consultados

| Recurso | Edición y comprobación | Uso |
| --- | --- | --- |
| [Visa Rules and Policy](https://www.visa.com/en-us/support/visa-rules.html) | El enlace redirige al catálogo oficial disponible. Visa indica que la versión pública omite cierta información propietaria y de seguridad. | Consulta en línea. |
| [Visa Merchant Data Standards Manual](https://usa.visa.com/dam/VCOM/download/merchants/visa-merchant-data-standards-manual.pdf) | Octubre de 2026, 108 páginas, con marca **VISA PUBLIC**. La descarga local devolvió HTTP 200. | Manual y extracto guardados localmente. Corrida en modo local. |
| [Visa Acceptance Risk Standards](https://usa.visa.com/dam/VCOM/download/merchants/visa-acceptance-risk-standards.pdf) | El enlace abre *Visa Ecosystem Risk Programs Guide*, octubre de 2024, con marca **Visa Confidential**. | Excluido de descargas y procesamiento. |
| [Visa Merchant Resource Library](https://usa.visa.com/support/merchant.html) | El enlace redirige a la biblioteca oficial de recursos sobre aceptación, operaciones y seguridad de comercios. | Consulta en línea. |
| [Mastercard Rules and compliance programs](https://www.mastercard.com/us/en/business/support/rules.html) | Catálogo oficial disponible. Mastercard indica que sus estándares oficiales prevalecen si existen diferencias con las copias del sitio. | Consulta de catálogo en línea. |
| [Mastercard Rules](https://www.mastercard.com/content/dam/mccom/shared/business/support/rules-pdfs/mastercard-rules.pdf) | Portada del 1 de diciembre de 2026, 468 páginas, verificada en línea. El intento de descarga local desde el enlace exacto devolvió HTTP 403. | Referencia de catálogo y portada. |
| [Mastercard Transaction Processing Rules](https://www.mastercard.com/content/dam/mccom/shared/business/support/rules-pdfs/transaction-processing-rules.pdf) | Portada del 9 de junio de 2026, 436 páginas, verificada en línea. El intento de descarga local desde el enlace exacto devolvió HTTP 403. | Referencia de catálogo y portada. |
| [Mastercard Chargebacks Made Simple Guide](https://www.mastercard.com/content/dam/mccom/shared/business/support/rules-pdfs/chargebacks-made-simple-guide.pdf) | Julio de 2025, 16 páginas, con marca **Proprietary and Confidential**. | Excluido de descargas y procesamiento. |

## Extracto Visa

Se seleccionó la sección *Summary of Changes for this Edition*. Se conserva la página original como PDF, con su capa de texto y sin transcribir la sección al repositorio. La **página 1 del extracto** corresponde a la **página física 5 del PDF original**, numerada **2** en el manual. La edición comprobada tiene SHA-256 `c4a4d1f554dff987ecc2c4841a5f86bec9fa17612ba7c7633c350b24017ce334`.

Con el perfil de demostración, la herramienta identificó Visa y el título de la sección. El dictamen fue `pending` con alerta `MEDIUM` y fecha de vigencia `null`. El texto reúne cambios de una edición y deja por confirmar el requisito individual aplicable a Lumina Pay y su fecha de entrada en vigor. Las citas de marca y título apuntan a la página 1 del extracto.

## Reproducción

Ejecuta desde la raíz con las dependencias del proyecto instaladas.

```powershell
python fuentes_publicas/preparar.py
python run.py --input fuentes_publicas/archivos/extractos/visa-mds-resumen-cambios.pdf --profile examples/perfil_demostracion.json --output fuentes_publicas/resultados --mode local --dataset public
```

El preparador usa enlaces oficiales fijos. Valida la edición y las marcas de la portada y páginas preliminares antes de guardar, identifica la sección por su encabezado y escribe el manifiesto de archivo, hash y correspondencia de páginas. `fuentes_publicas/archivos/` está excluida de Git e incluye los PDF originales, los extractos y el manifiesto local.

- `--actualizar` vuelve a descargar el manual. Revisa la portada y el manifiesto cuando el enlace sirva otra edición.
- `--incluir-mastercard` intenta también los dos PDF públicos de Mastercard. El script informa un error por fuente si el servidor rechaza la descarga. El extracto Visa puede generarse aunque otra descarga falle.
- `--desde <carpeta>` usa copias previamente descargadas desde las fuentes oficiales. Usa los nombres `visa-merchant-data-standards-manual.pdf`, `mastercard-rules.pdf` y `transaction-processing-rules.pdf` según los documentos seleccionados.

En una comprobación adicional anterior, la [ficha pública del programa VAMP](https://corporate.visa.com/content/dam/VCOM/corporate/visa-perspectives/security-and-trust/documents/visa-acquirer-monitoring-program-facts-sheet-2025.pdf) abrió como PDF de dos páginas y el lector solicitó OCR porque su capa extraíble carecía de texto alfabético.
