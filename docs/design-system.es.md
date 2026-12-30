# Design system

Los tokens y componentes detrás del panel de hireframe. La versión en vivo está en [design/system/es/](https://joselblas.github.io/hireframe/design/system/es/). Usa la hoja de estilos real (`app/style.css`), así que la página y el producto no pueden separarse.

## Principios

1. **Calma antes que urgencia.** Una búsqueda de empleo ya es estresante. Nada de rachas ni cuentas atrás. El rojo se guarda para errores y para acciones que pierden datos, y siempre dice por qué.
2. **Números honestos.** Una muestra pequeña se etiqueta como pequeña. Un número nunca aparece sin su etiqueta.
3. **El texto lleva el significado.** El color, la forma y la posición solo añaden énfasis. Cada estado tiene palabras, así que sobrevive al modo de colores forzados y al daltonismo.
4. **Funciona con teclado.** Cada control es un botón, enlace o campo real, con foco visible y un área de al menos 30 px.

## Tokens

Todos los tokens son propiedades CSS en `:root`, con un conjunto oscuro bajo `[data-theme="dark"]`.

| Grupo | Tokens |
|-------|--------|
| Superficies | `--bg`, `--surface`, `--surface-raised`, `--surface-soft`, `--surface-sunken` |
| Texto | `--ink`, `--ink-muted`, `--ink-faint` |
| Acción y estado | `--accent`, `--accent-soft`, `--calm`, `--calm-soft`, `--closed`, `--closed-soft`, `--caution`, `--caution-soft` |
| Líneas | `--line`, `--line-strong` |
| Agentes | Un color de identidad para cada uno, de `--agent-scout` a `--agent-nora`, con `-soft` e `-ink`. Nunca indican estado |
| Espacio | `--s-1` a `--s-8` (4, 8, 12, 16, 24, 32, 48, 72 px), más `--grid-gap` y `--stack-gap` (24 px) |
| Tipografía | `--t-xs` 12, `--t-sm` 13, `--t-base` 15, `--t-md` 18, `--t-lg` 24, `--t-xl` 30, `--t-2xl` 38 |
| Forma | `--r-sm` 6, `--r-md` 10, `--r-lg` 14, `--r-pill` 999 |
| Elevación | `--shadow` es casi plana (tarjetas, con borde fino), `--shadow-pop` eleva los menús y `--shadow-dialog` los diálogos. Sin degradados |
| Movimiento | `--dur-1` 120 ms, `--dur-2` 200 ms, `--dur-3` 320 ms, `--ease` |
| Áreas táctiles | `--target` 36 px, controles pequeños 30 px. Existe un ajuste compacto (`data-density="compact"`) |

La app es blanca con grises cálidos en claro, y carbón frío en oscuro. Un solo azul marca lo que depende de ti: `#2457D6` en claro, `#7EA3FF` en oscuro con texto oscuro encima. El verde tranquiliza. Una candidatura cerrada es gris, no roja. El logotipo y el material de marca mantienen la paleta anterior de bruma, teal, acero y dorado (ver [marca](brand.es.md)).

Las fuentes son Instrument Sans para la interfaz, JetBrains Mono para los datos y Pixelify Sans para la oficina. Van incluidas en `app/fonts/`, así que la app no pide fuentes a nadie.

Cada margen, relleno y separación en el producto y en la web sigue una **retícula estricta de 4 px** (`0` o múltiplo de `4 px`). Las tarjetas apiladas dentro de una columna de `.grid12` deben ir envueltas en `.stack` (`--stack-gap`, `24 px`) para que los canales verticales y horizontales coincidan.

### Contraste

Los pares de texto necesitan 4,5 a 1 y los bordes de controles 3 a 1. La página de diseño calcula cada par en vivo en los dos temas. Lee allí los valores actuales: se miden desde los tokens, no están escritos a mano.

## Personajes, logotipo y páginas

- **Inicio.** Un chat, una oficina y una lista corta de lo que necesita la persona. Sin tarjetas alrededor de la conversación.
- **Agentes.** Seis personajes en pixel art, cada uno ligado a una función real: **Nora** recibe cada petición y la reparte, **Scout** encuentra y criba ofertas, **Milo** trabaja el CV, el portfolio y el vault, **Iris** lee el correo y propone cambios, **Echo** aporta perspectiva (Calma) y **Piper** revisa los números (embudo, seguimientos, revisión semanal, preparación de entrevistas). Los nombres solo se muestran en pantalla: `activity.csv` mantiene los ids funcionales (`scout`, `craft`, `inbox`, `perspective`, `review`) y `app/agents.js` los asocia a cada personaje. Piper da los datos, Echo da la perspectiva. Se dibujan en `app/agents.js`, de 10 por 14 celdas, sin suavizar. La Oficina (Oficina y seguimiento, `app/office.js`) los muestra en una sala isométrica, un puesto cada uno, con estados que salen de datos reales. En Inicio son más grandes, teclean en su mesa, dicen lo que hacen y se pasan papeles, solo mientras hay trabajo real; con movimiento reducido se quedan quietos. Las placas con el nombre se dibujan al final para que nunca se solapen, y el inspector y la lista del equipo dan la misma información en texto. Cada fila mantiene el nombre en texto, así que sin los retratos no se pierde nada. Añade `no-agents` a `body` para ocultarlos. Más en [recruitment-office.es.md](recruitment-office.es.md).
- **Pixel frente a vector.** Pixel art solo para los personajes y la oficina. Marcos, gráficos, tablas, marcas de estado y logotipo siguen siendo vectoriales y texto.
- **Logotipo.** Esquinas de marco sobre una retícula de 8 unidades con un centro dorado cuadrado. La marca redondeada anterior queda retirada. Las fuentes están en `design/brand/assets/` y el icono de la app de 1024 px es `desktop/src-tauri/icons/app-icon-1024.png`.
- **Páginas de GitHub Pages.** Diseño, Instalación e Historia usan los colores y las fuentes del producto. Las páginas de marca mantienen la paleta de marca.
- **Salto rápido.** Cmd o Ctrl + K abre una lista de páginas y envía lo demás a Nora.

## Componentes

| Componente | Clase | Para qué |
|------------|-------|----------|
| Botón | `.btn`, `.ghost`, `.sm`, `.caution` | Un botón relleno por vista, el resto fantasma. Precaución solo para acciones que pierden datos. |
| Etiqueta | `.tag`, `.accent`, `.closed`, `.calm`, `.caution` | Un estado con texto. |
| Chip y control segmentado | `.chip`, `.seg` | Filtrar una lista o cambiar de modo. Usa `aria-pressed`. |
| Campo | `.field`, `.input`, `.hint`, `.err` | Etiqueta arriba, ayuda y error debajo. Enlázalos con `aria-describedby`. |
| Aviso | `.callout`, `.info`, `.calm`, `.caution` | Una nota corta dentro de una página. |
| Tarjeta y KPI | `.card`, `.kpi` | Agrupar una idea. Un número siempre lleva etiqueta. |
| Retícula y pila | `.grid12`, `.stack` | Retícula de 12 columnas (`--grid-gap`: 24 px) y pila vertical de tarjetas (`--stack-gap`: 24 px). |
| Fila de lista de control | `.chk` | Un paso con un estado y una acción. |
| Menú Más | `details.more` | Una acción principal y el resto guardado. |
| Estado vacío | `.proof-empty`, `.empty` | Decir qué falta y qué hacer ahora. |

Cada componente tiene su marcado, cuándo usarlo y sus notas de accesibilidad en la página de diseño.

## Reglas para componentes nuevos

- Empieza por un elemento nativo. Añade ARIA solo para el estado (`aria-pressed`, `aria-invalid`, `aria-describedby`).
- Usa múltiplos de `4 px` para todos los márgenes, rellenos y separaciones, y envuelve las tarjetas apiladas en `.stack`.
- Da palabras a cada estado, no solo color.
- Comprueba los dos temas y los colores forzados. Ejecuta `python3 scripts/a11y_audit.py` antes de hacer commit.
- Añade el componente a la página de diseño con su marcado y su nota de accesibilidad.
