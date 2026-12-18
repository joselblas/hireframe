<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="design/brand/assets/wordmark-dark.svg"><img src="design/brand/assets/wordmark-light.svg" alt="hireframe" height="64"></picture></p>

# hireframe: el kit de búsqueda de empleo con IA para diseñadores

*Encuentra el trabajo de tus sueños, sin detener el resto de tu búsqueda.* hireframe lleva una búsqueda de empleo cuidadosa y privada en tu propio ordenador. Cada mañana te deja hasta cinco ofertas que encajan con tu CV, con los CV adaptados listos. Rellena los formularios. **Tú lo revisas todo y pulsas Enviar.** Nunca se inventa nada sobre ti.

Para diseñadores UX, UI y de producto que nunca han usado Git, código ni un agente de IA. Funciona con Claude, Codex, Gemini o un modelo que corre en tu propio ordenador.

Lo que empezó como una ayuda local para buscar empleo es ahora un espacio personal que coordina flujos de trabajo, agentes, tus datos, proveedores de IA y las herramientas que ya tienes. **hireframe se adapta a tu forma de usar la IA, no al revés.** Funciona en local: no es un SaaS y no necesita ningún servicio en la nube de pago.

[English](README.md) · [Demo](https://joselblas.github.io/hireframe/app/) · [Instalación](https://joselblas.github.io/hireframe/setup/es/) · [Diseño](https://joselblas.github.io/hireframe/design/es/) · [Historia](https://joselblas.github.io/hireframe/story/es/) · [App de escritorio](https://github.com/joselblas/hireframe/releases/latest) · [Cambios](CHANGELOG.md) · [Recruitment Office](docs/recruitment-office.es.md) · [Arquitectura](docs/architecture.md) · [Eficiencia](docs/efficiency.md) · [Privacidad](docs/privacy.es.md) · [Modelos](docs/models.es.md)

![Hoy: cinco ofertas listas para enviar](docs/screenshots/today-es.png)

*Las capturas son de la v0.5 y muestran el estilo redondeado anterior. Faltan las de la v0.6.*

## Instalación en un paso

macOS o Linux, en Terminal:

```sh
curl -fsSL https://raw.githubusercontent.com/joselblas/hireframe/master/install.sh | bash
```

Windows (beta), en PowerShell:

```powershell
irm https://raw.githubusercontent.com/joselblas/hireframe/master/install.ps1 | iex
```

¿Ya tienes la carpeta descargada? Haz doble clic en `hireframe.command` (Mac) o ejecuta `./install.sh`.

La instalación tarda unos dos minutos y hace algunas preguntas con respuestas por defecto razonables (añade `--yes` para aceptarlas todas: `curl ... | bash -s -- --yes`). Necesita Python 3.8 o superior, que macOS te ofrece instalar.

### App de escritorio

¿Prefieres una aplicación? Descárgala desde la [última versión publicada](https://github.com/joselblas/hireframe/releases/latest): `.dmg` para macOS (Apple silicon), `.msi` o `-setup.exe` para Windows. Usa el mismo panel y el mismo servidor local, con menú nativo. Necesita Python 3.8 o superior en tu ordenador.

- **Actualizaciones:** la app comprueba si hay una nueva al arrancar, y puedes elegir **Check for Updates…** en el menú. Siempre pregunta antes de instalar nada. Las actualizaciones van firmadas y se comprueban.
- **macOS:** la app aún no está notarizada por Apple, así que macOS puede avisarte la primera vez que la abras.
- **Windows:** se publican versiones, pero la app aún no se ha probado a mano en Windows 10 ni 11. Considérala beta.

## Qué pasa

1. **Mira tu ordenador.** Qué agentes tienes (Claude Code, Codex CLI, Gemini CLI, OpenCode, Goose, Aider), qué modelos locales están en marcha (Ollama, LM Studio, llama.cpp), tus navegadores, tu correo y tu programador de tareas.
2. **Lo prepara todo.** Una carpeta privada fuera del repo (`~/hireframe-private`), las instrucciones para el agente dentro, las skills para Claude Code, los zip de skills para Claude en la web, un comando `hireframe` y una ejecución diaria en tu ordenador (launchd, systemd, cron o el Programador de tareas).
3. **Abre el panel** en tu propio ordenador, en `127.0.0.1` (o en la app de escritorio Tauri v2), con una **configuración inicial guiada en 5 pasos** (`#onboarding`) y un **centro de Ajustes de 7 secciones** (`#settings`). No se sube nada.
4. **`hireframe start`: te conoce** (unos 15 minutos). Lee tu CV y tu portafolio, te pide confirmar cada dato y escribe tu archivo de datos. Revisa el CV y el portafolio y te recomienda qué arreglar primero.
5. **Investiga dónde buscar** para tu tipo de trabajo, región e idioma: páginas de empleo de empresas, portales especializados, portales de remoto. Van a `sources.csv`, que tú apruebas.
6. **Cada mañana busca y filtra ofertas.** Lee las fuentes, aplica primero los filtros (remoto, región, idioma, empresas descartadas) como reglas fijas con la cita como prueba, puntúa el encaje con tu CV y se queda con las cinco mejores. Menos si solo hay menos buenas.
7. **`hireframe apply`: abre los formularios y los rellena**, de uno en uno, y se detiene antes de Enviar. Tú lees cada respuesta y pulsas el botón.
8. **Mantiene tu CV honesto y al día.** Cuando las ofertas piden una y otra vez algo que tus datos no mencionan, te pregunta si lo tienes. No añade nada hasta que lo confirmas con tus palabras.
9. **Te ayuda con el seguimiento.** Recordatorios a los 14 y 30 días, borradores para recruiters y responsables de contratación, y respuestas encontradas en tu correo (a mano, con una exportación del buzón o con un conector de Gmail). Cada mensaje lo envías tú.
10. **Lo registra todo** en `activity.csv` y lo muestra en el panel, en Actividad.
11. **Te ayuda a mantener la cabeza clara.** Una presencia filosófica contextual (`app/philosophy.js`) ofrece reflexiones de voces del diseño y la filosofía adaptadas a tu flujo actual y tu seguimiento. No es terapia, y puedes ocultarla o desactivarla.

## Cualquier IA, también en tu ordenador

| Tienes | Qué hace la búsqueda diaria | Adónde van tus datos |
|---|---|---|
| Claude Code, Codex CLI o Gemini CLI | El agente, siguiendo `playbooks/daily.md` | A ese proveedor, según la configuración de tu cuenta |
| OpenCode, Goose o Aider con Ollama o LM Studio | El agente, con tu modelo local | A ningún sitio. Se queda en tu ordenador |
| Solo Ollama, LM Studio o llama.cpp | hireframe lite: fuentes, filtros fijos, puntuación con tu modelo | A ningún sitio |
| API de OpenAI, Anthropic o Google Gemini | Tu propia clave API (guardada en el llavero del sistema / archivo `0600`) | A ese proveedor, según tu cuenta |
| Nada todavía | hireframe lite con una puntuación aproximada, o Claude en la web con los zip | A ningún sitio, o a Claude según tu cuenta |

Dentro de la app, algunas tareas concretas también pueden ir a un agente CLI. Claude Code es el primero que se admite ahí, en modo solo texto y con todas las herramientas desactivadas. Los demás se rechazan hasta que puedan ejecutarse de la misma forma segura. Ajustes muestra por separado si un agente se ha detectado, configurado y probado, y si su sesión está verificada. Detalles: [docs/models.es.md](docs/models.es.md#agentes-cli-dentro-de-la-app-v06).

Con `PRIVACY=local-only` (lo normal si no tienes un agente en la nube), el código se niega a enviar tus archivos a cualquier modelo que no esté en tu ordenador. Detalles y modelos recomendados: [docs/models.es.md](docs/models.es.md).

## Comandos

| Comando | Qué hace |
|---|---|
| `hireframe start` | Entrevista inicial, revisión de CV y portafolio, fuentes |
| `hireframe daily` | La ejecución de hoy (el programador la hace por ti) |
| `hireframe apply` | Rellenar los formularios de hoy, parando antes de Enviar |
| `hireframe serve` | Abrir el panel |
| `hireframe chat start` / `chat job N` | ¿Sin agente? Usa cualquier chat, también los gratis, copiando y pegando |
| `hireframe remind` | Lo pendiente hoy |
| `hireframe doctor` | Lo que hireframe ha encontrado en tu ordenador, y tu configuración |
| `hireframe model` | Elegir o probar el modelo, local o en la nube |
| `hireframe schedule install / status / remove` | La ejecución diaria |

La configuración está en `~/.config/hireframe/config`. Cambia una línea y hireframe la sigue.

## Privado por diseño, honesto sobre dónde está el límite

- **En tu ordenador:** el panel, tu carpeta privada, la ejecución diaria, los filtros y, con un modelo local, la puntuación. El servidor del panel solo escucha en `127.0.0.1`, con un token aleatorio por sesión. Sin cuentas, sin analítica, sin telemetría.
- **Fuentes:** la ejecución diaria descarga ofertas públicas de las fuentes que has aprobado. No se les envía nada sobre ti.
- **Con un agente o modelo en la nube:** lo que lee lo procesa ese proveedor según la configuración de tu cuenta. Lo eliges al instalar, y puedes pasar a local cuando quieras con `hireframe model`.
- **Nunca, en ningún modo:** enviar una candidatura, mandar un mensaje, crear una cuenta, escribir una contraseña o inventar un dato.

Lee [docs/privacy.es.md](docs/privacy.es.md) (dos minutos).

## Filosofía, no frases de ánimo

Una búsqueda de empleo puede encerrarte en una sola forma de verla: "no soy suficiente", "el mercado está roto", "tengo que enviar más". Los ánimos no arreglan eso. Otro punto de vista, a veces, sí.

Arriba del todo en **Hoy**, hireframe te ofrece una frase, una pregunta y una acción pequeña al día. En **Auto** lee tu seguimiento en tu ordenador, pone nombre a tu semana (varios rechazos, un silencio largo, demasiadas candidaturas, una semana tranquila, una entrevista, el comienzo) y elige una mirada que suele ayudar ahí: pensamiento crítico tras los rechazos, aceptación estoica en un silencio largo, equilibrio vital cuando te pasas. O elige tú: estoico, ikigai, pensamiento crítico, equilibrio vital, socrático, pragmático, epicúreo, taoísta, existencialista, ubuntu. Marca las que no quieras nunca (a algunas personas el estoicismo les parece frío en un mal día), o desactívalo.

![Un punto de vista, en Calma](docs/screenshots/perspective-es.png)

Tu elección se guarda en `settings.json` en tu carpeta, así que la ejecución diaria, la tarjeta tras un rechazo y tu asistente la siguen. Las frases están en palabras sencillas, en español e inglés, en `app/perspective-lines.json`: añade las tuyas. No es terapia: si la búsqueda te tiene mal durante semanas, tu asistente deja las miradas a un lado y te lo dice. Más en [playbooks/perspective.md](playbooks/perspective.md) y en la [página de diseño](https://joselblas.github.io/hireframe/design/es/#voice).

## Recruitment Office

hireframe funciona como una pequeña agencia de selección a tu lado. Tú diriges tu búsqueda; cinco agentes forman tu equipo, dibujados en pixel art en una oficina isométrica inspirada en los juegos de ZX Spectrum.

| Agente | Hace |
|---|---|
| **Scout** | Encuentra y filtra oportunidades, comprueba requisitos, evalúa el encaje |
| **Milo** | CV, portfolio, case studies y hooks: todo lo que prepara una candidatura |
| **Iris** | Lee el correo y propone cambios, con evidencia |
| **Echo** | Perspectiva y preguntas. Nunca métricas |
| **Piper** | Embudo, probabilidades, seguimientos, entrevistas y repasos. Datos, no consuelo |

Lo que ves en la oficina sale solo de tareas reales. Nadie finge trabajar y nada se muestra como terminado antes de estarlo. Los pasos sensibles esperan tu aprobación. Más en [docs/recruitment-office.es.md](docs/recruitment-office.es.md).

## El panel

Claro por defecto con opción oscura, en inglés y español, pensado para teclado y lector de pantalla según WCAG 2.1 AA. La comprobación de axe-core pasó en todas las páginas en la v0.5; aún no se ha repetido con la oficina y la navegación de la v0.6.

| Hoy | Actividad | Oscuro |
|---|---|---|
| ![Hoy](docs/screenshots/today-es.png) | ![Actividad](docs/screenshots/activity-light.png) | ![Oscuro](docs/screenshots/today-dark.png) |

El menú tiene tres grupos.

- **Diario.** **Hoy**: un punto de vista para tu semana y hasta cinco ofertas con puntuación, filtros, encaje y hueco, con tres acciones en cada una: preparar borrador de CV, registrar como enviada y descartar. **Espacio**: la Oficina y el Seguimiento, dos vistas de los mismos datos que cambias sin perder nada. **Actividad**: qué se ha hecho, quién lo hizo y qué espera tu aprobación. **Cambios propuestos** y **Retomar contacto**.
- **Herramientas.** **Resumen** (embudo, probabilidad de entrevista con un rango honesto, encaje, fuentes), **Registrar novedad**, **CV y portafolio**, **Pruebas**, **Revisión semanal**, **Calma** y **Preparar entrevistas** (próximamente).
- **Aplicación.** **Ajustes**: General, Perfil, Proveedores IA, Navegador y Agentes, Automatización (4 niveles, con reglas de aprobación que nunca se desbloquean), Uso y Eficiencia, Privacidad y Seguridad, y una lista de configuración inicial. **Acerca de**.

## Por dentro

Todo es contexto, escrito como texto. Claude o cualquier agente trabaja con archivos sencillos: quién eres (`career-context.md`), qué buscas (`profile.yml`), qué has hecho (`tracker.csv`), dónde buscar (`sources.csv`). Cambia un archivo y cambia lo que pasa.

| Parte | Dónde |
|---|---|
| Reglas para cualquier agente | `AGENTS.md` |
| Guías: inicio, diaria, búsqueda, filtros, CV y portafolio, candidatura, correo, contacto, recordatorios, perspectiva | `playbooks/` |
| Skills de Claude (las mismas guías, resumidas) | `skills/`, comprimidas en `dist/skills/` por el instalador |
| Scripts, solo biblioteca estándar de Python | `scripts/`: `hireframe.py`, `scout_feeds.py`, `llm.py`, `providers.py`, `secrets_store.py`, `profile_store.py`, `automation.py`, `context_engine.py`, `cache_store.py`, `router.py`, `usage.py`, `cv_factcheck.py`, `liveness.py`, `email_sweep.py`, `funnel.py`, `perspective.py`, `serve.py`, `task_store.py`, `cli_agent_runner.py`, `tracker_cli.py`, `workspace_state.py`, `hfcore.py`, `career_parser.py`, `privacy_check.py` |
| Panel, sin framework | `app/` (`app.js`, `office.js`, `agents.js`, `onboarding.js`, `settings.js`, `philosophy.js`, `philosophy-voices.json`, `perspective-lines.json`) |
| App de escritorio (macOS y Windows beta) | `desktop/` (Tauri v2) |
| Pruebas | `python3 -m unittest discover -s tests -v` (133 en la v0.6.3) y `cargo test` en `desktop/src-tauri` (6) |
| Documentación para desarrollo (en inglés) | [arquitectura](docs/architecture.md), [proceso de release](docs/release-process.md), [roadmap y limitaciones](docs/roadmap-and-limitations.md) |

## Principios

- **Filtros antes que puntuación.** Modalidad remota, geografía, idioma, permiso de trabajo y legitimidad, comprobados en la oferta de la propia empresa, con la cita, antes de tocar el CV.
- **Solo hechos.** Cada CV y respuesta sale de `career-context.md`. `cv_factcheck.py` marca números, fechas y nombres que no estén ahí.
- **Funciona fuera de EE. UU.** Las listas de países se comprueban, no se suponen por la palabra "remote".
- **Honesto con los huecos.** Se dicen, no se suavizan. Cinco ofertas flojas no son mejores que dos buenas.
- **El botón lo pulsas tú.** Siempre.

## Límites

- Las fuentes automáticas cubren Greenhouse, Lever, Ashby, Remotive, Remote OK y RSS. Otros portales, como LinkedIn, Indeed y los portales nacionales de empleo, necesitan un agente con navegador (`enabled=manual` en `sources.csv`). Funcionan en tu propio navegador con tu sesión iniciada: el agente te pide que inicies sesión cuando hace falta y nunca escribe una contraseña por ti. Cada resumen diario te pregunta además por más fuentes.
- Los filtros por reglas cubren los casos comunes. Los dudosos quedan como `unclear`, no como aprobados. Léelos.
- Los modelos locales pequeños (menos de unos 14B parámetros) puntúan de forma irregular. El panel dice qué puntuación se usó.
- Rellenar formularios necesita un agente con navegador. Sin él, `hireframe apply` te abre cada oferta, y **Copiar para el chat** en cada oferta te da el resumen del CV y las respuestas desde cualquier chat, con control de datos.
- LinkedIn, Indeed, InfoJobs y Tecnoempleo entran también gratis con sus alertas de empleo por correo ([docs/job-alerts.es.md](docs/job-alerts.es.md)). Las de LinkedIn están probadas; las demás, hechas lo mejor posible.
- `cv_factcheck.py` detecta números, fechas y nombres sin respaldo, no cambios de sentido al reescribir. Lee cada CV.
- El instalador y la app de escritorio de Windows aún no se han probado a mano en Windows.
- Dentro de la app, por ahora solo Claude Code puede funcionar como agente CLI (solo texto). La lista completa de limitaciones conocidas está en [docs/roadmap-and-limitations.md](docs/roadmap-and-limitations.md).
- Ninguna herramienta arregla un portafolio flojo o un mal encaje. Esta evita que pierdas esfuerzo en las ofertas equivocadas.

## Por qué existe

Soy diseñador UX. Usé IA para buscar trabajo y los resultados fueron pobres: muchos rechazos, y candidaturas que preguntaban cómo uso la IA en mi trabajo. Quería llevar el oficio UX a los grandes repos de flujos con agentes y hacer algo útil desde el primer día, fácil para creativos sin experiencia en IA. Esto es eso, hecho con Claude y usado en mi propia búsqueda. También es mi portafolio. [Lee la historia](https://joselblas.github.io/hireframe/story/es/).

Mi propia búsqueda, del 3 de agosto al 30 de noviembre de 2026: 402 ofertas registradas, 167 paradas en un filtro, 150 candidaturas, 68 rechazos, 1 entrevista. Datos de una persona. La herramienta no arregló el mercado. Hizo la búsqueda más clara.

Hecho por [Jose L. Blas](https://joselblas.com), diseñador de producto, durante una búsqueda real de puestos en remoto desde España.

## Créditos y licencia

Inspirado en [career-ops](https://github.com/career-ops-hq/career-ops), que sigue un enfoque parecido con markdown y línea de comandos. hireframe es un trabajo más pequeño e independiente con otro foco: filtros primero, comprobación de geografía para quien no está en EE. UU., CV comprobados, cualquier modelo incluidos los locales, y un panel tranquilo.

Licencia MIT. Ver `LICENSE`. Antes se llamaba `jobops-kit`: si instalaste skills `jobops-` o `faind-`, quítalas; tu carpeta privada sigue funcionando.

[Contribuir](CONTRIBUTING.md) · [Código de conducta](CODE_OF_CONDUCT.md) · [Seguridad](SECURITY.md) · [Accesibilidad](ACCESSIBILITY.md) · [Auditoría, 1 de diciembre de 2026 (histórica)](docs/audit-2026-12.md) · [Casos de uso](docs/use-cases.es.md)

---

*Nota (v0.11.1):* la versión actual es la v0.11.1. Consulta [CHANGELOG.md](CHANGELOG.md) (en inglés) para ver los cambios desde la v0.9.0.
