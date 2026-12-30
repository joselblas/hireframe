# Casos de uso: qué hace hireframe según lo que tengas

Versión en inglés: [use-cases.md](use-cases.md). Tabla actualizada para la v0.20.0 (30 de diciembre de 2026). Las limitaciones actuales están en [roadmap-and-limitations.md](roadmap-and-limitations.md) (en inglés).

hireframe tiene que servir a quien no paga ninguna IA y a quien ya tiene un plan con agente y navegador. Esta página dice, caso por caso, qué funciona hoy en cada situación, qué se hace a mano y qué falta construir. Es la lista con la que revisamos el onboarding.

## Los cinco caminos

| Camino | Qué tienes | Coste | Qué hace por ti |
|---|---|---|---|
| 1. Sin IA | Solo hireframe | 0 € | Busca en fuentes públicas cada mañana, descarta lo que no encaja con reglas fijas, ordena por palabras clave, guarda el historial |
| 2. IA en tu ordenador | Ollama o LM Studio, 16 GB de memoria o más | 0 € | Lo mismo, con una puntuación de encaje mejor. Nada sale de tu ordenador |
| 3. Chat gratis | ChatGPT, Gemini o Claude en el navegador, sin pagar | 0 € | Lo mismo que el camino 1, y copias y pegas en el chat para lo que necesita criterio: tus datos, el CV por oferta, las respuestas |
| 4. Agente gratis | Gemini CLI con tu cuenta de Google | 0 € (límite diario de Google) | Un agente que trabaja solo: verifica ofertas, adapta CVs, investiga fuentes. Sin navegador propio |
| 5. Plan de pago con navegador | Claude Pro con Claude Code y Claude in Chrome, o ChatGPT Plus con Codex y una herramienta de navegador | Desde unos 20 USD al mes | Todo, en piloto automático: también LinkedIn, Indeed y otros sitios con tu sesión, y formularios rellenos hasta antes de Enviar |

Datos de los proveedores, a 5 de diciembre de 2026 (cambian a menudo, compruébalos antes de publicar): Gemini CLI con cuenta de Google da hasta 1.000 peticiones al día gratis; Claude in Chrome solo está en planes de pago; Codex en la terminal empieza en ChatGPT Plus.

**Lo que nunca cambia, en ningún camino:** hireframe no envía candidaturas, no manda mensajes, no crea cuentas, no escribe contraseñas y no inventa nada sobre ti. El botón Enviar lo pulsas tú.

## Casos de uso

Leyenda: **Sí** funciona hoy. **A mano** lo haces tú con ayuda de hireframe. **Falta** hay que construirlo (ver la lista de abajo). **Probar** debería funcionar, sin comprobar.

| # | Quiero... | 1 Sin IA | 2 IA local | 3 Chat gratis | 4 Agente gratis | 5 De pago |
|---|---|---|---|---|---|---|
| 1 | Instalar y ver el panel | Sí | Sí | Sí | Sí | Sí |
| 2 | Pasar mi CV a datos confirmados (`career-context.md`) | Sí (suéltalo en el chat de Inicio) | Sí | Sí | Sí | Sí |
| 3 | Saber dónde buscar para mi perfil y país | Sí (fuentes elegidas por puesto y país) | Sí | Sí | Sí | Sí |
| 4 | Recibir ofertas nuevas cada mañana sin buscar | Sí | Sí | Sí | Sí | Sí |
| 5 | Descartar ofertas cuyo título encaja pero la descripción no (remoto, país, idioma) | Sí | Sí | Sí | Sí, y verifica en la web de la empresa | Sí, y verifica |
| 6 | Saber cuánto encaja cada oferta con mi CV | Aproximado (palabras clave) | Sí | A mano | Sí | Sí |
| 7 | No leer ni aplicar dos veces a lo mismo: historial | Sí | Sí | Sí | Sí | Sí |
| 8 | Buscar en sitios con sesión: LinkedIn, Indeed, InfoJobs | Sí, con alertas por correo | Sí, con alertas por correo | Sí, con alertas por correo | Sí, con alertas por correo | Sí |
| 9 | Comprobar que la oferta sigue abierta | A mano | A mano | A mano | Sí | Sí |
| 10 | Un CV adaptado a cada oferta, sin inventar nada | Sí, con reglas fijas: tus datos, ordenados para el puesto | Sí | Sí (`hireframe chat job`, con control de datos) | Sí | Sí |
| 11 | Ganchos reales en el CV (detalles que hacen preguntar) | Con un chat gratis | Con un chat gratis | Sí | Sí | Sí |
| 12 | Respuestas para el formulario y carta | Con un chat gratis | Con un chat gratis | Sí | Sí | Sí |
| 13 | Formularios rellenos hasta antes de Enviar | Probar: formularios sencillos en un navegador que abre hireframe. Si no puede, te da el CV y el enlace | Probar | Probar | Probar | Sí, probado con un formulario local |
| 14 | Enterarme de rechazos y respuestas por correo | Sí (exportando el buzón) | Sí | Sí | Sí | Sí, también con Gmail |
| 15 | Recordatorios a 14 y 30 días | Sí | Sí | Sí | Sí | Sí |
| 16 | Borradores para reclutadores | No | Falta | Falta | Sí | Sí |
| 17 | Mejorar CV y portafolio (auditoría) | No | No | Falta | Sí | Sí |
| 18 | Saber qué habilidad piden mucho y no tengo en mi CV | Sí | Sí | Sí | Sí | Sí |
| 19 | Ver mi embudo: vistas, filtradas, aplicadas, respuestas | Sí | Sí | Sí | Sí | Sí |
| 20 | Mirar una oferta que he encontrado yo | Sí (pega el enlace en el chat) | Sí | Sí | Sí | Sí |
| 21 | Preparar una entrevista | Probar (Seguimientos) | Probar | Probar | Sí, con el playbook | Sí, con el playbook |
| 22 | Un punto de vista para no perder la cabeza | Sí | Sí | Sí | Sí | Sí |

## Tus preguntas, contestadas

**¿Funciona sin pagar ninguna IA?** Sí, y no es un modo de prueba. La búsqueda diaria la lanza el programador de tareas de tu propio ordenador, no un plan de IA. Lee las fuentes públicas (Greenhouse, Lever, Ashby, Remotive, Remote OK, RSS), aplica las reglas de remoto, país e idioma sobre la descripción completa, puntúa y deja las cinco mejores en el panel, con historial. Tus datos salen del CV que sueltas en el chat, y el CV para cada oferta se construye con ellos y reglas fijas. Para una redacción mejor, usa cualquier chat en el que pegues, también los gratis (`hireframe chat`).

**¿La tarea programada diaria necesita un plan de pago?** No. La tarea la pone tu ordenador (launchd, systemd, cron o el Programador de tareas de Windows). Lo que cambia con el camino es lo que pasa dentro: en el 1 al 3, búsqueda, filtros y puntuación; en el 4 y 5, además verifica en la web de la empresa y prepara los CVs.

**¿Para añadir fuentes hace falta un agente con navegador?** No. hireframe elige fuentes para tu puesto y tu país cuando confirmas tu CV. Puedes añadir más en `sources.csv`, o pedir a un agente que las investigue. Hace falta navegador solo para buscar dentro de sitios con sesión iniciada (LinkedIn, Indeed, InfoJobs). Para esos hay un camino gratis: sus alertas de empleo por correo ([job-alerts.es.md](job-alerts.es.md)).

**¿Y rellenar formularios?** Pulsa Preparar en una oferta, o pídelo en el chat. hireframe hace el CV e intenta rellenar el formulario en un navegador de tu ordenador, o con Claude Code y Claude in Chrome si los tienes. Si la página no se abre o no tiene formulario, lo dice y te da el CV y el enlace. Siempre para antes de Enviar.

## El plan del 5 de diciembre de 2026

Se guarda como registro de lo previsto antes de las primeras pruebas. Hecho desde entonces: del 1 al 6, con otra forma (el chat de Inicio lee tu CV, elige fuentes, prepara CV y acepta un enlace pegado).

### P1: antes de probar con amigos

Estado a 5 de diciembre de 2026: del 1 al 5 hechos y probados con datos de prueba, y la página ilustrada de instalación ya muestra los cinco caminos.

1. **Elegir camino al instalar, en palabras llanas.** Una sola pregunta, "¿Qué tienes?", con los cinco caminos, su coste y lo que harás tú. El instalador ya detecta lo que hay; falta explicarlo y recomendar uno. La página de instalación con los mismos cinco caminos.
2. **Onboarding sin agente (casos 2 y 3).** `hireframe start --chat` y un botón en el panel: prepara un texto para pegar en cualquier chat gratis con tu CV y las instrucciones de onboarding. Pegas la respuesta en el panel, ves cada dato y lo confirmas, y hireframe guarda `career-context.md`, `profile.yml` y una propuesta de `sources.csv`.
3. **"Copiar para el chat" en cada oferta (casos 10 a 12, 16).** En Today, un botón por oferta: copia la oferta, tus datos confirmados y tus ganchos con instrucciones claras. Pegas la respuesta en el panel, pasa el control de datos (`cv_factcheck.py`) y genera el CV y las respuestas. Con IA local, lo mismo sin copiar y pegar.
4. **Alertas de empleo por correo (caso 8).** LinkedIn, Indeed e InfoJobs mandan alertas por correo gratis. Hoy `email_sweep.py` las descarta como ruido. Leerlas como candidatas, con su enlace, da acceso gratis a los sitios con sesión sin agente ni navegador. Guía de una página para crear las alertas.
5. **Panel: que pregunte por nuevas fuentes (caso 20)** en todos los caminos, con un campo para añadir una.

### P2: para que el boca a boca funcione

6. **Pegar una oferta** (un enlace o el texto) en el panel: reglas, puntuación y fila en el historial al momento. Es lo primero que la gente prueba.
7. **Gemini CLI como agente gratis recomendado.** Probar la ejecución diaria completa con la cuenta de Google y documentar el límite real.
8. **Navegador gratis.** Probar el servidor Playwright MCP con Gemini CLI u OpenCode, para formularios y sitios con sesión (caso 8 y 13 en el camino 4).
9. **Correo para quien usa Gmail sin Claude.** Hoy la exportación es fácil con Apple Mail o Thunderbird. Para Gmail, una guía de exportación o lectura IMAP de solo lectura configurada por la persona.
10. **Paquete de respuestas útil sin IA:** datos básicos listos para copiar (nombre, enlaces, disponibilidad, permiso de trabajo) en una tarjeta del panel.

### P3: después

11. Preparación de entrevistas (caso 21) a partir de los ganchos y la historia de cada uno.
12. Instalador de Windows probado en un Windows real.
13. Una forma de instalar sin Terminal para quien no la ha abierto nunca (en Mac ya existe el doble clic en `hireframe.command`).

## En qué tiene que destacar hireframe

[career-ops](https://github.com/santifer/career-ops) es la referencia: muy completo, muy usado, pensado para quien ya trabaja con una IA en la terminal. hireframe no compite en número de funciones. Compite en estos cuatro puntos. Son el objetivo: la tabla de arriba dice dónde estamos hoy.

- **Fácil:** se usa desde un panel visual, en español o inglés, sin saber qué es un repositorio. La Terminal solo para instalar (en Mac, doble clic tras descargar). Desde la v0.20.0 empiezas soltando tu CV en un chat, sin agente.
- **Económico:** funciona entero sin pagar ninguna IA (caminos 1 a 4). Pagar mejora el piloto automático, no desbloquea lo básico.
- **Flexible:** cualquier IA, local o en la nube, y puedes cambiar de camino sin perder nada. Tus archivos son texto en tu ordenador.
- **Hecho para personas:** reglas antes que puntuaciones, lenguaje claro, accesible (WCAG 2.1 AA), sin inventar nada, y un punto de vista para los días duros. Hecho por un diseñador, para cualquier tipo de trabajo y para quien busca desde fuera de Estados Unidos.

## Prueba con los primeros usuarios

Dos personas, una sesión de 45 minutos cada una, por videollamada con pantalla compartida. No ayudar salvo bloqueo total; apuntar dónde.

| Persona | Camino | Tareas |
|---|---|---|
| A | 1 o 3 (sin pagar) | Instalar, poner sus datos, ver sus primeras cinco ofertas, preparar un CV para una |
| B | 5, o el 4 si no paga | Lo mismo, más rellenar un formulario hasta antes de Enviar |

Qué medir: minutos hasta ver las primeras cinco ofertas; dónde se para y cuánto; palabras que no entiende; si sabe qué hacer mañana sin preguntar. Al final, tres preguntas: qué le ha sorprendido, qué le ha confundido, si lo usaría la semana que viene y por qué.

Resultados en `docs/tests/AAAA-MM-DD-nombre.md`, sin datos personales.
