# Configura hireframe en 15 minutos

Versión en inglés: [setup.md](setup.md). Hay una versión ilustrada en https://joselblas.github.io/hireframe/setup/.

No escribes código y no rellenas plantillas a mano. Instalas las habilidades una vez y Claude te entrevista para escribir tus archivos de partida. La idea en una línea: **todo es contexto, escrito en texto.** Claude lee unos pocos archivos sobre ti y sobre lo que buscas. Nunca se inventa nada.

## Lo que necesitas

| Necesitas | Para qué |
|---|---|
| Una cuenta de Claude que pueda crear Proyectos y añadir habilidades | El asistente vive en un Proyecto |
| Tu CV actual, como archivo o pegado como texto | Claude parte de él y te pide que confirmes cada dato |
| Cualquier navegador moderno (Safari, Firefox, Chrome, Edge) | Al arrancarlo con `hireframe.command` o `scripts/serve.py`, el panel se conecta automáticamente a tu carpeta privada en cualquier navegador. El modo archivo directo (`app/index.html`) también funciona en Chrome o Edge |
| Unos 15 minutos | Sobre todo, contestar preguntas sobre ti |
| Margen en tu plan de Claude | Rellenar formularios en el navegador necesita un plan de pago, y los pasos de agente consumen más. Lee [usage.es.md](usage.es.md) para ver cuánto consume cada paso |

No necesitas Python ni Git. Solo sirven para los scripts opcionales.

## Antes de empezar: qué se queda dónde

- **Solo en tu ordenador:** el panel, tu `tracker.csv` y tu carpeta privada (`~/Documents/hireframe-private` por defecto, fuera del repo para que `git pull` nunca toque tus datos). Al arrancarlo con `hireframe.command` o `scripts/serve.py`, un micro-servidor local en Python (`127.0.0.1`) conecta tu navegador mediante un token aleatorio por sesión, con cero peticiones externas de red y sin analítica.
- **En tu cuenta de Claude:** todo lo que escribas o subas al Proyecto. Se trata según los ajustes de privacidad de tu cuenta. Revísalos en Claude, en **Ajustes, Privacidad**, antes de subir nada.

Lee [privacy.es.md](privacy.es.md) una vez. Es corto.

## Pasos

**1. Descarga los archivos y ejecuta el instalador en un clic.**
Abre https://github.com/joselblas/hireframe, pulsa **Code**, luego **Download ZIP** y descomprime (o haz `git clone`).
- **macOS (doble clic):** Haz doble clic en `hireframe.command` desde el Finder.
- **Terminal (macOS / Linux):** Ejecuta `./install.sh` (añade `--claude-code` si usas Claude Code).

El instalador se encarga automáticamente de:
- Crear tu carpeta privada fuera del repositorio (`~/Documents/hireframe-private` por defecto) y guardar su ruta en `~/.config/hireframe/config`.
- Empaquetar todas las habilidades en archivos `.zip` listos para subir dentro de `dist/skills/`.
- Lanzar una guía paso a paso y abrir el panel local (`scripts/serve.py` en `127.0.0.1`) ya conectado a tu carpeta privada.

*(Alternativa manual sin ejecutar el script: crea una carpeta vacía `hireframe-private` en Documentos y comprime en `.zip` cada carpeta dentro de `skills/`.)*

**2. Verifica tu carpeta privada.**
Comprueba `~/Documents/hireframe-private` (o la ruta personalizada guardada en `~/.config/hireframe/config`).
Deberías ver tu carpeta de trabajo privada lista fuera del repositorio, además de `AGENTS.md` y `CLAUDE.md` si pasaste `--claude-code`.

**3. Añade las habilidades.**
En Claude abre **Ajustes, Habilidades**. Sube los archivos `.zip` ya empaquetados desde `dist/skills/` para estas cinco habilidades: `hireframe-start`, `hireframe-screen`, `hireframe-craft`, `hireframe-apply`, `hireframe-review`.
Deberías ver cinco habilidades de hireframe listadas y activadas. Opcional: añade también `hireframe-perspective` (o los `.zip` de `hireframe-vault`, `hireframe-hooks`, `hireframe-cv`).

**4. Crea un Proyecto.**
Crea un Proyecto llamado "Búsqueda de trabajo". En sus instrucciones pega: `Use the hireframe skills for job search tasks.`
Deberías ver un Proyecto vacío.

**5. Escribe Start.**
Abre un chat dentro del Proyecto. Adjunta tu CV si lo tienes. Escribe: `Start`.
Claude te explica cómo funciona, te pregunta qué quieres dejar fuera y luego te hace preguntas de una en una. Te enseña cada dato antes de guardarlo. Deja en blanco lo que no sepas. Un hueco es seguro, una suposición no.
Al final deberías recibir tres archivos: `career-context.md`, `profile.yml` y `tracker.csv`.

**6. Guarda los tres archivos en `hireframe-private`.**
Deberías ver tres archivos en la carpeta.

**7. Sube esos mismos tres archivos al Proyecto.**
Claude no puede ver tu carpeta, así que esta es la forma de que recuerde tus datos en el siguiente chat.
Deberías ver los tres archivos en la lista de archivos del Proyecto.

**8. Haz tu primera búsqueda.**
En un chat nuevo del Proyecto escribe: `Scout today's listings and run the gates.`
Deberías recibir una nota corta: ofertas nuevas con puntuación, los filtros comprobados en la página de la empresa con cita literal como prueba, y una lista de ofertas descartadas con el motivo de cada una.

**9. Abre el panel.**
Haz doble clic en `hireframe.command` en macOS (o ejecuta `python3 scripts/serve.py` en terminal). Abre el panel en tu navegador predeterminado, ya conectado a `~/Documents/hireframe-private` y sin volver a pedir permisos tras reiniciar.
*(Alternativa: abre `app/index.html` directamente en Chrome o Edge, pulsa **Connect folder** y elige `hireframe-private`.)*
Deberías ver tu propia búsqueda en el resumen. Los cambios se guardan directamente en tu archivo.

Puedes parar tras el paso 8 y usar solo el asistente, o abrir solo el panel del paso 9 con tu propio `tracker.csv`.

## Las reglas que sigue el asistente

Nunca envía una candidatura, ni un mensaje, ni crea una cuenta. El último botón lo pulsas tú, siempre. Nunca se inventa nada sobre ti. Mira `AGENTS.md`.

## Tu ritmo semanal

| Cuándo | Qué hacer |
|---|---|
| Cada día que busques | Pide al Proyecto que explore. Elige ofertas. Revisa cada CV adaptado antes de rellenar nada |
| Después de cada candidatura | **Log an update** en el panel |
| Cuando lleguen respuestas | **Log an update**, o pasa el barrido de correo y acepta las propuestas en **Proposed updates** |
| Tras tres semanas sin respuesta | **Follow-ups**: copia un borrador y envíalo tú |
| Una vez a la semana | **Weekly review**. Cinco minutos |

## Otras formas de usarlo

- **Sin habilidades.** Salta el paso 3. Sube `AGENTS.md` y todo `playbooks/` al Proyecto, luego escribe `Start`. Claude sigue `playbooks/start.md`.
- **Con Claude Code o agentes locales.** Ejecuta `./install.sh --claude-code`. Coloca `AGENTS.md` y `CLAUDE.md` en tu carpeta privada (`~/Documents/hireframe-private`, ruta guardada en `~/.config/hireframe/config`) para que los agentes locales lean y escriban tus datos fuera del repo sin necesidad de duplicarlos dentro del código.
- **Solo el panel.** Abre la demo en https://joselblas.github.io/hireframe/app/ o abre `app/index.html`. Añade tus ofertas a mano. No hace falta cuenta de Claude.

## Si algo no sale bien

| Ves | Prueba |
|---|---|
| Claude no se ofrece a empezar | Comprueba que `hireframe-start` está activada en Ajustes, Habilidades. O escribe: `Use the hireframe-start skill` |
| El panel enseña datos de ejemplo | Aún no has conectado tu carpeta. Pulsa **Connect folder** |
| **Connect folder** no funciona | Arranca el panel mediante `hireframe.command` o `python3 scripts/serve.py` para que funcione en cualquier navegador, o usa Chrome/Edge en modo archivo directo |
| El asistente se inventa un dato | No debería. Corrígelo en el chat, actualiza `career-context.md` y súbelo de nuevo |
| Los resultados ignoran tus filtros | Comprueba que `profile.yml` está en el Proyecto y no tiene marcadores sin rellenar |
| Una oferta decía remoto y no lo es | Es lo esperado. Los filtros se comprueban en la página de la empresa. Díselo al asistente y anota el motivo |

## Mantén tus datos privados

No subas nunca a un repositorio `career-context.md`, `profile.yml`, `tracker.csv`, `cv/` ni `logs/`. Están en `.gitignore`. Ejecuta `python3 scripts/privacy_check.py` antes de publicar un fork. Mira [lessons-learned.md](lessons-learned.md).
