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

Gemini quedó integrado mediante su SDK y se comprobó con respuestas simuladas. Instalé las dependencias y ejecuté personalmente las 33 pruebas de la versión anterior, con 33 aprobadas. También configuré mi clave de Gemini en el archivo `.env` de mi entorno local.

Para la revisión final pedí que el panel abriera con una demostración, que la selección y el historial conservaran cada lote y que el programa iniciara con un archivo por lotes de Windows. Con asistencia de IA se verificaron las ocho fuentes del enunciado, se preparó un extracto público de Visa y se comprobó el arranque y la persistencia. La revisión obtuvo 36 pruebas aprobadas.

En una verificación posterior pedí proteger la clave en `.env`, incorporar los cinco mandatos nuevos al selector y comparar un aviso sintético entre ambos motores. Con asistencia de Codex se corrigió el esquema de generación de Gemini y se obtuvo un resultado real para `DEMO-NEW-01`. La síntesis asistida fue distinta y el dictamen conservó los 18 campos del resultado local. El uso de NotebookLM queda pendiente de confirmar.

Validé manualmente un PDF sintético independiente en el dashboard con Gemini. Confirmé la marca, las fechas, los días, la alerta, la contradicción y la penalización. Detecté que el informe tomaba el rótulo del fixture como título, que la aplicabilidad figuraba como total y que el estado de conexión seguía sin verificar. Codex revisó el documento y el perfil de Visa, corrigió la selección del título y el alcance parcial, y separó el motor guardado de la conexión de la sesión. Se añadieron pruebas de regresión con casos sintéticos y se volvió a procesar el PDF de validación.
