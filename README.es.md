<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="design/brand/assets/wordmark-dark.svg"><img src="design/brand/assets/wordmark-light.svg" alt="hireframe" height="64"></picture></p>

# hireframe: el kit abierto de búsqueda de empleo para diseñadores, hecho con Claude

*Find a job. Keep your head.* **hireframe** es el kit de búsqueda de empleo con IA para diseñadores: hire + wireframe (contratar + boceto). Antes se llamaba `jobops-kit`, y durante unos días FaiND. El 18 de noviembre de 2026 todo pasó a un solo nombre: si instalaste habilidades `jobops-` o `faind-`, quítalas en Ajustes, Habilidades y añade las carpetas `hireframe-`. Tu carpeta privada y tus archivos siguen funcionando igual.

Para diseñadores UX, UI y de producto que nunca han usado Git, código ni un agente de IA. No necesitas nada de eso para empezar.

Una forma tranquila y cuidadosa de llevar una búsqueda de trabajo remoto con Claude. **Todo es contexto, escrito en texto.** Tú controlas todo lo que sale de tus manos.

[English](README.md)

**Por qué existe.** Soy diseñador UX. Usé IA para buscar trabajo y los resultados fueron pobres: muchos rechazos, y algunas candidaturas preguntaban cómo uso la IA en mi trabajo. Veía repos con decenas de miles de estrellas, un estudio entero de agentes o un flujo de contenido en una caja, y quise añadir lo que sé de UX a algo así: una herramienta útil desde el primer día, no un ejemplo, y fácil para creativos sin base de IA. Esto es eso, hecho con Claude y usado en mi propia búsqueda. También es mi portfolio. [Lee la historia](https://joselblas.github.io/hireframe/story/es/).

En mi propia búsqueda hasta ahora (del 3 de agosto al 16 de noviembre de 2026): 202 ofertas registradas, 65 frenadas en un filtro, 105 candidaturas, 53 rechazos (2 automáticos, uno después de una llamada de entrevista) y 1 llamada de entrevista. Son datos de una sola persona y la herramienta no arregló el mercado. Hizo la búsqueda más clara.

Creado por [Jose L. Blas](https://joselblas.com), diseñador de producto, durante una búsqueda real de roles remotos desde España. Sin framework, sin servidor externo, sin telemetría en el panel.

**[Configúralo en 15 minutos](https://joselblas.github.io/hireframe/setup/)** ([versión en texto](docs/setup.es.md)) · [Demo](https://joselblas.github.io/hireframe/app/) · [Diseño e historia](https://joselblas.github.io/hireframe/design/) · [Design system](docs/design-system.es.md) · [Marca](docs/brand.es.md) · [Privacidad](docs/privacy.es.md)

![Resumen](docs/screenshots/overview-light.png)

## Todo es contexto

No escribes código ni configuras nada. Claude trabaja a partir de unos pocos archivos de texto: quién eres (`career-context.md`), qué quieres (`profile.yml`) y qué has hecho hasta ahora (`tracker.csv`). No los rellenas a mano. Escribe `Start` y Claude te entrevista, te enseña cada dato antes de guardarlo y escribe los tres archivos. Cambias un archivo, cambias lo que hace Claude. Así trabaja también un desarrollador de IA, y ahora así trabajas tú.

## Empieza en tres movimientos

1. **Ejecuta el instalador.** Lanza `./install.sh` (o haz doble clic en `hireframe.command` en macOS). Crea tu carpeta privada fuera del repositorio (`~/Documents/hireframe-private` por defecto, guardada en `~/.config/hireframe/config`), genera los paquetes `dist/skills/*.zip` para Claude y abre una guía paso a paso. Añade `--claude-code` si usas Claude Code.
2. **Escribe Start.** En un Proyecto de Claude (adjuntando los `.zip` de `dist/skills/` y tu CV) o en Claude Code, escribe `Start`. Contesta unos 15 minutos de preguntas para rellenar los archivos de tu carpeta privada.
3. **Abre el panel.** `hireframe.command` (o `python3 scripts/serve.py`) abre el panel en cualquier navegador, ya conectado a tu carpeta privada.

Pasos completos, con lo que deberías ver en cada uno: [docs/setup.es.md](docs/setup.es.md).

## Privado por diseño, y claro sobre dónde está la línea

- **Solo en tu ordenador:** el panel, tu tracker y tu carpeta privada (`~/Documents/hireframe-private`, fuera del repo para que `git pull` nunca toque tus datos). Al arrancarlo con `hireframe.command` o `scripts/serve.py`, un micro-servidor local en Python (`127.0.0.1`) conecta tu navegador con esa carpeta mediante un token aleatorio por sesión. No hace peticiones externas de red, no tiene cuentas ni analítica.
- **En tu cuenta de Claude:** lo que escribas o subas al Proyecto lo procesa Claude según los ajustes de privacidad de tu cuenta. Tú decides qué entra, y `hireframe-start` te pregunta al principio qué dejar fuera.
- **El asistente nunca** envía una candidatura, manda un mensaje, crea una cuenta ni se inventa un dato sobre ti.

Lee [docs/privacy.es.md](docs/privacy.es.md) (dos minutos).

## Dos partes, una búsqueda

| | El kit de Claude | El panel |
|---|---|---|
| Qué es | Cinco habilidades de Claude (o los mismos playbooks en markdown) que convierten un Proyecto de Claude o Claude Code en un asistente de búsqueda | Una página en tu navegador que muestra tu tracker y te da pequeñas herramientas |
| Dónde vive | `skills/`, `AGENTS.md`, `playbooks/`, `templates/`, `scripts/` | `app/` |
| Qué hace | Busca y filtra ofertas, comprueba los filtros, adapta CVs desde tus datos, rellena formularios y se detiene antes de enviar, lee tu exportación de correo para encontrar respuestas | Embudo y probabilidades, tracker, actualizaciones paso a paso, propuestas, borradores de seguimiento, revisión semanal |
| Necesita | Una cuenta de Claude con Proyectos (o Claude Code / agente local) | Cualquier navegador (con `hireframe.command` o `scripts/serve.py`), o Chrome/Edge si abres `app/index.html` directamente |

Comparten un archivo, `tracker.csv`. El asistente escribe propuestas. Tú las aceptas en el panel. Ninguno trabaja a tus espaldas.

## Elige tu camino

- **Quiero el asistente.** Ejecuta `./install.sh` (o `hireframe.command` en macOS) y sigue [docs/setup.es.md](docs/setup.es.md). Instala los `.zip` de `dist/skills/`, crea un Proyecto y escribe `Start`. Antes, lee [cuánto de tu plan de Claude consume esto](docs/usage.es.md).
- **Uso Claude Code o agentes locales.** Ejecuta `./install.sh --claude-code` (consulta `AGENTS.md` y `CLAUDE.md` en tu carpeta privada).
- **Solo quiero el panel.** Abre la [demo](https://joselblas.github.io/hireframe/app/), ejecuta `hireframe.command` / `python3 scripts/serve.py`, o abre `app/index.html` en Chrome o Edge y pulsa **Connect folder** (columnas en `app/README.md`).

## Principios

- **Primero los filtros, luego la puntuación.** Modo remoto, geografía, idioma, permiso de trabajo y legitimidad se comprueban en la página de la propia empresa, con prueba citada, antes de tocar ningún CV.
- **Solo hechos.** Cada CV y cada respuesta sale de un archivo, `career-context.md`. Un script marca los números, fechas y nombres que no contiene.
- **Funciona desde fuera de EE. UU.** Las listas de países y la ubicación de la entidad se verifican, no se suponen por la palabra "remote".
- **Honesto con los huecos.** Los huecos de encaje se dicen, no se suavizan.
- **El botón lo pulsas tú.** El asistente no envía, no manda mensajes, no crea cuentas y no escribe contraseñas. No se inventa nada sobre ti.

## Las habilidades

| Habilidad | Qué cubre |
|---|---|
| `hireframe-start` | Entrevista inicial que escribe tus tres archivos de partida |
| `hireframe-screen` | Explorar, filtros, comprobación de legitimidad, puntuación de encaje |
| `hireframe-craft` | Auditar el CV maestro y el portfolio, y ajustarlos a cada oferta |
| `hireframe-apply` | Adaptar el CV, comprobar los datos, rellenar el formulario y parar antes de enviar |
| `hireframe-review` | Revisión del embudo, barrido de correo, valoraciones de encaje, banco de historias para entrevistas, bucle de aprendizaje |
| `hireframe-perspective` | Filosofía, no frases de ánimo: otro punto de vista en las semanas duras, si lo quieres |

Tres habilidades más recientes, `hireframe-vault` (la entrevista de excavación), `hireframe-hooks` (ganchos, posicionamiento, formatos de portfolio) y `hireframe-cv` (CV construido con datos graduados), están en `skills/` y todavía se están probando.

Los playbooks siguen siendo la referencia completa y el camino para Claude Code. Para comprobar que las habilidades se portan bien, ejecuta la prueba de [docs/testing-skills.md](docs/testing-skills.md).

## Qué hay en el panel

Tarjetas redondeadas, menú a la izquierda, tema claro por defecto con opción oscura, inglés y español. Lee tu propio `tracker.csv` y no envía nada a ningún sitio.

- **Overview**: embudo, probabilidad de entrevista en palabras claras, radar de encaje, puntuación frente a resultado, lista de espera.
- **Tracker**: filtra, busca, ordena y edita. En Chrome o Edge guarda directamente en tu archivo.
- **Log an update**: una pregunta por paso. Llegó una respuesta, envié una candidatura, hubo una entrevista.
- **Follow-ups**: candidaturas en silencio durante tres semanas, cada una con un borrador corto. Lo copias y lo envías tú. La app no envía nada.
- **Proposed updates**: el asistente lee tu exportación de correo y propone cambios con una cita como prueba. Aceptas u omites cada uno.
- **CV and portfolio**: etiqueta cada candidatura con la versión de CV y el enfoque de portfolio usados y mira cuál recibe respuestas, con la advertencia de muestra pequeña.
- **Weekly review**: cinco minutos tranquilos. La semana frente a la anterior, cerrar candidaturas muertas, una cosa que hiciste bien, un foco para la semana siguiente.
- **Proof**: lista de seis puntos de lo que un reclutador puede encontrar sobre ti, tu archivo de datos de carrera por grado de evidencia y tu registro de ganchos. Todo se queda en el navegador.
- **Steady** (vista previa): tu propia tasa base y una línea con humor seco tras un rechazo, con un borrador de petición de feedback que copias y envías tú.

## Límites

- `cv_factcheck.py` detecta números, fechas y nombres sin respaldo. No detecta una reformulación que cambie el sentido. Lee cada CV.
- `liveness.py` usa APIs públicas de Greenhouse, Lever y Ashby. Otros sistemas suelen necesitar comprobación en navegador.
- La automatización de formularios es frágil. Verifica los valores desde la página, no desde capturas.
- El barrido de correo busca frases. Se le escapan respuestas. Úsalo como ayuda, no como juez.
- Las muestras pequeñas engañan. Tus probabilidades en el panel llevan un rango por eso.
- Ninguna herramienta arregla un portfolio débil ni un mal encaje. Esta evita que gastes esfuerzo en las ofertas equivocadas.

## Créditos y licencia

Inspirado en el proyecto de código abierto [career-ops](https://github.com/career-ops-hq/career-ops), que sigue un enfoque parecido de markdown y línea de comandos, con un escáner mayor y un flujo de PDF. Este kit es un trabajo más pequeño e independiente con otro foco: filtros primero, comprobación geográfica para quien no vive en EE. UU. y verificación de datos del CV.

Licencia MIT. Mira `LICENSE`.

## Comunidad

[Cómo contribuir](CONTRIBUTING.md) · [Código de conducta](CODE_OF_CONDUCT.md) · [Política de seguridad](SECURITY.md) · [Declaración de accesibilidad](ACCESSIBILITY.md) (en inglés)
