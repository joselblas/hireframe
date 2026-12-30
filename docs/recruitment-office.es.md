# Recruitment Office

Versión en inglés: [recruitment-office.md](recruitment-office.md). Estado: implementado desde v0.6.0.

hireframe funciona como una pequeña agencia de selección que trabaja a tu lado. **Tú diriges tu búsqueda de empleo.** Hablas con **Nora**, que reparte el trabajo. Los cinco agentes son tu equipo. Preparan, comprueban y proponen. Tú decides y pulsas cada botón final.

## Dónde está

La oficina está en **Inicio**, junto al chat, y en grande en Más → **Oficina y seguimiento**. Oficina y Seguimiento son dos vistas del mismo espacio de trabajo. Al cambiar de una a otra no se pierden los datos ni el punto donde estabas. La oficina está en `app/office.js` y los personajes en `app/agents.js`.

## El equipo

| Agente | Responsabilidad | Flujos que refleja | Id de actor en `activity.csv` |
|---|---|---|---|
| **Scout** | Descubrimiento de oportunidades, filtros y evaluación de encaje | `daily_scout`, `analyze_job`, `evaluate_fit` | `scout` |
| **Milo** | CV, portafolio y casos de estudio; prepara candidaturas y verificación | `prepare_application`, `cv_factcheck`, `cv_review`, `case_studies` | `craft` |
| **Iris** | Organización del espacio, comunicación y cambios propuestos | `inbox`, propuestas, `record_update` | `inbox` |
| **Echo** | Reflexión, alternativas y preparación de entrevistas | `perspective`, `steady`, `interview_prep` | `perspective` |
| **Piper** | Métricas del embudo, seguimiento y repasos semanales | `review`, `followups`, `bottlenecks` | `review` |

Los nombres son solo identidades visuales. Los identificadores internos de los flujos y los valores `actor` de `activity.csv` no cambian, así que los scripts, los agentes y los registros antiguos siguen funcionando.

### Límites entre agentes

- **Piper aporta datos y seguimiento. Echo aporta perspectiva y preguntas.**
- Echo nunca calcula métricas.
- Piper no es un agente de consuelo.
- Milo concentra todo lo relacionado con preparar una candidatura.
- Milo también prepara el formulario, en un navegador de tu ordenador o con un agente que pueda usar uno. Siempre se detiene antes de Enviar.

## Cómo funcionan los estados

Cada estado de la oficina sale del estado real de la aplicación: tareas persistentes (`tasks.json`), el plan que Nora está ejecutando, propuestas, seguimientos, estadísticas y ajustes. Los estados son: en reposo, trabajando, esperando aprobación, requiere atención, verificación fallida, interrumpida y completada.

- Un agente solo aparece "trabajando" cuando hay una tarea real en curso.
- Una tarea nunca se muestra como completada si no lo está.
- No se inventa actividad para que la oficina parezca ocupada.
- Si nada requiere tu atención, la oficina lo dice ("Todo en calma").

Los personajes pueden hablar cuando tienen algo útil que aportar en ese contexto, por ejemplo una tarea que espera tu aprobación. Nunca fingen que trabajan.

## Aprobaciones y control

Los pasos sensibles esperan en la cola de aprobaciones (Actividad). Enviar una candidatura, enviar un mensaje, crear una cuenta, introducir una contraseña, hacer un pago, aceptar declaraciones legales y enviar información no verificada requieren siempre aprobación explícita, en cualquier nivel de automatización (`scripts/automation.py`). Las tareas interrumpidas se pueden reanudar de forma segura. Los resultados obsoletos o fallidos se rechazan en lugar de reutilizarse.

## Dirección visual

- Oficina isométrica en pixel art, inspirada en juegos de ZX Spectrum como Knight Lore, Head Over Heels y The Great Escape.
- Habitaciones coherentes, suelo en perspectiva, escritorios, objetos y personajes.
- Los mismos colores y tipografía que el resto de la app (ver [design-system.es.md](design-system.es.md)).
- El pixel art se usa solo para los personajes y la oficina. Marcos, gráficos, tablas, marcas de estado y logotipo siguen siendo vectoriales y texto.
- No es un panel de administración disfrazado de juego. Cada personaje tiene una responsabilidad real.

## Accesibilidad

La escena de la oficina es un grupo con etiqueta. Cada puesto es un botón accesible con teclado, con el nombre del agente y su estado actual, y `aria-pressed` en el seleccionado. Los retratos pequeños de otras partes (filas de Actividad) son decorativos (`aria-hidden`). Los nombres, funciones y estados están siempre disponibles como texto en la lista del equipo y en el inspector, así que no se pierde nada sin las imágenes. Añade la clase `no-agents` a `body` para ocultar los retratos. La oficina aún no ha pasado la comprobación automática de accesibilidad.
