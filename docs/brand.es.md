# Marca hireframe

La versión en vivo, con descargas, está en [design/brand/es/](https://joselblas.github.io/hireframe/design/brand/es/).

## La idea

Find a job. Keep your head. hireframe es un kit de búsqueda de empleo para diseñadores: hire más wireframe (contratar más boceto). La IA escribe, pero no es el titular. Lo más fuerte del producto es la privacidad, el contexto en texto plano y los números honestos; la IA sirve a eso.

## El nombre

- Se escribe **hireframe**, todo en minúscula, también al empezar una frase. Se dice "hire-frame".
- Es un juego de palabras de diseñador: hire (contratar) más wireframe. Los diseñadores lo pillan al momento, y es el mismo nombre que el repositorio, la web y las habilidades, así que solo hay una cosa que recordar y buscar.
- Nunca publiques el nombre solo. La primera vez en una página, un título o un post, añade qué es: "hireframe, the AI job search kit for designers" (en español: "hireframe, el kit de búsqueda de empleo con IA para diseñadores"). Los buscadores leen "hireframe" como "wireframe", y la descripción es lo que hace que te encuentren.
- El repositorio se llamó `jobops-kit` hasta noviembre de 2026, y el producto se llamó FaiND durante unos días. Los dos nombres quedan retirados. Los enlaces antiguos de GitHub redirigen. Las habilidades son `hireframe-start` y las demás (antes `jobops-` y luego `faind-`, renombradas el 18 de noviembre de 2026); quien tenga instaladas las antiguas las quita y añade las nuevas carpetas.

### Riesgo del nombre

Por qué no FaiND: una búsqueda el 13 de noviembre de 2026 encontró varios productos con el mismo nombre o casi (una app de IA llamada FAIND, dos productos Faind distintos y una empresa escrita exactamente FaiND), nadie lo escribiría así y algunos lectores de pantalla deletrean las palabras con mayúsculas en medio.

hireframe, comprobado el 18 de noviembre de 2026: los buscadores lo tratan como "wireframe", y el nombre más cercano fue Shireframe, una herramienta antigua de wireframes para programadores, no un producto de búsqueda de empleo. No he comprobado dominios, nombres en redes ni el registro de marcas de la UE (EUIPO). La mitigación es la regla de arriba: acompaña siempre el nombre de su descripción.

## Logotipo

La marca Hireframe y el nombre, dibujados como curvas para que se vean igual en todas partes. Cuatro esquinas de wireframe rectas sobre una retícula de 8 unidades, como los tiradores de una selección en una herramienta de diseño, encuadran un núcleo dorado cuadrado: hire más wireframe, y elegir lo que importa. Se redibujó en diciembre de 2026 a partir de la marca redondeada anterior, para que encaje con los agentes en pixel art y se vea nítida a 16 px. "hire" va en el color de acento. La letra es Poppins Medium, todo en minúscula. Elegida el 18 de noviembre de 2026 entre cinco propuestas en `design/brand/proposals/`; la marca pasó a esquinas rectas el 14 de diciembre de 2026.

- Sobre claro, el núcleo dorado va dentro de un anillo de acero profundo (`#2E5C72`), porque el dorado sobre bruma no llega a 3 a 1. Sobre oscuro y sobre tinta profunda, el núcleo va solo.

- Usa los archivos suministrados en `design/brand/assets/`. Versión clara sobre claro, oscura sobre oscuro.
- Espacio libre: tres veces el ancho del núcleo dorado. Ancho mínimo 96 px para el logotipo, 16 px para la marca sola.
- No lo reescribas, estires, contornees, le pongas sombras ni lo recolorees. No pongas "hire" en dorado ni el núcleo dorado sin anillo sobre fondo claro.

## Color

| Nombre | Valor | Uso |
|--------|-------|-----|
| Bruma | `#E1EBF0` | Superficie clara |
| Teal | `#A9CDD4` | Rellenos suaves, la marca sobre oscuro |
| Acero | `#477A91` | La marca y acentos secundarios sobre claro |
| Acero profundo | `#2E5C72` | Botones y enlaces sobre claro |
| Tinta | `#17313E` | Texto sobre claro |
| Dorado | `#D6AA58` | El núcleo de la marca, el punto, el color de acción en oscuro |
| Noche | `#0F2029` | Superficie oscura |

Contraste medido: dorado sobre blanco es 2,15 a 1, así que nunca se usa para texto pequeño sobre claro. Dorado sobre noche es 7,74 a 1. Acero profundo sobre blanco es 7,27 a 1. En el [design system](design-system.es.md) están todos los pares.

## Voz

Humor seco y columna estoica. Di el número, qué significa y una frase que valga la pena guardar. Nunca "no te preocupes". En Calma puedes elegir también un modo de punto de vista (estoico, ikigai, equilibrio vital y otros) o dejar que hireframe lo ajuste a tu semana.

- Suena a hireframe: "A rejection is mail. Not a verdict." "26 applications is a small sample. Treat every comparison as a hint, not a result."
- No suena a: "Don't worry, the right role is out there!" "Supercharge your career with AI."
- Palabras sencillas, frases cortas, sin exageraciones. Escribe para alguien que lee inglés como segunda lengua.

## Textos listos

Cada uno es cierto hoy. Ojo con las dos capas de privacidad: el panel y tus archivos son locales, y con un agente en la nube lo que lee lo procesa ese proveedor según los ajustes de tu cuenta (o usa `PRIVACY=local-only` para un modelo local). Mira [privacidad](privacy.es.md).

- **Lema:** Find a job. Keep your head.
- **Una línea:** hireframe es el kit de búsqueda de empleo con IA para diseñadores. Código abierto. Lleva un registro honesto, muestra tus probabilidades reales y mantiene tus archivos en tu ordenador.
- **Descripción corta:** hireframe, el kit de búsqueda de empleo con IA para diseñadores, se instala con un comando y funciona con Claude, Codex, Gemini o un modelo local. Sin código: todo es texto plano, el panel corre en local en `127.0.0.1` y tus archivos siguen siendo tuyos.
- **Bio (LinkedIn, X, GitHub):** hireframe: el kit de búsqueda de empleo con IA para diseñadores. Código abierto, compatible con cualquier IA o modelo local, hecho por un diseñador UX durante una búsqueda real. Números honestos, tus archivos en tu ordenador.
- **Descripción del repositorio:** The AI job search kit for designers. One-command local setup, honest numbers, gate-first screening, any AI including local models, and a dashboard on `127.0.0.1`.

## Recursos

En `design/brand/assets/`: tres logotipos con la marca (claro, oscuro, tinta profunda), tres sin ella, la marca para claro y para oscuro, un favicon que sigue el tema del sistema, un avatar de 512 px, una tarjeta para compartir de 1200 por 630 y un banner de LinkedIn de 1584 por 396.
