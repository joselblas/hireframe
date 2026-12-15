# Modelos y agentes: cualquier IA, también en tu ordenador

Versión en inglés: [models.md](models.md).

hireframe tiene dos partes que pueden usar IA, y eliges cada una:

- **El agente** hace el trabajo que necesita criterio y navegador: la entrevista inicial, comprobar ofertas en la página de la empresa, adaptar CV, rellenar formularios. Se configura con `AGENT=` en `~/.config/hireframe/config`.
- **El modelo** puntúa ofertas en modo lite, cuando ningún agente hace la búsqueda diaria. Se configura con `MODEL_PROVIDER=` y `MODEL=`.

`hireframe install` encuentra lo que tienes y elige por ti. Cámbialo cuando quieras con `hireframe install --reconfigure` o `hireframe model`. Mira lo que tienes con `hireframe doctor`.

## Agentes

| Agente | `AGENT=` | Dónde corre su modelo | Ejecución diaria (sin ti) | Formularios (`hireframe apply`) |
|---|---|---|---|---|
| Claude Code | `claude` | Anthropic | `claude -p ... --permission-mode acceptEdits` | Sí, con Claude in Chrome |
| Codex CLI | `codex` | OpenAI | `codex exec --sandbox workspace-write ...` | Con una herramienta de navegador |
| Gemini CLI | `gemini` | Google | `gemini --approval-mode auto_edit -p ...` | Con una herramienta de navegador |
| OpenCode | `opencode` | Cualquiera, incluidos Ollama y LM Studio | `opencode run ...` | Con una herramienta de navegador |
| Goose | `goose` | Cualquiera, incluido Ollama | `goose run -t ...` | Con una herramienta de navegador |
| Aider | `aider` | Cualquiera, incluido Ollama | `aider --message ...` | No (edita archivos, no navega) |
| Ninguno | `none` | | hireframe lite | hireframe te abre cada oferta |

Todos los agentes leen las mismas reglas: `AGENTS.md` (Claude Code también lee `CLAUDE.md`, Gemini CLI `GEMINI.md`; el instalador escribe los tres en tu carpeta privada). Los agentes trabajan dentro de tu carpeta privada, así que lo que escriben se queda ahí.

Las herramientas cambian sus opciones. Si una ejecución falla, mira el registro en `logs/agent-AAAA-MM-DD.log` y el `--help` de tu herramienta. Puedes poner tus propios comandos en la configuración, con `{p}` donde va el encargo:

```
AGENT_DAILY_CMD=opencode run --model ollama/qwen3:14b {p}
AGENT_APPLY_CMD=opencode
```

Codex corta la red dentro de su sandbox salvo que la permitas en su propia configuración. Sin red no puede abrir ofertas, y la ejecución diaria se queda con las fuentes automáticas.

**Navegador para formularios.** Rellenar formularios necesita un agente que maneje un navegador: Claude Code con Claude in Chrome, o cualquier agente con una herramienta de navegador como el servidor MCP de Playwright. Tú inicias sesión en cada web. El agente nunca escribe una contraseña ni pulsa Enviar.

## Agentes CLI dentro de la app (v0.6)

La tabla anterior trata de agentes que ejecutan los playbooks como **tu** agente (la ejecución diaria, `hireframe start`, `hireframe apply`). Aparte, la propia app puede enviar una tarea concreta a un agente CLI mediante `scripts/cli_agent_runner.py`. Ese ejecutor es más estricto:

| Agente | Ejecutor de la app | Por qué |
|---|---|---|
| Claude Code | Soportado, modo `text_only` | Herramientas, servidores MCP, comandos slash, persistencia de sesión y Chrome se pueden desactivar con opciones |
| Gemini CLI, Codex CLI, Aider, OpenCode, Goose | No soportado: se bloquea por seguridad | No hay una forma verificada de ejecutarlos con todas las herramientas desactivadas |

Cómo se ejecuta: una lista de argumentos (sin shell), el prompt por stdin, una lista cerrada de variables de entorno (tus claves de API de Hireframe no se pasan), una carpeta temporal vacía y límites de tiempo, de tamaño del prompt y de salida. La carpeta temporal no es un sandbox del sistema operativo, por eso el ejecutor rechaza cualquier agente que no pueda funcionar con las herramientas desactivadas.

**Ajustes → Navegador y Agentes** muestra cada agente con estados separados:

- **Detectado:** se encontró el programa (por ejemplo con `--version`).
- **Configurado:** lo añadiste como proveedor.
- **Estado de la prueba:** la última prueba de conexión fue bien o mal (`cli_tested_ok`).
- **Solo texto:** en esta app solo puede devolver texto.

Que se detecte o pase una prueba no demuestra que haya iniciado sesión. `auth_verified` sigue en falso mientras no haya una evidencia real. Las ejecuciones programadas desde la app siguen desactivadas hasta que la configuración lo permite, y Ajustes explica por qué, con un enlace a Configurar en Automatización.

## Modelos para el modo lite

| `MODEL_PROVIDER=` | Dirección por defecto | ¿Sale de tu ordenador? |
|---|---|---|
| `ollama` | `http://127.0.0.1:11434/v1` | No |
| `lmstudio` | `http://127.0.0.1:1234/v1` | No |
| `llamacpp` | `http://127.0.0.1:8080/v1` | No |
| `openai` (o cualquier servicio compatible, con `MODEL_URL=`) | `https://api.openai.com/v1` | Sí |
| `anthropic` | `https://api.anthropic.com/v1` | Sí |
| `gemini` | `https://generativelanguage.googleapis.com/v1beta` | Sí |
| `none` | | Puntuación aproximada por palabras, sin modelo |

Las claves salen del entorno (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`), del almacenamiento de credenciales del sistema (`io.hireframe.secrets` en el Llavero de macOS o `secret-tool` en Linux) o de `~/.config/hireframe/secrets` (archivo `0600`). Nunca del repo.

También puedes gestionar múltiples proveedores, probar conexiones, asignar flujos y elegir políticas de enrutamiento del Motor de Eficiencia (`local_first`, `lowest_cost`, `lowest_latency`, `quality_first`, `user_selected`) en **Ajustes → Proveedores IA** (`~/.config/hireframe/providers.json`). Ver [architecture.md](architecture.md) y [efficiency.md](efficiency.md).

Prueba el modelo: `hireframe model --test`.

## Un modelo en tu propio ordenador

1. Instala [Ollama](https://ollama.com) o [LM Studio](https://lmstudio.ai).
2. Descarga un modelo. Para puntuar, un modelo de instrucciones de unos 14B parámetros o más va bien en un portátil con 16 GB de memoria o más, por ejemplo `ollama pull qwen3:14b`. Con 8 GB, prueba uno de 7B u 8B y espera puntuaciones más bastas.
3. Ejecuta `hireframe model` y elígelo. hireframe pone `PRIVACY=local-only`.

Para tener también un agente local, instala OpenCode o Goose y apúntalo al mismo modelo en su configuración. Después, `hireframe install --reconfigure`.

Límites honestos: los modelos locales pequeños pierden matices y a veces rompen el formato JSON. Cuando pasa, hireframe usa la puntuación aproximada, y el panel dice qué puntuación se usó en cada oferta. Los filtros nunca los decide un modelo, así que son los mismos uses el modelo que uses.

## `PRIVACY=local-only`

Con este ajuste el código se niega a:

- enviar nada a un modelo cuya dirección no sea `127.0.0.1`, `localhost` o `::1`;
- arrancar Claude Code, Codex CLI o Gemini CLI para la ejecución diaria o los formularios (envían lo que leen a su proveedor).

OpenCode, Goose y Aider sí se permiten, porque pueden usar modelos locales. hireframe no puede comprobar qué modelo usan: configúralo en sus ajustes. Las únicas peticiones de red que quedan son las fuentes públicas de ofertas que aprobaste en `sources.csv`. No llevan nada sobre ti.

Cámbialo con `hireframe model`, o edita la línea en `~/.config/hireframe/config`.
