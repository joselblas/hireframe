<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="design/brand/assets/wordmark-dark.svg"><img src="design/brand/assets/wordmark-light.svg" alt="hireframe" height="64"></picture></p>

# hireframe

**Tu búsqueda de empleo, desde un solo chat y en tu propio ordenador.**

Suelta tu CV. Hireframe lo lee, busca ofertas que encajen, escribe un CV para cada una y rellena el formulario. Tú lo revisas y pulsas Enviar.

![Inicio de Hireframe: un chat con Nora a la izquierda y el equipo trabajando en su oficina a la derecha](docs/screenshots/home/home-light-es.png)

*Datos de ejemplo. La persona y las empresas son inventadas.*

[Descargar](https://github.com/joselblas/hireframe/releases/latest) · [Probar la demo](https://joselblas.github.io/hireframe/app/) · [Guía de instalación](https://joselblas.github.io/hireframe/setup/es/) · [English](README.md)

## Empezar

1. **Instala.** Descarga la app de la [última versión](https://github.com/joselblas/hireframe/releases/latest): `.dmg` para Mac (Apple silicon), `-setup.exe` o `.msi` para Windows, `.AppImage`, `.deb` o `.rpm` para Linux. Necesita Python 3.8 o superior.
2. **Suelta tu CV** en el chat. PDF, Word o texto. Revisa lo que Nora ha leído y corrígelo. No se guarda nada hasta que lo confirmas.
3. **Di lo que quieres.** "Busca ofertas nuevas." "Solo remoto, desde 45k." "Prepara las 3 mejores." "Cambia a Ollama."

La app de Mac aún no está notarizada por Apple, así que macOS avisa la primera vez. Las apps de Windows y Linux se generan automáticamente y no se han probado a mano en equipos reales.

¿Prefieres la terminal? Esto instala lo mismo y añade el comando `hireframe`:

```sh
curl -fsSL https://raw.githubusercontent.com/joselblas/hireframe/master/install.sh | bash
```

```powershell
irm https://raw.githubusercontent.com/joselblas/hireframe/master/install.ps1 | iex
```

## Qué hace

- **Lee tu CV y tu portafolio.** Tus datos van a un archivo de texto que es tuyo. Cada CV sale de ese archivo y se comprueba con él. Lo que no has confirmado no se escribe.
- **Busca donde toca.** Las fuentes se eligen según tu trabajo y tu país. Tus condiciones (remoto, región, idioma, empresas que evitas) se aplican antes de puntuar, con la frase de la oferta como prueba.
- **Prepara la candidatura.** Un CV para esa oferta, las respuestas a las preguntas y el formulario relleno en un navegador de tu ordenador. Lo que falta se deja en blanco y te lo enseña.
- **Se detiene antes de Enviar.** Nunca envía una candidatura ni un mensaje, no crea cuentas ni escribe contraseñas.
- **Lleva la cuenta.** Qué has enviado, quién no ha contestado y qué espera por ti.

Los portales que se pueden leer automáticamente publican sobre todo trabajo en remoto. Para ofertas cerca de ti, Hireframe abre búsquedas ya preparadas en LinkedIn, Indeed y portales locales, y tú pegas el enlace de la que te guste.

## La oficina

Hablas con **Nora**. Ella reparte el trabajo y ves cómo lo hace el equipo.

| | |
|---|---|
| **Scout** | busca ofertas, comprueba tus condiciones y puntúa el encaje |
| **Milo** | CV, portafolio y candidaturas |
| **Iris** | seguimiento y correo, con cambios que tú aceptas |
| **Echo** | práctica de entrevistas y otro punto de vista |
| **Piper** | números, seguimientos y repaso semanal |

Los personajes solo se mueven cuando hay trabajo real. Los pasos que terminan demasiado rápido se muestran uno detrás de otro. Si tu sistema pide menos movimiento, se quedan quietos. Más en [docs/recruitment-office.es.md](docs/recruitment-office.es.md).

## Usa la IA que ya tienes

Cámbiala en el chat o con el botón de arriba. Tu perfil, tu historial y tus borradores siguen igual.

| Tienes | Adónde van tus datos |
|---|---|
| Ollama, LM Studio o llama.cpp | A ningún sitio. Se quedan en tu ordenador |
| Claude Code, Codex CLI, Gemini CLI, OpenCode, Mistral Vibe | A ese proveedor, con tu cuenta |
| Una clave API (OpenAI, Anthropic, Google, Mistral) | A ese proveedor, que te cobra por uso |
| Nada | A ningún sitio. La búsqueda, los filtros, el seguimiento y los CV funcionan con reglas fijas |

La primera vez que eliges una IA que funciona en línea, o una que cobra, Hireframe te pregunta. Si la que usas falla, sigue otra gratis o incluida que ya hayas probado. Nunca pasa a una de pago por su cuenta. Detalles: [docs/models.es.md](docs/models.es.md).

## Tus datos

Todo está en una carpeta de tu ordenador, en archivos de texto y CSV que puedes abrir. Sin cuenta, sin analítica, sin telemetría. La app solo escucha en tu propio equipo. Con `PRIVACY=local-only`, que es lo normal, nada sobre ti va a una IA en línea. Lee [docs/privacy.es.md](docs/privacy.es.md).

## Si quieres más control

- **Cmd o Ctrl + K** salta a cualquier página o envía una petición.
- **Enséñame antes el plan** muestra los pasos antes de empezar.
- **Ofertas, Seguimiento, Tablero y Números** enseñan los mismos datos al completo.
- **Ajustes, Avanzado** elige una IA por tarea y fija el navegador y los límites de uso.
- **Terminal:**

| Comando | Qué hace |
|---|---|
| `hireframe daily` | La búsqueda de hoy, con filtros y puntuación |
| `hireframe serve` | Abre la app en tu navegador |
| `hireframe apply` | Rellena formularios y para antes de Enviar |
| `hireframe remind` | Seguimientos pendientes |
| `hireframe doctor` | Lo que ha encontrado en tu ordenador |
| `hireframe model` | Elegir o probar un modelo |
| `hireframe schedule install \| status \| remove` | La ejecución diaria |

Cualquier agente puede trabajar también sobre tu carpeta: [AGENTS.md](AGENTS.md) tiene las reglas y `playbooks/` los pasos.

## Documentación

[Uso](docs/usage.es.md) · [Casos de uso](docs/use-cases.es.md) · [Preparar candidaturas](docs/application-preparation.md) · [Fuentes y registros](docs/web-intelligence.md) · [Arquitectura](docs/architecture.md) · [Limitaciones](docs/roadmap-and-limitations.md) · [Cambios](CHANGELOG.md) · [Contribuir](CONTRIBUTING.md) · [Seguridad](SECURITY.md) · [Accesibilidad](ACCESSIBILITY.md)

Licencia MIT, ver [LICENSE](LICENSE). Hecho por [Jose L. Blas](https://joselblas.com). Inspirado en [career-ops](https://github.com/career-ops-hq/career-ops).
