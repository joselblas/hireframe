# Design system

Los tokens y componentes detrás del panel de hireframe. La versión en vivo está en [design/system/es/](https://joselblas.github.io/hireframe/design/system/es/). Usa la hoja de estilos real (`app/style.css`), así que la página y el producto no pueden separarse.

## Principios

1. **Calma antes que urgencia.** Una búsqueda de empleo ya es estresante. Nada de alarmas rojas, rachas ni cuentas atrás. La precaución es ámbar y siempre dice por qué.
2. **Números honestos.** Una muestra pequeña se etiqueta como pequeña. Un número nunca aparece sin su etiqueta.
3. **El texto lleva el significado.** El color, la forma y la posición solo añaden énfasis. Cada estado tiene palabras, así que sobrevive al modo de colores forzados y al daltonismo.
4. **Funciona con teclado.** Cada control es un botón, enlace o campo real, con foco visible y un área de 40 px.

## Tokens

Todos los tokens son propiedades CSS en `:root`, con un conjunto oscuro bajo `[data-theme="dark"]`.

| Grupo | Tokens |
|-------|--------|
| Superficies | `--surface`, `--surface-raised`, `--surface-sunken` |
| Texto | `--ink`, `--ink-muted`, `--ink-faint` |
| Acción y estado | `--accent`, `--accent-soft`, `--calm`, `--calm-soft`, `--closed`, `--closed-soft`, `--caution`, `--caution-soft` |
| Líneas | `--line`, `--line-strong` |
| Espacio | `--s-1` a `--s-9` (4, 8, 12, 16, 20, 24, 32, 48, 64 px), más `--grid-gap` y `--stack-gap` (20 px) |
| Tipografía | `--t-xs` 12, `--t-sm` 13, `--t-base` 15, `--t-md` 18, `--t-lg` 28, más los tamaños fluidos de h1 y KPI |
| Forma | `--r-sm` 4, `--r-md` 6, `--r-lg` 8, `--r-pill` 3. Esquinas rectas; círculos solo para avatares |
| Elevación | `--shadow` es un anillo de 1 px (tarjetas); `--shadow-hard` y `--shadow-pop` son un desplazamiento duro de 3 px (diálogos, menús). Sin sombras difuminadas ni degradados |
| Movimiento | `--dur-1` 120 ms, `--dur-2` 250 ms, `--ease` |
| Áreas táctiles | `--target` 40 px |

La paleta es bruma, teal, acero y dorado (ver [marca](brand.es.md)). En el tema claro el color de acción es un acero profundo, `#2E5C72`. En el oscuro es dorado, `#D6AA58`, con texto oscuro encima. El dorado nunca se usa para texto pequeño sobre fondo claro, porque ahí solo llega a 2,15 a 1.

Cada margen, relleno y separación en el producto y en la web sigue una **retícula estricta de 4 px** (`0` o múltiplo de `4 px`). Las tarjetas apiladas dentro de una columna de `.grid12` deben ir envueltas en `.stack` (separación de `20 px`) para que los canales verticales y horizontales coincidan.

### Contraste

Los pares de texto necesitan 4,5 a 1 y los bordes de controles 3 a 1. La página de diseño calcula cada par en vivo en los dos temas. Hoy todos pasan; el par de texto más bajo es 5,06 a 1 (texto terciario sobre el fondo de página, tema claro) y el borde más bajo es 3,44 a 1.

## Blueprint Desk (diciembre de 2026)

La dirección visual desde diciembre de 2026: una mesa de dibujo técnico. Fondo bruma, marcos de línea fina, esquinas rectas y escuadras de acero de 2 px en las esquinas del único panel activo (la tarjeta de Calma y el formulario por pasos), como en el logotipo. El dorado sigue siendo el centro de la marca y el estado seleccionado, nunca texto pequeño sobre fondo claro.

- **Agentes.** Cinco personajes en pixel art, cada uno ligado a una función real: **Scout** encuentra y criba ofertas, **Milo** trabaja el CV, el portfolio y el vault, **Iris** lee el correo y propone cambios, **Echo** aporta perspectiva (Calma) y **Piper** revisa los números (embudo, seguimientos, revisión semanal, preparación de entrevistas). Apply aún no tiene personaje porque esa fase no está construida en la app. Los nombres solo se muestran en pantalla: `activity.csv` mantiene los ids funcionales (`scout`, `craft`, `inbox`, `perspective`, `review`) y `app/agents.js` los asocia a cada personaje. Piper da los datos, Echo da la perspectiva. Se dibujan en `app/agents.js`, de 10 por 14 celdas, sin suavizar. La Oficina (Diario → Espacio → Oficina, `app/office.js`) los muestra en una sala isométrica, un puesto cada uno, con estados que salen de datos reales; las placas con el nombre se dibujan al final para que nunca se solapen, y el inspector y la lista del equipo dan la misma información en texto. Cada fila mantiene el nombre en texto, así que sin los retratos no se pierde nada. Añade `no-agents` a `body` para ocultarlos. Más en [recruitment-office.es.md](recruitment-office.es.md).
- **Pixel frente a vector.** Pixel art solo para los personajes y la oficina. Marcos, gráficos, tablas, marcas de estado y logotipo siguen siendo vectoriales y texto.
- **Logotipo.** Esquinas de marco sobre una retícula de 8 unidades con un centro dorado cuadrado. La marca redondeada anterior queda retirada. Las fuentes están en `design/brand/assets/` y el icono de la app de 1024 px es `desktop/src-tauri/icons/app-icon-1024.png`.
- **Pendiente.** Incluir Poppins e IBM Plex en el paquete (la app sigue usando fuentes del sistema, así que no hace peticiones de red), un ajuste de densidad compacta, un panel inspector general y una paleta de comandos.
- **Páginas de GitHub Pages.** Setup, Historia y Diseño tienen el contenido al día, pero su estilo sigue siendo el redondeado anterior. Pendiente de pasar a Blueprint Desk.

## Componentes

| Componente | Clase | Para qué |
|------------|-------|----------|
| Botón | `.btn`, `.ghost`, `.sm`, `.caution` | Un botón relleno por vista, el resto fantasma. Precaución solo para acciones que pierden datos. |
| Etiqueta | `.tag`, `.accent`, `.closed`, `.calm`, `.caution` | Un estado con texto. |
| Chip y control segmentado | `.chip`, `.seg` | Filtrar una lista o cambiar de modo. Usa `aria-pressed`. |
| Campo | `.field`, `.input`, `.hint`, `.err` | Etiqueta arriba, ayuda y error debajo. Enlázalos con `aria-describedby`. |
| Aviso | `.callout`, `.info`, `.calm`, `.caution` | Una nota corta dentro de una página. |
| Tarjeta y KPI | `.card`, `.kpi` | Agrupar una idea. Un número siempre lleva etiqueta. |
| Retícula y pila | `.grid12`, `.stack` | Retícula de 12 columnas (`--grid-gap`: 20 px) y pila vertical de tarjetas (`--stack-gap`: 20 px). |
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
