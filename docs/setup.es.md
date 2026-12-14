# Instalar hireframe

Versión en inglés: [setup.md](setup.md). Versión ilustrada: https://joselblas.github.io/hireframe/setup/es/

Un comando lo instala todo en unos dos minutos. Después, una conversación de 15 minutos para que hireframe te conozca. No escribes código ni rellenas plantillas. **Todo es contexto, escrito como texto:** unos pocos archivos te describen a ti y lo que buscas, y el asistente los lee. Nunca adivina.

## Qué necesitas

| Necesitas | Para qué |
|---|---|
| Un Mac, un ordenador con Linux o Windows (beta) | hireframe corre en tu propio ordenador |
| Python 3.8 o superior | El instalador y los scripts. El Mac te ofrece instalarlo la primera vez |
| Tu CV, en un archivo | hireframe parte de él y te pide confirmar cada dato |
| Una IA, cualquiera de estas | Claude Code, Codex CLI, Gemini CLI, OpenCode, Goose o Aider; o un modelo local en Ollama o LM Studio; o Claude en la web. Ver [models.es.md](models.es.md) |

## 1. Instala (un paso, unos dos minutos)

macOS o Linux, en Terminal:

```sh
curl -fsSL https://raw.githubusercontent.com/joselblas/hireframe/master/install.sh | bash
```

Windows (beta, aún sin probar en Windows), en PowerShell:

```powershell
irm https://raw.githubusercontent.com/joselblas/hireframe/master/install.ps1 | iex
```

¿Prefieres descargar primero? En GitHub pulsa **Code** y luego **Download ZIP**, descomprímelo y haz doble clic en `hireframe.command` (Mac) o ejecuta `./install.sh`.

El instalador te dice lo que hace en cada uno de sus siete pasos:

1. **Mira tu ordenador:** agentes, modelos locales, navegadores, correo, programador de tareas.
2. **Tu carpeta privada:** `~/hireframe-private`, fuera de la carpeta de hireframe para que las actualizaciones nunca toquen tus datos.
3. **Tu asistente y tu modelo:** te propone lo que ha encontrado. Si es un agente en la nube, te pregunta si puede leer tus archivos. Di que no para que todo se quede en tu ordenador.
4. **Tus preferencias:** idioma, hora de la ejecución diaria, el punto de vista que quieres en los días difíciles, cómo hacer el seguimiento del correo.
5. **Archivos, skills e instrucciones:** tu seguimiento vacío, un `sources.csv` inicial, instrucciones para el agente en tu carpeta, skills para Claude Code, zip de skills para Claude en la web y un comando `hireframe`.
6. **Ejecución diaria:** cada mañana, en tu ordenador.
7. **Primera ejecución y panel:** abre el panel en `127.0.0.1`.

Deberías ver el panel en la página Hoy, diciendo que la configuración aún no está terminada.

Para aceptar todo sin preguntas: `curl -fsSL .../install.sh | bash -s -- --yes`.

### O usa la app de escritorio

Descarga la app desde la [última versión publicada](https://github.com/joselblas/hireframe/releases/latest): `.dmg` para macOS (Apple silicon), `.msi` o `-setup.exe` para Windows. Abre el mismo panel con su propio servidor local. Comprueba si hay actualizaciones al arrancar y desde **Check for Updates…** en el menú, y siempre pregunta antes de instalar. La app aún no está notarizada por Apple, así que macOS puede avisarte la primera vez. La app de Windows aún no se ha probado a mano.

La app necesita Python 3.8 o superior en tu ordenador, porque usa el mismo servidor local. El comando `hireframe` de Terminal, las instrucciones para agentes y las skills de Claude vienen del comando de instalación de arriba.

## 2. Di start (unos 15 minutos)

En Terminal:

```sh
hireframe start
```

Se abre tu agente y sigue `playbooks/onboarding.md` contigo:

1. **Tus datos.** Lee tu CV y te propone cada sección. Tú confirmas, corriges o dejas en blanco. Un blanco es seguro. Una suposición no. Escribe `career-context.md` y `profile.yml` en tu carpeta privada.
2. **Revisión de CV y portafolio.** Tres mejoras para cada uno, ordenadas, con la línea a la que se refieren, guardadas en `reports/`. No cambia nada por su cuenta.
3. **Dónde buscar.** Investiga fuentes para tu tipo de trabajo, región e idioma, te enseña la lista y escribe `sources.csv` cuando estás de acuerdo.
4. **Primeras cinco ofertas.** Hace la primera búsqueda y deja hasta cinco en el panel.

Si no encuentra `hireframe`, usa `python3 ~/hireframe/scripts/hireframe.py start`, o añade `~/.local/bin` a tu PATH.

**¿Sin agente? Usa cualquier chat, también los gratis.** Abre el panel (`hireframe serve`), ve a Hoy y pulsa **Empieza con cualquier chat**: copia el texto, pégalo en ChatGPT, Gemini o Claude, responde a sus preguntas y pega su respuesta final. Lees y corriges cada archivo antes de guardarlo. En la Terminal es `hireframe chat start`. Después, cada oferta de Hoy tiene **Copiar para el chat** para el resumen del CV y las respuestas, con control de datos al pegarlas. Qué camino te encaja: [use-cases.es.md](use-cases.es.md). Para LinkedIn e Indeed sin navegador: [job-alerts.es.md](job-alerts.es.md).

**¿Usas Claude en la web en lugar de un agente?** En Claude abre **Settings, Skills**, añade los zip de `~/hireframe/dist/skills/`, crea un Proyecto llamado "Búsqueda de empleo", adjunta tu CV y escribe `Start`. Guarda los archivos que te dé en tu carpeta privada. La ejecución diaria de tu ordenador usará entonces el modo lite.

## 3. Cada día

| Cuándo | Qué pasa | Qué haces tú |
|---|---|---|
| Por la mañana, solo | `hireframe daily`: fuentes, filtros, puntuación, hasta cinco ofertas, CV adaptados, recordatorios, un punto de vista | Nada. Te llega un aviso |
| Cuando tengas un rato | Abres el panel (`hireframe serve`) y lees Hoy | Eliges qué enviar |
| Al presentarte | `hireframe apply`: el agente abre cada formulario, lo rellena y para antes de Enviar | Lees cada respuesta. Pulsas Enviar tú |
| Llegan respuestas | Con `MAIL=mbox`, exporta tu bandeja a `mail-inbox/` en tu carpeta; la siguiente ejecución propone cambios | Aceptas u omites cada uno en Cambios propuestos |
| Tras 14 y 30 días de silencio | Un recordatorio con un borrador | Lo envías tú, o no |
| Los lunes | Un recordatorio para la revisión semanal | Cinco minutos |

Todo lo que hacen el asistente y hireframe aparece en **Actividad**.

## Cambia lo que quieras

| Para cambiar | Haz esto |
|---|---|
| Agente o modelo | `hireframe install --reconfigure` o `hireframe model` |
| Hora diaria | Edita `DAILY_TIME=` en `~/.config/hireframe/config` y luego `hireframe schedule install` |
| Ofertas al día | `top_n` en `settings.json` de tu carpeta |
| Punto de vista | Arriba en Hoy, o en Calma: Modo, y No me muestres nunca para las tradiciones que no quieras |
| Tus filtros | Díselo a tu agente, o edita `profile.yml` |
| Dónde busca | Díselo a tu agente, o edita `sources.csv` |
| Parar la ejecución diaria | `hireframe schedule remove` |

Para actualizar hireframe, vuelve a ejecutar el comando de instalación. Tu carpeta nunca se toca. La app de escritorio se actualiza sola, después de preguntarte.

## Las reglas del asistente

Nunca envía una candidatura, manda un mensaje, crea una cuenta ni escribe una contraseña. El botón final lo pulsas tú siempre. Nunca se inventa nada sobre ti. Ver `AGENTS.md`.

## Si algo no va bien

| Ves | Prueba |
|---|---|
| `hireframe: command not found` | Usa `python3 ~/hireframe/scripts/hireframe.py ...`, o añade `~/.local/bin` a tu PATH |
| `hireframe doctor` no encuentra agente | Instala uno (ver [models.es.md](models.es.md)) y luego `hireframe install --reconfigure`. Mientras, funciona el modo lite |
| La ejecución diaria no ocurrió en un Mac | Si tu carpeta está en Documentos, macOS bloquea el acceso en segundo plano. Muévela a `~/hireframe-private` y reinstala, o da a python3 acceso total al disco |
| Hoy dice que el agente fue rechazado | Tienes `PRIVACY=local-only` y tu agente es de la nube. Elige un modelo local, o permítelo con `hireframe model` |
| Una fuente falla siempre | Mira Actividad. Desactívala con `enabled=no` en `sources.csv` |
| Las puntuaciones parecen raras | Mira qué puntuación se usó en cada oferta. La aproximada por palabras es solo una pista |
| El asistente se inventa un dato | No debería. Corrígelo y arregla `career-context.md` |
| Una oferta decía remoto y no lo es | Es normal. Los filtros se comprueban en la página de la empresa. La fila guarda el motivo |

## Tus datos, privados

Tus archivos viven fuera del repo y además están en `.gitignore` por nombre. Ejecuta `python3 scripts/privacy_check.py` antes de publicar un fork. Ver [privacy.es.md](privacy.es.md).
