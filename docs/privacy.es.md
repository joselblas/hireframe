# Privacidad y seguridad

Versión en inglés: [privacy.md](privacy.md).

**Resumen.** hireframe tiene dos capas. El panel, tus archivos, la ejecución diaria y los filtros son siempre locales. La IA la eliges tú: un modelo en tu propio ordenador (nada sobre ti sale de él) o un agente en la nube como Claude, Codex o Gemini (lo que lee lo procesa ese proveedor según los ajustes de tu cuenta). Con `PRIVACY=local-only` el código se niega a enviar tus archivos a cualquier modelo que no esté en tu ordenador. Ver [models.es.md](models.es.md).

## Capa 1: en tu ordenador

| Qué | Dónde vive | Qué sale de tu ordenador |
|---|---|---|
| El panel (`app/`) | Tu navegador, mediante `hireframe.command` / `scripts/serve.py` (`127.0.0.1`), desde un archivo o desde la página de demo | Nada externo. Sin analítica, sin cuentas, sin fuentes ni scripts de otros sitios |
| `tracker.csv`, `career-context.md`, `profile.yml`, `sources.csv`, `today.json`, `activity.csv`, `dreams.csv`, `automation.json`, `usage-limits.json`, `executions.jsonl`, `tasks.json`, `chat.json`, `cache/efficiency-cache.json` | Fuera del repo en `~/hireframe-private` por defecto (instalaciones antiguas: `~/Documents/hireframe-private`; ruta guardada en `~/.config/hireframe/config`) | Nada |
| La ejecución diaria (`hireframe daily`, lanzada por el programador de tu ordenador) | Tu ordenador | Peticiones de ofertas públicas a las fuentes de `sources.csv`. No llevan nada sobre ti |
| Un modelo local (Ollama, LM Studio, llama.cpp) | Tu ordenador, en `127.0.0.1` | Nada |
| La lectura de tu CV (`scripts/cv_import.py`, `scripts/pdf_text.py`) | Tu ordenador | Nada. No se usa ninguna IA ni servicio externo para leer el archivo |
| Tu portafolio | Das el enlace en el chat | Una petición a esa página, como haría cualquier navegador |
| Los scripts (`scripts/`) | Tu ordenador | Peticiones de ofertas a portales públicos, y a la página de una oferta cuando pides prepararla. Tus respuestas solo se escriben en un formulario en el navegador de tu ordenador, y tú pulsas Enviar |
| Credenciales API (`scripts/secrets_store.py`) | Llavero de macOS (`io.hireframe.secrets`), `secret-tool` en Linux o archivo `0600` (`~/.config/hireframe/secrets`) | Nunca se devuelven al frontend ni se guardan en `localStorage`. Nota: el archivo `0600` depende de los permisos del sistema, no de cifrado de archivo |
| El servidor local (`scripts/serve.py`) y el enlace de carpeta | Solo loopback (`127.0.0.1`) con un token aleatorio por sesión, o permiso de carpeta del navegador | Nada sale de tu ordenador |
| La app de escritorio (`desktop/`, Tauri v2) | Tu ordenador; usa el mismo servidor local | Una petición a GitHub Releases para buscar actualizaciones (al arrancar y cuando lo pides). No se envía nada sobre ti. Solo se instalan después de que confirmes |
| Agentes CLI que lanza la app (`scripts/cli_agent_runner.py`) | Una carpeta temporal desechable en tu ordenador, con las herramientas desactivadas para tareas de texto. Cuando pides a un agente que prepare una candidatura, también accede a tu carpeta y al navegador | El prompt va al proveedor de ese agente según tu cuenta. Tus claves de API de Hireframe no se le pasan. Se rechaza con `PRIVACY=local-only` |

Cómo lo comprobamos: al abrirlo directamente como archivo, cargamos nueve páginas del panel y registramos todas las peticiones de red; hubo cuatro, todas a archivos locales del propio panel, sin `fetch` externos, `XMLHttpRequest` ni beacons. Al arrancarlo con `hireframe.command` o `scripts/serve.py`, la página usa `fetch` exclusivamente contra el servidor local de loopback (`127.0.0.1`) con un token aleatorio por sesión y validación de `Host`/`Origin` para leer y escribir los archivos permitidos de tu carpeta privada. Puedes comprobarlo en las herramientas de desarrollo del navegador en **Network**.

Una salvedad. Si abres la demo en `joselblas.github.io`, la propia página se carga desde GitHub, como cualquier web. Tu tracker nunca se envía allí. Para evitar incluso eso, ejecuta `hireframe.command` / `scripts/serve.py` en local o abre `app/index.html`.

## Capa 2: el asistente

**Con un modelo local** (`PRIVACY=local-only`), esta capa también está en tu ordenador. Salta a los límites del asistente, más abajo.

**Con un agente o modelo en la nube**, por ejemplo Claude en tu cuenta de Claude: Lo que escribes, los archivos que adjuntas a un chat y los que subes a un Proyecto llegan a los servidores de Anthropic para que Claude pueda leerlos. Cómo se conservan, y si pueden usarse para mejorar Claude, depende del tipo de cuenta y de tus ajustes de privacidad.

Haz esto una vez:

1. En Claude, abre **Ajustes y luego Privacidad**.
2. Lee el ajuste **Help improve Claude** y elige lo que prefieras.
3. Aprende a borrar un chat o un archivo del Proyecto cuando termines.

Anthropic lo explica aquí: https://privacy.claude.com/en/articles/12109829-how-do-i-change-my-model-improvement-privacy-settings. Las políticas cambian, así que lee la página actual y no te fíes de un resumen, tampoco de este.

### Lo que ve el asistente

Solo lo que le das: tu CV, los datos que confirmas en la entrevista, tus reglas de búsqueda, tu tracker si lo subes, y las ofertas que lee en la web. No ve el resto de tu ordenador. No llega a tu carpeta privada a menos que adjuntes un archivo.

### Qué dejar fuera

No lo necesitas para una buena búsqueda, así que déjalo fuera:

- Números de documentos de identidad, datos bancarios, información de salud.
- Detalles de un proyecto bajo NDA. Escribe el método y tu papel, no el cliente ni las cifras.
- Teléfonos y correos privados de tus referencias. Con el nombre y el cargo basta.
- Historial salarial. Escribe el rango que quieres, no lo que cobraste.

`hireframe-start` te pregunta al principio qué dejar fuera y respeta tu respuesta.

## Los límites del propio asistente

Son reglas de `AGENTS.md`, no suposiciones sobre su comportamiento:

- Nunca envía una candidatura, ni un mensaje, ni crea una cuenta. El botón lo pulsas tú.
- Nunca escribe una contraseña.
- Nunca se inventa un dato sobre ti. Si falta, queda en blanco o te pregunta.
- Anota qué comprobó, con la prueba, para que veas cómo decidió.

## Si quieres la configuración más local

- Usa solo el panel, con tu propio `tracker.csv`. No se envía nada a ningún sitio.
- Usa solo los scripts. Igual.
- Usa un modelo local (Ollama o LM Studio) con `PRIVACY=local-only`, y un agente local (OpenCode o Goose apuntando a ese modelo) si también quieres formularios rellenados. Nada sobre ti sale de tu ordenador. Ver [models.es.md](models.es.md).
- Usa Claude Code, Codex o Gemini con tus archivos en disco. Los archivos se quedan en tu ordenador, pero lo que el agente lee se envía a su proveedor para procesarlo.

No hay manera de usar un asistente de IA sin enviarle el texto con el que trabaja. hireframe lo reduce al mínimo y te dice dónde está la línea.

## Antes de publicar un fork

Ejecuta `python3 scripts/privacy_check.py`. Mantén tus archivos reales fuera del repo (`.gitignore` cubre las rutas habituales) y revisa `git status` y el historial antes de cada push. La lista de comprobación está en [lessons-learned.md](lessons-learned.md).
