# Cómo usé la IA en la Pista A

Usé **OpenAI Codex** para leer y resumir la consigna y las referencias, y como apoyo para escribir y depurar el código de análisis, el panel local y la exportación. También me ayudó a preparar casos sintéticos, ejecutar pruebas y documentar los resultados.

## Prompts clave

| Tarea | Instrucción usada |
| --- | --- |
| Lectura | Extrae los requisitos, entregables, criterios y extras de la Pista A. Distingue lo que dice el PDF de lo que queda sin confirmar. |
| Código | Implementa y verifica el comando `run.py` con rutas configurables para los mandatos, el perfil y la salida. La herramienta tiene que procesar documentos nuevos. |
| Evidencia | Conserva citas literales breves para los hechos. Reporta fechas contradictorias, información faltante y preguntas con responsable. |
| Verificación | Prueba la herramienta con un lote nuevo y comprueba los cambios de alerta en los días 14, 15, 60 y 61. Identifica los ejemplos como sintéticos. |
| Documentación | Explica cómo reproducir la corrida, reúne capturas de los pasos y prepara una guía de estudio detallada. |

## Mi aporte

Elegí la Pista A, aporté la consigna y definí qué debía incluir la entrega. Pedí comprobar documentos nuevos y confirmé que el material disponible consistía en el PDF con los enlaces públicos. A partir de esas decisiones se preparó la implementación con apoyo de IA.

En cada corrida, el programa aplica reglas de Python a los documentos y al perfil suministrados. El análisis se ejecuta localmente y funciona sin una cuenta o una clave de IA.
