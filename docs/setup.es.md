# Instalar hireframe

Versión en inglés: [setup.md](setup.md). Versión ilustrada: https://joselblas.github.io/hireframe/setup/es/

Instala la app o ejecuta un comando. Después suelta tu CV en el chat y revisa lo que ha entendido. No escribes código ni rellenas plantillas. **Todo es contexto, escrito como texto:** unos pocos archivos te describen a ti y lo que buscas, y el asistente los lee. Nunca adivina.

## Qué necesitas

| Necesitas | Para qué |
|---|---|
| Un Mac, un ordenador con Linux o Windows (beta) | hireframe corre en tu propio ordenador |
| Python 3.8 o superior | El instalador y los scripts. El Mac te ofrece instalarlo la primera vez |
| Tu CV, en un archivo (PDF, Word o texto) | hireframe parte de él y te pide confirmar lo que ha leído |
| Una IA, si quieres | Opcional. La búsqueda, los filtros, el seguimiento y los CV funcionan con reglas fijas. Con una IA los textos y las puntuaciones son mejores. Ver [models.es.md](models.es.md) |

## 1. Instala

### La app de escritorio

Descárgala desde la [última versión publicada](https://github.com/joselblas/hireframe/releases/latest): `.dmg` para macOS (Apple silicon), `-setup.exe` o `.msi` para Windows, `.AppImage`, `.deb` o `.rpm` para Linux. Necesita Python 3.8 o superior en tu ordenador. Comprueba si hay actualizaciones al arrancar y desde **Check for Updates…** en el menú, y siempre pregunta antes de instalar.

La app aún no está notarizada por Apple, así que macOS te avisa la primera vez. Las apps de Windows y Linux se generan automáticamente y no se han probado a mano en equipos reales.

### O un comando, en Terminal

Abre la misma app en tu navegador. Además añade el comando `hireframe`, las instrucciones para agentes y las skills de Claude. macOS o Linux:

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

Deberías ver Inicio: un chat con Nora, que te pide el CV, y al lado el equipo en su oficina.

Para aceptar todo sin preguntas: `curl -fsSL .../install.sh | bash -s -- --yes`.

## 2. Suelta tu CV

1. **Suelta el archivo en el chat**, o pulsa **Añadir CV**. PDF, Word o texto. Para esto no hace falta ninguna IA.
2. **Revisa la tarjeta.** Muestra lo que Nora ha leído: nombre, puesto, lugar, experiencia, habilidades, idiomas. Corrige lo que esté mal. Un blanco es seguro, una suposición no. No se guarda nada antes de que confirmes. Después hireframe escribe `career-context.md` y `profile.yml` en tu carpeta privada y elige fuentes de empleo para tu puesto y tu país.
3. **Di lo que quieres.** "Busca ofertas nuevas." "Solo remoto, desde 45k." "Este es mi portafolio: https://..." "Prepara las 3 mejores."

También puedes pegar el enlace de una oferta que hayas encontrado tú.

### Una entrevista más larga, con un agente

Si usas Claude Code, Codex, Gemini CLI u otro agente, esto profundiza más. En Terminal:

```sh
hireframe start
```

Se abre tu agente y sigue `playbooks/onboarding.md` contigo:

1. **Tus datos.** Lee tu CV y te propone cada sección. Tú confirmas, corriges o dejas en blanco. Un blanco es seguro. Una suposición no. Escribe `career-context.md` y `profile.yml` en tu carpeta privada.
2. **Revisión de CV y portafolio.** Tres mejoras para cada uno, ordenadas, con la línea a la que se refieren, guardadas en `reports/`. No cambia nada por su cuenta.
3. **Dónde buscar.** Investiga fuentes para tu tipo de trabajo, región e idioma, te enseña la lista y escribe `sources.csv` cuando estás de acuerdo.
4. **Primeras cinco ofertas.** Hace la primera búsqueda y deja hasta cinco en el panel.

Si no encuentra `hireframe`, usa `python3 ~/hireframe/scripts/hireframe.py start`, o añade `~/.local/bin` a tu PATH.

**¿Prefieres un chat que ya tengas, también gratis?** Ejecuta `hireframe chat start`: copia un texto para que lo pegues en ChatGPT, Gemini o Claude. Responde a sus preguntas, copia su respuesta final y ejecuta `hireframe chat start --answer`. Lees cada archivo antes de guardarlo. Para el resumen del CV y las respuestas de una oferta, usa `hireframe chat job 1` del mismo modo. Al traerlas pasan el control de datos. Qué camino te encaja: [use-cases.es.md](use-cases.es.md). Para LinkedIn e Indeed sin navegador: [job-alerts.es.md](job-alerts.es.md).

**¿Usas Claude en la web en lugar de un agente?** En Claude abre **Settings, Skills**, añade los zip de `~/hireframe/dist/skills/`, crea un Proyecto llamado "Búsqueda de empleo", adjunta tu CV y escribe `Start`. Guarda los archivos que te dé en tu carpeta privada. La ejecución diaria de tu ordenador usará entonces el modo lite.

## 3. Cada día

| Cuándo | Qué pasa | Qué haces tú |
|---|---|---|
| Por la mañana, solo | `hireframe daily`: fuentes, filtros, puntuación, hasta cinco ofertas, CV adaptados, recordatorios, un punto de vista | Nada. Te llega un aviso |
| Cuando tengas un rato | Abres la app. Inicio dice qué hay nuevo y qué necesita de ti | Eliges qué enviar |
| Al presentarte | "Prepara las 3 mejores", o **Preparar** en una oferta: un CV para ese puesto y el formulario relleno si el navegador puede abrirlo. Para antes de Enviar. Con un agente: `hireframe apply` | Lees cada respuesta. Pulsas Enviar tú |
| Llegan respuestas | Con `MAIL=mbox`, exporta tu bandeja a `mail-inbox/` en tu carpeta; la siguiente ejecución propone cambios | Aceptas u omites cada uno en Cambios propuestos |
| Tras 14 y 30 días de silencio | Un recordatorio con un borrador | Lo envías tú, o no |
| Los lunes | Un recordatorio para la revisión semanal | Cinco minutos |

Todo lo que hacen el asistente y hireframe aparece en **Actividad**.

## Cambia lo que quieras

| Para cambiar | Haz esto |
|---|---|
| Qué IA usa | Dilo en el chat ("Cambia a Ollama"), o el botón de arriba en Inicio. En Terminal: `hireframe model` |
| Hora diaria | Edita `DAILY_TIME=` en `~/.config/hireframe/config` y luego `hireframe schedule install` |
| Ofertas al día | `top_n` en `settings.json` de tu carpeta |
| Punto de vista | Calma: Modo, y No me muestres nunca para las tradiciones que no quieras |
| Tus condiciones | Dilo en el chat ("Solo remoto"), o Ajustes, Perfil, o edita `profile.yml` |
| Dónde busca | Díselo a tu agente, o edita `sources.csv` |
| Parar la ejecución diaria | `hireframe schedule remove` |

Para actualizar hireframe, vuelve a ejecutar el comando de instalación. Tu carpeta nunca se toca. La app de escritorio se actualiza sola, después de preguntarte.

## Las reglas del asistente

Nunca envía una candidatura, manda un mensaje, crea una cuenta ni escribe una contraseña. El botón final lo pulsas tú siempre. Nunca se inventa nada sobre ti. Ver `AGENTS.md`.

## Si algo no va bien

| Ves | Prueba |
|---|---|
| `hireframe: command not found` | Usa `python3 ~/hireframe/scripts/hireframe.py ...`, o añade `~/.local/bin` a tu PATH |
| `hireframe doctor` no encuentra agente | No lo necesitas. Para añadir uno, mira [models.es.md](models.es.md) y luego `hireframe install --reconfigure` |
| "No he podido rellenar el formulario" | El navegador no arrancó, o la página no tiene formulario. El CV está listo: abre la página y adjúntalo |
| Una búsqueda no encuentra nada | Las fuentes que se leen automáticamente son sobre todo de trabajo en remoto. Usa en Ofertas las búsquedas ya preparadas de LinkedIn, Indeed y portales locales, y pega un enlace en el chat |
| La ejecución diaria no ocurrió en un Mac | Si tu carpeta está en Documentos, macOS bloquea el acceso en segundo plano. Muévela a `~/hireframe-private` y reinstala, o da a python3 acceso total al disco |
| Dice que el agente fue rechazado | Tienes `PRIVACY=local-only` y tu agente es de la nube. Elige un modelo local, o permítelo con `hireframe model` |
| Una fuente falla siempre | Mira Actividad. Desactívala con `enabled=no` en `sources.csv` |
| Las puntuaciones parecen raras | Mira qué puntuación se usó en cada oferta. La aproximada por palabras es solo una pista |
| El asistente se inventa un dato | No debería. Corrígelo y arregla `career-context.md` |
| Una oferta decía remoto y no lo es | Es normal. Los filtros se comprueban en la página de la empresa. La fila guarda el motivo |

## Tus datos, privados

Tus archivos viven fuera del repo y además están en `.gitignore` por nombre. Ejecuta `python3 scripts/privacy_check.py` antes de publicar un fork. Ver [privacy.es.md](privacy.es.md).
