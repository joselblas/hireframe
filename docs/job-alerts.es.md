# Alertas de empleo por correo: LinkedIn, Indeed y más, gratis

Versión en inglés: [job-alerts.md](job-alerts.md).

LinkedIn, Indeed, InfoJobs y Tecnoempleo te piden iniciar sesión y bloquean las búsquedas automáticas. Pero todos mandan las ofertas nuevas por correo, gratis. hireframe lee esos correos, así que esos sitios entran en tu lista diaria sin plan de pago, sin agente y sin navegador.

## 1. Crea las alertas (una vez, unos 5 minutos)

| Sitio | Cómo |
|---|---|
| LinkedIn | Busca empleos con tu puesto y región, pon los filtros (remoto, últimas 24 horas) y activa **Crear alerta**, diaria, por correo |
| Indeed | Busca y pulsa **Recibir nuevas ofertas de esta búsqueda por email** |
| InfoJobs | Busca y pulsa **Crear alerta** |
| Tecnoempleo | **Alertas** en tu cuenta |

Haz dos o tres alertas, una por puesto. Mejor pocas y precisas que una muy amplia.

## 2. Exporta tu buzón a tu carpeta

hireframe lee una exportación del buzón en `mail-inbox/`, dentro de tu carpeta privada. No se envía nada a ningún sitio.

- **Apple Mail:** selecciona tu bandeja de entrada, luego **Buzón, Exportar buzón**, y elige `mail-inbox` en tu carpeta privada. Espera a que el nombre acabe en `.mbox` y no en `.partial.mbox`.
- **Thunderbird:** con el complemento ImportExportTools NG, botón derecho en la bandeja, **Exportar carpeta**, como mbox, en `mail-inbox`.
- **Gmail:** Google Takeout da un archivo mbox, pero tarda. Más fácil: añade tu cuenta de Gmail a Apple Mail o Thunderbird y exporta desde ahí.

Exporta una o dos veces por semana. La misma exportación te trae también rechazos y respuestas (ver [setup.es.md](setup.es.md)).

## 3. Activa la fuente

`sources.csv` necesita esta línea (las instalaciones nuevas ya la tienen):

```
yes,mail-alerts,Job alert emails,mail-inbox,LinkedIn, Indeed, InfoJobs and Tecnoempleo alerts
```

La siguiente ejecución diaria lee las alertas de los últimos 14 días, quita lo que ya está en tu historial y aplica tus reglas a cada oferta.

## Qué lee, sin exagerar

- **LinkedIn:** puesto, empresa y lugar de la alerta. Probado con alertas reales. Para hasta 10 ofertas al día lee además la página pública de la oferta, así que las reglas de remoto, región e idioma se aplican a la descripción completa. LinkedIn limita estas consultas; cuando se niega, el resto quedan como `unclear` hasta que las abras.
- **Indeed, InfoJobs, Tecnoempleo:** los enlaces y títulos de las ofertas del correo. Hecho lo mejor posible, todavía sin probar con alertas reales de estos sitios. Revisa los primeros resultados y cuéntanos qué falta.
- Una oferta de alerta sin descripción queda como `unclear`, nunca como `pass`. Ábrela antes de decidir.

Compruébalo tú: `python3 scripts/alerts.py --mbox ~/hireframe-private/mail-inbox`
