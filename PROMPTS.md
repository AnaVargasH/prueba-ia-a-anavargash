# Cómo usé la IA en la Pista A

Usé **ChatGPT y Codex**, como asistente de programación, para leer y sintetizar la consigna y las referencias públicas, escribir y depurar el análisis en Python, mejorar el panel y construir las exportaciones. El apoyo incluyó casos sintéticos, pruebas automatizadas, validaciones de seguridad y documentación de resultados.

## Prompts clave

| Tarea | Instrucción usada |
| --- | --- |
| Lectura | Extrae los requisitos, entregables, criterios y extras de la Pista A. Distingue lo que dice el PDF de lo que queda sin confirmar. |
| Código | Implementa y verifica el comando `run.py` con rutas configurables para los mandatos, el perfil y la salida. La herramienta tiene que procesar documentos nuevos. |
| Evidencia | Conserva citas literales breves para los hechos. Reporta fechas contradictorias, información faltante y preguntas con responsable. |
| Verificación | Prueba la herramienta con un lote nuevo y comprueba los cambios de alerta en los días 14, 15, 60 y 61. Identifica los ejemplos como sintéticos. |
| Documentación | Explica cómo reproducir la corrida, reúne capturas de los pasos y prepara una guía de estudio detallada. |

## Mi aporte

Elegí la Pista A, aporté la consigna y definí qué debía incluir la entrega. Pedí comprobar documentos nuevos y confirmé que el material disponible consistía en el PDF con los enlaces públicos. Para esta revisión indiqué prioridades de exactitud y seguridad, funciones del panel, colores, formato de los reportes y criterios de prueba. A partir de esas decisiones se preparó y verificó la implementación con asistencia de IA.

## Revisión e integración semántica

- «Implementa una arquitectura híbrida» con salida estructurada de Gemini, citas literales validadas, caché, modo local y alternativa ante errores.
- «No alteres el esquema obligatorio» al añadir trazabilidad, responsables, chat y exportaciones. Las reglas de aplicabilidad, fechas y alertas quedan en Python.
- «Utiliza pruebas simuladas» para errores, cuotas y red. Verifica por separado el panel en Chrome y los reportes exportados con documentos nuevos.

Gemini quedó integrado mediante su SDK y se comprobó con respuestas simuladas. Tengo pendiente configurar mi propia clave y ejecutar la comprobación real. El uso de NotebookLM para investigar documentos públicos también queda pendiente de confirmar. El producto funciona en local desde el comando original de la prueba.
