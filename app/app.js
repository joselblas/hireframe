/* hireframe dashboard. No dependencies, no network. Reads tracker.csv in the browser. */
(function () {
  "use strict";

  var DIMS = ["domain", "skill", "level", "evidence", "terms"];
  var MILESTONES = ["reached_response", "date_responded", "reached_interview", "date_interview", "reached_offer", "date_offer"];
  var EXTRA = ["cv_version", "portfolio_lead", "dream", "dream_why"].concat(MILESTONES);
  var APP_META = { version: "", date: "2026-12-30" };
  var DIM_KEY = { domain: "dim.domain", skill: "dim.skill", level: "dim.level", evidence: "dim.evidence", terms: "dim.terms" };
  var OUTCOMES = ["", "rejected", "rejected-auto", "interview", "offer", "withdrawn", "no-response"];
  var STATUSES = ["new", "found", "shortlisted", "tailored", "applied", "interview", "offer", "withdrawn", "gated", "skipped", "closed"];
  var SOURCES = ["linkedin", "job-board", "company-site", "indeed", "email", "recruiter", "referral", "other"];

  /* ---------- Language ---------- */
  var I = {
    "nav.overview": ["Overview", "Resumen"], "nav.tracker": ["Tracker", "Seguimiento"], "nav.log": ["Log an update", "Registrar novedad"],
    "nav.settings": ["Settings", "Ajustes"], "title.settings": ["Settings.", "Ajustes."],
    "nav.onboarding": ["Setup", "Configuración"], "title.onboarding": ["Welcome to Hireframe.", "Bienvenido a Hireframe."],
    "nav.proof": ["Proof", "Pruebas"], "title.proof": ["What a recruiter can see.", "Lo que ve un reclutador."],
    "btn.more": ["More", "Más"], "welcome.k": ["New here?", "¿Primera vez?"], "welcome.t": ["Set up your own search in about 15 minutes.", "Prepara tu propia búsqueda en unos 15 minutos."], "welcome.s": ["You are looking at sample data. Setup is a short chat with Claude, and your files stay on your computer.", "Estás viendo datos de ejemplo. La configuración es una conversación corta con Claude, y tus archivos se quedan en tu ordenador."], "welcome.go": ["Open the setup guide", "Abrir la guía de instalación"], "welcome.no": ["Dismiss", "Descartar"], "src.read": ["{a} applied, {h} heard back, {i} interview or better", "{a} enviadas, {h} con respuesta, {i} entrevista o más"], "proof.empty": ["Nothing loaded yet. Try the sample data to see how it works, or load your own files.", "Aún no hay nada cargado. Prueba los datos de ejemplo para ver cómo funciona, o carga tus propios archivos."], "proof.intro": ["The evidence behind your CV and portfolio, read from your own files. Nothing leaves your browser, and nothing here is saved except your ticks.", "La evidencia detrás de tu CV y tu portafolio, leída de tus propios archivos. Nada sale de tu navegador, y aquí solo se guardan tus marcas."],
    "proof.of": ["{n} of {t}", "{n} de {t}"], "proof.k": ["Proof", "Pruebas"], "proof.sub": ["Six things a recruiter can find without asking you.", "Seis cosas que un reclutador puede encontrar sin preguntarte."],
    "pr.mark": ["Mark done", "Marcar hecho"], "pr.done": ["Done", "Hecho"], "pr.pos": ["Positioning sentence written", "Frase de posicionamiento escrita"], "pr.sig": ["Six-second signal check done", "Prueba de los seis segundos hecha"], "pr.fmt": ["Portfolio format chosen", "Formato de portafolio elegido"],
    "pr.cases": ["Case studies ready", "Casos de estudio listos"], "pr.plants": ["Hooks placed on a confirmed fact", "Ganchos colocados sobre un hecho confirmado"], "pr.stories": ["A story ready for each placed hook", "Una historia lista para cada gancho colocado"],
    "pr.fmt.none": ["Choose one", "Elige uno"], "pr.fmt.web": ["Own website", "Web propia"], "pr.fmt.design": ["Figma, Canva or slides", "Figma, Canva o diapositivas"], "pr.fmt.pdf": ["PDF", "PDF"], "pr.fmt.platform": ["Notion, Read.cv, Behance or LinkedIn", "Notion, Read.cv, Behance o LinkedIn"], "pr.fmt.nowhere": ["Nowhere yet", "Todavía en ningún sitio"],
    "pr.needhooks": ["Load hooks.csv to check this.", "Carga hooks.csv para comprobarlo."], "pr.more": ["more", "más"], "pr.less": ["fewer", "menos"],
    "vault.k": ["Career vault", "Archivo de carrera"], "vault.sub": ["How solid the facts behind your CV are.", "Lo sólidas que son las bases de tu CV."], "vault.none": ["Load career-vault.md to see how solid your evidence is.", "Carga career-vault.md para ver lo sólida que es tu evidencia."],
    "g.M": ["Measured", "Medido"], "g.R": ["Remembered", "Recordado"], "g.E": ["Estimated", "Estimado"], "g.Q": ["Open question", "Pregunta abierta"], "vault.parked": ["{n} parked", "{n} aparcados"],
    "vault.unlock": ["Unlock first", "Desbloquea primero"], "vault.unlock.sub": ["High-relevance facts that are still estimates or open questions. One answer each upgrades them.", "Hechos de alta relevancia que aún son estimaciones o preguntas. Una respuesta para cada uno los mejora."], "vault.allgood": ["Nothing to unlock. Every high-relevance fact is measured or remembered.", "Nada que desbloquear. Todo hecho de alta relevancia está medido o recordado."],
    "led.k": ["Hook ledger", "Registro de ganchos"], "led.sub": ["True details that make a recruiter ask. Each points to a fact.", "Detalles ciertos que hacen que un reclutador pregunte. Cada uno apunta a un hecho."], "led.none": ["Load hooks.csv to see your hooks.", "Carga hooks.csv para ver tus ganchos."],
    "led.sum": ["{p} placed, {c} to look at.", "{p} colocados, {c} por revisar."], "led.th.h": ["Hook", "Gancho"], "led.th.k": ["Kind", "Tipo"], "led.th.a": ["Fact", "Hecho"], "led.th.g": ["Grade", "Grado"], "led.th.s": ["Strength", "Fuerza"], "led.th.p": ["Placed in", "Colocado en"], "led.th.st": ["Status", "Estado"], "led.th.c": ["Check", "Revisión"], "led.ok": ["Fine", "Bien"],
    "w.eq": ["Placed on an unconfirmed fact", "Colocado sobre un hecho sin confirmar"], "w.low": ["Strength under 4", "Fuerza menor de 4"], "w.story": ["No story yet", "Aún sin historia"], "w.missing": ["Fact not in the vault", "Hecho no está en el archivo"], "w.grade": ["Grade differs from the vault", "El grado difiere del archivo"], "w.cap": ["More than 3 plants in one place", "Más de 3 plantas en un mismo sitio"],
    "btn.hooks": ["Load hooks.csv", "Cargar hooks.csv"], "btn.vault": ["Load career-vault.md", "Cargar career-vault.md"], "btn.psample": ["Sample data", "Datos de ejemplo"],
    "nav.steady": ["Steady", "Calma"], "nav.review": ["Weekly review", "Revisión semanal"], "title.review": ["Weekly review.", "Revisión semanal."],
    "rev.lede": ["Five calm minutes, once a week. See the week, tidy what is waiting, name one thing that went well, and pick a focus.", "Cinco minutos de calma, una vez por semana. Mira la semana, ordena lo que espera, nombra algo que fue bien y elige un enfoque."],
    "rev.start": ["Start the review", "Empezar la revisión"], "rev.last": ["Last review: {d}. Focus: {f}.", "Última revisión: {d}. Enfoque: {f}."],
    "rev.q1": ["This week", "Esta semana"], "rev.h1": ["The last seven days, against the seven before.", "Los últimos siete días, frente a los siete anteriores."],
    "rev.applied": ["Applications sent", "Candidaturas enviadas"], "rev.replies": ["Replies received", "Respuestas recibidas"], "rev.rej": ["Rejections", "Rechazos"], "rev.int": ["Interviews or offers", "Entrevistas u ofertas"], "rev.prev": ["last week {n}", "semana pasada {n}"],
    "rev.wit0": ["A quiet week. Quiet is data too. Pick one small thing for next week.", "Una semana tranquila. Lo tranquilo también es un dato. Elige una cosa pequeña para la próxima."],
    "rev.wit1": ["{a} sent, {r} answered. Replies lag by weeks, so this week's replies are mostly last month's work.", "{a} enviadas, {r} con respuesta. Las respuestas llegan con semanas de retraso, así que las de esta semana son sobre todo trabajo del mes pasado."],
    "rev.q2": ["Still waiting", "Siguen en espera"], "rev.h2": ["Anything waiting 30 days or more can be closed as no reply. You can always reopen it in the tracker.", "Lo que lleva 30 días o más en espera puede cerrarse como sin respuesta. Siempre puedes reabrirlo en el seguimiento."],
    "rev.fresh": ["{n} are under two weeks old. Nothing to do about those.", "{n} llevan menos de dos semanas. Con esas no hay nada que hacer."], "rev.midn": ["{n} are two to four weeks old. Still normal.", "{n} llevan de dos a cuatro semanas. Aún es normal."],
    "rev.close": ["Mark as no reply", "Marcar sin respuesta"], "rev.none30": ["Nothing waiting 30 days or more.", "Nada esperando 30 días o más."], "rev.closed": ["Closed as no reply.", "Cerrada como sin respuesta."],
    "rev.q3": ["One thing you did well this week?", "¿Una cosa que hiciste bien esta semana?"], "rev.h3": ["Optional. Small counts. Saved in this browser only, and it will show in Steady.", "Opcional. Lo pequeño cuenta. Se guarda solo en este navegador y aparecerá en Calma."],
    "rev.q4": ["What is the focus for next week?", "¿Cuál es el enfoque de la próxima semana?"],
    "rev.f.apply": ["Send new applications", "Enviar candidaturas nuevas"], "rev.f.apply.d": ["A few good ones beat many fast ones.", "Pocas buenas valen más que muchas rápidas."],
    "rev.f.follow": ["Follow up on old ones", "Retomar las antiguas"], "rev.f.follow.d": ["A short, plain note is enough.", "Una nota corta y sencilla basta."],
    "rev.f.craft": ["Improve the CV and portfolio", "Mejorar el CV y el portafolio"], "rev.f.craft.d": ["Sharper material helps every application after.", "Un material más afinado ayuda a todas las candidaturas siguientes."],
    "rev.f.rest": ["Rest", "Descansar"], "rev.f.rest.d": ["A search needs a person who can keep going.", "Una búsqueda necesita a alguien que pueda seguir."],
    "rev.done": ["Review done.", "Revisión hecha."], "rev.next": ["Next week: {f}.", "Próxima semana: {f}."],
    "rev.line.apply": ["New applications. Choose the ones you would be glad to get.", "Candidaturas nuevas. Elige las que te alegraría conseguir."], "rev.line.follow": ["Follow-ups. Be brief, be kind, ask one question.", "Seguimientos. Sé breve, amable y haz una sola pregunta."],
    "rev.line.craft": ["The CV and portfolio. You will reuse the work every time.", "El CV y el portafolio. Reutilizarás ese trabajo cada vez."], "rev.line.rest": ["Rest. The search will still be here, and so will you.", "Descanso. La búsqueda seguirá aquí, y tú también."],
    "rev.wins": ["Your wins", "Tus logros"], "rev.wins.none": ["Wins from your weekly reviews will appear here.", "Los logros de tus revisiones semanales aparecerán aquí."],
    "nav.design": ["Design and story", "Diseño e historia"], "grp.about": ["About", "Acerca de"], "nav.inbox": ["Proposed updates", "Cambios propuestos"], "title.inbox": ["Proposed updates.", "Cambios propuestos."],
    "inbox.lede": ["An agent reads your email and proposes changes with the evidence. You decide each one. Nothing changes until you accept.", "Un agente lee tu correo y propone cambios con la evidencia. Tú decides cada uno. Nada cambia hasta que aceptes."],
    "inbox.load": ["Load proposals.csv", "Cargar proposals.csv"], "inbox.sample": ["Sample proposals", "Propuestas de ejemplo"], "inbox.acceptall": ["Accept all matched", "Aceptar todas las coincidentes"],
    "inbox.accept": ["Accept", "Aceptar"], "inbox.skip": ["Skip", "Omitir"], "inbox.pending": ["{n} waiting for you", "{n} esperando tu decisión"], "inbox.empty": ["Nothing to review. Load a proposals file, or try the sample.", "Nada que revisar. Carga un archivo de propuestas o prueba el ejemplo."],
    "inbox.accepted": ["Accepted", "Aceptada"], "inbox.skipped": ["Skipped", "Omitida"], "inbox.nomatch": ["No matching application in the tracker. Skip it, or add it with Log an update.", "No hay candidatura coincidente en el seguimiento. Omítela o añádela con Registrar novedad."],
    "inbox.newapp": ["New application", "Candidatura nueva"], "inbox.change": ["Change", "Cambio"], "inbox.evidence": ["Evidence", "Evidencia"], "inbox.from": ["from", "desde"], "inbox.guess": ["Closest match, check the role.", "Coincidencia más cercana, comprueba el puesto."],
    "inbox.fit": ["Fit profile", "Perfil de encaje"], "inbox.fitavg": ["average {a}", "media {a}"], "inbox.fitnow": ["current score {s}", "puntuación actual {s}"], "inbox.fitrep": ["Replaces the current profile.", "Sustituye al perfil actual."], "inbox.fitwhy": ["Why these ratings", "Por qué estas puntuaciones"], "inbox.fitbad": ["Ratings must be five numbers from 1 to 5.", "Las puntuaciones deben ser cinco números del 1 al 5."],
    "inbox.done": ["{a} accepted, {s} skipped.", "{a} aceptadas, {s} omitidas."], "nav.scout": ["Scout", "Buscar ofertas"], "nav.craft": ["CV and portfolio", "CV y portafolio"],
    "nav.apply": ["Apply", "Candidaturas"], "nav.prepare": ["Interview prep", "Preparar entrevistas"],
    "nav.followups": ["Follow-ups", "Retomar contacto"], "title.followups": ["Follow up, calmly.", "Retomar contacto, con calma."],
    "fu.intro": ["Applications with no reply after three weeks. A short note is normal and often useful. Nothing is sent from here: copy the draft and send it yourself.", "Candidaturas sin respuesta pasadas tres semanas. Una nota corta es normal y a menudo útil. Desde aquí no se envía nada: copia el borrador y envíalo tú."],
    "fu.none": ["Nothing has waited 21 days or more. Good.", "Nada lleva esperando 21 días o más. Bien."],
    "fu.days": ["days", "días"], "fu.draft": ["Draft a note", "Redactar nota"], "fu.hide": ["Hide", "Ocultar"],
    "fu.lang": ["Language", "Idioma"], "fu.tone": ["Tone", "Tono"], "fu.t.check": ["Check in", "Preguntar"], "fu.t.close": ["Close the loop", "Cerrar el tema"],
    "fu.name": ["Your name", "Tu nombre"], "fu.link": ["Portfolio link (optional)", "Enlace al portafolio (opcional)"],
    "fb.draft": ["Draft a feedback request", "Redactar una petición de comentarios"], "fb.hide": ["Hide the draft", "Ocultar el borrador"], "fb.learn": ["Note what I learned", "Anotar lo que he aprendido"], "fb.note": ["Replies are rare, and that is normal. A short, polite ask costs nothing and you can skip it.", "Las respuestas son raras, y es normal. Una petición breve y amable no cuesta nada y puedes saltártela."], "fb.auto": ["This looks like a filter, so there is probably nobody to ask.", "Parece un filtro, así que probablemente no hay nadie a quien preguntar."], "fu.copy": ["Copy draft", "Copiar borrador"], "fu.copied": ["Copied. Paste it into your own email or message.", "Copiado. Pégalo en tu propio correo o mensaje."],
    "fu.sent": ["Mark as sent", "Marcar como enviado"], "fu.noreply": ["Close as no reply", "Cerrar sin respuesta"],
    "fu.marked": ["Noted in the tracker.", "Anotado en el seguimiento."],
    "fu.ago": ["Followed up {n} days ago", "Seguimiento hace {n} días"], "fu.agotoday": ["Followed up today", "Seguimiento hoy"],
    "fu.wit": ["Silence is usually a queue, not a verdict.", "El silencio suele ser una cola, no un veredicto."],
    "fu.draftlabel": ["Draft (edit freely)", "Borrador (edítalo)"], "fu.ph.name": ["[Your name]", "[Tu nombre]"],
    "fu.link.line": ["Portfolio: ", "Portafolio: "],
    "grp.work": ["Your search", "Tu búsqueda"], "grp.soon": ["Coming", "Próximamente"],
    "tag.soon": ["Soon", "Pronto"], "tag.preview": ["Preview", "Avance"],
    "title.overview": ["The search, in numbers.", "La búsqueda, en números."], "title.tracker": ["Every listing.", "Cada oferta."],
    "title.log": ["Log an update.", "Registra una novedad."], "title.steady": ["Keep a clear head.", "Cabeza clara."],
    "title.scout": ["Scout.", "Buscar ofertas."], "title.craft": ["Tune your CV and portfolio.", "Afina tu CV y tu portafolio."],
    "craft.intro": ["Tag each application with the CV and portfolio lead you used, then see what gets replies. Small numbers are hints, not findings.", "Etiqueta cada candidatura con el CV y el portafolio que usaste y mira qué recibe respuesta. Los números pequeños son pistas, no conclusiones."],
    "craft.by": ["Compare by", "Comparar por"], "craft.by.cv": ["CV version", "Versión del CV"], "craft.by.pf": ["Portfolio lead", "Portafolio principal"],
    "craft.th.v": ["Version", "Versión"], "craft.th.n": ["Applied", "Enviadas"], "craft.th.r": ["Replies", "Respuestas"], "craft.th.w": ["Too recent", "Muy recientes"], "craft.th.i": ["Interviews", "Entrevistas"], "craft.th.rate": ["Reply rate", "Tasa de respuesta"],
    "craft.few": ["Too few to compare", "Muy pocas para comparar"], "craft.range": ["likely {a} to {b}", "probable {a} a {b}"],
    "craft.untagged": ["{n} applications have no value here. Add it in the tracker editor.", "{n} candidaturas no tienen valor aquí. Añádelo en el editor del seguimiento."],
    "craft.none": ["Nothing is tagged yet. Open any applied listing in the Tracker and fill in CV version, for example cv-2026-11-systems. After about ten applications per version, this table starts to say something.", "Aún no hay nada etiquetado. Abre cualquier oferta enviada en el Seguimiento y rellena la versión del CV, por ejemplo cv-2026-11-systems. Con unas diez candidaturas por versión, esta tabla empieza a decir algo."],
    "craft.caveat": ["Applications under 21 days old with no reply are left out of the rate, because silence is not an answer yet. Under about 30 applications per version, treat differences as hints. A reply is any answer that is not silence, so it includes rejections.", "Las candidaturas de menos de 21 días sin respuesta se dejan fuera de la tasa, porque el silencio aún no es una respuesta. Con menos de unas 30 candidaturas por versión, trata las diferencias como pistas. Una respuesta es cualquier contestación que no sea silencio, así que incluye rechazos."],
    "craft.ask": ["Ask Claude", "Pregunta a Claude"], "craft.ask.s": ["Copy a prompt, paste it into your Job search Project. It uses the hireframe-craft skill and proposes. It never edits your files.", "Copia un prompt y pégalo en tu Proyecto de búsqueda. Usa la skill hireframe-craft y propone. Nunca edita tus archivos."],
    "craft.p.cv": ["Audit my CV", "Auditar mi CV"], "craft.p.pf": ["Audit my portfolio", "Auditar mi portafolio"], "craft.p.tune": ["Tune for a listing", "Afinar para una oferta"],
    "craft.p.pick": ["Listing", "Oferta"], "craft.p.nopick": ["Choose a listing", "Elige una oferta"], "craft.copy": ["Copy prompt", "Copiar prompt"], "craft.copied": ["Copied. Paste it into your Project.", "Copiado. Pégalo en tu Proyecto."],
    "craft.t.cv": ["Use hireframe-craft. Audit my master CV against career-context.md. Rank the fixes as must, should and nice, and name the line each one applies to. Do not change my files. If a fact is missing, ask me.", "Usa hireframe-craft. Audita mi CV maestro contra career-context.md. Ordena los arreglos en obligatorios, recomendables y opcionales, e indica a qué línea afecta cada uno. No cambies mis archivos. Si falta un dato, pregúntame."],
    "craft.t.pf": ["Use hireframe-craft. Audit my portfolio the way a hiring manager skims it. Tell me which three or four case studies to lead with for my target roles, what to cut, and what each case study is missing. Do not invent projects.", "Usa hireframe-craft. Audita mi portafolio como lo hojea quien contrata. Dime con qué tres o cuatro casos de estudio abrir para mis roles objetivo, qué quitar y qué le falta a cada uno. No inventes proyectos."],
    "craft.t.tune": ["Use hireframe-craft. Tune my CV and portfolio for {co}, {role}. Give me the requirements table with evidence or GAP, the two case studies to lead with, one true headline for this role, what to leave out, and your open questions. Then wait for my approval.", "Usa hireframe-craft. Afina mi CV y mi portafolio para {co}, {role}. Dame la tabla de requisitos con evidencia o GAP, los dos casos de estudio con los que abrir, un titular veraz para este rol, qué dejar fuera y tus preguntas abiertas. Después espera mi aprobación."],
   
    "title.apply": ["Apply.", "Candidaturas."], "title.prepare": ["Interview prep.", "Entrevistas."],
    "meta.listings": ["listings", "ofertas"], "meta.asof": ["as of", "a fecha"], "meta.unsaved": ["unsaved changes", "cambios sin guardar"], "meta.saved": ["saved to file", "guardado en el archivo"], "meta.copy": ["copy in this page, not saved to the file", "copia en esta página, sin guardar en el archivo"], "toast.loaded": ["Loaded {f}: {n} listings. Edits stay in this page: use Download CSV to keep them, or Connect folder to save straight to the file.", "Cargado {f}: {n} ofertas. Los cambios se quedan en esta página: usa Descargar CSV para conservarlos, o Conectar carpeta para guardarlos en el archivo."],
    "btn.open": ["Open and edit", "Abrir y editar"], "btn.load": ["Load tracker.csv", "Cargar tracker.csv"], "btn.download": ["Download CSV", "Descargar CSV"],
    "btn.sample": ["Sample data", "Datos de ejemplo"], "btn.add": ["Add listing", "Añadir oferta"], "btn.edit": ["Edit", "Editar"],
    "btn.cancel": ["Cancel", "Cancelar"], "btn.save": ["Save", "Guardar"], "btn.back": ["Back", "Atrás"], "btn.continue": ["Continue", "Continuar"], "btn.skip": ["Skip", "Omitir"],
    "btn.another": ["Log another", "Registrar otra"], "btn.totracker": ["Go to tracker", "Ir al seguimiento"], "btn.close": ["Close", "Cerrar"],
    "foot": ["hireframe sends nothing. Your files stay on this computer. Gates first, then fit. Small samples stay small.", "hireframe no envía nada. Tus archivos se quedan en este ordenador. Primero los filtros, luego el encaje. Las muestras pequeñas siguen siendo pequeñas."],
    "kpi.logged": ["Logged", "Registradas"], "kpi.gated": ["Stopped at a gate", "Frenadas en un filtro"], "kpi.applied": ["Applied", "Enviadas"], "kpi.heard": ["Heard back", "Con respuesta"], "kpi.inter": ["Interview or better", "Entrevista o más"],
    "card.funnel": ["Funnel", "Embudo"], "card.funnel.s": ["Where the effort goes, and where it stops.", "Dónde va el esfuerzo y dónde se detiene."],
    "f.logged": ["Logged", "Registradas"], "f.passed": ["Passed gates", "Pasan filtros"], "f.applied": ["Applied", "Enviadas"], "f.heard": ["Heard back", "Con respuesta"], "f.inter": ["Interview or better", "Entrevista o más"],
    "f.prev": ["of previous", "del anterior"],
    "caveat.small": ["Only {n} applications. Treat every comparison as a hint, not a result.", "Solo {n} candidaturas. Trata cada comparación como una pista, no como un resultado."],
    "caveat.mid": ["Buckets under about 30 applications are still noisy. Read with care.", "Los grupos de menos de 30 candidaturas aún tienen mucho ruido. Léelos con cuidado."],
    "card.fit": ["Fit", "Encaje"], "card.fit.s": ["Pick an opportunity to see how your evidence matches it.", "Elige una oportunidad para ver cómo encaja tu experiencia."],
    "fit.none": ["No scored listings yet.", "Aún no hay ofertas puntuadas."], "fit.select": ["Select an opportunity.", "Selecciona una oportunidad."],
    "fit.overall": ["overall {s} / 5", "total {s} / 5"], "fit.unscored": ["unscored", "sin puntuar"],
    "fit.nodims": ["No fit profile for this row yet. Use Edit and rate the five dimensions, 1 to 5.", "Esta fila aún no tiene perfil de encaje. Usa Editar y puntúa las cinco dimensiones del 1 al 5."],
    "dim.domain": ["Domain", "Ámbito"], "dim.skill": ["Skills", "Habilidades"], "dim.level": ["Level", "Nivel"], "dim.evidence": ["Evidence", "Evidencia"], "dim.terms": ["Terms", "Condiciones"],
    "card.swarm": ["Score against outcome", "Puntuación y resultado"], "card.swarm.s": ["Does the fit score predict anything? Each dot is one application.", "¿Predice algo la puntuación? Cada punto es una candidatura."],
    "swarm.none": ["No scored applications yet.", "Aún no hay candidaturas puntuadas."], "swarm.rec": ["Recommend", "Recomendado"],
    "lg.int": ["Interview or better", "Entrevista o más"], "lg.rej": ["Closed", "Cerrada"], "lg.wait": ["Waiting", "En espera"],
    "swarm.n": ["{n} scored applications. Too few to say the score predicts anything.", "{n} candidaturas puntuadas. Pocas para decir que la puntuación predice algo."],
    "swarm.n2": ["{n} scored applications. Read the pattern as a hint.", "{n} candidaturas puntuadas. Lee el patrón como una pista."],
    "card.gates": ["Gates", "Filtros"], "card.gates.s": ["Listings stopped before any CV work.", "Ofertas frenadas antes de tocar el CV."], "none": ["None logged.", "Nada registrado."],
    "card.sources": ["Sources", "Fuentes"], "card.sources.s": ["Applied / heard back / interview or better.", "Enviadas / con respuesta / entrevista o más."], "noapps": ["No applications yet.", "Aún no hay candidaturas."],
    "card.waiting": ["Waiting", "En espera"], "card.waiting.s": ["Applied, no outcome after two weeks or more.", "Enviadas, sin resultado tras dos semanas o más."],
    "wait.none": ["Nothing waiting 14 days or more.", "Nada esperando 14 días o más."], "wait.days": ["DAYS", "DÍAS"], "wait.follow": ["30+ follow up", "30+ seguimiento"],
    "st.waiting": ["Waiting", "En espera"], "st.interview": ["Interview", "Entrevista"], "st.offer": ["Offer", "Oferta"], "st.rejected": ["Closed", "Cerrada"], "st.auto": ["Closed, auto", "Cerrada, automático"],
    "st.withdrawn": ["Withdrawn", "Retirada"], "st.silent": ["No reply", "Sin respuesta"], "st.gated": ["Gated", "Filtrada"], "st.other": ["Logged", "Registrada"], "st.found": ["Found", "Encontrada"], "st.tailored": ["CV tailored", "CV adaptado"],
    "ch.all": ["All", "Todas"], "ch.applied": ["Applied", "Enviadas"], "ch.waiting": ["Waiting", "En espera"], "ch.interview": ["Interview", "Entrevista"], "ch.rejected": ["Closed", "Cerradas"], "ch.silent": ["No reply", "Sin respuesta"], "ch.gated": ["Gated", "Filtradas"],
    "th.found": ["Found", "Encontrada"], "th.company": ["Company", "Empresa"], "th.role": ["Role", "Puesto"], "th.source": ["Source", "Fuente"], "th.score": ["Score", "Puntuación"], "th.state": ["State", "Estado"],
    "search": ["Search company, role, note", "Buscar empresa, puesto, nota"], "count": ["{a} of {b} listings", "{a} de {b} ofertas"], "nomatch": ["No listings match.", "Ninguna oferta coincide."],
    "edit.new": ["New listing", "Nueva oferta"], "edit.newsub": ["Log a listing by hand.", "Registra una oferta a mano."], "edit.legend": ["Fit profile, 1 to 5 each. Leave all blank if unrated.", "Perfil de encaje, del 1 al 5. Déjalo en blanco si no lo has puntuado."],
    "none.yet": ["none yet", "ninguno aún"],
    "toast.saved": ["Saved to {f}", "Guardado en {f}"], "toast.pagecopy": ["Changed in this page only. Use Download CSV to keep it.", "Cambiado solo en esta página. Usa Descargar CSV para conservarlo."],
    "toast.fail": ["Could not save to the file: {e}. Use Download CSV instead.", "No se pudo guardar en el archivo: {e}. Usa Descargar CSV."], "toast.editing": ["Editing {f}. Changes save straight to this file.", "Editando {f}. Los cambios se guardan directamente en este archivo."],
    "toast.need": ["Please answer this one first.", "Responde a esta primero."],
    "log.lede": ["One question at a time. Pick what happened.", "Una pregunta cada vez. Elige qué ha pasado."],
    "flow.reply": ["A reply arrived", "Ha llegado una respuesta"], "flow.reply.d": ["Rejection, interview invite, offer or silence.", "Rechazo, invitación a entrevista, oferta o silencio."],
    "flow.apply": ["I applied to something", "He enviado una candidatura"], "flow.apply.d": ["Add a new application to the tracker.", "Añade una candidatura nueva al seguimiento."],
    "flow.interview": ["An interview happened", "He tenido una entrevista"], "flow.interview.d": ["Log the stage, the date and how it felt.", "Registra la fase, la fecha y cómo fue."],
    "step.of": ["Step {a} of {b}", "Paso {a} de {b}"], "step.review": ["Review", "Revisión"],
    "q.which": ["Which application?", "¿Qué candidatura?"], "h.which": ["Search by company or role. The ones still waiting come first.", "Busca por empresa o puesto. Primero las que siguen en espera."],
    "q.reply": ["What was the reply?", "¿Cuál fue la respuesta?"],
    "o.rejected": ["Rejected", "Rechazada"], "o.rejected.d": ["A person or a template said no.", "Una persona o una plantilla dijo que no."],
    "o.auto": ["Rejected within a day or two", "Rechazada en uno o dos días"], "o.auto.d": ["Probably a filter, not a reader.", "Probablemente un filtro, no una persona."],
    "o.interview": ["Interview invite", "Invitación a entrevista"], "o.interview.d": ["They want to talk.", "Quieren hablar."], "o.offer": ["Offer", "Oferta"], "o.offer.d": ["In writing or on a call.", "Por escrito o en llamada."],
    "o.silent": ["No reply, treat as closed", "Sin respuesta, darla por cerrada"], "o.silent.d": ["It has been long enough. Move on.", "Ha pasado tiempo suficiente. Sigue adelante."],
    "o.withdrawn": ["I withdrew", "Me retiré"], "o.withdrawn.d": ["You decided not to continue.", "Decidiste no continuar."],
    "q.when": ["When was it?", "¿Cuándo fue?"], "h.when": ["Today is filled in for you.", "Hoy viene rellenado."],
    "q.note": ["Anything worth remembering?", "¿Algo que merezca recordarse?"], "h.note": ["Optional. The reason they gave, pay, feedback, the person's name.", "Opcional. El motivo que dieron, el salario, comentarios, el nombre de la persona."],
    "q.company": ["Which company?", "¿Qué empresa?"], "q.role": ["Which role?", "¿Qué puesto?"], "q.source": ["Where did you find it?", "¿Dónde la encontraste?"],
    "q.applied": ["When did you apply?", "¿Cuándo la enviaste?"], "q.score": ["How strong is the fit, 1 to 5?", "¿Qué tan fuerte es el encaje, del 1 al 5?"], "h.score": ["Optional. Rate it honestly, you can change it later.", "Opcional. Puntúa con honestidad, puedes cambiarlo después."],
    "q.stage": ["Which stage?", "¿Qué fase?"], "stg.recruiter": ["Recruiter call", "Llamada con reclutador"], "stg.manager": ["Hiring manager", "Responsable de contratación"], "stg.exercise": ["Design exercise", "Ejercicio de diseño"], "stg.panel": ["Panel or team", "Panel o equipo"], "stg.final": ["Final round", "Ronda final"], "stg.other": ["Something else", "Otra"],
    "q.date.int": ["When was the interview?", "¿Cuándo fue la entrevista?"], "q.note.int": ["How did it go?", "¿Cómo fue?"], "h.note.int": ["Optional. What they asked, what landed, what you would change, what happens next.", "Opcional. Qué preguntaron, qué funcionó, qué cambiarías, qué sigue."],
    "r.application": ["Application", "Candidatura"], "r.reply": ["Reply", "Respuesta"], "r.date": ["Date", "Fecha"], "r.note": ["Note", "Nota"], "r.company": ["Company", "Empresa"], "r.role": ["Role", "Puesto"], "r.source": ["Source", "Fuente"], "r.score": ["Score", "Puntuación"], "r.stage": ["Stage", "Fase"],
    "done.title": ["Logged.", "Registrado."], "done.sub": ["The tracker is updated.", "El seguimiento está actualizado."],
    "steady.k": ["Steady", "Calma"], "steady.reject": ["Closed", "Cerrada"], "steady.days": ["{n} days after you applied", "{n} días después de enviar"], "steady.applied": ["Applied", "Enviada"], "steady.closedOn": ["Closed", "Cerrada"],
    "steady.big": ["A rejection is the usual result: about {p} in 100 applications.", "Un rechazo es lo habitual: unas {p} de cada 100 candidaturas."],
    "steady.body": ["{k} of {n} applications led to an interview so far. {co}, {role}.", "{k} de {n} candidaturas llegaron a entrevista hasta ahora. {co}, {role}."],
    "steady.hands": ["In your hands", "En tus manos"], "steady.hands.t": ["The next application, and the story you tell about this one.", "La próxima candidatura y la historia que cuentas sobre esta."],
    "steady.not": ["Not in your hands", "Fuera de tu alcance"], "steady.not.t": ["The other candidates, the budget, the inbox.", "Los demás candidatos, el presupuesto, la bandeja."],
    "steady.many": ["{n} rejections logged today. That is mail, not a trend. Close the inbox.", "Hoy has registrado {n} rechazos. Es correo, no una tendencia. Cierra la bandeja."],
    "wit": [["Mail, not a verdict.", "The inbox is not yours. The next application is.", "One more data point. Not one more opinion of you.", "You were never going to win every game. You are playing a lot of them."],
            ["Correo, no un veredicto.", "La bandeja no es tuya. La próxima candidatura sí.", "Un dato más. No una opinión más sobre ti.", "Nunca ibas a ganar todas las partidas. Estás jugando muchas."]],
    "wit.auto": ["Answered in under two days. That was a filter, not a reader.", "Respuesta en menos de dos días. Eso fue un filtro, no una persona."],
    "odds.k": ["Odds of an interview, per application", "Probabilidad de entrevista, por candidatura"], "odds.about": ["about {p} in 100", "unas {p} de cada 100"], "odds.none": ["none in {n} yet", "ninguna en {n} por ahora"],
    "odds.range": ["Range {a} to {b} percent. {n} applications is a small sample, so treat this as a hint. Quality still beats volume here.", "Rango de {a} a {b} por ciento. {n} candidaturas es una muestra pequeña, así que tómalo como una pista. Aquí la calidad sigue ganando al volumen."],
    "odds.range2": ["Range {a} to {b} percent, from {n} applications.", "Rango de {a} a {b} por ciento, con {n} candidaturas."],
    "odds.s": ["Your own history, in plain words.", "Tu propia historia, en palabras claras."],
    "pace.k": ["Today", "Hoy"], "pace.s": ["Pacing", "Ritmo"], "pace.msg0": ["Nothing sent today. Three is a good day. Fewer is fine too.", "Nada enviado hoy. Tres es un buen día. Menos también está bien."],
    "pace.msg": ["{a} of {l} applications today. One more is a good day.", "{a} de {l} candidaturas hoy. Una más es un buen día."],
    "pace.full": ["{a} applications today. That is a day's work. The rest can wait.", "{a} candidaturas hoy. Eso es una jornada. Lo demás puede esperar."],
    "pace.note": ["The limit is yours to set. The tool only reminds.", "El límite lo pones tú. La herramienta solo recuerda."],
    "last.none": ["No rejections logged yet. When one arrives, it will land here with the odds and one line to carry.", "Aún no hay rechazos registrados. Cuando llegue uno, aparecerá aquí con las probabilidades y una frase para llevarte."],
    "conf.k": ["Confidence bank", "Banco de confianza"], "conf.t": ["Your proven strengths, with the evidence behind each. They will appear here from your career record.", "Tus fortalezas probadas, con la evidencia detrás de cada una. Aparecerán aquí a partir de tu historial."],
    "soon.phase": ["Planned", "Previsto"], "soon.status": ["Works in Claude today", "Ya funciona en Claude"], "soon.dash": ["Dashboard version coming", "Versión en el panel próximamente"], "soon.try": ["Copy this into your Claude Project:", "Copia esto en tu Proyecto de Claude:"], "soon.copy": ["Copy prompt", "Copiar prompt"],
    "soon.p.scout": ["Scout today's listings and run the gates.", "Scout today's listings and run the gates."], "soon.p.apply": ["Tailor my CV for this listing, fact-check it, fill the form and stop before Submit. Listing link: ", "Tailor my CV for this listing, fact-check it, fill the form and stop before Submit. Listing link: "], "soon.p.prepare": ["Build my interview story bank from my career context and tracker, and prepare me for the next stage.", "Build my interview story bank from my career context and tracker, and prepare me for the next stage."],
    "soon.scout.l": ["Search for free, from new sources, or check a link.", "Busca libremente, desde nuevas fuentes o comprueba un enlace."],
    "soon.scout.b": [["Free search with the gates applied before you see a result.", "New sources added without touching code.", "Paste a link and get the fit, the gates and what is missing."], ["Búsqueda libre con los filtros aplicados antes de ver el resultado.", "Nuevas fuentes sin tocar código.", "Pega un enlace y obtén el encaje, los filtros y lo que falta."]],
    "soon.craft.l": ["Create and improve your CV and portfolio from facts you have confirmed.", "Crea y mejora tu CV y tu portafolio a partir de datos que has confirmado."],
    "soon.craft.b": [["A CV tailored per listing, fact-checked against your career record.", "A portfolio review that tells you what to cut and what to add.", "ATS readiness check and a clean export."], ["Un CV adaptado a cada oferta, contrastado con tu historial.", "Una revisión del portafolio que te dice qué quitar y qué añadir.", "Comprobación para sistemas ATS y una exportación limpia."]],
    "soon.apply.l": ["Prepare every application. You press the final button.", "Prepara cada candidatura. El botón final lo pulsas tú."],
    "soon.apply.b": [["Forms filled from your record, one at a time.", "Screening answers drafted from your own stories, shown to you before anything is sent.", "A stop before every final submit."], ["Formularios rellenados desde tu historial, de uno en uno.", "Respuestas de cribado redactadas con tus propias historias, que ves antes de enviar nada.", "Una pausa antes de cada envío final."]],
    "soon.prepare.l": ["Stories and practice built from your own record.", "Historias y práctica construidas desde tu propio historial."],
    "soon.prepare.b": [["A story bank: situation, action, result, and the claim each one proves.", "Practice questions for the stage you are about to face.", "A short debrief after each interview, saved to the tracker."], ["Un banco de historias: situación, acción, resultado y qué afirmación prueba cada una.", "Preguntas de práctica para la fase que vas a afrontar.", "Un breve repaso tras cada entrevista, guardado en el seguimiento."]]
  };
  var NAV = [
    ["", [["home", "live"], ["opportunities", "live"], ["craft", "live"], ["prepare", "live"]]],
    ["grp.more", [["workspace", "live"], ["dashboard", "live"], ["activity", "live"], ["steady", "live"]]]
  ];
  var PHASE = { scout: "5", craft: "3", apply: "4", prepare: "3" };


  var I2 = {
    "grp.workspace": ["Workspace", "Espacio"], "grp.work": ["Work", "Trabajo"], "grp.ops": ["Operations", "Operaciones"],
    "nav.home": ["Home", "Inicio"], "title.home": ["Nora", "Nora"], "grp.more": ["More", "Más"],
    "nav.dashboard": ["Numbers", "Números"], "title.dashboard": ["Search overview & actions.", "Resumen y próximas acciones."],
    "nav.workspace": ["Office and tracker", "Oficina y seguimiento"],
    "nav.board": ["Board", "Tablero"], "title.board": ["Pipeline board.", "Tablero del embudo."],
    "nav.opportunities": ["Jobs", "Ofertas"], "title.opportunities": ["Jobs.", "Ofertas."],
    "nav.prepare": ["Follow-ups", "Seguimientos"], "title.prepare": ["Interviews and follow-ups.", "Entrevistas y seguimientos."],
    "nav.activity": ["Activity", "Actividad"], "title.activity": ["Tasks, proposals, and log.", "Tareas, propuestas y registro."],
    "nav.today": ["Jobs", "Ofertas"], "title.today": ["Jobs.", "Ofertas."],
    "nav.office": ["Office", "Oficina"], "title.office": ["Your recruitment office.", "Tu oficina de selección."],
    "grp.daily": ["Daily", "Diario"], "grp.tools": ["Tools", "Herramientas"], "grp.app": ["App", "Aplicación"],
    "nav.about": ["About", "Acerca de"], "title.about": ["About Hireframe.", "Acerca de Hireframe."],
    "ws.switch": ["Workspace view", "Vista del espacio"],
    "off.open": ["Open full office", "Abrir oficina completa"],
    "off.room.h": ["Your recruitment team", "Tu equipo de selección"],
    "off.team.quiet": ["All quiet — no items need your review.", "Todo en calma — nada requiere tu revisión."],
    "off.team.one": ["1 item needs your review.", "1 elemento requiere tu revisión."],
    "off.team.many": ["{n} items need your review.", "{n} elementos requieren tu revisión."],
    "off.roster.h": ["Your five specialists", "Tus cinco especialistas"],
    "off.recent": ["Recent activity", "Actividad reciente"],
    "off.st.idle": ["Idle", "En espera"], "off.st.working": ["Working", "Trabajando"], "off.st.completed": ["Completed", "Completado"],
    "off.st.partial": ["Completed with warnings", "Completado con avisos"],
    "off.st.ready": ["Active", "Activo"], "off.st.waiting_approval": ["Needs approval", "Requiere aprobación"],
    "off.st.review_proposals": ["Review proposals", "Revisar propuestas"], "off.st.followup_due": ["Follow-up due", "Seguimiento pendiente"],
    "off.st.fact_check_failed": ["Fact-check failed", "Verificación fallida"],
    "off.st.interrupted": ["Interrupted", "Interrumpido"], "off.st.failed": ["Error", "Error"],
    "off.scout.working": ["Running job discovery or analysis.", "Ejecutando búsqueda o análisis de ofertas."],
    "off.scout.interrupted": ["A discovery or analysis task was interrupted.", "Una tarea de búsqueda o análisis se interrumpió."],
    "off.scout.top1": ["1 job shortlisted today", "1 oferta seleccionada hoy"],
    "off.scout.top": ["{n} jobs shortlisted today", "{n} ofertas seleccionadas hoy"],
    "off.scout.top_d": ["Gates checked first, then fit. Review before applying.", "Filtros comprobados primero, luego encaje. Revisa antes de enviar."],
    "off.scout.done_d": ["Latest discovery run finished cleanly.", "La última búsqueda terminó correctamente."],
    "off.scout.run": ["Run discovery", "Buscar ofertas"],
    "off.scout.idle": ["Standing by for discovery", "Listo para buscar ofertas"],
    "off.scout.idle_d": ["No active discovery or screening task right now.", "No hay ninguna búsqueda o cribado activo ahora mismo."],
    "off.milo.wait_d": ["CV draft passed fact-check and awaits your approval.", "El borrador de CV pasó la verificación y espera tu aprobación."],
    "off.milo.exp_d": ["Draft or profile changed since generation. Open Activity to inspect or regenerate.", "El borrador o tu perfil cambiaron tras generarse. Abre Actividad para revisar o regenerar."],
    "off.milo.fail_d": ["Fact-check flagged unverified claims. Draft withheld.", "La verificación detectó datos sin respaldo. Borrador retenido."],
    "off.milo.work_d": ["Tailoring CV and checking claims against your vault.", "Adaptando el CV y comprobando datos contra tu archivo."],
    "off.milo.int_d": ["CV preparation was interrupted and can be retried.", "La preparación del CV se interrumpió y puede reintentarse."],
    "off.milo.done_d": ["Latest CV draft completed and reviewed.", "El último borrador de CV se completó y revisó."],
    "off.milo.idle": ["Standing by for CV & vault work", "Listo para CV y portafolio"],
    "off.milo.idle_d": ["No CV draft is running or awaiting approval.", "Ningún borrador está en curso ni pendiente de aprobación."],
    "off.iris.pend1": ["1 proposed update", "1 propuesta pendiente"],
    "off.iris.pend": ["{n} proposed updates", "{n} propuestas pendientes"],
    "off.iris.pend_d": ["Email-derived updates waiting for your review. Nothing is applied automatically.", "Actualizaciones desde tu correo esperando revisión. Nada se aplica solo."],
    "off.iris.idle": ["Inbox clear", "Bandeja al día"],
    "off.iris.idle_d": ["No pending proposals from mail sweeps.", "Sin propuestas pendientes del correo."],
    "off.echo.off": ["Perspective off", "Perspectiva desactivada"],
    "off.echo.off_d": ["Enable a mode on Steady or Today to see one grounded line a day.", "Activa un modo en Calma o Hoy para ver una frase al día."],
    "off.echo.loading": ["Loading today's perspective line.", "Cargando la perspectiva de hoy."],
    "off.echo.ready_d": ["Providing grounded perspective matched to your search.", "Aportando perspectiva ajustada a tu búsqueda."],
    "off.piper.fu1": ["1 follow-up due", "1 seguimiento pendiente"],
    "off.piper.fu": ["{n} follow-ups due", "{n} seguimientos pendientes"],
    "off.piper.rem1": ["1 reminder due", "1 recordatorio pendiente"],
    "off.piper.rem": ["{n} reminders due", "{n} recordatorios pendientes"],
    "off.piper.tracked1": ["1 tracked application", "1 candidatura en seguimiento"],
    "off.piper.tracked": ["{n} tracked applications", "{n} candidaturas en seguimiento"],
    "off.piper.k.tracked": ["Tracked", "Seguimiento"],
    "off.piper.k.inter": ["Interviews", "Entrevistas"],
    "off.piper.k.fu": ["Follow-ups", "Seguimientos"],
    "off.piper.attn_d": ["Applications waiting 21+ days or scheduled reminders.", "Candidaturas con 21+ días sin respuesta o recordatorios."],
    "off.piper.idle": ["Pipeline on track", "Seguimiento al día"],
    "off.piper.idle_d": ["Review your funnel, probabilities, and weekly progress.", "Revisa tu embudo, probabilidades y progreso semanal."],
    "td.none": ["No daily run yet. After install it runs every morning on your computer and leaves up to five jobs here.", "Aún no hay ejecución diaria. Tras instalar, se ejecuta cada mañana en tu ordenador y deja aquí hasta cinco ofertas."],
    "td.cmd": ["To run it now:", "Para ejecutarla ahora:"], "td.sample": ["See a sample day", "Ver un día de ejemplo"],
    "td.setup2": ["Finish setup first: run hireframe start if you have an agent, or use Start with any chat below. Either one writes your facts and finds your sources.", "Primero termina la configuración: ejecuta hireframe start si tienes un agente, o usa Empieza con cualquier chat, aquí debajo. Cualquiera de los dos escribe tus datos y busca tus fuentes."],
    "td.setup": ["Finish setup first: run hireframe start. It writes your facts, audits your CV and portfolio, and finds your sources.", "Primero termina la configuración: ejecuta hireframe start. Escribe tus datos, revisa tu CV y portafolio y busca tus fuentes."],
    "td.meta": ["Run {d} · {m} · scorer {s} · {p}", "Ejecución {d} · {m} · puntuación {s} · {p}"],
    "td.local": ["files stay on this computer", "los archivos no salen de este ordenador"], "td.cloud": ["your agent's provider reads what it needs", "el proveedor de tu agente lee lo que necesita"],
    "td.top": ["Your top {n}", "Tus {n} mejores"], "td.top.s": ["Gates checked first, then fit. Review everything before you press Submit.", "Primero los filtros, luego el encaje. Revisa todo antes de pulsar Enviar."],
    "td.empty": ["No job passed the gates today. That is a result, not a failure: nothing weak was added to fill the list.", "Hoy ninguna oferta ha pasado los filtros. Es un resultado, no un fallo: no se ha añadido nada flojo para rellenar."],
    "ch.ob.t": ["Start with any chat", "Empieza con cualquier chat"],
    "ch.ob.s": ["No agent needed. Works with ChatGPT, Gemini or Claude, free plans included.", "Sin agente. Funciona con ChatGPT, Gemini o Claude, también en sus planes gratis."],
    "ch.ob.priv": ["This step shares your CV with the chat you choose. Check its data settings, especially on free plans.", "Este paso comparte tu CV con el chat que elijas. Revisa su configuración de datos, sobre todo en los planes gratis."],
    "td.h.jobs": ["{n} ready to send today.", "{n} para enviar hoy."],
    "td.h.none": ["No jobs yet today.", "Aún no hay ofertas hoy."],
    "td.h.fu": ["{n} follow-ups waiting.", "{n} seguimientos pendientes."],
    "td.h.fu1": ["1 follow-up waiting.", "1 seguimiento pendiente."],
    "td.fu.title": ["Follow-ups due", "Seguimientos pendientes"],
    "td.fu.sub": ["Waiting 21 days or more.", "En espera 21 días o más."],
    "td.fu.all": ["See all {n}", "Ver los {n}"],
    "td.fu.none": ["No follow-ups due today.", "Sin seguimientos pendientes hoy."],
    "pv.hide": ["Hide", "Ocultar"],
    "pv.show": ["Show", "Mostrar"],
    "craft.rebuild": ["Rebuild from a chat", "Reconstruir desde un chat"],
    "ch.ob.1": ["1. Copy this text and paste it into a new chat. Add your CV when the chat asks.", "1. Copia este texto y pégalo en un chat nuevo. Añade tu CV cuando el chat te lo pida."],
    "ch.ob.2": ["2. Answer its questions. When it gives you the three files, copy its whole answer and paste it here.", "2. Responde a sus preguntas. Cuando te dé los tres archivos, copia su respuesta entera y pégala aquí."],
    "ch.copy": ["Copy text for the chat", "Copiar texto para el chat"], "ch.paste": ["Chat answer", "Respuesta del chat"],
    "ch.check": ["Check the answer", "Revisar la respuesta"], "ch.save": ["Save my files", "Guardar mis archivos"],
    "ch.review": ["Read each file. Fix anything that is wrong right here, then save. Nothing is saved until you press Save.", "Lee cada archivo. Corrige aquí lo que esté mal y luego guarda. No se guarda nada hasta que pulses Guardar."],
    "ch.none": ["No files found in the answer. Paste the chat's whole answer, with the === lines.", "No hay archivos en la respuesta. Pega la respuesta entera del chat, con las líneas ===."],
    "ch.saved": ["Saved: {f}. Sources added: {n}. Earlier versions were kept as backups.", "Guardado: {f}. Fuentes añadidas: {n}. Las versiones anteriores quedan como copia."],
    "ch.job": ["Copy for chat", "Copiar para el chat"], "ch.jobpaste": ["Paste the chat's answer", "Pegar la respuesta del chat"],
    "ch.jobhint": ["Paste the chat's whole answer. hireframe saves the headline, summary and answers in cv/ and runs the fact check.", "Pega la respuesta entera del chat. hireframe guarda el titular, el resumen y las respuestas en cv/ y pasa el control de datos."],
    "ch.jobsave": ["Save and check", "Guardar y comprobar"],
    "ch.jobok": ["Saved {cv} and {a}. Fact check: nothing unsupported. Read it before you send.", "Guardado {cv} y {a}. Control de datos: nada sin respaldo. Léelo antes de enviar."],
    "ch.jobflag": ["Saved {cv}. The fact check flagged these, fix them before you use it:", "Guardado {cv}. El control de datos marca esto, corrígelo antes de usarlo:"],
    "ch.copied": ["Copied. Paste it into your chat.", "Copiado. Pégalo en tu chat."], "ch.err": ["Could not do that: {e}", "No se ha podido: {e}"],
    "src.t": ["Any other source I should check?", "¿Alguna otra fuente que deba revisar?"],
    "src.s": ["A job board, a company careers page, a newsletter feed. Paste the link.", "Un portal de empleo, la página de empleo de una empresa, el feed de una newsletter. Pega el enlace."],
    "src.name": ["Name", "Nombre"], "src.url": ["Link", "Enlace"], "src.add": ["Add source", "Añadir fuente"],
    "src.added": ["Added {n} as {k}. It is read from the next daily run.", "Añadida {n} como {k}. Se lee desde la próxima ejecución diaria."],
    "src.manual": ["Added {n}. This site needs a browser: an agent with one, or set up an email alert there and hireframe reads it from your mailbox export.", "Añadida {n}. Este sitio necesita navegador: un agente con navegador, o crea ahí una alerta por correo y hireframe la lee de tu buzón exportado."],
    "src.dup": ["{n} is already in your sources.", "{n} ya está en tus fuentes."],
    "td.open": ["Open posting", "Abrir oferta"], "td.match": ["Match", "Encaje"], "td.gap": ["Gap", "Hueco"], "td.cv": ["CV", "CV"],
    "td.rough": ["rough keyword score", "puntuación aproximada por palabras"],
    "td.apply": ["When you are ready: hireframe apply. The assistant opens each form, fills it and stops. You press Submit.", "Cuando quieras: hireframe apply. El asistente abre cada formulario, lo rellena y se detiene. Tú pulsas Enviar."],
    "td.rem": ["Reminders", "Recordatorios"], "rk.follow-up": ["Follow-up", "Seguimiento"], "rk.decide": ["Decide", "Decidir"], "rk.interview": ["Interview", "Entrevista"], "rk.review": ["Review", "Revisión"], "rk.mail": ["Email", "Correo"], "td.rem.none": ["Nothing due today.", "Nada pendiente hoy."],
    "td.skills": ["Skills to check", "Habilidades a revisar"], "td.skills.s": ["Several listings ask for these and your facts do not mention them. If you have real experience, tell your assistant in your own words and it adds it after you confirm. If not, leave it. Nothing is added for you.", "Varias ofertas las piden y tus datos no las mencionan. Si tienes experiencia real, cuéntaselo a tu asistente con tus palabras y la añade cuando lo confirmes. Si no, déjalo. No se añade nada por ti."],
    "td.skills.n": ["{n} listings", "{n} ofertas"],
    "td.persp": ["A point of view", "Un punto de vista"], "td.mode": ["Mode", "Modo"],
    "pv.k": ["Philosophy, not pep talks", "Filosofía, no frases de ánimo"], "pv.more": ["How this works", "Cómo funciona"], "pv.auto": ["chosen for your week", "elegido según tu semana"],
    "pv.loading": ["Loading today's line.", "Cargando la frase de hoy."], "pv.offnote": ["Turned off. Choose a mode to see one line a day.", "Desactivado. Elige un modo para ver una frase al día."],
    "pv.savedb": ["Saved on this computer. Connect your folder so the daily run uses it too.", "Guardado en este ordenador. Conecta tu carpeta para que la ejecución diaria también lo use."],
    "pv.intro": ["A job search can lock you into one way of seeing it. Once a day, hireframe offers a different angle: one line, one question, one small action. On Auto it reads your tracker, names your week (rejections, silence, too many applications, a quiet week, an interview, just starting) and picks a tradition that tends to help there. Or choose one yourself.", "Una búsqueda de empleo puede encerrarte en una sola forma de verla. Una vez al día, hireframe te ofrece otro ángulo: una frase, una pregunta y una acción pequeña. En Auto lee tu seguimiento, pone nombre a tu semana (rechazos, silencio, demasiadas candidaturas, una semana tranquila, una entrevista, el comienzo) y elige una tradición que suele ayudar ahí. O elige una tú."],
    "pv.avoid": ["Never show me", "No me muestres nunca"], "pv.avoid.s": ["Auto skips these. Some people find Stoicism cold on a bad day. That is a fair reaction.", "Auto se las salta. A algunas personas el estoicismo les parece frío en un mal día. Es una reacción razonable."],
    "pv.how": ["Saved in settings.json in your folder. The daily run, the Steady card after a rejection and your assistant all use it. Lines live in app/perspective-lines.json: add your own.", "Se guarda en settings.json en tu carpeta. Lo usan la ejecución diaria, la tarjeta de Calma tras un rechazo y tu asistente. Las frases están en app/perspective-lines.json: añade las tuyas."],
    "ps.rejections": ["several rejections this week", "varios rechazos esta semana"], "ps.silence": ["no replies for a while", "sin respuestas desde hace un tiempo"], "ps.overload": ["a lot of applications in a short time", "muchas candidaturas en poco tiempo"],
    "ps.quiet": ["a quiet week", "una semana tranquila"], "ps.interview": ["an interview in play", "una entrevista en marcha"], "ps.start": ["just starting", "empezando"], "ps.steady": ["a steady week", "una semana normal"],
    "pd.auto": ["Matched to your week. It changes as your tracker changes.", "Según tu semana. Cambia cuando cambia tu seguimiento."],
    "pd.stoic": ["Separate what is in your control from what is not, and put your effort only into the first.", "Separa lo que depende de ti de lo que no, y pon tu esfuerzo solo en lo primero."],
    "pd.ikigai": ["Look for work where what you love, what you are good at, what is needed and what pays meet.", "Busca el trabajo donde se cruzan lo que te gusta, lo que haces bien, lo que se necesita y lo que se paga."],
    "pd.critical": ["Critical thinking: other explanations, sample size, and the evidence that would change your mind.", "Pensamiento crítico: otras explicaciones, el tamaño de la muestra y la prueba que te haría cambiar de opinión."],
    "pd.balance": ["Life balance: pace, rest, people and body. A search is long; keep the rest of your life in it.", "Equilibrio vital: ritmo, descanso, personas y cuerpo. La búsqueda es larga; que el resto de tu vida quepa en ella."],
    "pd.socratic": ["Questions before answers: what do you know, and what are you assuming?", "Preguntas antes que respuestas: qué sabes y qué estás suponiendo."],
    "pd.pragmatist": ["Treat the search as experiments: change one thing, look at the result.", "Trata la búsqueda como experimentos: cambia una cosa y mira el resultado."],
    "pd.epicurean": ["Calm, simple pleasures and friends matter more than status or volume.", "La calma, los placeres sencillos y los amigos importan más que el estatus o el volumen."],
    "pd.taoist": ["Do the easy, right thing first. Do not force a stuck door.", "Haz primero lo fácil y correcto. No fuerces una puerta atascada."],
    "pd.existentialist": ["You are not your job title. You are what you choose to do next.", "No eres tu cargo. Eres lo que eliges hacer a continuación."],
    "pd.ubuntu": ["A person is a person through other people. Go through people, not only forms.", "Una persona es persona a través de otras. Ve a través de personas, no solo de formularios."],
    "pd.off": ["No lines. The rest of hireframe works the same.", "Sin frases. El resto de hireframe funciona igual."],
    "td.persp.note": ["Not therapy. If the search is making you feel low for weeks, talk to a person you trust or a professional.", "No es terapia. Si la búsqueda te tiene mal durante semanas, habla con alguien de confianza o con un profesional."],
    "td.saved": ["Saved. Next daily run uses it too.", "Guardado. La próxima ejecución diaria también lo usará."],
    "pm.auto": ["Auto (matched to your week)", "Auto (según tu semana)"], "pm.off": ["Off", "Desactivado"], "pm.stoic": ["What you control", "Lo que controlas"], "pm.ikigai": ["Work that fits", "Trabajo con sentido"],
    "pm.critical": ["Check the evidence", "Comprobar los datos"], "pm.balance": ["Pace and rest", "Ritmo y descanso"], "pm.socratic": ["Question assumptions", "Cuestionar suposiciones"],
    "pm.pragmatist": ["Small experiments", "Pequeños experimentos"], "pm.epicurean": ["Simple and calm", "Calma y sencillez"], "pm.taoist": ["Easy things first", "Lo fácil primero"], "pm.existentialist": ["Own your next move", "Tu próximo paso"], "pm.ubuntu": ["Through people", "A través de personas"],
    "act.office": ["Office view", "Vista de oficina"], "act.office.alt": ["Pixel office with five agents at their desks: Scout, Milo, Iris, Echo and Piper.", "Oficina pixel con cinco agentes en sus mesas: Scout, Milo, Iris, Echo y Piper."], "act.office.note": ["A quiet view of who does what. The table below has the same facts in words.", "Una vista tranquila de quién hace qué. La tabla de abajo tiene los mismos datos en palabras."],
    "act.none": ["No activity yet. Every action by hireframe, your agent and the dashboard is written to activity.csv in your folder and shows here.", "Aún no hay actividad. Cada acción de hireframe, tu agente y el panel se escribe en activity.csv en tu carpeta y aparece aquí."],
    "act.tasks.h": ["Tasks & work history", "Tareas e historial de trabajo"],
    "act.attn.h": ["Needs your attention", "Requiere tu atención"],
    "act.work.h": ["Running & recent work", "Trabajo en curso y reciente"],
    "act.tasks.none": ["No tasks recorded yet. Tasks you run appear here and survive restarts.", "Aún no hay tareas registradas. Las tareas que ejecutes aparecen aquí y persisten al reiniciar."],
    "act.attn.one": ["1 item needs your attention", "1 elemento requiere tu atención"],
    "act.attn.many": ["{n} items need your attention", "{n} elementos requieren tu atención"],
    "act.wf.prepare_application": ["CV draft", "Borrador de CV"],
    "act.wf.analyze_job": ["Job analysis", "Análisis de oferta"],
    "act.wf.daily_scout": ["Daily job discovery", "Búsqueda diaria"],
    "act.you": ["You", "Tú"],
    "act.tasks.corrupt": ["tasks.json could not be parsed; existing file was preserved without overwriting.", "No se pudo leer tasks.json; el archivo se ha conservado sin sobrescribir."],
    "act.audit.h": ["Audit log", "Registro de actividad"],
    "act.cancel": ["Cancel", "Cancelar"],
    "act.review": ["Review draft", "Revisar borrador"],
    "act.close": ["Close", "Cerrar"],
    "act.approve": ["Approve draft", "Aprobar borrador"],
    "act.reject": ["Reject", "Rechazar"],
    "act.retry": ["Retry", "Reintentar"],
    "act.note": ["Rejection note (optional)", "Nota de rechazo (opcional)"],
    "act.manual": ["Approved means reviewed and ready for you to submit manually.", "Aprobado significa revisado y listo para que lo envíes manualmente."],
    "act.fresh": ["Fresh", "Vigente"],
    "act.stale": ["Expired / stale", "Caducado / desactualizado"],
    "act.app.approved": ["Approved (manual submit)", "Aprobado (envío manual)"],
    "act.app.rejected": ["Rejected", "Rechazado"],
    "act.app.expired": ["Expired / stale", "Caducado / desactualizado"],
    "act.retryof": ["Retried attempt", "Reintento"],
    "act.loading": ["Loading draft...", "Cargando borrador..."],
    "act.st.running": ["Running", "En curso"],
    "act.st.queued": ["Queued", "En cola"],
    "act.st.paused_for_approval": ["Waiting for approval", "Esperando aprobación"],
    "act.st.fact_check_failed": ["Fact-check failed", "Fallo de verificación"],
    "act.st.interrupted": ["Interrupted", "Interrumpida"],
    "act.st.completed": ["Completed", "Completada"],
    "act.st.cancelled": ["Cancelled", "Cancelada"],
    "act.st.error": ["Failed", "Error"],
    "act.th.t": ["When", "Cuándo"], "act.th.a": ["Who", "Quién"], "act.th.x": ["What", "Qué"], "act.th.d": ["Detail", "Detalle"], "act.th.f": ["File", "Archivo"],
    "act.all": ["Everyone", "Todos"], "act.count": ["{n} entries", "{n} entradas"],
    "fd.title": ["Your folder", "Tu carpeta"],
    "fd.lede": ["Pick the folder that holds tracker.csv. The dashboard reads it and saves your changes straight back. Nothing is uploaded.", "Elige la carpeta con tracker.csv. El panel la lee y guarda tus cambios directamente. No se sube nada."],
    "fd.sample": ["You are looking at sample data.", "Estás viendo datos de ejemplo."],
    "fd.connect": ["Connect folder", "Conectar carpeta"],
    "fd.needs": ["One click and you are back where you left off.", "Un clic y vuelves donde lo dejaste."],
    "fd.reconnect": ["Reconnect {n}", "Reconectar {n}"],
    "fd.refresh": ["Refresh", "Actualizar"], "fd.disconnect": ["Disconnect", "Desconectar"],
    "fd.checked": ["Checked {t}", "Revisado {t}"],
    "fd.now": ["just now", "ahora mismo"], "fd.min": ["{n} min ago", "hace {n} min"], "fd.hour": ["{n} h ago", "hace {n} h"],
    "fd.nobrowser": ["This browser cannot open folders. Chrome or Edge can. You can still load files by hand.", "Este navegador no puede abrir carpetas. Chrome o Edge sí. Aún puedes cargar archivos a mano."],
    "fd.notracker": ["No tracker.csv in this folder yet.", "Aún no hay tracker.csv en esta carpeta."],
    "fd.create": ["Create tracker.csv here", "Crear tracker.csv aquí"],
    "fd.stale": ["Changed on disk", "Cambió en el disco"], "fd.reload": ["Load it", "Cargarlo"],
    "fd.optional": ["optional", "opcional"],
    "fd.server": ["Opened by hireframe on this computer. Changes save to this folder.", "Abierto por hireframe en este ordenador. Los cambios se guardan en esta carpeta."],
    "fd.srvlost": ["hireframe stopped or was restarted. Open it again with hireframe.command, then close this tab.", "hireframe se ha parado o se ha reiniciado. Ábrelo otra vez con hireframe.command y cierra esta pestaña."],
    "fd.retry": ["Try again", "Reintentar"],
    "toast.connected": ["Connected to {d}. Read: {f}.", "Conectado a {d}. Leído: {f}."],
    "toast.refreshed": ["Updated from your folder: {f}.", "Actualizado desde tu carpeta: {f}."],
    "toast.created": ["Created tracker.csv in {d}.", "Creado tracker.csv en {d}."],
    "toast.lost": ["Cannot reach the folder. Reconnect it to carry on.", "No se puede acceder a la carpeta. Reconéctala para seguir."],
    "cf.title": ["This file changed while you were working", "Este archivo cambió mientras trabajabas"],
    "cf.body": ["{f} was changed outside the dashboard, probably by Claude or a script. Your last edit is not saved yet.", "{f} se cambió fuera del panel, probablemente por Claude o un script. Tu última edición aún no se guardó."],
    "cf.reload": ["Load the new file and drop my last edit", "Cargar el archivo nuevo y descartar mi última edición"],
    "cf.keep": ["Save my version over it", "Guardar mi versión encima"],
    "cf.note": ["If you save over it, the file on disk is copied first, so nothing is lost.", "Si guardas encima, antes se copia el archivo del disco, así no se pierde nada."],
    "inbox.empty2": ["Nothing waiting. When Claude writes proposals.csv or fit-proposals.csv in your folder, it shows up here by itself.", "Nada pendiente. Cuando Claude escriba proposals.csv o fit-proposals.csv en tu carpeta, aparecerá aquí solo."]
  };
  var I3 = {
    "a11y.skip": ["Skip to content", "Saltar al contenido"],
    "a11y.list": ["Scrollable list", "Lista con desplazamiento"],
    "a11y.fit": ["Listings by score. Choose one to see its fit.", "Ofertas por puntuación. Elige una para ver su encaje."],
    "ch.dreams": ["Dreams only", "Solo sueños"],
    "dr.title": ["Dreams", "Sueños"],
    "dr.sub": ["High-stakes roles and companies you are watching. A dream never pauses the rest of your search.", "Puestos y empresas clave que sigues de cerca. Un sueño nunca detiene el resto de tu búsqueda."],
    "dr.empty": ["No dream roles or companies marked yet. Mark a row with the heart in the tracker, or watch a company even before it posts a role.", "Aún no hay puestos ni empresas sueño. Marca una fila con el corazón en el registro, o vigila una empresa aunque aún no tenga vacante."],
    "dr.add": ["Add dream company", "Añadir empresa sueño"],
    "dr.co": ["Company", "Empresa"],
    "dr.careers": ["Careers URL", "URL de empleo"],
    "dr.news": ["News / blog URL", "URL de noticias / blog"],
    "dr.why": ["Why it matters (your words)", "Por qué te importa (tus palabras)"],
    "dr.watching": ["Watching · no open role yet", "En vigilancia · sin vacante abierta aún"],
    "dr.next.watch": ["Next: check careers and news pages", "Siguiente: revisar páginas de empleo y noticias"],
    "dr.next.apply": ["Next: review fit and prepare application", "Siguiente: revisar encaje y preparar candidatura"],
    "dr.next.wait": ["Next: keep other leads moving while you wait", "Siguiente: seguir moviendo otras ofertas mientras esperas"],
    "dr.next.rej": ["Kept on your dreams watch list", "Se mantiene en tu lista de sueños"],
    "dr.wait": ["{n} days waiting", "{n} días esperando"],
    "dr.waiting.d": ["Waiting {n} days", "Esperando {n} días"],
    "dr.waiting.d1": ["Waiting 1 day", "Esperando 1 día"],
    "dr.heart.on": ["Remove {c} from dreams", "Quitar {c} de sueños"],
    "dr.heart.off": ["Mark {c} as a dream", "Marcar {c} como sueño"],
    "dr.careers.link": ["Careers", "Empleo"],
    "dr.news.link": ["News", "Noticias"],
    "ps.dream_marked": ["A dream role or company", "Un puesto o empresa sueño"],
    "ps.dream_waiting": ["Waiting on a dream application", "Esperando respuesta de un sueño"],
    "ps.dream_rejected": ["A no from a dream role", "Un no de un puesto sueño"],
    "pm.day1": ["Acknowledgement", "Reconocimiento"],
    "foot.meta": ["hireframe v{v} · {d} · © 2026 Jose L. Blas · MIT License", "hireframe v{v} · {d} · © 2026 Jose L. Blas · Licencia MIT"],
    "dr.matches": ["Already in your tracker (click to link):", "Ya en tu registro (clic para enlazar):"],
    "dr.linked": ["Linked {c} with {n} tracked role(s).", "Enlazado {c} con {n} oferta(s) del registro."]
  };
  for (var i2k in I2) I[i2k] = I2[i2k];
  for (var i3k in I3) I[i3k] = I3[i3k];

  var state = {
    rows: [], head: [], handle: null, dirty: false, editing: null, selected: null,
    filter: "all", q: "", sortKey: "date_found", sortDir: -1, ref: new Date(), label: "",
    view: "home", lang: "en", theme: "light", limit: 3, wiz: null, props: [], rev: null, craft: { by: "cv_version", pick: -1 }, fu: { open: -1, lang: "", tone: "", text: "", edited: false }, fb: null, proof: { hooks: null, vault: null, hl: "", vl: "" },
    oppFamily: "all", oppShowClosed: false, oppTab: "new", prepTab: "interviews", prepIdx: -1, actTab: "tasks",
    today: null, activity: [], settings: null, lines: null, actWho: "all", dreams: [], dreamForm: false, dreamsCleared: false,
    tasks: [], tasksAttention: 0, tasksCorrupted: false, tasksError: "", openDraft: null, taskNote: "", officeAgent: "scout", pendingDraftId: null,
    wsView: (function () { try { return localStorage.getItem("jo.wsView") || "office"; } catch (e) { return "office"; } })()
  };

  state.dir = null; state.dirName = ""; state.dirState = "none"; state.fstat = {}; state.stale = false; state.trackerMtime = 0; state.backed = ""; state.lastScan = 0; state.scanning = false;

  function $(s) { return document.querySelector(s); }
  function esc(v) { return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function t(k, v) {
    var e = I[k]; if (!e) return k;
    var s = e[state.lang === "es" ? 1 : 0];
    if (v) for (var x in v) s = s.split("{" + x + "}").join(v[x]);
    return s;
  }
  function tl(k) { var e = I[k]; return e ? e[state.lang === "es" ? 1 : 0] : k; }
  function store(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* ignore */ } }
  function fetchStore(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }

  /* ---------- CSV ---------- */
  function parseCSV(text) {
    var rows = [], row = [], cur = "", inQ = false, i, c;
    text = text.replace(/^﻿/, "");
    for (i = 0; i < text.length; i++) {
      c = text[i];
      if (inQ) {
        if (c === '"') { if (text[i + 1] === '"') { cur += '"'; i++; } else { inQ = false; } } else { cur += c; }
      } else if (c === '"') { inQ = true; }
      else if (c === ",") { row.push(cur); cur = ""; }
      else if (c === "\n" || c === "\r") {
        if (c === "\r" && text[i + 1] === "\n") i++;
        row.push(cur); cur = "";
        if (row.length > 1 || row[0] !== "") rows.push(row);
        row = [];
      } else { cur += c; }
    }
    if (cur !== "" || row.length) { row.push(cur); rows.push(row); }
    if (!rows.length) return [];
    var head = rows[0].map(function (h) { return h.trim().toLowerCase(); });
    parseCSV.lastHead = head.slice();
    return rows.slice(1).map(function (r) { var o = {}; head.forEach(function (h, k) { o[h] = (r[k] || "").trim(); }); return o; });
  }
  function csvCell(v) { v = v == null ? "" : String(v); return /[",\n\r]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; }
  function serialise() {
    var head = state.head.slice();
    var used = state.rows.some(function (r) { return DIMS.some(function (d) { return r.raw[d]; }); });
    if (used) DIMS.forEach(function (d) { if (head.indexOf(d) < 0) head.push(d); });
    EXTRA.forEach(function (x) { if (head.indexOf(x) < 0 && state.rows.some(function (r) { return r.raw[x]; })) head.push(x); });
    var lines = [head.join(",")];
    state.rows.forEach(function (r) { lines.push(head.map(function (h) { return csvCell(r.raw[h]); }).join(",")); });
    return lines.join("\n") + "\n";
  }
  function toDate(s) {
    if (!s) return null;
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
    if (m) return new Date(+m[1], +m[2] - 1, +m[3]);
    m = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(s);
    if (m) return new Date(+m[3], +m[2] - 1, +m[1]);
    return null;
  }
  function days(a, b) { return Math.round((b - a) / 86400000); }
  function todayISO() { var d = new Date(); return d.getFullYear() + "-" + ("0" + (d.getMonth() + 1)).slice(-2) + "-" + ("0" + d.getDate()).slice(-2); }

  function normalise(r) {
    var o = {};
    for (var k in r) o[k] = r[k];
    o.raw = r;
    o.score = r.score === "" || isNaN(parseFloat(r.score)) ? null : parseFloat(r.score);
    o.gate = r.gate_result || "";
    o.gated = o.gate.indexOf("fail") === 0;
    o.outcome = r.outcome || "";
    o.dream = /^(1|true|yes)$/i.test(String(r.dream || "").trim());
    o.dreamWhy = r.dream_why || "";
    o.dims = null;
    var vals = DIMS.map(function (d) { return parseFloat(r[d]); });
    if (vals.every(function (v) { return !isNaN(v); })) o.dims = vals;
    o.dFound = toDate(r.date_found); o.dApplied = toDate(r.date_applied); o.dOutcome = toDate(r.date_outcome);
    o.dResponded = toDate(r.date_responded); o.dInterview = toDate(r.date_interview); o.dOffer = toDate(r.date_offer);
    var E = window.HireframeEligibility;
    o.applied = E
      ? E.isAppliedRecord(o)
      : (!!o.dApplied || /^(applied|screen|interview|offer)$/i.test((r.status || "").trim()) || /^in conversation/i.test((r.status || "").trim()));
    o.reachedOffer = E ? E.reachedOffer(o) : (/^(1|true|yes)$/i.test(String(r.reached_offer || "").trim()) || !!o.dOffer || o.outcome === "offer" || (r.status || "").trim().toLowerCase() === "offer");
    o.reachedInterview = E ? E.reachedInterview(o) : (o.reachedOffer || /^(1|true|yes)$/i.test(String(r.reached_interview || "").trim()) || !!o.dInterview || o.outcome === "interview" || /^(interview|screen)$/i.test((r.status || "").trim()) || /^in conversation/i.test((r.status || "").trim()));
    o.reachedResponse = E ? E.reachedResponse(o) : (o.reachedInterview || /^(1|true|yes)$/i.test(String(r.reached_response || "").trim()) || !!o.dResponded || (!!o.outcome && o.outcome !== "no-response"));
    o.inbound = E ? E.isInboundOpportunity(o) : (!o.applied && (o.reachedResponse || o.reachedInterview || o.reachedOffer));
    var sk = (r.status || "").trim().toLowerCase();
    if (o.gated) { o.stateKey = "gated"; o.stateText = tl("st.gated") + ": " + o.gate.replace(/^fail:?/, ""); }
    else if (o.outcome === "interview" || o.outcome === "offer" || sk === "interview" || sk === "screen" || sk === "offer" || sk.indexOf("in conversation") === 0) {
      o.stateKey = "interview";
      o.stateText = (o.outcome === "offer" || sk === "offer") ? tl("st.offer") : (sk.indexOf("in conversation") === 0 ? r.status : tl("st.interview"));
    }
    else if (o.outcome.indexOf("rejected") === 0 || sk === "rejected") { o.stateKey = "rejected"; o.stateText = tl(o.outcome === "rejected-auto" ? "st.auto" : "st.rejected"); }
    else if (o.outcome === "no-response") { o.stateKey = "silent"; o.stateText = tl("st.silent"); }
    else if (o.outcome === "withdrawn" || sk === "withdrawn") { o.stateKey = "rejected"; o.stateText = tl("st.withdrawn"); }
    else if (o.applied && !o.outcome) { o.stateKey = "waiting"; o.stateText = tl("st.waiting"); }
    else { o.stateKey = "other"; o.stateText = I["st." + sk] ? tl("st." + sk) : (r.status ? r.status.charAt(0).toUpperCase() + r.status.slice(1) : tl("st.other")); }
    return o;
  }
  function renorm() { state.rows = state.rows.map(function (r) { return normalise(r.raw); }); if (state.selected) { var i = 0; } }

  function load(text, label, keepHandle) {
    if (!keepHandle) state.handle = null;
    state.dirty = false;
    var raw = parseCSV(text);
    state.head = (parseCSV.lastHead || []).slice();
    state.rows = raw.filter(function (r) { return r.company || r.role; }).map(normalise);
    state.label = label;
    state.isSample = /^Sample data/.test(label || "");
    var latest = null;
    state.rows.forEach(function (r) { [r.dFound, r.dApplied, r.dOutcome].forEach(function (d) { if (d && (!latest || d > latest)) latest = d; }); });
    var today = new Date();
    if (latest) { var cap = new Date(latest.getTime() + 3 * 86400000); state.ref = cap < today ? cap : today; } else { state.ref = today; }
    var best = state.rows.filter(function (r) { return r.score != null; }).sort(function (a, b) { return b.score - a.score; })[0];
    state.selected = best || null;
    state.filter = "all"; state.q = ""; state.wiz = null;
    if (state.isSample && !state.dreamsCleared && state.dirState !== "ready" && window.SAMPLE_DREAMS) loadDreams(window.SAMPLE_DREAMS);
    render();
  }

  /* ---------- Stats ---------- */
  function stats() {
    var rows = state.rows;
    var applied = rows.filter(function (r) { return r.applied; });
    var inbound = rows.filter(function (r) { return r.inbound; });
    var heard = rows.filter(function (r) { return r.reachedResponse && (r.applied || r.inbound); });
    var heardApplied = applied.filter(function (r) { return r.reachedResponse; });
    var inter = rows.filter(function (r) { return r.reachedInterview && (r.applied || r.inbound); });
    var offers = rows.filter(function (r) { return r.reachedOffer && (r.applied || r.inbound); });
    var gated = rows.filter(function (r) { return r.gated; });
    return { rows: rows, applied: applied, inbound: inbound, heard: heard, heardApplied: heardApplied, inter: inter, offers: offers, gated: gated };
  }
  function pct(a, b) { return b ? Math.round(100 * a / b) + "%" : "n/a"; }
  function wilson(k, n) {
    if (!n) return [0, 0];
    var z = 1.96, p = k / n, d = 1 + z * z / n, c = p + z * z / (2 * n), a = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n));
    return [Math.max(0, (c - a) / d), Math.min(1, (c + a) / d)];
  }
  function fmt(v) { var s = v < 10 ? (Math.round(v * 10) / 10).toString() : String(Math.round(v)); return state.lang === "es" ? s.replace(".", ",") : s; }

  /* ---------- Chrome ---------- */
  function navIcon(id) {
    var paths = {
      home: '<path d="M21 12a8 8 0 0 1-8 8H4l1.8-3.2A8 8 0 1 1 21 12z"/><path d="M9 12h.01M13 12h.01M17 12h.01"/>',
      dashboard: '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
      workspace: '<path d="M3 10.5L12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
      opportunities: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
      craft: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/><path d="M8 13h8"/><path d="M8 17h5"/>',
      prepare: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
      activity: '<path d="M3 12h4l3-7 4 14 3-7h4"/>',
      steady: '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5z"/>',
      settings: '<circle cx="12" cy="12" r="3"/><path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2M4.93 19.07l1.41-1.41m11.32-11.32 1.41-1.41"/>'
    };
    return '<svg class="nav-ico" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + (paths[id] || paths.dashboard) + '</svg>';
  }
  function renderNav() {
    var h = "";
    NAV.forEach(function (g) {
      if (g[0]) h += '<p class="label nav-group">' + esc(tl(g[0])) + "</p>";
      g[1].forEach(function (it) {
        var id = it[0];
        var isWs = id === "workspace";
        var href = isWs ? ("#" + (state.wsView === "tracker" ? "tracker" : state.wsView === "board" ? "board" : "office")) : ("#" + id);
        var active = isWs ? (state.view === "office" || state.view === "tracker" || state.view === "board") : (state.view === id || (id === "dashboard" && state.view === "overview") || (id === "opportunities" && state.view === "today"));
        var pend = id === "activity" ? ((state.tasksAttention || 0) + state.props.filter(function (p) { return p.status === "pending"; }).length) : id === "prepare" ? followList().length : 0;
        var tag = pend ? '<span class="nav-badge">' + pend + "</span>" : "";
        h += '<a href="' + href + '"' + (active ? ' aria-current="page"' : "") + '><span class="nav-link-main">' + navIcon(id) + '<span>' + esc(tl("nav." + id)) + '</span></span>' + tag + "</a>";
      });
    });
    $("#nav").innerHTML = h;
    var su = $("#sideUtil");
    if (su) {
      su.innerHTML = '<a href="#settings"' + (state.view === "settings" ? ' aria-current="page"' : "") + '><span class="nav-link-main">' + navIcon("settings") + '<span>' + esc(tl("nav.settings")) + '</span></span></a>';
    }
    $("#themeSeg").innerHTML = ["light", "dark"].map(function (m) { return '<button type="button" data-theme-set="' + m + '" aria-pressed="' + (state.theme === m) + '">' + (m === "light" ? (state.lang === "es" ? "Claro" : "Light") : (state.lang === "es" ? "Oscuro" : "Dark")) + "</button>"; }).join("");
    $("#langSeg").innerHTML = ["en", "es"].map(function (m) { return '<button type="button" data-lang-set="' + m + '" aria-pressed="' + (state.lang === m) + '">' + m.toUpperCase() + "</button>"; }).join("");
    if (window.innerWidth < 860) {
      var curNav = $("#nav a[aria-current=\"page\"]");
      if (curNav && curNav.scrollIntoView) requestAnimationFrame(function () { curNav.scrollIntoView({ inline: "center", block: "nearest" }); });
    }
    renderFolder();
  }
  function ensureSampleToday() {
    if (!state.today && state.isSample && state.dirState !== "ready" && window.SAMPLE_TODAY) {
      try { state.today = JSON.parse(window.SAMPLE_TODAY); state.activity = actObjs(window.SAMPLE_ACTIVITY || ""); } catch (e) { /* ignore */ }
    }
  }
  function renderTop() {
    var s = stats();
    var inData = ["tracker", "board", "dashboard", "overview"].indexOf(state.view) >= 0; // file details only where the file is what you are looking at
    $("#meta").hidden = !inData && !state.dirty;
    $("#meta").textContent = (state.label || "Tracker") + "  ·  " + s.rows.length + " " + tl("meta.listings") + "  ·  " + tl("meta.asof") + " " + state.ref.toISOString().slice(0, 10) +
      (state.dirty ? "  ·  " + tl("meta.unsaved") : state.handle ? "  ·  " + tl("meta.saved") : state.isSample ? "" : "  ·  " + tl("meta.copy"));
    var subEl = $("#titleSub");
    if (state.view === "today") {
      ensureSampleToday();
      var T = state.today, nJobs = (T && !T.setup_needed && Array.isArray(T.top)) ? T.top.length : 0;
      var nFu = followList().length;
      var nProps = state.props.filter(function (p) { return p.status === "pending"; }).length;
      if (nJobs > 0) {
        $("#title").textContent = t("td.h.jobs", { n: nJobs });
      } else if (nFu > 0 || nProps > 0) {
        var parts = [];
        if (nFu > 0) parts.push(nFu + " " + (state.lang === "es" ? "seguimientos" : "follow-ups"));
        if (nProps > 0) parts.push(nProps + " " + (state.lang === "es" ? "cambios propuestos" : "proposed updates"));
        $("#title").textContent = parts.join(" · ") + (state.lang === "es" ? " pendientes." : " waiting.");
      } else {
        $("#title").textContent = tl("td.h.none");
      }
      if (subEl) {
        if (nJobs > 0 && nFu > 0) { subEl.textContent = nFu === 1 ? tl("td.h.fu1") : t("td.h.fu", { n: nFu }); subEl.hidden = false; }
        else if (!T && state.rows.length > 0) { subEl.textContent = state.rows.length + " " + (state.lang === "es" ? "ofertas registradas · la búsqueda diaria aún no se ha ejecutado" : "tracked listings · daily discovery has not run yet"); subEl.hidden = false; }
        else { subEl.textContent = ""; subEl.hidden = true; }
      }
    } else {
      $("#title").textContent = tl("title." + state.view);
      if (subEl) { subEl.textContent = ""; subEl.hidden = true; }
    }
    var a = "";
    var ready = state.dirState === "ready";
    var wsActive = window.HireframeWorkspaceSurface && (window.HireframeWorkspaceSurface.isOpen() || window.HireframeWorkspaceSurface.isMinimized());
    if (wsActive) a += '<button class="btn sm accent" type="button" data-act="ws-surf-open">' + esc(state.lang === "es" ? "Documentos" : "Documents") + '</button>';
    if (srv.token) a += '<button class="btn sm ghost" type="button" data-act="rec-goto">' + esc(state.lang === "es" ? "Pedir a Nora" : "Ask Nora") + '</button>';
    if (state.view === "office" || state.view === "tracker" || state.view === "board") {
      a += '<div class="seg ws-switch" role="group" aria-label="' + esc(tl("ws.switch")) + '">' +
        '<button type="button" data-act="ws-switch" data-ws="office" aria-pressed="' + (state.view === "office") + '">' + esc(tl("nav.office")) + '</button>' +
        '<button type="button" data-act="ws-switch" data-ws="tracker" aria-pressed="' + (state.view === "tracker") + '">' + esc(tl("nav.tracker")) + '</button>' +
        '<button type="button" data-act="ws-switch" data-ws="board" aria-pressed="' + (state.view === "board") + '">' + esc(tl("nav.board")) + '</button>' +
        "</div>";
    }
    if (state.view === "dashboard" || state.view === "overview" || state.view === "tracker" || state.view === "board") {
      var more = "";
      if (state.view === "tracker" || state.view === "board") {
        a += '<button class="btn accent" type="button" data-act="add">' + esc(tl("btn.add")) + "</button>";
        a += '<a class="btn ghost" href="#log">' + esc(tl("nav.log")) + "</a>";
      }
      if (ready) a += '<button class="btn ghost" type="button" data-act="fd-refresh">' + esc(tl("fd.refresh")) + "</button>";
      else {
        a += '<button type="button" class="btn' + (state.view === "dashboard" || state.view === "overview" ? "" : " ghost") + '" data-act="pick-file" data-target="file">' + esc(tl("btn.load")) + "</button>";
        more += '<button class="btn ghost" type="button" data-act="sample">' + esc(tl("btn.sample")) + "</button>";
        more += '<button class="btn ghost" type="button" data-act="download">' + esc(tl("btn.download")) + "</button>";
        if (!canDir && window.showOpenFilePicker) more += '<button class="btn ghost" type="button" data-act="open">' + esc(tl("btn.open")) + "</button>";
        a += '<details class="more"><summary class="btn ghost">' + esc(tl("btn.more")) + '</summary><div class="more-menu">' + more + "</div></details>";
      }
    }
    if (state.view === "activity") {
      a += '<button class="btn sm accent" type="button" data-act="recipe-open" data-recipe="record_update_from_text">' + esc(state.lang === "es" ? "Registrar novedad" : "Record update") + "</button>";
      a += '<a class="btn sm ghost" href="#log">' + esc(tl("nav.log")) + "</a>";
    }
    if (state.view === "inbox") {
      if (!ready) {
        a += '<button class="btn ghost" type="button" data-act="prop-sample">' + esc(tl("inbox.sample")) + "</button>";
        a += '<button type="button" class="btn" data-act="pick-file" data-target="pfile">' + esc(tl("inbox.load")) + "</button>";
      }
    }
    if (state.view === "proof") {
      var empty = !state.proof.hooks && !state.proof.vault;
      a += '<button class="btn ' + (empty ? "accent" : "ghost") + '" type="button" data-act="proof-sample">' + esc(tl("btn.psample")) + "</button>";
      if (!ready) {
        a += '<button type="button" class="btn ghost" data-act="pick-file" data-target="vfile">' + esc(tl("btn.vault")) + "</button>";
        a += '<button type="button" class="btn ghost" data-act="pick-file" data-target="hfile">' + esc(tl("btn.hooks")) + "</button>";
      }
    }
    $("#actions").innerHTML = a;
    $("#foot").innerHTML = '<span>' + esc(tl("foot")) + '</span><span class="foot-meta">' + esc(t("foot.meta", { v: appVersion(), d: APP_META.date })) + '</span>'; var sk = $("#skip"); if (sk) sk.textContent = tl("a11y.skip");
    document.documentElement.lang = state.lang;
    document.title = "hireframe · " + tl("nav." + state.view);
  }
  function setBadge(n) { return n; }

  function settingsViewHtml() {
    if (window.HireframeSettings) return window.HireframeSettings.view();
    var es = state.lang === "es";
    return '<section class="card c12"><h2>' + esc(es ? "No se pudo cargar Ajustes" : "Settings failed to load") + '</h2><p class="muted" style="margin:8px 0 16px">' + esc(es ? "El módulo de ajustes no respondió al cargar la página." : "The settings module was unavailable when the page loaded.") + '</p><button type="button" class="btn accent" onclick="location.reload()">' + esc(es ? "Recargar página" : "Reload page") + '</button></section>';
  }

  function appVersion() { return state.installedVersion || (state.sysStatus && state.sysStatus.version) || "…"; }

  function render() {
    if (window.HireframeRecipes) window.HireframeRecipes.ensureLoaded(recipeCtx());
    if (window.HireframeWorkspaceSurface) {
      window.HireframeWorkspaceSurface.setContext({
        lang: state.lang,
        hasServer: !!(srv.token),
        srvApi: srvApi,
        toast: toast,
        esc: esc,
        rows: state.rows,
        tasks: state.tasks,
        activity: state.activity,
        onRefresh: function () { loadTasks(); if (srv.token) scanFolder(true); },
        onEditRow: function (idx) { openEditor(idx); },
        onAskReception: function (q) {
          if (window.HireframeHome) window.HireframeHome.send(q);
        }
      });
    }
    if (window.HireframeReception) {
      window.HireframeReception.ensureLoaded({
        lang: state.lang,
        hasServer: !!(srv.token),
        srvApi: srvApi,
        toast: toast,
        esc: esc,
        onRefresh: function () { loadTasks(); if (srv.token) scanFolder(true); },
        onViewUpdate: function () {
          if (state.view === "home") { if (window.HireframeHome) window.HireframeHome.update(); return; }
          if (state.view === "office" && !(window.HireframeReception && window.HireframeReception.isInputFocused())) {
            $("#view").innerHTML = viewOffice();
          }
        }
      });
    }
    if (window.HireframeHome) {
      window.HireframeHome.setContext({
        lang: state.lang, hasServer: !!(srv.token), srvApi: srvApi, toast: toast, esc: esc, state: state, tl: tl, t: t,
        stats: stats, followups: followList, philosophyMode: persMode,
        onRefresh: function () { loadTasks(); if (srv.token) scanFolder(true); }
      });
    }
    if (!state.intel && state.dir && state.dir.server) loadIntel();
    renderNav(); renderTop();
    var v = state.view, box = $("#view");
    document.body.classList.toggle("is-home", v === "home");
    if (v === "home" && window.HireframeHome) {
      if ($("#hmThread")) window.HireframeHome.update(); else window.HireframeHome.mount(box);
      return;
    }
    try {
      if (v === "dashboard" || v === "overview") box.innerHTML = viewDashboard();
      else if (v === "opportunities" || v === "today") box.innerHTML = viewOpportunities();
      else if (v === "onboarding") box.innerHTML = window.HireframeOnboarding ? window.HireframeOnboarding.view() : "";
      else if (v === "settings") { loadTasks(); box.innerHTML = settingsViewHtml(); }
      else if (v === "activity") { loadTasks(); box.innerHTML = viewActivity(); }
      else if (v === "office") { loadTasks(); loadLines(); box.innerHTML = viewOffice(); }
      else if (v === "tracker") { box.innerHTML = viewTracker(); renderTableBody(); }
      else if (v === "board") { box.innerHTML = viewBoard(); }
      else if (v === "log") { box.innerHTML = viewLog(); }
      else if (v === "inbox") box.innerHTML = viewInbox();
      else if (v === "review") box.innerHTML = viewReview();
      else if (v === "followups") box.innerHTML = viewFollowups();
      else if (v === "prepare") { box.innerHTML = viewPrepare(); }
      else if (v === "craft") box.innerHTML = viewCraft();
      else if (v === "proof") box.innerHTML = viewProof();
      else if (v === "steady") box.innerHTML = viewSteady();
      else if (v === "about") box.innerHTML = viewAbout();
      else box.innerHTML = viewDashboard();
    } catch (err) {
      box.innerHTML = '<section class="card c12"><h2>' + esc(state.lang === "es" ? "No se pudo cargar esta vista" : "Could not render this view") + '</h2><p class="muted">' + esc(err && err.message ? err.message : String(err)) + "</p></section>";
    }
  }

  /* ---------- Shared pieces ---------- */
  function tagFor(r) {
    var cls = r.stateKey === "interview" ? "accent" : r.stateKey === "rejected" ? "closed" : "";
    return '<span class="tag ' + cls + '">' + esc(r.stateText) + "</span>";
  }
  function card(cls, title, sub, body) {
    return '<section class="card ' + cls + '"><div class="card-head"><h2>' + esc(title) + "</h2>" + (sub ? "<p>" + esc(sub) + "</p>" : "") + "</div>" + body + "</section>";
  }

  function neverApplyList() {
    var pc = state.profileCache || {};
    return Array.isArray(pc.never_apply) ? pc.never_apply : [];
  }

  function recipeCtx() {
    return {
      lang: state.lang,
      rows: state.rows,
      neverApply: neverApplyList(),
      hasServer: !!srv.token,
      srvApi: srvApi,
      toast: toast,
      onApplied: function () { if (srv.token) scanFolder(true); else render(); }
    };
  }

  /* ---------- Dashboard (2.0) ---------- */
  function isClosedRow(r) {
    if (window.HireframeEligibility) return window.HireframeEligibility.isClosedOrIneligible(r);
    if (!r) return true;
    if (r.gated || r.stateKey === "rejected" || r.stateKey === "silent") return true;
    var st = String((r.raw && r.raw.status) || r.status || "").toLowerCase();
    var out = String(r.outcome || "").toLowerCase();
    return st === "closed" || st === "expired" || st === "withdrawn" || st === "skipped" || st === "not eligible" || st === "gated" || out === "withdrawn";
  }
  function roleFamilyOf(roleText) {
    var low = String(roleText || "").toLowerCase();
    if (/design\s*system|ui\s*engineer|design\s*ops/.test(low)) return "Design Systems";
    if (/product\s*design|ux\/ui|ui\/ux|ux\s*design|interaction/.test(low)) return "Product / UX Design";
    if (/research|uxr/.test(low)) return "User Research";
    if (/front.?end|react|typescript|web\s*dev/.test(low)) return "Frontend / UI Eng";
    if (/lead|head|director|principal|staff|manager/.test(low)) return "Design Leadership";
    return "Other";
  }
  function viewDashboard() {
    var s = stats();
    var es = state.lang === "es";
    var nApp = s.applied.length;
    var nInb = s.inbound.length;
    var nResp = s.heard.length;
    var nRespApp = s.heardApplied.length;
    var nInt = s.inter.length;
    var nOff = s.offers.length;
    var respRate = nApp
      ? (Math.round(1000 * nRespApp / nApp) / 10) + "% (" + nRespApp + "/" + nApp + (nInb ? (es ? ", +" + nInb + " entr." : ", +" + nInb + " inbound") : "") + ")"
      : (nInb ? (es ? "+" + nInb + (nInb === 1 ? " entrante" : " entrantes") : "+" + nInb + " inbound") : "—");
    var intRate = nResp ? (Math.round(1000 * nInt / nResp) / 10) + "% (" + nInt + "/" + nResp + ")" : "—";

    var kpis = [
      [nApp, (es ? "Candidaturas enviadas" : "Applications sent") + (nInb ? (es ? (nInb === 1 ? " · +1 entrante" : " · +" + nInb + " entrantes") : " · +" + nInb + " inbound") : ""), ""],
      [nResp, (es ? "Respuestas · " : "Responses · ") + respRate, ""],
      [nInt, (es ? "Entrevistas · " : "Interviews · ") + intRate, "accent"],
      [nOff, es ? "Ofertas" : "Offers", ""]
    ];
    var actionCentre = (window.HireframeEngine && window.HireframeEngine.actionCentreCard) ? window.HireframeEngine.actionCentreCard() : "";
    var h = welcomeHTML() + '<div class="grid12">' + actionCentre + '<div class="c12"><div class="kpis">' + kpis.map(function (i) {
      return '<div class="card kpi ' + i[2] + '"><div class="n">' + esc(i[0]) + '</div><div class="label">' + esc(i[1]) + "</div></div>";
    }).join("") + "</div></div>";

    // B. Pipeline health & natural guidance
    var bottleneck = nApp === 0
      ? (es ? "Aún no has enviado candidaturas. Inicia el flujo arriba para descubrir y preparar tus primeras ofertas." : "You haven't sent any applications yet. Start the workflow above to discover and prepare your first roles.")
      : (nRespApp / nApp < 0.15)
        ? (es ? "Tu punto clave ahora es conseguir respuestas: has enviado " + nApp + " candidaturas y recibido " + nRespApp + " respuestas. Conviene afinar el encaje y la claridad del CV antes de enviar más." : "Your main focus right now is getting responses: you have sent " + nApp + " applications and received " + nRespApp + " responses. Tightening role fit and CV clarity will help most.")
        : (nResp > 0 && nInt / nResp < 0.25)
          ? (es ? "Tu punto clave ahora es pasar de respuesta a entrevista: de " + nResp + " respuestas, " + nInt + " han llegado a entrevista. Prepara historias concretas para destacar." : "Your main focus right now is turning responses into interviews: out of " + nResp + " responses, " + nInt + " reached interview stage.")
          : (es ? "Tus conversiones van equilibradas para el volumen actual de candidaturas." : "Your application-to-interview pace looks balanced for your current volume.");
    var pipeBody = funnelHTML(s) + '<p class="callout info" style="margin-top:12px"><i>!</i><span>' + esc(bottleneck) + "</span></p>";
    h += card("c7", es ? "Salud del embudo" : "Pipeline health", es ? "Tasas con denominadores reales" : "Stage conversion with real denominators", pipeBody);

    // C. Weekly activity (last 7 days vs prior 7 days)
    var nowMs = state.ref.getTime(), dayMs = 86400000;
    function inWindow(d, a, b) { if (!d) return false; var diff = (nowMs - d.getTime()) / dayMs; return diff >= a && diff < b; }
    var wFound = state.rows.filter(function (r) { return inWindow(r.dFound, 0, 7); }).length;
    var wApp = state.rows.filter(function (r) { return inWindow(r.dApplied, 0, 7); }).length;
    var pApp = state.rows.filter(function (r) { return inWindow(r.dApplied, 7, 14); }).length;
    var wInt = state.rows.filter(function (r) {
      return r.reachedInterview && inWindow(r.dInterview || (r.stateKey === "interview" ? (r.dOutcome || r.dApplied) : null), 0, 7);
    }).length;
    var weekHtml = '<ul class="bars">' +
      '<li class="b-row"><span class="b-label">' + esc(es ? "Encontradas (7d)" : "Found (7d)") + '</span><span class="b-track"><i style="width:' + Math.min(100, wFound * 10) + '%"></i></span><span class="b-val">' + wFound + '</span></li>' +
      '<li class="b-row"><span class="b-label">' + esc(es ? "Enviadas (7d)" : "Sent (7d)") + '</span><span class="b-track"><i style="width:' + Math.min(100, wApp * 20) + '%"></i></span><span class="b-val">' + wApp + ' <small class="muted">(' + (es ? "ant: " : "prev: ") + pApp + ')</small></span></li>' +
      '<li class="b-row"><span class="b-label">' + esc(es ? "Entrevistas (7d)" : "Interviews (7d)") + '</span><span class="b-track"><i style="width:' + Math.min(100, wInt * 33) + '%"></i></span><span class="b-val">' + wInt + '</span></li>' +
      '</ul>' +
      '<div class="primary-action-row"><button type="button" class="btn sm ghost" data-act="recipe-open" data-recipe="analyze_bottlenecks">' + esc(es ? "Analizar cuellos de botella" : "Analyse bottlenecks") + '</button>' +
      '<a class="btn sm ghost" href="#review">' + esc(tl("nav.review")) + '</a></div>';
    h += card("c5", es ? "Actividad semanal" : "Weekly activity", es ? "Últimos 7 días frente a los 7 anteriores" : "Last 7 days vs prior 7 days", weekHtml);

    // E. Actions Today (single primary action per item)
    var fuDue = followList();
    var pendingProps = state.props.filter(function (p) { return p.status === "pending"; });
    var dashParts = window.HireframeEligibility
      ? window.HireframeEligibility.partitionOpportunities(state.rows, { neverApply: neverApplyList(), dreams: state.dreams })
      : null;
    var topOpps = (dashParts ? dashParts.opportunities : state.rows.filter(function (r) { return !isClosedRow(r) && !r.applied; }))
      .filter(function (r) { return r.score != null; })
      .sort(function (a, b) { return b.score - a.score; })
      .slice(0, 3);
    var actItems = [];
    if (pendingProps.length) {
      actItems.push('<li style="display:flex;justify-content:space-between;align-items:center;gap:12px;padding:10px 0;border-bottom:1px solid var(--line)">' +
        '<div><strong>' + esc(pendingProps.length + (es ? " propuestas pendientes de revisión" : " pending tracker proposals")) + '</strong><br><span class="muted small">' + esc(es ? "Detectadas por Iris desde tu correo" : "Detected by Iris from your inbox") + '</span></div>' +
        '<button type="button" class="btn sm accent" data-act="dash-proposals">' + esc(es ? "Revisar propuestas" : "Review proposals") + '</button></li>');
    }
    if (fuDue.length) {
      var firstFu = fuDue[0];
      actItems.push('<li style="display:flex;justify-content:space-between;align-items:center;gap:12px;padding:10px 0;border-bottom:1px solid var(--line)">' +
        '<div><strong>' + esc(fuDue.length + (es ? " seguimientos pendientes (21+ días)" : " follow-ups due (21+ days)")) + '</strong><br><span class="muted small">' + esc((es ? "Más antiguo: " : "Oldest: ") + firstFu.r.company + " · " + firstFu.d + "d") + '</span></div>' +
        '<a class="btn sm accent" href="#prepare">' + esc(es ? "Redactar seguimiento" : "Draft follow-up") + '</a></li>');
    }
    topOpps.forEach(function (r) {
      var idx = state.rows.indexOf(r);
      var rUrl = (r.raw && r.raw.url) || "";
      var rev = (window.HireframeEngine && window.HireframeEngine.findReviewItem) ? window.HireframeEngine.findReviewItem(r.company, r.role, rUrl) : null;
      var actBtns = rUrl
        ? '<button type="button" class="btn sm accent" data-act="opp-fill-form" data-i="' + idx + '">' + esc(es ? "Preparar" : "Prepare") + '</button>'
        : '<button type="button" class="btn sm accent" data-act="opp-prepare" data-i="' + idx + '">' + esc(es ? "Preparar candidatura" : "Prepare application") + '</button>';
      if (rev && rev.status !== "submitted") {
        actBtns += ' <button type="button" class="btn sm ghost" data-act="opp-open-review" data-id="' + esc(rev.id) + '">' + esc(es ? "Revisar y enviar" : "Review and send") + '</button>';
      }
      if (/^https?:\/\//.test(rUrl)) {
        actBtns += ' <a class="btn sm ghost" href="' + esc(rUrl) + '" target="_blank" rel="noopener noreferrer">' + esc(es ? "Abrir" : "Open") + '</a>';
      }
      actItems.push('<li style="display:flex;justify-content:space-between;align-items:center;gap:12px;padding:10px 0;border-bottom:1px solid var(--line)">' +
        '<div><strong>' + esc(r.company + " · " + r.role) + '</strong><br><span class="muted small">' + esc((es ? "Encaje " : "Fit ") + r.score.toFixed(1) + " · " + (r.source || "unknown")) + '</span></div>' +
        '<div class="fd-actions" style="margin:0">' + actBtns + '</div></li>');
    });
    var actionsBody = actItems.length
      ? '<ul style="list-style:none;margin:0;padding:0">' + actItems.join("") + '</ul>'
      : '<p class="empty">' + esc(es ? "Todo al día. Pulsa Buscar ofertas nuevas para traer más." : "All caught up. Press Find new jobs to bring in more.") + '</p>';
    h += card("c12", es ? "Acciones para hoy" : "Actions today", es ? "Una acción principal clara por elemento" : "One clear primary action per item", actionsBody);

    // D. Response Patterns (time to response, source, role family)
    var respDays = s.applied.filter(function (r) {
      var dr = r.dResponded || (r.outcome && r.outcome !== "no-response" ? r.dOutcome : null);
      return r.dApplied && dr && dr >= r.dApplied;
    }).map(function (r) {
      var dr = r.dResponded || r.dOutcome;
      return days(r.dApplied, dr);
    }).sort(function (a, b) { return a - b; });
    var respTimeText = respDays.length >= 3
      ? (es ? "Mediana: " : "Median: ") + respDays[Math.floor(respDays.length / 2)] + "d (" + respDays[0] + "–" + respDays[respDays.length - 1] + "d, n=" + respDays.length + ")"
      : (es ? "Datos insuficientes (<3 respuestas con fecha)" : "Insufficient data (<3 dated responses)");
    var byFam = {};
    s.applied.forEach(function (r) {
      var fam = roleFamilyOf(r.role);
      byFam[fam] = byFam[fam] || { a: 0, h: 0 };
      byFam[fam].a++;
      if (r.reachedResponse) byFam[fam].h++;
    });
    var famKeys = Object.keys(byFam).sort(function (a, b) { return byFam[b].a - byFam[a].a; });
    var famHtml = famKeys.length
      ? '<ul class="bars">' + famKeys.map(function (k) {
        var v = byFam[k];
        var pctV = Math.round(100 * v.h / v.a);
        return '<li class="b-row"><span class="b-label">' + esc(k) + '</span><span class="b-track"><i style="width:' + pctV + '%"></i></span><span class="b-val">' + v.h + "/" + v.a + '</span></li>';
      }).join("") + '</ul>'
      : '<p class="empty">' + esc(tl("noapps")) + '</p>';
    h += card("c6", es ? "Patrones de respuesta" : "Response patterns", respTimeText, famHtml);
    h += card("c6", tl("card.sources"), tl("card.sources.s"), sourcesHTML());
    loadLines();
    var dashPhil = "";
    if (window.HireframePhilosophy) {
      var dSit = persSituation();
      var dPhCtx = dSit === "rejections" ? "today_rejections" : dSit === "overload" ? "today_overload" : "today_steady";
      dashPhil = window.HireframePhilosophy.render(dPhCtx, "conversational");
    }
    h += (dashPhil || persCard("top"));
    return h + "</div>";
  }
  function viewOverview() { return viewDashboard(); }
  function welcomeHTML() {
    if (state.dirState === "ready" || !state.isSample || state.welcomeOff || fetchStore("jo.welcome") === "off") return "";
    return '<section class="card welcome" aria-labelledby="welcomeT"><div><span class="label">' + esc(tl("welcome.k")) + '</span><h2 id="welcomeT">' + esc(tl("welcome.t")) + "</h2><p>" + esc(tl("welcome.s")) + '</p></div><div class="welcome-act"><a class="btn accent" href="../setup/index.html">' + esc(tl("welcome.go")) + '</a><button class="btn ghost" type="button" data-act="welcome-off">' + esc(tl("welcome.no")) + "</button></div></section>";
  }
  function funnelHTML(s) {
    var steps = [["f.logged", s.rows.length], ["f.passed", s.rows.length - s.gated.length], ["f.applied", s.applied.length], ["f.heard", s.heard.length], ["f.inter", s.inter.length]];
    var top = steps[0][1] || 1, n = s.applied.length, nInb = s.inbound ? s.inbound.length : 0;
    var es = state.lang === "es";
    var inbNote = nInb === 1
      ? (es ? "Incluye 1 oportunidad entrante en Respuestas/Entrevistas (no contada como Candidaturas enviadas)." : "Includes 1 inbound opportunity in Responses/Interviews (not counted as Applications sent).")
      : (es ? "Incluye " + nInb + " oportunidades entrantes en Respuestas/Entrevistas (no contadas como Candidaturas enviadas)." : "Includes " + nInb + " inbound opportunities in Responses/Interviews (not counted as Applications sent).");
    return '<ol class="funnel">' + steps.map(function (st, i) {
      var of = i === 3 && nInb ? (s.applied.length + nInb) : (i ? steps[i - 1][1] : 0);
      var sub = i ? pct(st[1], of) + " " + (i === 3 && nInb ? (es ? "de enviadas + entr." : "of sent + inbound") : tl("f.prev")) : "";
      return '<li class="f-row"><div class="f-label">' + esc(tl(st[0])) + '</div><div class="f-track" aria-hidden="true"><div class="f-bar" style="width:' + (100 * st[1] / top) + '%"></div></div><div class="f-val">' + st[1] + (sub ? " <small>" + esc(sub) + "</small>" : "") + "</div></li>";
    }).join("") + "</ol>" +
      (nInb ? '<p class="caveat">' + esc(inbNote) + "</p>" : "") +
      "<p class=\"caveat\">" + esc(n < 30 ? t("caveat.small", { n: n }) : tl("caveat.mid")) + "</p>";
  }
  function oddsCard(s) {
    var n = s.applied.length + (s.inbound ? s.inbound.length : 0), k = s.inter.length, w = wilson(k, n), p = n ? 100 * k / n : 0;
    var est = k ? t("odds.about", { p: fmt(p) }) : t("odds.none", { n: n });
    var cap = t(n < 30 ? "odds.range" : "odds.range2", { a: fmt(w[0] * 100), b: fmt(w[1] * 100), n: n });
    var scale = Math.max(w[1] * 100, 5) * 1.1;
    return '<section class="card meter" style="height:100%"><span class="label" style="color:var(--calm)">' + esc(tl("steady.k")) + '</span><div class="card-head" style="margin:8px 0 0"><h2>' + esc(tl("odds.k")) + '</h2></div><p class="est num">' + esc(est) +
      '</p><div class="track" role="img" aria-label="' + esc(est) + '"><div class="fill" style="left:' + (100 * w[0] * 100 / scale) + '%;width:' + Math.max(1, 100 * (w[1] - w[0]) * 100 / scale) + '%"></div><div class="tick" style="left:' + (100 * p / scale) + '%"></div></div><p class="caveat" style="margin-top:8px">' + esc(cap) + "</p></section>";
  }
  function fitHTML() {
    var scored = state.rows.filter(function (r) { return r.score != null && !isClosedRow(r); }).sort(function (a, b) { return b.score - a.score; });
    if (!scored.length) return '<p class="empty">' + esc(tl("fit.none")) + "</p>";
    var list = '<ul class="fit-list" aria-label="' + esc(tl("a11y.fit")) + '" tabindex="0">' + scored.map(function (r) {
      return '<li><button type="button" class="fit-item" aria-pressed="' + (r === state.selected) + '" data-act="select" data-i="' + state.rows.indexOf(r) + '"><span class="fit-score">' + r.score.toFixed(1) + '</span><span><span>' + esc(r.company) + '</span><br><span class="fit-role">' + esc(r.role) + "</span></span>" + tagFor(r) + "</button></li>";
    }).join("") + "</ul>";
    return '<div class="fit">' + list + '<div class="radar" aria-live="polite">' + radarHTML() + "</div></div>";
  }
  function pt(cx, cy, r, k, n) { var a = -Math.PI / 2 + (2 * Math.PI * k) / n; return [cx + r * Math.cos(a), cy + r * Math.sin(a)]; }
  function radarHTML() {
    var r = state.selected;
    if (!r) return '<p class="empty">' + esc(tl("fit.select")) + "</p>";
    var head = "<h3>" + esc(r.company) + '</h3><p class="sub">' + esc(r.role) + " · " + (r.score != null ? t("fit.overall", { s: r.score.toFixed(1) }) : tl("fit.unscored")) + " · " + esc(r.stateText) + "</p>";
    if (!r.dims) return head + '<p class="radar-note">' + esc(tl("fit.nodims")) + "</p>" + (r.notes ? '<p class="radar-note">' + esc(r.notes) + "</p>" : "");
    var size = 360, c = size / 2, R = 120, n = DIMS.length, svg = "", ring;
    for (ring = 1; ring <= 5; ring++) svg += '<polygon points="' + DIMS.map(function (_, k) { return pt(c, c, R * ring / 5, k, n).join(","); }).join(" ") + '" fill="none" stroke="var(--line-strong)" opacity=".45"/>';
    DIMS.forEach(function (d, k) {
      var e = pt(c, c, R, k, n), l = pt(c, c, R + 26, k, n), anc = l[0] < c - 8 ? "end" : l[0] > c + 8 ? "start" : "middle";
      svg += '<line x1="' + c + '" y1="' + c + '" x2="' + e[0] + '" y2="' + e[1] + '" stroke="var(--line-strong)" opacity=".45"/><text x="' + l[0] + '" y="' + (l[1] + 4) + '" text-anchor="' + anc + '" fill="var(--ink-muted)" font-size="11" letter-spacing="1.2" font-family="var(--sans)">' + esc(tl(DIM_KEY[d]).toUpperCase()) + "</text>";
    });
    svg += '<polygon points="' + r.dims.map(function (v, k) { return pt(c, c, R * Math.max(0, Math.min(5, v)) / 5, k, n).join(","); }).join(" ") + '" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.6" stroke-linejoin="round"/>';
    r.dims.forEach(function (v, k) { var p = pt(c, c, R * v / 5, k, n); svg += '<circle cx="' + p[0] + '" cy="' + p[1] + '" r="3.5" fill="var(--accent)"/>'; });
    var list = DIMS.map(function (d, k) { return "<li><span>" + esc(tl(DIM_KEY[d])) + '</span><span class="dim-bar"><i style="width:' + (r.dims[k] * 20) + '%"></i></span><b>' + r.dims[k] + "</b></li>"; }).join("");
    return head + '<svg viewBox="' + [-60, 0, 480, 360].join(" ") + '" role="img" aria-label="' + esc(r.company) + ": " + DIMS.map(function (d, k) { return tl(DIM_KEY[d]) + " " + r.dims[k]; }).join(", ") + '">' + svg + '</svg><ul class="dim-list">' + list + "</ul>" + (r.notes ? '<p class="radar-note">' + esc(r.notes) + "</p>" : "");
  }
  function swarmLabel(apps) {
    var g = { interview: [], rejected: [], other: [] };
    apps.forEach(function (a) { (g[a.reachedInterview ? "interview" : a.stateKey === "rejected" ? "rejected" : "other"]).push(a.score); });
    function part(k, lbl) { var v = g[k]; if (!v.length) return ""; var m = v.reduce(function (p, c) { return p + c; }, 0) / v.length; return tl(lbl) + ": " + v.length + ", " + m.toFixed(1); }
    return [tl("card.swarm") + ". " + tl("kpi.applied") + " " + apps.length, part("interview", "lg.int"), part("rejected", "lg.rej"), part("other", "lg.wait")].filter(Boolean).join(". ");
  }
  function swarmHTML() {
    var apps = state.rows.filter(function (r) { return (r.applied || r.inbound) && r.score != null; });
    if (!apps.length) return '<p class="empty">' + esc(tl("swarm.none")) + "</p>";
    var W = 1000, H = 200, padL = 20, padR = 20, base = 140;
    var min = Math.min(3, Math.floor(Math.min.apply(null, apps.map(function (a) { return a.score; }))));
    function x(s) { return padL + (W - padL - padR) * (s - min) / (5 - min); }
    var svg = '<line x1="' + padL + '" x2="' + (W - padR) + '" y1="' + base + '" y2="' + base + '" stroke="var(--line-strong)"/>';
    for (var tk = min; tk <= 5.001; tk += 0.5) svg += '<line x1="' + x(tk) + '" x2="' + x(tk) + '" y1="' + base + '" y2="' + (base + 6) + '" stroke="var(--line-strong)"/><text x="' + x(tk) + '" y="' + (base + 26) + '" text-anchor="middle" fill="var(--ink-muted)" font-size="13" font-family="var(--sans)">' + tk.toFixed(1) + "</text>";
    var gx = x(4);
    svg += '<line x1="' + gx + '" x2="' + gx + '" y1="14" y2="' + base + '" stroke="var(--accent)" stroke-dasharray="3 5"/><text x="' + (gx + 8) + '" y="24" fill="var(--accent)" font-size="12" letter-spacing="1.2" font-family="var(--sans)">' + esc(tl("swarm.rec").toUpperCase()) + "</text>";
    var bk = {};
    apps.slice().sort(function (a, b) { return a.score - b.score; }).forEach(function (a) {
      var key = Math.round(a.score * 10), kk = bk[key] = (bk[key] || 0) + 1, cy = base - 12 - (kk - 1) * 20, cx = x(a.score), ti = esc(a.company) + ", " + a.score.toFixed(1) + ", " + esc(a.stateText);
      if (a.reachedInterview) svg += '<circle cx="' + cx + '" cy="' + cy + '" r="8" fill="var(--accent)"><title>' + ti + "</title></circle>";
      else if (a.stateKey === "rejected") svg += '<circle cx="' + cx + '" cy="' + cy + '" r="8" fill="var(--ink-faint)"><title>' + ti + "</title></circle>";
      else svg += '<circle cx="' + cx + '" cy="' + cy + '" r="7" fill="none" stroke="var(--ink)" stroke-width="1.5"><title>' + ti + "</title></circle>";
    });
    return '<div class="swarm"><svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="' + esc(swarmLabel(apps)) + '">' + svg + '</svg><div class="legend"><span class="l-int">' + esc(tl("lg.int")) + '</span><span class="l-rej">' + esc(tl("lg.rej")) + '</span><span class="l-wait">' + esc(tl("lg.wait")) + "</span></div></div>" +
      '<p class="caveat">' + esc(t(apps.length < 30 ? "swarm.n" : "swarm.n2", { n: apps.length })) + "</p>";
  }
  function gatesHTML() {
    var counts = {};
    state.rows.filter(function (r) { return r.gated; }).forEach(function (r) { var k = r.gate.replace(/^fail:?/, "") || "other"; counts[k] = (counts[k] || 0) + 1; });
    var keys = Object.keys(counts).sort(function (a, b) { return counts[b] - counts[a]; });
    if (!keys.length) return '<p class="empty">' + esc(tl("none")) + "</p>";
    var top = counts[keys[0]];
    return '<ul class="bars">' + keys.map(function (k) { return '<li class="b-row"><span class="b-label">' + esc(k) + '</span><span class="b-track" aria-hidden="true"><i style="width:' + (100 * counts[k] / top) + '%"></i></span><span class="b-val">' + counts[k] + "</span></li>"; }).join("") + "</ul>";
  }
  function sourcesHTML() {
    var by = {};
    state.rows.filter(function (r) { return r.applied || r.inbound; }).forEach(function (r) {
      var s = r.source || "unknown";
      by[s] = by[s] || { a: 0, h: 0, i: 0 };
      if (r.applied) by[s].a++;
      if (r.reachedResponse) by[s].h++;
      if (r.reachedInterview) by[s].i++;
    });
    var keys = Object.keys(by).sort(function (a, b) { return (by[b].a || by[b].h) - (by[a].a || by[a].h); });
    if (!keys.length) return '<p class="empty">' + esc(tl("noapps")) + "</p>";
    var top = Math.max(1, by[keys[0]].a || by[keys[0]].h);
    return '<ul class="bars">' + keys.map(function (k) { var v = by[k]; return '<li class="b-row"><span class="b-label">' + esc(k) + '</span><span class="b-track" aria-hidden="true"><i style="width:' + (100 * v.a / top) + '%"></i></span><span class="b-val" aria-hidden="true">' + v.a + " / " + v.h + " / " + v.i + '</span><span class="sr">' + esc(t("src.read", { a: v.a, h: v.h, i: v.i })) + "</span></li>"; }).join("") + "</ul>";
  }
  function waitingHTML() {
    var list = state.rows.filter(function (r) { return r.stateKey === "waiting" && r.dApplied; }).map(function (r) { return { r: r, d: days(r.dApplied, state.ref) }; }).filter(function (x) { return x.d >= 14; }).sort(function (a, b) { return b.d - a.d; });
    return list.length ? '<ul class="waiting" tabindex="0" aria-label="' + esc(tl("a11y.list")) + '">' + list.map(function (x) {
      return '<li><span class="d num">' + x.d + " <small>" + esc(tl("wait.days")) + "</small></span><span>" + esc(x.r.company) + ' <span class="fit-role">' + esc(x.r.role) + "</span></span>" + (x.d >= 30 ? '<span class="tag accent">' + esc(tl("wait.follow")) + "</span>" : '<span class="tag">14+</span>') + "</li>";
    }).join("") + "</ul>" : '<p class="empty">' + esc(tl("wait.none")) + "</p>";
  }


  /* ---------- Follow-ups ---------- */
  function lastSent(r) {
    var m, last = null, re = /\[(\d{4}-\d{2}-\d{2})\] Follow-up sent/g;
    while ((m = re.exec(r.raw.notes || ""))) last = m[1];
    return last ? toDate(last) : null;
  }
  function followList() {
    var out = [];
    state.rows.forEach(function (r, i) {
      if (r.stateKey === "waiting" && r.dApplied) { var d = days(r.dApplied, state.ref); if (d >= 21) out.push({ r: r, i: i, d: d }); }
    });
    return out.sort(function (a, b) { return b.d - a.d; });
  }
  var FU = {
    en: {
      check: "Hello,\n\nI applied for the {role} role at {co} on {date} and wanted to check where things stand. I am still interested and happy to send anything else you need.\n\nThank you for your time.\n\n{sig}",
      close: "Hello,\n\nI applied for the {role} role at {co} on {date} and have not heard back. If the role is still open, I would be glad to hear where it stands. If it has been filled, no problem, and thank you for considering me.\n\n{sig}"
    },
    es: {
      check: "Hola,\n\nMe presenté al puesto de {role} en {co} el {date} y quería saber cómo va el proceso. Mantengo mi interés y puedo enviar lo que necesitéis.\n\nGracias por tu tiempo.\n\n{sig}",
      close: "Hola,\n\nMe presenté al puesto de {role} en {co} el {date} y no he recibido respuesta. Si la vacante sigue abierta, me gustaría saber en qué punto está. Si ya está cubierta, sin problema, y gracias por tener en cuenta mi candidatura.\n\n{sig}"
    }
  };
  function fuMe() {
    var pc = state.profileCache || {};
    var n = fetchStore("jo.me.name") || pc.name || "";
    var l = fetchStore("jo.me.link") || pc.portfolio || "";
    return { name: n, link: l };
  }
  function fuDraft(r, lang, tone) {
    var me = fuMe(), d = r.dApplied;
    var date = d.toLocaleDateString(lang === "es" ? "es-ES" : "en-GB", { day: "numeric", month: "long" });
    var sig = me.name || I["fu.ph.name"][lang === "es" ? 1 : 0];
    if (me.link) sig += "\n" + I["fu.link.line"][lang === "es" ? 1 : 0] + me.link;
    return FU[lang][tone].split("{role}").join(r.role || "").split("{co}").join(r.company || "").split("{date}").join(date).split("{sig}").join(sig);
  }
  function fuCurrent() {
    var f = state.fu, x = state.rows[f.open]; if (!x) return null;
    var d = days(x.dApplied, state.ref);
    return { r: x, lang: f.lang || state.lang, tone: f.tone || (d >= 45 ? "close" : "check") };
  }
  function fuRefill() {
    var c = fuCurrent(); if (!c) return;
    state.fu.text = fuDraft(c.r, c.lang, c.tone); state.fu.edited = false;
  }
  function viewFollowups() {
    var list = followList();
    var phHtml = (list.length && window.HireframePhilosophy) ? window.HireframePhilosophy.render("followups_silence", "inline") : "";
    var h = '<p class="muted" style="max-width:62ch;margin-bottom:16px">' + esc(tl("fu.intro")) + "</p>" + phHtml;
    if (!list.length) return h + '<section class="card"><p class="empty">' + esc(tl("fu.none")) + "</p></section>";
    h += '<div class="fu-list">' + list.map(function (x) {
      var open = state.fu.open === x.i, sent = lastSent(x.r), tag = "";
      if (sent) { var n = days(sent, state.ref); tag = '<span class="tag calm">' + esc(n <= 0 ? tl("fu.agotoday") : t("fu.ago", { n: n })) + "</span>"; }
      var row = '<div class="fu-row"><span class="d num">' + x.d + " <small>" + esc(tl("fu.days")) + "</small></span><span class=\"fu-who\">" + esc(x.r.company) + ' <span class="fit-role">' + esc(x.r.role) + "</span></span>" + tag +
        '<button class="btn ' + (open ? "ghost" : "") + '" type="button" data-act="' + (open ? "fu-close" : "fu-open") + '" data-i="' + x.i + '">' + esc(tl(open ? "fu.hide" : "fu.draft")) + "</button></div>";
      return '<section class="card fu">' + row + (open ? fuPanel(x) : "") + "</section>";
    }).join("") + "</div>";
    return h + '<p class="steady wit" style="margin:16px 0 0;padding:16px 20px">' + esc(tl("fu.wit")) + "</p>";
  }
  function fuPanel(x) {
    var c = fuCurrent(), me = fuMe();
    var seg = function (act, cur, opts) {
      return '<div class="seg" role="group">' + opts.map(function (o) { return '<button type="button" data-act="' + act + '" data-v="' + o[0] + '" aria-pressed="' + (cur === o[0]) + '">' + esc(o[1]) + "</button>"; }).join("") + "</div>";
    };
    return '<div class="fu-panel"><div class="fu-controls"><div><span class="label">' + esc(tl("fu.lang")) + "</span>" + seg("fu-lang", c.lang, [["en", "EN"], ["es", "ES"]]) + '</div><div><span class="label">' + esc(tl("fu.tone")) + "</span>" +
      seg("fu-tone", c.tone, [["check", tl("fu.t.check")], ["close", tl("fu.t.close")]]) + "</div></div>" +
      '<div class="fu-me"><label><span class="label">' + esc(tl("fu.name")) + '</span><input id="fuName" type="text" value="' + esc(me.name) + '" autocomplete="name"></label><label><span class="label">' + esc(tl("fu.link")) + '</span><input id="fuLink" type="url" value="' + esc(me.link) + '" placeholder="https://"></label></div>' +
      '<label><span class="label">' + esc(tl("fu.draftlabel")) + '</span><textarea id="fuText" rows="9">' + esc(state.fu.text) + '</textarea></label>' +
      '<div class="fu-actions"><button class="btn accent" type="button" data-act="fu-copy">' + esc(tl("fu.copy")) + '</button><button class="btn" type="button" data-act="fu-sent" data-i="' + x.i + '">' + esc(tl("fu.sent")) + '</button><button class="btn ghost" type="button" data-act="fu-noreply" data-i="' + x.i + '">' + esc(tl("fu.noreply")) + "</button></div></div>";
  }
  function fuCopy() {
    var txt = $("#fuText") ? $("#fuText").value : state.fu.text;
    var done = function () { toast(tl("fu.copied")); };
    if (navigator.clipboard && navigator.clipboard.writeText) { navigator.clipboard.writeText(txt).then(done, function () { fuCopyOld(txt); done(); }); }
    else { fuCopyOld(txt); done(); }
  }
  function fuCopyOld(txt) { var ta = $("#fuText"); if (ta) { ta.focus(); ta.select(); try { document.execCommand("copy"); } catch (e) { /* ignore */ } } }

  /* ---------- Proof ---------- */
  var PR_FORMATS = [["", "pr.fmt.none"], ["web", "pr.fmt.web"], ["design", "pr.fmt.design"], ["pdf", "pr.fmt.pdf"], ["platform", "pr.fmt.platform"], ["nowhere", "pr.fmt.nowhere"]];
  function prManual() {
    var m = {}; try { m = JSON.parse(fetchStore("jo.proof") || "{}") || {}; } catch (e) { m = {}; }
    return { pos: !!m.pos, sig: !!m.sig, fmt: m.fmt || "", cases: Math.max(0, Math.min(3, +m.cases || 0)) };
  }
  function prSave(m) { store("jo.proof", JSON.stringify(m)); }
  function toObjs(text) {
    return parseCSV(text).map(function (r) { var o = {}; Object.keys(r).forEach(function (k) { o[k.trim()] = String(r[k] || "").trim(); }); return o; }).filter(function (o) { return o.hook; });
  }
  function parseVault(text) {
    var atoms = [], sec = "";
    String(text).split(/\r?\n/).forEach(function (ln) {
      var h = /^#{2,3}\s+(.*)$/.exec(ln); if (h) { sec = h[1].trim(); return; }
      var m = /^\s*-\s*\[([A-Za-z]\d+)\]\[([MREQmreq])\](\[NDA\])?\s*(.*)$/.exec(ln); if (!m) return;
      var txt = m[4], rel = /\(rel:\s*(high|some|low)\)\s*$/i.exec(txt);
      if (rel) txt = txt.slice(0, rel.index).trim();
      atoms.push({ id: m[1].toUpperCase(), grade: m[2].toUpperCase(), nda: !!m[3], text: txt, rel: rel ? rel[1].toLowerCase() : "", sec: sec, parked: /^parked/i.test(sec), retired: /^retired/i.test(sec) });
    });
    return atoms;
  }
  function prChecks(hooks, vault) {
    var byId = {}; (vault || []).forEach(function (a) { byId[a.id] = a; });
    var perDoc = {}; hooks.forEach(function (h) { if (h.status === "placed" && h.kind === "plant") perDoc[h.placed_in] = (perDoc[h.placed_in] || 0) + 1; });
    return hooks.map(function (h) {
      var w = [], g = (h.grade || "").toUpperCase(), sc = parseFloat(h.score), placed = h.status === "placed", live = placed || h.status === "drafted";
      if (placed && (g === "E" || g === "Q")) w.push("w.eq");
      if (live && !isNaN(sc) && sc < 4) w.push("w.low");
      if (placed && !h.story) w.push("w.story");
      if (vault) { var a = byId[(h.atom || "").toUpperCase()]; if (!a) w.push("w.missing"); else if (a.grade !== g) w.push("w.grade"); }
      if (placed && h.kind === "plant" && perDoc[h.placed_in] > 3) w.push("w.cap");
      return w;
    });
  }
  function viewProof() {
    var P = state.proof, m = prManual(), hooks = P.hooks, vault = P.vault, chk = hooks ? prChecks(hooks, vault) : [];
    var placed = hooks ? hooks.filter(function (h) { return h.status === "placed"; }) : [];
    var plantsOK = !!hooks && placed.length > 0 && !placed.some(function (h, i) { var g = (h.grade || "").toUpperCase(); return g === "E" || g === "Q"; });
    var storiesOK = !!hooks && placed.length > 0 && placed.every(function (h) { return !!h.story; });
    var items = [
      ["pos", m.pos, tl("pr.pos"), '<button class="btn ghost" type="button" data-act="proof-tick" data-k="pos" aria-pressed="' + (m.pos ? "true" : "false") + '">' + esc(tl(m.pos ? "pr.done" : "pr.mark")) + "</button>"],
      ["sig", m.sig, tl("pr.sig"), '<button class="btn ghost" type="button" data-act="proof-tick" data-k="sig" aria-pressed="' + (m.sig ? "true" : "false") + '">' + esc(tl(m.sig ? "pr.done" : "pr.mark")) + "</button>"],
      ["fmt", !!m.fmt, tl("pr.fmt"), '<select id="proofFmt" aria-label="' + esc(tl("pr.fmt")) + '">' + PR_FORMATS.map(function (f) { return '<option value="' + f[0] + '"' + (m.fmt === f[0] ? " selected" : "") + ">" + esc(tl(f[1])) + "</option>"; }).join("") + "</select>"],
      ["cases", m.cases >= 3, tl("pr.cases") + ": " + m.cases + " / 3", '<span class="stepper"><button class="btn ghost" type="button" data-act="proof-cases" data-d="-1" aria-label="' + esc(tl("pr.less")) + '">−</button><button class="btn ghost" type="button" data-act="proof-cases" data-d="1" aria-label="' + esc(tl("pr.more")) + '">+</button></span>'],
      ["plants", plantsOK, tl("pr.plants"), hooks ? "" : '<span class="muted small">' + esc(tl("pr.needhooks")) + "</span>"],
      ["stories", storiesOK, tl("pr.stories"), hooks ? "" : '<span class="muted small">' + esc(tl("pr.needhooks")) + "</span>"]
    ];
    var done = items.filter(function (x) { return x[1]; }).length;
    var list = '<ul class="chk">' + items.map(function (x) { return '<li class="' + (x[1] ? "ok" : "") + '"><i aria-hidden="true">' + (x[1] ? "✓" : "") + "</i><span>" + esc(x[2]) + "</span>" + x[3] + "</li>"; }).join("") + "</ul>";
    var h = '<p class="muted" style="max-width:66ch;margin-bottom:' + (hooks || vault ? 16 : 8) + 'px">' + esc(tl("proof.intro")) + "</p>" + (hooks || vault ? "" : '<p class="proof-empty">' + esc(tl("proof.empty")) + "</p>") + "<div class=\"grid12\">";
    h += '<section class="card c5"><div class="card-head"><h2>' + esc(tl("proof.k")) + '</h2><p>' + esc(tl("proof.sub")) + '</p></div><p class="proof-big">' + esc(t("proof.of", { n: done, t: items.length })) + "</p>" + list + "</section>";
    // vault card
    var vb;
    if (!vault) vb = '<p class="empty">' + esc(tl("vault.none")) + "</p>";
    else {
      var live = vault.filter(function (a) { return !a.parked && !a.retired; }), cnt = { M: 0, R: 0, E: 0, Q: 0 }; live.forEach(function (a) { cnt[a.grade]++; });
      var parked = vault.filter(function (a) { return a.parked; }).length;
      var unlock = live.filter(function (a) { return (a.grade === "E" || a.grade === "Q") && a.rel === "high"; });
      vb = '<div class="grades">' + ["M", "R", "E", "Q"].map(function (g) { return '<div class="gr gr-' + g + '"><b class="num">' + cnt[g] + "</b><span>" + esc(tl("g." + g)) + "</span></div>"; }).join("") + "</div>" +
        '<p class="muted small">' + esc(t("vault.parked", { n: parked })) + "</p>" +
        '<h3 class="sub-h">' + esc(tl("vault.unlock")) + '</h3><p class="muted small">' + esc(tl("vault.unlock.sub")) + "</p>" +
        (unlock.length ? '<ul class="unlock">' + unlock.slice(0, 8).map(function (a) { return "<li><span class=\"tag\">" + esc(a.id) + " " + esc(a.grade) + "</span> " + esc(a.text) + "</li>"; }).join("") + "</ul>" : '<p class="empty">' + esc(tl("vault.allgood")) + "</p>");
    }
    h += '<section class="card c7"><div class="card-head"><h2>' + esc(tl("vault.k")) + "</h2><p>" + esc(P.vl ? P.vl : tl("vault.sub")) + "</p></div>" + vb + "</section>";
    // ledger
    var lb;
    if (!hooks) lb = '<p class="empty">' + esc(tl("led.none")) + "</p>";
    else {
      var look = chk.filter(function (w) { return w.length; }).length;
      lb = '<p class="muted small" style="margin-bottom:12px">' + esc(t("led.sum", { p: placed.length, c: look })) + '</p><div class="table-wrap"><table class="craft-table"><thead><tr><th>' + ["led.th.h", "led.th.k", "led.th.a", "led.th.g", "led.th.s", "led.th.p", "led.th.st", "led.th.c"].map(function (k) { return esc(tl(k)); }).join("</th><th>") + "</th></tr></thead><tbody>" +
        hooks.map(function (x, i) {
          var w = chk[i];
          return "<tr><td>" + esc(x.hook) + "</td><td class=\"muted\">" + esc(x.kind) + "</td><td class=\"muted\">" + esc(x.atom) + "</td><td>" + esc((x.grade || "").toUpperCase()) + "</td><td class=\"num\">" + esc(x.score) + "</td><td class=\"muted\">" + esc(x.placed_in) + "</td><td>" + esc(x.status) + "</td><td>" +
            (w.length ? w.map(function (k) { return '<span class="tag warn">' + esc(tl(k)) + "</span>"; }).join(" ") : '<span class="muted">' + esc(tl("led.ok")) + "</span>") + "</td></tr>";
        }).join("") + "</tbody></table></div>";
    }
    h += '<section class="card c12"><div class="card-head"><h2>' + esc(tl("led.k")) + "</h2><p>" + esc(P.hl ? P.hl : tl("led.sub")) + "</p></div>" + lb + "</section></div>";
    return h;
  }
  function loadHooks(text, label) { state.proof.hooks = toObjs(text); state.proof.hl = label || ""; render(); }
  function loadVault(text, label) { state.proof.vault = parseVault(text); state.proof.vl = label || ""; render(); }

  /* ---------- Craft ---------- */
  function craftGroups(by) {
    var g = {}, untagged = 0;
    state.rows.forEach(function (r) {
      if (!r.applied) return;
      var v = (r.raw[by] || "").trim();
      if (!v) { untagged++; return; }
      var o = g[v] || (g[v] = { v: v, n: 0, heard: 0, inter: 0, young: 0 });
      o.n++;
      var replied = r.outcome && r.outcome !== "no-response";
      if (replied) o.heard++;
      else if (!r.outcome && r.dApplied && days(r.dApplied, state.ref) < 21) o.young++;
      if (r.stateKey === "interview") o.inter++;
    });
    var list = Object.keys(g).map(function (k) { return g[k]; }).sort(function (a, b) { return b.n - a.n; });
    return { list: list, untagged: untagged };
  }
  function craftCandidates() {
    var out = [];
    var na = neverApplyList();
    state.rows.forEach(function (r, i) {
      var ok = window.HireframeEligibility
        ? window.HireframeEligibility.isEligibleForCraftSelector(r, { neverApply: na })
        : (!r.gated && !r.applied && !r.outcome && r.raw.status !== "skipped" && r.company);
      if (ok) out.push({ r: r, i: i });
    });
    return out.slice(-30).reverse();
  }
  function craftPrompt(k) {
    if (k === "cv") return tl("craft.t.cv");
    if (k === "pf") return tl("craft.t.pf");
    var c = state.rows[state.craft.pick];
    return t("craft.t.tune", { co: c ? c.company : "[company]", role: c ? c.role : "[role]" });
  }
  function viewCraft() {
    var es = state.lang === "es";
    var by = state.craft.by, G = craftGroups(by);
    var h = '<p class="muted" style="max-width:66ch;margin-bottom:16px">' + esc(tl("craft.intro")) + "</p>";

    // Integrated CV & Portfolio Actions (no Montaigne banner, no copy-paste wall)
    var cand = craftCandidates();
    var opts = '<option value="-1">' + esc(tl("craft.p.nopick")) + "</option>" + cand.map(function (c) { return '<option value="' + c.i + '"' + (state.craft.pick === c.i ? " selected" : "") + ">" + esc(c.r.company + " · " + c.r.role) + "</option>"; }).join("");
    h += '<div class="grid12" style="margin-bottom:20px">';
    h += '<section class="card c6"><div class="card-head"><h2>' + esc(es ? "Revisión y mejora del CV" : "CV quality & improvements") + '</h2><p>' + esc(es ? "Milo audita tu career-context.md y propone cambios línea a línea sin inventar datos." : "Milo audits your career-context.md and proposes line-level edits without fabricating facts.") + '</p></div>' +
      '<div class="primary-action-row"><button type="button" class="btn accent" data-act="recipe-open" data-recipe="review_improve_cv">' + esc(es ? "Revisar y mejorar CV" : "Review & improve CV") + '</button>' +
      '<a class="btn ghost" href="#proof">' + esc(es ? "Ver banco de pruebas" : "Open proof bank") + '</a></div></section>';
    h += '<section class="card c6"><div class="card-head"><h2>' + esc(es ? "Casos de portafolio por oferta" : "Portfolio case-study selector") + '</h2><p>' + esc(es ? "Selecciona una oportunidad para ordenar tus casos de estudio confirmados." : "Pick an opportunity to rank and attach your confirmed case studies.") + '</p></div>' +
      '<label class="craft-pick"><span class="label">' + esc(tl("craft.p.pick")) + '</span><select id="craftPick">' + opts + '</select></label>' +
      '<div class="primary-action-row"><button type="button" class="btn accent" data-act="craft-select-cases">' + esc(es ? "Seleccionar casos" : "Select case studies") + '</button>' +
      '<button type="button" class="btn ghost" data-act="craft-prepare-app">' + esc(es ? "Preparar candidatura" : "Prepare application") + '</button></div></section>';
    h += '</div>';

    var seg = '<div class="seg" role="group" aria-label="' + esc(tl("craft.by")) + '">' + [["cv_version", "craft.by.cv"], ["portfolio_lead", "craft.by.pf"]].map(function (o) {
      return '<button type="button" data-act="craft-by" data-v="' + o[0] + '" aria-pressed="' + (by === o[0]) + '">' + esc(tl(o[1])) + "</button>";
    }).join("") + "</div>";
    var body;
    if (!G.list.length) body = '<p class="empty">' + esc(tl("craft.none")) + "</p>";
    else {
      body = '<div class="table-wrap"><table class="craft-table"><thead><tr><th>' + esc(tl("craft.th.v")) + '</th><th class="num">' + esc(tl("craft.th.n")) + '</th><th class="num">' + esc(tl("craft.th.w")) + '</th><th class="num">' + esc(tl("craft.th.r")) + '</th><th class="num">' + esc(tl("craft.th.i")) + "</th><th>" + esc(tl("craft.th.rate")) + "</th></tr></thead><tbody>" +
        G.list.map(function (o) {
          var rated = o.n - o.young, w = wilson(o.heard, rated), few = rated < 10;
          var rate = rated ? Math.round(100 * o.heard / rated) : 0;
          return "<tr><td>" + esc(o.v) + '</td><td class="num">' + o.n + '</td><td class="num">' + o.young + '</td><td class="num">' + o.heard + '</td><td class="num">' + o.inter + '</td><td><div class="rate">' +
            (few ? '<span class="tag">' + esc(tl("craft.few")) + ' (' + rated + ')</span>' : '<span class="bar"><i style="width:' + rate + '%"></i></span><span class="num">' + rate + '%</span><small class="muted">' + esc(t("craft.range", { a: Math.round(w[0] * 100) + "%", b: Math.round(w[1] * 100) + "%" })) + "</small>") + "</div></td></tr>";
        }).join("") + "</tbody></table></div>";
    }
    h += '<section class="card"><div class="card-head row-head"><h2>' + esc(tl(by === "cv_version" ? "craft.by.cv" : "craft.by.pf")) + "</h2>" + seg + "</div>" + body +
      (G.untagged && G.list.length ? '<p class="muted" style="margin-top:16px">' + esc(t("craft.untagged", { n: G.untagged })) + "</p>" : "") +
      '<p class="muted small-note">' + esc(tl("craft.caveat")) + "</p></section>";
    return h;
  }
  function craftCopy(k) {
    var txt = craftPrompt(k);
    var done = function () { toast(tl("craft.copied")); };
    var old = function () { var ta = document.createElement("textarea"); ta.value = txt; document.body.appendChild(ta); ta.select(); try { document.execCommand("copy"); } catch (e) { /* ignore */ } ta.remove(); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(txt).then(done, function () { old(); done(); }); else { old(); done(); }
  }

  /* ---------- Tracker ---------- */
  var CHIPS = [["all", "ch.all"], ["dreams", "ch.dreams"], ["applied", "ch.applied"], ["waiting", "ch.waiting"], ["interview", "ch.interview"], ["rejected", "ch.rejected"], ["silent", "ch.silent"], ["gated", "ch.gated"]];
  function viewTracker() {
    var th = [["date_found", "th.found"], ["company", "th.company"], ["role", "th.role"], ["source", "th.source"], ["score", "th.score", "num"], ["state", "th.state"]];
    return '<section class="card"><div class="controls"><div class="chips" role="group" aria-label="Filter">' + CHIPS.map(function (c) {
      return '<button class="chip" type="button" data-act="filter" data-f="' + c[0] + '" aria-pressed="' + (state.filter === c[0]) + '">' + esc(tl(c[1])) + "</button>";
    }).join("") + '</div><input type="search" id="q" placeholder="' + esc(tl("search")) + '" aria-label="' + esc(tl("search")) + '" value="' + esc(state.q) + '"></div><p class="muted" id="count" style="margin-bottom:12px"></p><div class="table-wrap"><table id="table"><thead><tr>' +
      th.map(function (h) { return '<th class="' + (h[2] || "") + '"' + (state.sortKey === h[0] ? ' aria-sort="' + (state.sortDir > 0 ? "ascending" : "descending") + '"' : "") + '><button type="button" class="th-btn" data-act="sort" data-sort="' + h[0] + '">' + esc(tl(h[1])) + "</button></th>"; }).join("") + '<th><span class="sr">' + esc(tl("dr.title")) + '</span></th><th><span class="sr">' + esc(tl("btn.edit")) + '</span></th></tr></thead><tbody id="tbody"></tbody></table></div></section>';
  }
  function visibleRows() {
    var q = state.q.toLowerCase();
    var na = neverApplyList();
    var rows = state.rows.filter(function (r) {
      if (state.filter === "dreams") {
        if (window.HireframeEligibility ? !window.HireframeEligibility.isEligibleForDreamFilter(r, na) : (!r.dream || isLegacyDreamWatchRow(r))) return false;
      }
      else if (state.filter === "applied" && !r.applied) return false;
      else if (state.filter !== "all" && state.filter !== "applied" && state.filter !== "dreams" && r.stateKey !== state.filter) return false;
      if (q && (r.company + " " + r.role + " " + (r.notes || "") + " " + (r.source || "") + " " + (r.dreamWhy || "")).toLowerCase().indexOf(q) < 0) return false;
      return true;
    });
    var k = state.sortKey, dir = state.sortDir;
    rows.sort(function (a, b) {
      var va, vb;
      if (k === "score") { va = a.score == null ? -1 : a.score; vb = b.score == null ? -1 : b.score; }
      else if (k === "date_found") { va = a.dFound ? a.dFound.getTime() : 0; vb = b.dFound ? b.dFound.getTime() : 0; }
      else if (k === "state") { va = a.stateText; vb = b.stateText; }
      else { va = (a[k] || "").toLowerCase(); vb = (b[k] || "").toLowerCase(); }
      return (va < vb ? -1 : va > vb ? 1 : 0) * dir;
    });
    return rows;
  }
  function viewBoard() {
    var es = state.lang === "es";
    var rows = visibleRows().filter(function (r) { return r.company || r.role; });
    var cols = [
      { id: "shortlisted", title: es ? "En lista / Detectadas" : "Shortlisted / Found", items: [] },
      { id: "applied", title: es ? "Enviadas / En espera" : "Applied / Waiting", items: [] },
      { id: "interview", title: es ? "Entrevista" : "Interview", items: [] },
      { id: "offer", title: es ? "Oferta" : "Offer", items: [] },
      { id: "closed", title: es ? "Cerradas / Descartadas" : "Closed / Rejected", items: [] }
    ];
    rows.forEach(function (r) {
      var st = String((r.raw && r.raw.status) || "").toLowerCase();
      var out = String(r.outcome || "").toLowerCase();
      if (st === "offer" || out === "offer") cols[3].items.push(r);
      else if (r.stateKey === "interview" || st === "interview" || st === "screen") cols[2].items.push(r);
      else if (r.gated || r.stateKey === "rejected" || r.stateKey === "silent" || st === "closed" || st === "expired" || st === "skipped" || st === "withdrawn") cols[4].items.push(r);
      else if (r.applied || r.stateKey === "waiting") cols[1].items.push(r);
      else cols[0].items.push(r);
    });
    var chipsHtml = '<div class="chips" role="group" aria-label="Filter">' + CHIPS.map(function (c) {
      return '<button class="chip" type="button" data-act="filter" data-f="' + c[0] + '" aria-pressed="' + (state.filter === c[0]) + '">' + esc(tl(c[1])) + "</button>";
    }).join("") + '</div>';
    var ctrl = '<div class="controls">' + chipsHtml +
      '<input type="search" id="q" placeholder="' + esc(tl("search")) + '" aria-label="' + esc(tl("search")) + '" value="' + esc(state.q) + '"></div>' +
      '<p class="muted" style="margin-bottom:12px">' + esc(rows.length + " " + tl("meta.listings")) + '</p>';
    var boardHtml = '<div class="board-grid" role="region" aria-label="' + esc(tl("nav.board")) + '">' + cols.map(function (c) {
      var cards = c.items.slice(0, 40).map(function (r) {
        var idx = state.rows.indexOf(r);
        var waitDays = (c.id === "applied" && r.dApplied) ? days(r.dApplied, state.ref) : null;
        var ctxAct = c.id === "shortlisted"
          ? '<button type="button" class="btn sm ghost" data-act="opp-prepare" data-i="' + idx + '">' + esc(es ? "Preparar" : "Prepare") + '</button>'
          : c.id === "interview"
            ? '<button type="button" class="btn sm ghost" data-act="board-interview" data-i="' + idx + '">' + esc(es ? "Guía" : "Prep brief") + '</button>'
            : (waitDays != null && waitDays >= 21)
              ? '<button type="button" class="btn sm ghost" data-act="board-followup" data-i="' + idx + '">' + esc(es ? "Seguimiento" : "Follow up") + '</button>'
              : "";
        return '<article class="board-card">' +
          '<div class="board-card-top"><strong>' + esc(r.company) + '</strong>' + (r.score != null ? '<span class="tag accent">' + r.score.toFixed(1) + '</span>' : '') + '</div>' +
          '<p class="muted small">' + esc(r.role) + '</p>' +
          (waitDays != null ? '<p class="muted" style="font-size:12px">' + esc(waitDays + (es ? " días esperando" : "d waiting")) + '</p>' : '') +
          '<div class="board-card-acts"><button type="button" class="edit" data-act="edit" data-i="' + idx + '">' + esc(tl("btn.edit")) + '</button><button type="button" class="btn sm quiet" data-act="ws-surf-opp" data-i="' + idx + '">' + esc(es ? "Abrir" : "Open") + '</button>' + ctxAct + '</div>' +
          '</article>';
      }).join("");
      var moreNote = c.items.length > 40 ? '<p class="muted small" style="padding:4px 0">+' + (c.items.length - 40) + (es ? " más en Seguimiento" : " more in Tracker") + '</p>' : "";
      return '<section class="board-col"><header class="board-col-head"><h2>' + esc(c.title) + '</h2><span class="tag">' + c.items.length + '</span></header>' +
        '<div class="board-col-list">' + (cards || '<p class="empty small">' + esc(es ? "Sin elementos" : "No items") + '</p>') + moreNote + '</div></section>';
    }).join("") + '</div>';
    return '<section class="card">' + ctrl + boardHtml + '</section>';
  }
  function heartSvg() { return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20.5s-7-4.6-9.2-9C1.1 8.1 3.1 4.5 6.8 4.5c2 0 3.7 1.1 5.2 2.9 1.5-1.8 3.2-2.9 5.2-2.9 3.7 0 5.7 3.6 4 7-2.2 4.4-9.2 9-9.2 9z"/></svg>'; }
  function renderTableBody() {
    var rows = visibleRows();
    $("#count").textContent = t("count", { a: rows.length, b: state.rows.length });
    $("#tbody").innerHTML = rows.map(function (r) {
      var idx = state.rows.indexOf(r);
      var hLbl = t(r.dream ? "dr.heart.on" : "dr.heart.off", { c: r.company });
      return '<tr class="row"><td class="date">' + esc(r.date_found) + "</td><td>" + esc(r.company) + '</td><td class="muted">' + esc(r.role) + '</td><td class="muted">' + esc(r.source) + '</td><td class="num score num">' + (r.score != null ? r.score.toFixed(1) : "") + "</td><td>" + tagFor(r) + '</td><td><button type="button" class="heart-btn" data-act="dream-toggle" data-i="' + idx + '" aria-pressed="' + (!!r.dream) + '" aria-label="' + esc(hLbl) + '">' + heartSvg() + '</button></td><td><button type="button" class="edit" data-act="edit" data-i="' + idx + '" aria-label="' + esc(tl("btn.edit") + " " + r.company) + '">' + esc(tl("btn.edit")) + '</button> <button type="button" class="btn sm quiet" data-act="ws-surf-opp" data-i="' + idx + '">' + esc(state.lang === "es" ? "Abrir" : "Open") + "</button></td></tr>";
    }).join("") || '<tr><td colspan="8" class="empty">' + esc(tl("nomatch")) + "</td></tr>";
  }

  /* ---------- Steady ---------- */
  var FB = {
    en: "Hello,\n\nThank you for letting me know about the {role} role at {co}. If you have a minute, I would value any short feedback on my application, even one line, on what would have made it stronger. I understand if that is not possible.\n\nThank you for your time.\n\n{sig}",
    es: "Hola,\n\nGracias por avisarme sobre el puesto de {role} en {co}. Si tienes un minuto, agradecería cualquier comentario breve sobre mi candidatura, aunque sea una línea, sobre qué la habría mejorado. Entiendo que no sea posible.\n\nGracias por tu tiempo.\n\n{sig}"
  };
  function fbDraft(r, lang) {
    var me = fuMe(), sig = me.name || I["fu.ph.name"][lang === "es" ? 1 : 0];
    if (me.link) sig += "\n" + I["fu.link.line"][lang === "es" ? 1 : 0] + me.link;
    return FB[lang].split("{role}").join(r.role || "").split("{co}").join(r.company || "").split("{sig}").join(sig);
  }
  function fbRefill() { var f = state.fb, r = f && state.rows[f.i]; if (r) { f.text = fbDraft(r, f.lang || state.lang); f.edited = false; } }
  function fbActions(r) {
    var i = state.rows.indexOf(r); if (i < 0) return "";
    var open = state.fb && state.fb.i === i, h = '<div class="fb">';
    if (r.outcome === "rejected-auto") h += '<p class="muted fb-auto">' + esc(tl("fb.auto")) + "</p>";
    h += '<div class="fb-btns">';
    if (r.outcome !== "rejected-auto") h += '<button class="btn accent" type="button" data-act="' + (open ? "fb-close" : "fb-open") + '" data-i="' + i + '">' + esc(tl(open ? "fb.hide" : "fb.draft")) + "</button>";
    h += '<button class="btn ghost" type="button" data-act="edit" data-i="' + i + '">' + esc(tl("fb.learn")) + "</button></div>";
    if (open) {
      var me = fuMe(), lang = state.fb.lang || state.lang;
      h += '<div class="fu-panel"><p class="muted">' + esc(tl("fb.note")) + '</p><div class="fu-controls"><div><span class="label">' + esc(tl("fu.lang")) + '</span><div class="seg" role="group">' + [["en", "EN"], ["es", "ES"]].map(function (o) { return '<button type="button" data-act="fb-lang" data-v="' + o[0] + '" aria-pressed="' + (lang === o[0]) + '">' + o[1] + "</button>"; }).join("") + "</div></div></div>" +
        '<div class="fu-me"><label><span class="label">' + esc(tl("fu.name")) + '</span><input id="fbName" type="text" value="' + esc(me.name) + '" autocomplete="name"></label><label><span class="label">' + esc(tl("fu.link")) + '</span><input id="fbLink" type="url" value="' + esc(me.link) + '" placeholder="https://"></label></div>' +
        '<label><span class="label">' + esc(tl("fu.draftlabel")) + '</span><textarea id="fbText" rows="9">' + esc(state.fb.text) + '</textarea></label><div class="fu-actions"><button class="btn accent" type="button" data-act="fb-copy">' + esc(tl("fu.copy")) + "</button></div></div>";
    }
    return h + "</div>";
  }
  function fbCopy() {
    var ta = $("#fbText"), txt = ta ? ta.value : (state.fb ? state.fb.text : "");
    var done = function () { toast(tl("fu.copied")); };
    if (navigator.clipboard && navigator.clipboard.writeText) { navigator.clipboard.writeText(txt).then(done, function () { if (ta) { ta.focus(); ta.select(); try { document.execCommand("copy"); } catch (e) { /* ignore */ } } done(); }); }
    else { if (ta) { ta.focus(); ta.select(); try { document.execCommand("copy"); } catch (e) { /* ignore */ } } done(); }
  }
  function steadyCardFor(r, extra) {
    var s = stats(), n = s.applied.length + (s.inbound ? s.inbound.length : 0), k = s.inter.length, p = n ? Math.round(100 * (n - k) / n) : 0;
    var lines = I.wit[state.lang === "es" ? 1 : 0], h = 0, name = r.company || "";
    for (var i = 0; i < name.length; i++) h = (h + name.charCodeAt(i)) % 997;
    var wit = r.outcome === "rejected-auto" ? tl("wit.auto") : lines[h % lines.length];
    var loc = state.lang === "es" ? "es-ES" : "en-GB", fd = function (d) { return d.toLocaleDateString(loc, { day: "numeric", month: "short" }); }, trail = "", when = "";
    if (r.dApplied && r.dOutcome && r.dOutcome >= r.dApplied) { var nd = Math.round((r.dOutcome - r.dApplied) / 86400000); when = '<span class="when">' + esc(t("steady.days", { n: nd })) + "</span>"; trail = '<div class="trail"><div><b>' + esc(tl("steady.applied")) + "</b>" + esc(fd(r.dApplied)) + "</div><div><b>" + esc(tl("steady.closedOn")) + "</b>" + esc(fd(r.dOutcome)) + "</div></div>"; }
    return '<section class="steady"><span class="label k">' + esc(tl("steady.reject")) + "</span>" + when + trail + '<p class="big">' + esc(t("steady.big", { p: p })) + "</p><p>" + esc(t("steady.body", { k: k, n: n, co: r.company, role: r.role })) + '</p><div class="row"><span class="label">' + esc(tl("steady.hands")) + "</span><p>" + esc(tl("steady.hands.t")) + '</p></div><div class="row"><span class="label">' + esc(tl("steady.not")) + "</span><p>" + esc(tl("steady.not.t")) + '</p></div><p class="wit">' + esc(wit) + "</p>" + persInline("rejections") + fbActions(r) + (extra || "") + "</section>";
  }
  function lastRejection() {
    return state.rows.filter(function (r) { return r.stateKey === "rejected" && r.outcome.indexOf("rejected") === 0; }).sort(function (a, b) { return (b.dOutcome ? b.dOutcome.getTime() : 0) - (a.dOutcome ? a.dOutcome.getTime() : 0); })[0];
  }
  function appliedOn(iso) { return state.rows.filter(function (r) { return r.applied && r.raw.date_applied === iso; }).length; }
  function viewSteady() {
    var s = stats(), last = lastRejection(), a = appliedOn(todayISO()), L = state.limit, dots = "";
    for (var i = 0; i < L; i++) dots += "<i" + (i < a ? ' class="on"' : "") + "></i>";
    var msg = a === 0 ? tl("pace.msg0") : a >= L ? t("pace.full", { a: a }) : t("pace.msg", { a: a, l: L });
    var h = '<div class="grid12">' + persCard("full") + '<div class="c7">' + (last ? steadyCardFor(last) : '<section class="card"><p class="muted">' + esc(tl("last.none")) + "</p></section>") + "</div>";
    h += '<div class="c5">' + oddsCard(s) + "</div>";
    h += '<section class="card c6"><span class="label" style="color:var(--calm)">' + esc(tl("pace.s")) + '</span><div class="card-head" style="margin:8px 0 0"><h2>' + esc(tl("pace.k")) + '</h2></div><div class="dots" role="img" aria-label="' + a + " / " + L + '">' + dots + "</div><p>" + esc(msg) + '</p><p class="caveat">' + esc(tl("pace.note")) + "</p></section>";
    h += '<section class="card c6"><span class="label" style="color:var(--calm)">' + esc(tl("tag.soon")) + '</span><div class="card-head" style="margin:8px 0 0"><h2>' + esc(tl("conf.k")) + "</h2></div><p class=\"muted\">" + esc(tl("conf.t")) + "</p>" + winsHTML() + "</section>";
    if (window.HireframePhilosophy) {
      var sit = persSituation();
      var phCtx = sit === "rejections" ? "today_rejections" : sit === "overload" ? "today_overload" : "today_steady";
      h += window.HireframePhilosophy.render(phCtx, "editorial") + window.HireframePhilosophy.renderSaved();
    }
    return h + "</div>";
  }


  /* ---------- Proposed updates ---------- */
  var OUT_KEY = { "rejected": "st.rejected", "rejected-auto": "st.auto", "interview": "st.interview", "offer": "st.offer", "withdrawn": "st.withdrawn", "no-response": "st.silent" };
  function normName(s) { return String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim(); }
  function matchRow(p) {
    var c = normName(p.company), pr = normName(p.role), best = -1, score = -1;
    state.rows.forEach(function (r, i) {
      if (normName(r.company) !== c) return;
      var s = 0;
      if (r.applied) s += 2;
      if (r.applied && !r.outcome) s += 2;
      if (pr && normName(r.role) === pr) s += 5;
      else if (pr && (normName(r.role).indexOf(pr) >= 0 || pr.indexOf(normName(r.role)) >= 0)) s += 3;
      if (s > score) { score = s; best = i; }
    });
    return best;
  }
  function matchTodayRow(j) {
    if (!j) return -1;
    var targetUrl = String(j.url || "").trim();
    if (targetUrl) {
      var urlHits = [];
      state.rows.forEach(function (r, idx) {
        if (String((r.raw && r.raw.url) || r.url || "").trim() === targetUrl) urlHits.push(idx);
      });
      if (urlHits.length) {
        var unappliedUrl = urlHits.find(function (idx) { return !state.rows[idx].applied; });
        return unappliedUrl !== undefined ? unappliedUrl : urlHits[0];
      }
    }
    var jc = normName(j.company), jr = normName(j.role);
    if (!jc || !jr) return -1;
    var exactHits = [];
    state.rows.forEach(function (r, idx) {
      if (normName(r.company) === jc && normName(r.role) === jr) exactHits.push(idx);
    });
    if (!exactHits.length) return -1;
    var unappliedExact = exactHits.find(function (idx) { return !state.rows[idx].applied; });
    return unappliedExact !== undefined ? unappliedExact : exactHits[0];
  }
  function propKey(p) { return [p.kind, p.company, p.role, p.outcome, p.date, (p.dims || []).join("")].join("|").toLowerCase(); }
  function propMem() { try { return JSON.parse(fetchStore("jo.props.done") || "{}") || {}; } catch (e) { return {}; } }
  function propRemember() { var m = propMem(); state.props.forEach(function (p) { if (p.status !== "pending" && !p.sample) m[propKey(p)] = p.status; }); store("jo.props.done", JSON.stringify(m)); }
  function loadProps(text, sample) { loadPropsRaw(parseCSV(text), sample); }
  function loadPropsRaw(raw, sample) {
    var keep = state.head.slice(), mem = sample ? {} : propMem();
    state.head = keep;
    state.props = raw.filter(function (r) { return r.company; }).map(function (r, i) {
      var p = { id: i, kind: (r.kind || r.type || "outcome").toLowerCase(), company: r.company, role: r.role || "", outcome: (r.outcome || "").toLowerCase(), date: r.date || "", evidence: r.evidence || "", source: r.source || "email", status: "pending" };
      if (p.kind === "update") p.kind = "outcome";
      if (p.kind === "fit") {
        p.dims = [r.domain, r.skill, r.level, r.evidence, r.terms].map(function (x) { return parseFloat(x); });
        p.bad = p.dims.some(function (x) { return isNaN(x) || x < 1 || x > 5; });
        p.reason = r.reason || ""; p.evidence = p.reason;
      }
      p.sample = !!sample; var remembered = mem[propKey(p)]; if (remembered) p.status = remembered;
      p.match = p.kind === "applied" ? -1 : matchRow(p);
      return p;
    });
    render();
  }
  function viewInbox() {
    var es = state.lang === "es";
    var scanBar = srv.token
      ? '<div class="card" style="margin-bottom:14px;display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap">' +
        '<div><strong>' + esc(es ? "Detección en correo" : "Mailbox discovery") + '</strong><br><span class="muted small">' + esc(es ? "Escanea correos exportados (.eml/.mbox) en mail-inbox/ para detectar entrevistas, rechazos o confirmaciones." : "Scan exported emails (.eml/.mbox) in mail-inbox/ for interview invites, rejections, and confirmations.") + '</span></div>' +
        '<button type="button" class="btn sm accent" data-act="mailbox-scan">' + esc(es ? "Escanear correo" : "Scan mailbox") + '</button></div>'
      : "";
    var list = state.props, pend = list.filter(function (p) { return p.status === "pending"; });
    if (!list.length) return scanBar + '<p class="muted" style="margin:0 0 16px">' + esc(tl("inbox.lede")) + '</p><div class="card"><p class="empty">' + esc(tl(state.dirState === "ready" ? "inbox.empty2" : "inbox.empty")) + "</p></div>";
    var acc = list.filter(function (p) { return p.status === "accepted"; }).length, sk = list.filter(function (p) { return p.status === "skipped"; }).length;
    var h = scanBar + '<p class="muted" style="margin:0 0 16px">' + esc(tl("inbox.lede")) + '</p><div class="controls"><span class="tag accent">' + esc(t("inbox.pending", { n: pend.length })) + "</span>" + (acc + sk ? '<span class="muted">' + esc(t("inbox.done", { a: acc, s: sk })) + "</span>" : "") + (pend.some(function (p) { return (p.match >= 0 || p.kind === "applied") && !p.bad; }) ? '<button class="btn" type="button" data-act="prop-acceptall">' + esc(tl("inbox.acceptall")) + "</button>" : "") + '</div><div class="prop-list">';
    list.forEach(function (p) {
      var row = p.match >= 0 ? state.rows[p.match] : null, change;
      var dimsHTML = "";
      if (p.kind === "fit") {
        var okd = !p.bad, avg = okd ? p.dims.reduce(function (a, b) { return a + b; }, 0) / 5 : 0;
        change = tl("inbox.fit") + (okd ? ": " + t("inbox.fitavg", { a: fmt(avg) }) : "") + (row && row.score != null ? " · " + t("inbox.fitnow", { s: row.score.toFixed(1) }) : "");
        if (okd) dimsHTML = '<ul class="dim-list">' + DIMS.map(function (d, k) { return "<li><span>" + esc(tl(DIM_KEY[d])) + '</span><span class="dim-bar"><i style="width:' + (p.dims[k] * 20) + '%"></i></span><b>' + p.dims[k] + "</b></li>"; }).join("") + "</ul>" + (row && row.dims ? '<p class="caveat">' + esc(tl("inbox.fitrep")) + "</p>" : "");
      } else if (p.kind === "applied") change = tl("inbox.newapp") + ": " + p.role + (p.date ? ", " + p.date : "");
      else change = (row ? row.stateText : "?") + " → " + tl(OUT_KEY[p.outcome] || "st.other") + (p.date ? ", " + p.date : "");
      var ok = p.kind === "applied" || (row && !p.bad), done = p.status !== "pending";
      h += '<article class="card prop' + (done ? " done" : "") + '"><div class="prop-head"><div><h2>' + esc(p.company) + '</h2><p class="fit-role">' + esc(row ? row.role : p.role) + "</p></div>" +
        (done ? '<span class="tag ' + (p.status === "accepted" ? "calm" : "") + '">' + esc(tl(p.status === "accepted" ? "inbox.accepted" : "inbox.skipped")) + "</span>" : "") + "</div>" +
        '<p class="label">' + esc(tl("inbox.change")) + '</p><p class="prop-change">' + esc(change) + "</p>" + dimsHTML +
        (p.evidence ? '<p class="label">' + esc(p.kind === "fit" ? tl("inbox.fitwhy") : tl("inbox.evidence")) + " · " + esc(tl("inbox.from")) + " " + esc(p.source) + '</p><blockquote>' + esc(p.evidence) + "</blockquote>" : "") +
        (!ok ? '<p class="caveat">' + esc(p.bad ? tl("inbox.fitbad") : tl("inbox.nomatch")) + "</p>" : "") +
        (done ? "" : '<div class="wiz-nav"><button class="btn ghost" type="button" data-act="prop-skip" data-i="' + p.id + '">' + esc(tl("inbox.skip")) + "</button>" + (ok ? '<button class="btn accent" type="button" data-act="prop-accept" data-i="' + p.id + '">' + esc(tl("inbox.accept")) + "</button>" : "") + "</div>") + "</article>";
    });
    return h + "</div>";
  }
  function applyProp(p) {
    var date = p.date || todayISO();
    if (p.kind === "fit") {
      var fr = state.rows[p.match]; if (!fr || p.bad) return false;
      var fw = fr.raw; DIMS.forEach(function (d, k) { fw[d] = String(p.dims[k]); });
      if (!fw.score) fw.score = String(Math.round(p.dims.reduce(function (a, b) { return a + b; }, 0) / 5 * 2) / 2);
      state.rows[p.match] = normalise(fw); if (state.selected === fr) state.selected = state.rows[p.match];
      p.status = "accepted"; state.dirty = true; return true;
    }
    if (p.kind === "applied") {
      var raw = {}; state.head.forEach(function (h) { raw[h] = ""; });
      raw.date_found = date; raw.company = p.company; raw.role = p.role; raw.source = p.source || "email"; raw.gate_result = "pass"; raw.status = "applied"; raw.date_applied = date;
      state.rows.push(normalise(raw));
    } else {
      var row = state.rows[p.match]; if (!row) return false;
      var rw = row.raw; rw.outcome = p.outcome; rw.date_outcome = p.outcome === "no-response" ? "" : date; if (!rw.status) rw.status = "applied";
      if (window.HireframeEligibility) window.HireframeEligibility.latchMilestones(rw, rw.date_outcome);
      state.rows[p.match] = normalise(rw);
      if (state.selected === row) state.selected = state.rows[p.match];
    }
    p.status = "accepted"; state.dirty = true; return true;
  }


  /* ---------- Weekly review ---------- */
  var FOCI = ["apply", "follow", "craft", "rest"];
  function getReviews() { try { return JSON.parse(fetchStore("jo.reviews") || "[]") || []; } catch (e) { return []; } }
  function winsHTML() {
    var w = getReviews().filter(function (r) { return r.win; }).slice(-3).reverse();
    return '<p class="label" style="margin-top:16px">' + esc(tl("rev.wins")) + "</p>" + (w.length ? '<ul class="review">' + w.map(function (r) { return "<li><span class=\"label\">" + esc(r.date) + "</span><span>" + esc(r.win) + "</span></li>"; }).join("") + "</ul>" : '<p class="muted">' + esc(tl("rev.wins.none")) + "</p>");
  }
  function day0(d) { return new Date(d.getFullYear(), d.getMonth(), d.getDate()); }
  function weekStats() {
    var end = day0(state.ref), s1 = new Date(end.getTime() - 6 * 86400000), p1 = new Date(end.getTime() - 13 * 86400000), p2 = new Date(end.getTime() - 7 * 86400000);
    function inR(d, a, b) { return d && d >= a && d <= b; }
    function cnt(a, b) {
      var o = { applied: 0, replies: 0, rej: 0, int: 0 };
      state.rows.forEach(function (r) {
        if (inR(r.dApplied, a, b)) o.applied++;
        var dr = r.dResponded || (r.outcome && r.outcome !== "no-response" ? r.dOutcome : null);
        if (inR(dr, a, b)) { o.replies++; if (r.outcome.indexOf("rejected") === 0) o.rej++; }
        var di = r.dInterview || ((r.outcome === "interview" || r.outcome === "offer" || r.stateKey === "interview") ? r.dOutcome : null);
        if (r.reachedInterview && inR(di, a, b)) o.int++;
      });
      return o;
    }
    return { cur: cnt(s1, end), prev: cnt(p1, p2) };
  }
  function viewReview() {
    var w = state.rev;
    if (!w) {
      var last = getReviews().slice(-1)[0];
      return '<div class="wiz-wrap"><div class="wiz"><span class="label">' + esc(tl("nav.review")) + "</span><h2>" + esc(tl("title.review")) + '</h2><p class="hint">' + esc(tl("rev.lede")) + "</p>" +
        (last ? '<p class="muted">' + esc(t("rev.last", { d: last.date, f: tl("rev.f." + last.focus) })) + "</p>" : "") +
        '<div class="wiz-nav"><span></span><button class="btn accent" type="button" data-act="rev-start">' + esc(tl("rev.start")) + "</button></div></div></div>";
    }
    var h = '<div class="wiz-wrap"><div class="wiz" role="group" aria-live="polite">';
    if (w.done) {
      var f = w.data.focus;
      return h + '<span class="label">' + esc(tl("rev.done")) + "</span><h2>" + esc(t("rev.next", { f: tl("rev.f." + f).toLowerCase() })) + '</h2><section class="steady"><span class="label k">' + esc(tl("steady.k")) + '</span><p class="big">' + esc(tl("rev.line." + f)) + "</p>" +
        (w.data.win ? '<p class="wit">' + esc(w.data.win) + "</p>" : "") + '</section><div class="wiz-nav"><button class="btn ghost" type="button" data-act="rev-again">' + esc(tl("btn.close")) + '</button><a class="btn" href="#overview">' + esc(tl("nav.overview")) + "</a></div></div></div>";
    }
    var n = 4, i = w.step;
    h += '<div class="prog" role="img" aria-label="' + esc(t("step.of", { a: i + 1, b: n })) + '">' + [0, 1, 2, 3].map(function (k) { return "<i" + (k <= i ? ' class="on"' : "") + "></i>"; }).join("") + "</div>";
    h += '<span class="label">' + esc(t("step.of", { a: i + 1, b: n })) + "</span><h2>" + esc(tl("rev.q" + (i + 1))) + "</h2>";
    if (i === 0) {
      var ws = weekStats(), c = ws.cur, p = ws.prev;
      h += '<p class="hint">' + esc(tl("rev.h1")) + '</p><ul class="review">' + [["rev.applied", "applied"], ["rev.replies", "replies"], ["rev.rej", "rej"], ["rev.int", "int"]].map(function (x) {
        return "<li><span class=\"label\">" + esc(tl(x[0])) + "</span><span><b>" + c[x[1]] + "</b> · " + esc(t("rev.prev", { n: p[x[1]] })) + "</span></li>";
      }).join("") + '</ul><p class="steady wit" style="margin:16px 0 0;padding:16px 20px">' + esc(c.applied === 0 ? tl("rev.wit0") : t("rev.wit1", { a: c.applied, r: c.replies })) + "</p>";
    } else if (i === 1) {
      var wait = state.rows.filter(function (r) { return r.stateKey === "waiting" && r.dApplied; }).map(function (r) { return { r: r, d: days(r.dApplied, state.ref) }; });
      var fresh = wait.filter(function (x) { return x.d < 14; }).length, mid = wait.filter(function (x) { return x.d >= 14 && x.d < 30; }).length, old = wait.filter(function (x) { return x.d >= 30; }).sort(function (a, b) { return b.d - a.d; });
      h += '<p class="hint">' + esc(tl("rev.h2")) + '</p><p class="muted" style="margin:0 0 12px">' + esc(t("rev.fresh", { n: fresh })) + " " + esc(t("rev.midn", { n: mid })) + "</p>";
      h += old.length ? '<ul class="waiting" style="max-height:340px" tabindex="0" aria-label="' + esc(tl("a11y.list")) + '">' + old.slice(0, 40).map(function (x) {
        return '<li><span class="d num">' + x.d + " <small>" + esc(tl("wait.days")) + "</small></span><span>" + esc(x.r.company) + ' <span class="fit-role">' + esc(x.r.role) + '</span></span><button type="button" class="btn ghost" data-act="rev-close" data-i="' + state.rows.indexOf(x.r) + '">' + esc(tl("rev.close")) + "</button></li>";
      }).join("") + "</ul>" : '<p class="empty">' + esc(tl("rev.none30")) + "</p>";
    } else if (i === 2) {
      h += '<p class="hint">' + esc(tl("rev.h3")) + '</p><textarea class="big-input" id="revIn" rows="3">' + esc(w.data.win || "") + "</textarea>";
    } else {
      h += '<p class="hint"></p><div class="opts">' + FOCI.map(function (f) {
        return '<button class="opt" type="button" data-act="rev-focus" data-v="' + f + '" aria-pressed="' + (w.data.focus === f) + '"><strong>' + esc(tl("rev.f." + f)) + "</strong><small>" + esc(tl("rev.f." + f + ".d")) + "</small></button>";
      }).join("") + "</div>";
    }
    h += '<div class="wiz-nav"><button class="btn ghost" type="button" data-act="rev-back">' + esc(i === 0 ? tl("btn.cancel") : tl("btn.back")) + "</button>" + (i < 3 ? '<button class="btn" type="button" data-act="rev-next">' + esc(i === 2 && !w.data.win ? tl("btn.skip") : tl("btn.continue")) + "</button>" : "") + "</div></div></div>";
    return h;
  }
  function revCapture() { var el = $("#revIn"); if (el && state.rev) state.rev.data.win = el.value.trim(); }
  function revFinish() {
    var d = state.rev.data, list = getReviews();
    list.push({ date: todayISO(), focus: d.focus, win: d.win || "" });
    store("jo.reviews", JSON.stringify(list.slice(-60)));
    state.rev.done = true; render();
  }

  /* ---------- Opportunities (2.0) ---------- */
  function loadIntel() {
    if (!(state.dir && state.dir.server) || loadIntel.busy) return;
    loadIntel.busy = true;
    srvApi("intel/summary").then(function (r) { return r.json(); }).then(function (d) {
      state.intel = d && typeof d === "object" ? d : null;
      loadIntel.busy = false;
      if (state.view === "opportunities" || state.view === "today") {
        $("#view").innerHTML = viewOpportunities();
      }
    }).catch(function () { loadIntel.busy = false; });
  }
  function intelForRow(r) {
    var intel = state.intel;
    if (!intel) return null;
    var url = ((r.raw && r.raw.url) || r.url || "").trim();
    if (url && intel.by_url) {
      var cleanUrl = url.split("#")[0];
      if (intel.by_url[cleanUrl]) return intel.by_url[cleanUrl];
      var baseUrl = cleanUrl.split("?")[0].replace(/\/+$/, "") || cleanUrl;
      if (intel.by_url[baseUrl]) return intel.by_url[baseUrl];
    }
    if (intel.by_key) {
      var key = normCo(r.company || "") + "||" + normCo(r.role || "");
      if (intel.by_key[key]) return intel.by_key[key];
    }
    return null;
  }
  function scoutRunBanner() {
    var es = state.lang === "es";
    var rep = (state.intel && state.intel.latest_run) || (state.today && state.today.discovery_report) || null;
    if (!rep || !rep.totals) return "";
    var tot = rep.totals;
    var st = rep.status || "ok";
    var pillCls = st === "failed" ? "is-err" : (st === "partial" ? "is-waiting" : "is-done");
    var stLbl = st === "failed" ? (es ? "Búsqueda fallida" : "Search failed") : (st === "partial" ? (es ? "Búsqueda parcial" : "Partial search") : (es ? "Búsqueda completa" : "Search complete"));
    var when = rep.completed_at ? new Date(rep.completed_at) : null;
    when = when && !isNaN(when) ? when.toLocaleString(es ? "es-ES" : "en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "";
    var nOk = tot.sources_ok || 0, nNew = tot.new || 0, nOut = tot.gated || 0;
    var summary = (es ? nOk + (nOk === 1 ? " fuente" : " fuentes") + ", " + nNew + (nNew === 1 ? " oferta nueva" : " ofertas nuevas") + (nOut ? ", " + nOut + (nOut === 1 ? " descartada" : " descartadas") + " por tus condiciones" : "")
      : nOk + (nOk === 1 ? " source" : " sources") + ", " + nNew + (nNew === 1 ? " new job" : " new jobs") + (nOut ? ", " + nOut + " ruled out by your conditions" : "")) +
      (tot.sources_failed ? (es ? ", " + tot.sources_failed + " sin respuesta" : ", " + tot.sources_failed + " did not answer") : "") + ".";
    var srcList = (rep.sources || []).map(function (src) {
      var sCls = src.status === "failed" ? "is-err" : (src.status === "skipped_manual" ? "is-paused" : "is-done");
      return '<li style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;padding:4px 0;border-bottom:1px solid var(--line)">' +
        '<span><span class="status-pill ' + sCls + '">' + esc(src.status) + '</span> <strong>' + esc(src.name) + '</strong> <span class="muted small">(' + esc(src.type) + ')</span></span>' +
        '<span class="muted small mono">' + esc(src.error ? src.error : ("fetched " + src.fetched + " · new " + src.new + " · dup " + src.duplicates + " · gated " + src.gated)) + '</span></li>';
    }).join("");
    return '<section class="opp-run">' +
      '<p class="muted small">' + (st !== "ok" ? '<span class="status-pill ' + pillCls + '">' + esc(stLbl) + '</span> ' : "") + esc((when ? (es ? "Última búsqueda, " : "Last search, ") + when + ": " : "") + summary) + '</p>' +
      (srcList ? '<details' + (st === "failed" ? " open" : "") + '><summary class="small muted" style="cursor:pointer">' + esc(es ? "Ver fuentes" : "See sources") + '</summary><ul style="list-style:none;margin:8px 0 0;padding:0">' + srcList + '</ul></details>' : "") +
    '</section>';
  }
  function viewOpportunities() {
    if (!state.intel && state.dir && state.dir.server) loadIntel();
    var es = state.lang === "es";
    var na = neverApplyList();
    var tab = state.oppTab || "new";
    if (tab === "active") tab = "new";
    var parts = window.HireframeEligibility
      ? window.HireframeEligibility.partitionOpportunities(state.rows, { neverApply: na, dreams: state.dreams })
      : {
          opportunities: state.rows.filter(function (r) { return (r.company || r.role) && !isClosedRow(r) && !r.applied && !r.dream; }),
          pipeline: state.rows.filter(function (r) { return (r.company || r.role) && !isClosedRow(r) && r.applied; }),
          closed: state.rows.filter(function (r) { return (r.company || r.role) && isClosedRow(r); }),
          review: []
        };
    var dreamCount = window.HireframeEligibility
      ? window.HireframeEligibility.resolveDreamItems(state.rows, state.dreams, na).uniqueCount
      : state.rows.filter(function (r) { return r.dream && !isLegacyDreamWatchRow(r); }).length;
    var tabBar = '<div style="margin-bottom:16px"><div class="view-tabs" role="tablist">' +
      '<button type="button" role="tab" aria-selected="' + (tab === "new") + '" data-act="opp-tab" data-tab="new">' + esc(es ? "Por revisar" : "To review") + " (" + parts.opportunities.length + ")" + '</button>' +
      '<button type="button" role="tab" aria-selected="' + (tab === "dreams") + '" data-act="opp-tab" data-tab="dreams">' + esc(tl("dr.title")) + (dreamCount ? " (" + dreamCount + ")" : "") + '</button>' +
      '<button type="button" role="tab" aria-selected="' + (tab === "pipeline") + '" data-act="opp-tab" data-tab="pipeline">' + esc(es ? "En curso" : "In progress") + " (" + parts.pipeline.length + ")" + '</button>' +
      '<button type="button" role="tab" aria-selected="' + (tab === "closed") + '" data-act="opp-tab" data-tab="closed">' + esc(es ? "Cerradas" : "Closed") + " (" + parts.closed.length + ")" + '</button>' +
      ((parts.review.length > 0 || tab === "review") ? '<button type="button" role="tab" aria-selected="' + (tab === "review") + '" data-act="opp-tab" data-tab="review">' + esc(es ? "Estado por revisar" : "Needs review") + " (" + parts.review.length + ")" + '</button>' : '') +
      '</div></div>';

    if (tab === "dreams") {
      return tabBar + '<div class="grid12">' + dreamsStrip() + '</div>';
    }

    var tabRows = tab === "pipeline" ? parts.pipeline
      : (tab === "closed" ? parts.closed
        : (tab === "review" ? parts.review : parts.opportunities));

    var families = {};
    tabRows.forEach(function (r) { families[roleFamilyOf(r.role)] = (families[roleFamilyOf(r.role)] || 0) + 1; });
    var famList = Object.keys(families).sort(function (a, b) { return families[b] - families[a]; });
    var activeFam = (state.oppFamily === "all" || families[state.oppFamily]) ? state.oppFamily : "all";
    var filtered = activeFam === "all" ? tabRows : tabRows.filter(function (r) { return roleFamilyOf(r.role) === activeFam; });
    var todayStr = todayISO();
    filtered = filtered.slice().sort(function (a, b) {
      if (tab === "pipeline") {
        var ai = a.stateKey === "interview" ? 0 : 1;
        var bi = b.stateKey === "interview" ? 0 : 1;
        if (ai !== bi) return ai - bi;
        var ad = a.dApplied ? days(a.dApplied, state.ref) : -1;
        var bd = b.dApplied ? days(b.dApplied, state.ref) : -1;
        var afu = (a.stateKey === "waiting" && ad >= 21) ? 0 : 1;
        var bfu = (b.stateKey === "waiting" && bd >= 21) ? 0 : 1;
        if (afu !== bfu) return afu - bfu;
        if (afu === 0 && bd !== ad) return bd - ad;
        var at = a.dApplied ? a.dApplied.getTime() : 0;
        var bt = b.dApplied ? b.dApplied.getTime() : 0;
        if (bt !== at) return bt - at;
      } else if (tab === "closed") {
        var ao = a.dOutcome ? a.dOutcome.getTime() : (a.dFound ? a.dFound.getTime() : 0);
        var bo = b.dOutcome ? b.dOutcome.getTime() : (b.dFound ? b.dFound.getTime() : 0);
        if (bo !== ao) return bo - ao;
      } else if (tab === "new") {
        var an = (a.raw && a.raw.date_found === todayStr) ? 0 : 1;
        var bn = (b.raw && b.raw.date_found === todayStr) ? 0 : 1;
        if (an !== bn) return an - bn;
      }
      return (b.score || 0) - (a.score || 0);
    });

    var h = tabBar + (tab === "new" ? scoutRunBanner() : "");
    if (tab === "pipeline") {
      var fuCount = followList().length;
      h += '<section class="card" style="margin-bottom:16px"><div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap">' +
        '<div><strong>' + esc(es ? "Candidaturas ya enviadas y procesos en curso" : "Submitted applications & active processes") + '</strong>' +
        '<p class="muted small" style="margin:4px 0 0">' + esc(es ? "Estas vacantes ya tienen candidatura o proceso abierto. Gestiona estados y seguimientos aquí o en Seguimiento y Tablero." : "These roles already have an application or active process. Manage statuses and follow-ups here or in Tracker and Board.") + '</p></div>' +
        '<div style="display:flex;gap:8px;flex-wrap:wrap">' +
          '<a class="btn sm ghost" href="#tracker">' + esc(tl("nav.tracker")) + '</a>' +
          '<a class="btn sm ghost" href="#board">' + esc(tl("nav.board")) + '</a>' +
          (fuCount ? '<a class="btn sm accent" href="#prepare">' + esc((es ? "Seguimientos pendientes" : "Follow-ups due") + " (" + fuCount + ")") + '</a>' : '') +
        '</div></div></section>';
    } else if (tab === "review") {
      h += '<section class="card" style="margin-bottom:16px">' +
        '<strong>' + esc(es ? "Registros con estado incompleto o no reconocido" : "Records with blank or unrecognized status") + '</strong>' +
        '<p class="muted small" style="margin:4px 0 0">' + esc(es ? "No se muestran como nuevas oportunidades automáticamente. Revisa y confirma su estado antes de actuar." : "These are held out of New / To review so ambiguous records are not misclassified as unapplied. Review each status before acting.") + '</p>' +
        '</section>';
    }

    h += '<div class="controls" style="margin-bottom:16px">' +
      '<div class="chips" role="group" aria-label="' + esc(es ? "Familia de rol" : "Role family") + '">' +
      '<button class="chip" type="button" data-act="opp-family" data-f="all" aria-pressed="' + (activeFam === "all") + '">' + esc((es ? "Todas" : "All") + " (" + tabRows.length + ")") + '</button>' +
      famList.map(function (fm) {
        return '<button class="chip" type="button" data-act="opp-family" data-f="' + esc(fm) + '" aria-pressed="' + (activeFam === fm) + '">' + esc(fm + " (" + families[fm] + ")") + '</button>';
      }).join("") +
      '</div>' +
      '<div style="display:flex;gap:8px;align-items:center">' +
      (tab === "new" && srv.token ? '<button type="button" class="btn sm accent" data-act="recipe-open" data-recipe="discover_opportunities">' + esc(es ? "Buscar ofertas nuevas" : "Find new jobs") + '</button>' : '') +
      '</div></div>';

    if (!filtered.length) {
      var emptyMsg = tab === "pipeline"
        ? (es ? "No hay candidaturas en curso con este filtro." : "No active applications in the pipeline match this filter.")
        : (tab === "closed"
          ? (es ? "No hay registros cerrados con este filtro." : "No closed records match this filter.")
          : (tab === "review"
            ? (es ? "No hay registros pendientes de revisar." : "No records need status review.")
            : (es ? "No hay nuevas oportunidades sin candidatura con este filtro." : "No unapplied opportunities match this filter.")));
      h += '<section class="card"><p class="empty">' + esc(emptyMsg) + '</p></section>';
      return h;
    }

    h += '<div class="opp-grid">' + filtered.slice(0, 30).map(function (r) {
      var idx = state.rows.indexOf(r);
      var intel = intelForRow(r);
      var sf = (intel && intel.source_facts) || {};
      var ev = (intel && intel.evidence) || {};
      var ai = (intel && intel.ai_assessment) || {};
      var det = (intel && intel.deterministic) || {};
      var gateText = r.gate || (r.gated ? "fail" : "pass");
      var gateCls = r.gated ? "is-err" : (String(gateText).indexOf("unclear") === 0 ? "is-waiting" : "is-done");
      var isNewToday = !!(r.raw && r.raw.date_found && r.raw.date_found === todayStr);
      var fresh = r.dFound ? (isNewToday ? (es ? "Nueva hoy" : "New today") : (es ? "Anterior · " : "Earlier · ") + days(r.dFound, state.ref) + "d") : "—";
      var waitDays = (r.applied && r.dApplied && !r.outcome) ? days(r.dApplied, state.ref) : null;
      var url = (r.raw && r.raw.url) || "";
      var reviewItem = (window.HireframeEngine && window.HireframeEngine.findReviewItem)
        ? window.HireframeEngine.findReviewItem(r.company, r.role, url) : null;
      var formBadge = "";
      if (reviewItem) {
        if (reviewItem.status === "submitted") formBadge = '<span class="status-pill is-done">' + esc(es ? "Enviada" : "Submitted") + '</span>';
        else if (reviewItem.handoff) formBadge = '<span class="status-pill is-waiting">' + esc(es ? "Requiere paso manual" : "Manual step needed") + '</span>';
        else if (reviewItem.stage === "filled") formBadge = '<span class="status-pill is-done">' + esc(es ? "Lista para revisar y enviar" : "Ready to review & send") + '</span>';
        else if (reviewItem.stage === "partially_filled") formBadge = '<span class="status-pill is-waiting">' + esc(es ? "Necesita tus datos" : "Needs your input") + '</span>';
        else if (reviewItem.status === "ready_for_review" || reviewItem.status === "approved") formBadge = '<span class="status-pill is-done">' + esc(es ? "Lista para revisar y enviar" : "Ready to review & send") + '</span>';
      }
      var dimsLine = r.dims ? ("D:" + r.dims[0] + " S:" + r.dims[1] + " L:" + r.dims[2] + " E:" + r.dims[3] + " T:" + r.dims[4]) : (es ? "Sin desglose de dimensiones" : "No dimension breakdown");
      var factsParts = [];
      if (sf.work_arrangement && sf.work_arrangement !== "unknown") factsParts.push({ remote: es ? "Remoto" : "Remote", hybrid: es ? "Híbrido" : "Hybrid", onsite: es ? "Presencial" : "On-site" }[sf.work_arrangement] || sf.work_arrangement);
      if (sf.location) factsParts.push(sf.location);
      if (sf.salary) factsParts.push(sf.salary);
      var gateWhy = gateCls === "is-done" ? "" : String(gateText).replace(/^(?:fail|unclear):?\s*/, "");
      var lacks = String(ai.gap || "").replace(/^missing:\s*/, "");
      var fitLine = [ai.match ? (es ? "Coincide: " : "Matches: ") + ai.match : (r.dims ? dimsLine : ""), lacks ? (es ? "No está en tu CV: " : "Not in your CV: ") + lacks : (r.notes || "").slice(0, 120)].filter(Boolean).join(". ") || dimsLine;
      var fitProv = ai.scorer ? (ai.scorer + (ai.provider_name && ai.provider_name !== "none" ? " · " + ai.provider_name : "")) : "";
      var cta = window.HireframeEligibility
        ? window.HireframeEligibility.primaryActionForOpportunity(r, state.lang, { appliedIndex: parts.appliedIndex })
        : { act: r.applied ? "board-followup" : "opp-prepare", label: r.applied ? (es ? "Preparar seguimiento" : "Prepare follow-up") : (es ? "Preparar candidatura" : "Prepare application") };
      var statusBadge = "";
      if (tab === "pipeline") {
        var pipeCls = r.stateKey === "interview" ? "is-done" : ((waitDays != null && waitDays >= 21) ? "is-waiting" : "is-paused");
        var pipeLabel = r.stateKey === "interview"
          ? r.stateText
          : ((waitDays != null && waitDays >= 21)
            ? (es ? "Seguimiento · " : "Follow-up due · ") + waitDays + "d"
            : (waitDays != null ? (r.stateText + " · " + waitDays + "d") : r.stateText));
        statusBadge = '<span class="status-pill ' + pipeCls + '">' + esc(pipeLabel) + '</span>';
      } else if (tab === "closed") {
        statusBadge = '<span class="status-pill is-err">' + esc(r.stateText) + '</span>';
      } else if (tab === "review") {
        var rawSt = ((r.raw && r.raw.status) || "").trim();
        statusBadge = '<span class="status-pill is-waiting">' + esc(rawSt ? ((es ? "Estado: " : "Status: ") + rawSt) : (es ? "Sin estado" : "Blank status")) + '</span>';
      } else {
        statusBadge = isNewToday ? '<span class="tag calm">' + esc(es ? "Nueva hoy" : "New today") + '</span>' : '<span class="tag">' + esc(es ? "Histórica" : "Earlier") + '</span>';
      }
      var subtitleParts = [(r.source || "unknown"), roleFamilyOf(r.role)];
      if (tab === "pipeline" && r.raw && r.raw.date_applied) {
        subtitleParts.push((es ? "Enviada " : "Applied ") + r.raw.date_applied);
      } else {
        subtitleParts.push(fresh);
      }
      if (tab !== "new" && r.stateText) subtitleParts.push(r.stateText);
      return '<article class="opp-card">' +
        '<div class="opp-card-head">' +
          '<div><h3>' + esc(r.company) + ' · ' + esc(r.role) + '</h3>' +
          '<p class="muted small">' + esc(subtitleParts.join(" · ")) + '</p></div>' +
          '<div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">' +
            statusBadge +
            formBadge +
            (det.possible_duplicate_of ? '<span class="tag caution">' + esc(es ? "Posible duplicada" : "Possible duplicate") + '</span>' : '') +
            (intel && Array.isArray(intel.changes) && intel.changes.length ? '<span class="tag accent">' + esc(es ? "Cambio detectado" : "Snapshot changed") + '</span>' : '') +
            (gateCls === "is-done" ? "" : '<span class="status-pill ' + gateCls + '">' + esc(r.gated ? (es ? "Descartada" : "Ruled out") : (es ? "Por comprobar" : "Check this")) + '</span>') +
            (r.score != null ? '<span class="tag accent" title="' + esc(es ? "Encaje sobre 5" : "Fit out of 5") + '">' + esc(r.score.toFixed(1) + (es ? " de 5" : " of 5")) + '</span>' : "") +
          '</div>' +
        '</div>' +
        '<div class="opp-split">' +
          '<div><strong>' + esc(es ? "La oferta dice" : "The listing says") + '</strong><p class="muted" style="margin-top:4px">' + esc(factsParts.join(" · ") || (es ? "Ni lugar ni sueldo." : "No place or pay stated.")) + (gateWhy ? '<br>' + esc((r.gated ? (es ? "Descartada: " : "Ruled out: ") : (es ? "Por comprobar: " : "Check: ")) + gateWhy) : "") + '</p></div>' +
          '<div><strong>' + esc(es ? "Tu encaje" : "Your fit") + (ai.scorer === "rough" ? ' <span class="muted small">' + esc(es ? "(estimación)" : "(estimate)") + '</span>' : (fitProv ? ' <span class="muted small">(' + esc(fitProv) + ')</span>' : '')) + '</strong><p class="muted" style="margin-top:4px">' + esc(fitLine) + '</p></div>' +
        '</div>' +
        '<div class="primary-action-row">' +
          (url && !r.applied && (!reviewItem || reviewItem.status !== "submitted")
            ? '<button type="button" class="btn sm accent" data-act="opp-fill-form" data-i="' + idx + '">' + esc(es ? "Preparar" : "Prepare") + '</button>'
            : '<button type="button" class="btn sm accent" data-act="' + esc(cta.act) + '" data-i="' + idx + '">' + esc(cta.label) + '</button>') +
          (reviewItem && reviewItem.status !== "submitted"
            ? '<button type="button" class="btn sm accent" data-act="opp-open-review" data-id="' + esc(reviewItem.id) + '">' + esc(es ? "Revisar y enviar" : "Review and send") + '</button>' +
              '<button type="button" class="btn sm ghost" data-act="opp-mark-submitted" data-id="' + esc(reviewItem.id) + '">' + esc(es ? "Marcar enviada" : "Mark as submitted") + '</button>' : '') +
          '<details class="more"><summary class="btn sm ghost">' + esc(tl("btn.more")) + '</summary><div class="more-menu">' +
            (/^https?:\/\//.test(url) ? '<a href="' + esc(url) + '" data-ext="1" target="_blank" rel="noopener noreferrer">' + esc(tl("td.open")) + '</a>' : '') +
            '<button type="button" data-act="ws-surf-opp" data-i="' + idx + '">' + esc(es ? "Abrir en Espacio" : "Open in Workspace") + '</button>' +
            (/^https?:\/\//.test(url) ? '<button type="button" data-act="ws-surf-url" data-url="' + esc(url) + '">' + esc(es ? "Abrir en Navegador" : "Open in Browser") + '</button>' : '') +
            (tab === "new" ? '<button type="button" data-act="opp-eval" data-i="' + idx + '">' + esc(es ? "Evaluar encaje" : "Evaluate fit") + '</button>' : '') +
            (tab !== "new" ? '<button type="button" data-act="opp-view-tracker" data-i="' + idx + '">' + esc(es ? "Ver en Seguimiento" : "View in Tracker") + '</button>' : '') +
            '<button type="button" data-act="edit" data-i="' + idx + '">' + esc(tl("btn.edit")) + '</button>' +
          '</div></details>' +
        '</div>' +
      '</article>';
    }).join("") + '</div>';
    return h;
  }

  /* ---------- Interviews & Follow-ups (2.0) ---------- */
  function viewPrepare() {
    var es = state.lang === "es";
    var tab = state.prepTab || "interviews";
    var h = '<div style="margin-bottom:16px"><div class="view-tabs" role="tablist">' +
      '<button type="button" role="tab" aria-selected="' + (tab === "interviews") + '" data-act="prep-tab" data-tab="interviews">' + esc(es ? "Preparación de entrevistas" : "Interview preparation") + '</button>' +
      '<button type="button" role="tab" aria-selected="' + (tab === "followups") + '" data-act="prep-tab" data-tab="followups">' + esc(es ? "Seguimientos" : "Follow-ups") + ' (' + followList().length + ')</button>' +
      '</div></div>';

    if (tab === "followups") {
      return h + viewFollowups();
    }

    var candidates = state.rows.filter(function (r) { return !r.gated && (r.stateKey === "interview" || r.applied || r.score >= 3.5); });
    if (state.prepIdx < 0 && candidates.length) state.prepIdx = state.rows.indexOf(candidates[0]);
    var sel = state.rows[state.prepIdx] || candidates[0] || null;
    var opts = candidates.map(function (r) {
      var idx = state.rows.indexOf(r);
      return '<option value="' + idx + '"' + (idx === state.prepIdx ? " selected" : "") + '>' + esc(r.company + " · " + r.role + " (" + r.stateText + ")") + '</option>';
    }).join("");

    h += '<div class="grid12">';
    h += '<section class="card c5"><div class="card-head"><h2>' + esc(es ? "Oportunidad vinculada" : "Linked opportunity") + '</h2></div>' +
      (candidates.length
        ? '<label class="recipe-field"><span>' + esc(es ? "Elige oferta" : "Select opportunity") + '</span><select id="prepOppSel" data-act="prep-select">' + opts + '</select></label>'
        : '<p class="empty">' + esc(es ? "Añade o marca candidaturas en el seguimiento para preparar entrevistas." : "Add or apply to opportunities in the tracker to prepare interviews.") + '</p>') +
      (sel ? '<div style="margin-top:12px;display:grid;gap:6px;font-size:13px">' +
        '<div><strong>' + esc(es ? "CV usado:" : "CV version:") + '</strong> ' + esc((sel.raw && sel.raw.cv_version) || (es ? "Sin etiquetar" : "Not tagged")) + '</div>' +
        '<div><strong>' + esc(es ? "Portafolio:" : "Portfolio lead:") + '</strong> ' + esc((sel.raw && sel.raw.portfolio_lead) || (es ? "Sin etiquetar" : "Not tagged")) + '</div>' +
        (sel.notes ? '<div class="muted">' + esc(sel.notes) + '</div>' : '') +
        '</div>' : '') +
      '</section>';

    h += '<section class="card c7"><div class="card-head"><h2>' + esc(es ? "Actividades con Echo" : "Echo interview workspace") + '</h2><p>' + esc(es ? "Guías y práctica basadas en tu historial confirmado." : "Briefs and practice grounded in your confirmed career record.") + '</p></div>' +
      '<div class="primary-action-row">' +
        '<button type="button" class="btn accent" data-act="prep-recipe" data-recipe="prepare_interview_brief">' + esc(es ? "Preparar guía" : "Prepare interview brief") + '</button>' +
        '<button type="button" class="btn ghost" data-act="prep-recipe" data-recipe="practice_interview">' + esc(es ? "Practicar preguntas" : "Practise questions") + '</button>' +
        '<button type="button" class="btn ghost" data-act="prep-recipe" data-recipe="debrief_interview">' + esc(es ? "Registrar repaso" : "Debrief interview") + '</button>' +
      '</div></section>';
    h += '</div>';
    return h;
  }

  /* ---------- Today (legacy alias) ---------- */
  var PMODES = ["auto", "stoic", "ikigai", "critical", "balance", "socratic", "pragmatist", "epicurean", "taoist", "existentialist", "ubuntu", "off"];
  var PAUTO = { dream_marked: ["ikigai", "socratic", "existentialist", "critical"], dream_waiting: ["stoic", "balance", "pragmatist", "taoist"], dream_rejected: ["balance", "epicurean", "socratic", "stoic"], rejections: ["critical", "pragmatist", "socratic", "balance"], silence: ["stoic", "ubuntu", "pragmatist", "taoist"], overload: ["balance", "taoist", "epicurean", "stoic"], quiet: ["taoist", "existentialist", "ikigai", "pragmatist"], interview: ["stoic", "ikigai", "socratic"], start: ["ikigai", "socratic", "existentialist"], steady: ["ikigai", "critical", "balance", "stoic"] };
  function persMode() {
    var s = state.settings && state.settings.philosophy;
    if (s && PMODES.indexOf(s) >= 0) return s;
    var ls = fetchStore("hf.philosophy");
    return (ls && PMODES.indexOf(ls) >= 0) ? ls : "auto";
  }
  function loadLines() {
    if (state.lines || loadLines.busy) return;
    loadLines.busy = true;
    fetch("perspective-lines.json").then(function (r) { return r.ok ? r.json() : null; }).then(function (j) { state.lines = j; loadLines.busy = false; if (state.view === "today" || state.view === "steady" || state.view === "office") render(); }, function () { loadLines.busy = false; });
  }
  function dreamContext() {
    var rows = state.rows || [], now = new Date(), day = 86400000;
    var todayUtc = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate());
    var day1 = false, otherActive = 0;
    rows.forEach(function (r) {
      var out = (r.outcome || "").toLowerCase(), gate = (r.gate || "").toLowerCase(), st = (r.raw && r.raw.status || "").toLowerCase();
      if (r.dream) {
        if (out.indexOf("rejected") === 0 && r.dOutcome) {
          var dUtc = Date.UTC(r.dOutcome.getUTCFullYear(), r.dOutcome.getUTCMonth(), r.dOutcome.getUTCDate());
          if (dUtc === todayUtc) day1 = true;
        }
      } else {
        if (gate.indexOf("fail") !== 0 && out.indexOf("rejected") !== 0 && out !== "no-response" && out !== "withdrawn") {
          if (st === "applied" || st === "shortlisted" || st === "tailored" || st === "new" || st === "found" || out === "interview") otherActive++;
        }
      }
    });
    return { day1: day1, other_active: otherActive };
  }
  function persSituation() {
    var rows = state.rows || [];
    if (!rows.length) return (state.today && state.today.perspective && state.today.perspective.situation) || "start";
    var now = new Date(), day = 86400000, wk = now - 7 * day;
    var dreams = rows.filter(function (r) { return r.dream; });
    for (var i = 0; i < dreams.length; i++) {
      if ((dreams[i].outcome || "").indexOf("rejected") === 0 && dreams[i].dOutcome && dreams[i].dOutcome >= wk && dreams[i].dOutcome <= now) return "dream_rejected";
    }
    var intv = rows.some(function (r) { return (r.outcome === "interview" || r.outcome === "offer") && r.dOutcome && r.dOutcome >= now - 21 * day; });
    if (intv) return "interview";
    for (var j = 0; j < dreams.length; j++) {
      if ((dreams[j].dApplied || dreams[j].applied) && !dreams[j].outcome) return "dream_waiting";
    }
    for (var k = 0; k < dreams.length; k++) {
      if (!(dreams[k].dApplied || dreams[k].applied) && (dreams[k].outcome || "").indexOf("rejected") !== 0 && !dreams[k].gated) return "dream_marked";
    }
    var applied = rows.filter(function (r) { return r.dApplied || r.applied; });
    if (!applied.length) return "start";
    var rej = rows.filter(function (r) { return r.outcome.indexOf("rejected") === 0 && r.dOutcome && r.dOutcome >= wk; }).length;
    var weekApps = applied.filter(function (r) { return r.dApplied && r.dApplied >= wk; }).length;
    var last = 0; rows.forEach(function (r) { if (r.dOutcome && +r.dOutcome > last) last = +r.dOutcome; });
    if (rej >= 3) return "rejections";
    if (weekApps >= 20) return "overload";
    if (last && (now - last) / day >= 30) return "silence";
    if (!weekApps) return "quiet";
    return "steady";
  }
  function persAvoid() { var a = state.settings && state.settings.avoid; if (a && a.length) return a; try { return JSON.parse(fetchStore("hf.avoid") || "[]"); } catch (e) { return []; } }
  function persPick(sitOver) {
    var mode = persMode();
    if (mode === "off" || !state.lines) return null;
    var sit = sitOver || persSituation(), avoid = persAvoid(), now = new Date();
    var day = Math.floor(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()) / 86400000);
    var lg = state.lang === "es" ? "es" : "en", ctx = dreamContext();
    if (sit === "dream_rejected" && ctx.day1 && state.lines._dream_rejected_day1) {
      var dPool = state.lines._dream_rejected_day1[lg] || state.lines._dream_rejected_day1.en;
      var dx = dPool[day % dPool.length];
      return { mode: "day1", auto: false, situation: sit, line: dx[0], question: dx[1], action: dx[2] };
    }
    var chosen = mode;
    if (mode === "auto") { var order = (PAUTO[sit] || PAUTO.steady).filter(function (m) { return avoid.indexOf(m) < 0; }); if (!order.length) order = PMODES.filter(function (m) { return m !== "auto" && m !== "off" && avoid.indexOf(m) < 0; }); chosen = order.length ? order[day % Math.min(2, order.length)] : "socratic"; }
    var L = state.lines[chosen]; if (!L) return null;
    var pool = L[sit + "_" + lg] || L[lg];
    if (!Array.isArray(pool) || !pool.length) return null;
    var x = pool[day % pool.length];
    if (!x) return null;
    var act = x[2];
    if (sit === "dream_waiting" && ctx.other_active > 0 && state.lines._dream_waiting_guard) {
      var g = state.lines._dream_waiting_guard[lg] || "";
      if (g) act = act + " " + g.split("{n}").join(String(ctx.other_active));
    }
    return { mode: chosen, auto: mode === "auto", situation: sit, line: x[0], question: x[1], action: act };
  }
  function saveSettings(msg, silent) {
    state.settings = state.settings || {};
    if (state.settings.workspace_version == null) state.settings.workspace_version = 1;
    store("hf.philosophy", state.settings.philosophy || "auto"); store("hf.avoid", JSON.stringify(state.settings.avoid || []));
    if (state.settings.perspective_open !== undefined) store("hf.pv_open", state.settings.perspective_open ? "1" : "0");
    if (state.dirState === "ready" && state.dir) {
      state.dir.getFileHandle("settings.json", { create: true }).then(function (h) { return writeTo(h, JSON.stringify(state.settings, null, 2) + "\n"); }).then(function () { if (!silent) toast(msg || tl("td.saved")); }).catch(function (e) { toast(e.message); });
    } else if (!silent) toast(tl("pv.savedb"));
  }
  function persOpen() {
    if (state.settings && typeof state.settings.perspective_open === "boolean") return state.settings.perspective_open;
    return fetchStore("hf.pv_open") !== "0";
  }
  function togglePersOpen() {
    state.settings = state.settings || {};
    state.settings.perspective_open = !persOpen();
    saveSettings(null, true);
    render();
    var btn = document.querySelector('[data-act="pv-toggle"]');
    if (btn) btn.focus({ preventScroll: true });
  }
  function saveMode(m) { state.settings = state.settings || {}; state.settings.philosophy = m; saveSettings(); render(); }
  function toggleAvoid(m) {
    state.settings = state.settings || {}; var a = persAvoid().slice(), i = a.indexOf(m);
    if (i >= 0) a.splice(i, 1); else a.push(m);
    state.settings.avoid = a; saveSettings(); render();
  }
  function loadDreams(text) {
    state.dreams = parseCSV(text).filter(function (d) { return (d.company || "").trim(); }).map(function (d) {
      return { company: d.company || "", careers_url: d.careers_url || "", news_url: d.news_url || "", why: d.why || "", added: d.added || "" };
    });
  }
  function saveDreams() {
    if (state.dirState !== "ready" || !state.dir) return;
    var head = ["company", "careers_url", "news_url", "why", "added"];
    var txt = [head.join(",")].concat(state.dreams.map(function (d) { return head.map(function (k) { return csvCell(d[k]); }).join(","); })).join("\n") + "\n";
    state.dir.getFileHandle("dreams.csv", { create: true }).then(function (h) { return writeTo(h, txt); }).catch(function (e) { toast(e && e.message ? e.message : String(e)); });
  }
  function normCo(s) { return String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim(); }
  function compactCo(s) { return String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, ""); }
  function hostOf(s) {
    var m = String(s || "").toLowerCase().match(/(?:https?:\/\/)?(?:www\.)?([a-z0-9-]+(?:\.[a-z0-9-]+)+)/);
    return m ? m[1] : "";
  }
  function companyMatches(a, b, dreamObj, rowObj) {
    var na = normCo(a), nb = normCo(b);
    if (na && na === nb) return true;
    var ca = compactCo(a), cb = compactCo(b);
    if (ca.length >= 3 && cb.length >= 3 && (ca.indexOf(cb) >= 0 || cb.indexOf(ca) >= 0)) return true;
    if (dreamObj && rowObj) {
      var dHosts = [hostOf(dreamObj.careers_url), hostOf(dreamObj.news_url)].filter(Boolean);
      var rHosts = [hostOf(rowObj.raw && rowObj.raw.url), hostOf(rowObj.source)].filter(Boolean);
      if (dHosts.some(function (h) { return rHosts.indexOf(h) >= 0; })) return true;
    }
    return false;
  }
  function dreamMatchesHTML(q) {
    var v = String(q || "").trim();
    if (!v) return "";
    var low = v.toLowerCase(), seen = {}, hits = [];
    (state.rows || []).forEach(function (r) {
      if (!r.company || seen[r.company]) return;
      if (companyMatches(v, r.company) || (r.company + " " + (r.role || "") + " " + (r.source || "")).toLowerCase().indexOf(low) >= 0) {
        seen[r.company] = true;
        hits.push(r);
      }
    });
    if (!hits.length) return "";
    return '<p class="small muted" style="margin:0 0 6px">' + esc(tl("dr.matches")) + '</p><div class="chips">' +
      hits.slice(0, 6).map(function (r) {
        return '<button type="button" class="chip" data-act="dream-pick-co" data-co="' + esc(r.company) + '">' + esc(r.company) + (r.role ? " · " + esc(r.role) : "") + "</button>";
      }).join("") + "</div>";
  }
  function isLegacyDreamWatchRow(r) {
    return /^dream:/i.test(String((r && r.source) || "")) && /^dream watch/i.test(String((r && r.notes) || ""));
  }
  function dreamsStrip() {
    var na = neverApplyList();
    var resolved = window.HireframeEligibility
      ? window.HireframeEligibility.resolveDreamItems(state.rows, state.dreams, na)
      : { dreamRows: [], watchCos: state.dreams || [], legacySkipped: 0, uniqueCount: 0 };
    var dreamRows = resolved.dreamRows;
    var watchCos = resolved.watchCos;
    var legacySkipped = resolved.legacySkipped;
    var cards = [];
    dreamRows.forEach(function (item) {
      var r = item.r, d = item.d, idx = state.rows.indexOf(r);
      var waitDays = r.dApplied && !r.outcome ? days(r.dApplied, state.ref) : null;
      var next = r.stateKey === "rejected" ? tl("dr.next.rej") : (r.applied && !r.outcome ? "" : tl("dr.next.apply"));
      var hLbl = t("dr.heart.on", { c: r.company });
      var whyText = r.dreamWhy || (d && d.why) || "";
      var links = [];
      if (d && /^https?:\/\//.test(d.careers_url)) links.push('<a class="btn sm ghost" href="' + esc(d.careers_url) + '" target="_blank" rel="noopener noreferrer">' + esc(tl("dr.careers.link")) + '</a>');
      if (d && /^https?:\/\//.test(d.news_url)) links.push('<a class="btn sm ghost" href="' + esc(d.news_url) + '" target="_blank" rel="noopener noreferrer">' + esc(tl("dr.news.link")) + '</a>');
      var metaChip = (r.stateKey === "waiting" && waitDays != null)
        ? '<span class="tag">' + esc(waitDays === 1 ? tl("dr.waiting.d1") : t("dr.waiting.d", { n: waitDays })) + '</span>'
        : tagFor(r);
      cards.push('<article class="dream-card"><div class="dream-card-top"><div><h3>' + esc(r.role || r.company) + '</h3><p class="muted small">' + esc(r.company) + '</p></div><button type="button" class="heart-btn" data-act="dream-toggle" data-i="' + idx + '" aria-pressed="true" aria-label="' + esc(hLbl) + '">' + heartSvg() + '</button></div>' +
        '<div class="dream-meta">' + metaChip + '</div>' +
        (next ? '<p class="small muted">' + esc(next) + '</p>' : '') +
        (whyText ? '<blockquote class="dream-why" style="margin:0">' + esc(whyText) + '</blockquote>' : '') +
        (links.length ? '<div class="dream-meta">' + links.join("") + '</div>' : '') + '</article>');
    });
    watchCos.forEach(function (d) {
      var origIdx = state.dreams.indexOf(d);
      var hLbl = t("dr.heart.on", { c: d.company });
      var links = [];
      if (/^https?:\/\//.test(d.careers_url)) links.push('<a class="btn sm ghost" href="' + esc(d.careers_url) + '" target="_blank" rel="noopener noreferrer">' + esc(tl("dr.careers.link")) + '</a>');
      if (/^https?:\/\//.test(d.news_url)) links.push('<a class="btn sm ghost" href="' + esc(d.news_url) + '" target="_blank" rel="noopener noreferrer">' + esc(tl("dr.news.link")) + '</a>');
      cards.push('<article class="dream-card"><div class="dream-card-top"><div><h3>' + esc(d.company) + '</h3><p class="muted small">' + esc(tl("dr.watching")) + '</p></div><button type="button" class="heart-btn" data-act="dream-co-remove" data-i="' + origIdx + '" aria-pressed="true" aria-label="' + esc(hLbl) + '">' + heartSvg() + '</button></div>' +
        '<p class="small muted">' + esc(tl("dr.next.watch")) + '</p>' +
        (d.why ? '<blockquote class="dream-why" style="margin:0">' + esc(d.why) + '</blockquote>' : '') +
        (links.length ? '<div class="dream-meta">' + links.join("") + '</div>' : '') + '</article>');
    });
    var form = state.dreamForm ? '<div class="dream-form"><div class="dream-form-grid"><label>' + esc(tl("dr.co")) + '<input id="drCo" required autocomplete="off"></label><label>' + esc(tl("dr.careers")) + '<input id="drCar" type="url" placeholder="https://"></label><label>' + esc(tl("dr.news")) + '<input id="drNews" type="url" placeholder="https://"></label></div><div id="drMatches" class="dream-matches" aria-live="polite"></div><label>' + esc(tl("dr.why")) + '<textarea id="drWhy" rows="2"></textarea></label><div class="fu-actions"><button class="btn accent" type="button" data-act="dream-form-save">' + esc(tl("btn.save")) + '</button><button class="btn ghost" type="button" data-act="dream-form-cancel">' + esc(tl("btn.cancel")) + '</button></div></div>' : '';
    var legacyNote = legacySkipped > 0
      ? '<p class="muted small" style="margin-top:8px">' + esc(state.lang === "es"
        ? (legacySkipped + " elementos heredados de fuentes automáticas se conservan en el registro pero no se muestran en Sueños. Marca con el corazón cualquier oferta concreta en el registro para fijarla aquí.")
        : (legacySkipped + " legacy auto-imported feed item(s) remain preserved in Tracker and are hidden from Dreams. Heart any specific role in Tracker to pin it here.")) + "</p>"
      : "";
    var body = cards.length ? '<div class="dreams-grid">' + cards.join("") + '</div>' : '<p class="muted">' + esc(tl("dr.empty")) + '</p>';
    return '<section class="card c12 dreams-strip" aria-labelledby="dreamsHead"><div class="dreams-head"><div><h2 id="dreamsHead">' + esc(tl("dr.title")) + '</h2><p class="muted small">' + esc(tl("dr.sub")) + '</p></div><button class="btn sm ghost" type="button" data-act="dream-form-open">' + esc(tl("dr.add")) + '</button></div>' + body + legacyNote + form + '</section>';
  }
  function isSetupMissing() {
    if (state.rows && state.rows.length > 0) return false;
    if (state.workspace && state.workspace.onboarding && state.workspace.onboarding.status === "configured") return false;
    if (state.dirState === "ready") {
      var hasV = !!(state.fstat["career-vault.md"] && state.fstat["career-vault.md"].found);
      var hasH = !!(state.fstat["hooks.csv"] && state.fstat["hooks.csv"].found);
      return !hasV || !hasH;
    }
    return !state.proof.vault || !state.proof.hooks;
  }
  function todayFollowupsCard() {
    var list = followList();
    var link = list.length ? '<a class="text-link" href="#followups">' + esc(t("td.fu.all", { n: list.length })) + "</a>" : "";
    var head = '<div class="card-head row-head"><div><h2>' + esc(tl("td.fu.title")) + '</h2><p>' + esc(tl("td.fu.sub")) + "</p></div>" + link + "</div>";
    var body = !list.length ? '<p class="muted">' + esc(tl("td.fu.none")) + "</p>" :
      '<ul class="td-fu-list">' + list.slice(0, 5).map(function (x) {
        var sent = lastSent(x.r), tag = "";
        if (sent) { var n = days(sent, state.ref); tag = '<span class="tag calm">' + esc(n <= 0 ? tl("fu.agotoday") : t("fu.ago", { n: n })) + "</span>"; }
        return '<li><span class="d num">' + x.d + " <small>" + esc(tl("fu.days")) + '</small></span><span><strong>' + esc(x.r.company) + '</strong> <span class="fit-role">' + esc(x.r.role) + "</span></span>" + tag + "</li>";
      }).join("") + "</ul>";
    return '<section class="card c12">' + head + body + "</section>";
  }
  function viewToday() {
    loadLines();
    ensureSampleToday();
    var T = state.today;
    var setupMiss = isSetupMissing();
    var showChat = setupMiss && !!srv.token;
    var engCard = window.HireframeEngine ? window.HireframeEngine.card() : "";
    var opsGrid = (window.HireframeEngine && window.HireframeEngine.schedulerSummaryCard && window.HireframeEngine.reviewQueueCard)
      ? '<div class="office-ops-grid c12">' + window.HireframeEngine.schedulerSummaryCard() + window.HireframeEngine.reviewQueueCard() + '</div>'
      : "";
    var runBtn = srv.token ? '<p style="margin-bottom:12px"><button type="button" class="btn accent" data-act="run-discovery">' + esc(state.lang === "es" ? "Buscar ofertas ahora" : "Run discovery now") + '</button></p>' : "";
    if (!T) {
      return engCard + opsGrid + runBtn + '<div class="grid12">' +
        '<section class="card c12"><p>' + esc(tl("td.none")) + '</p><p class="muted small">' + esc(tl("td.cmd")) + ' <code>hireframe daily</code></p><div class="fd-actions" style="margin-top:12px"><button class="btn-link" type="button" data-act="today-sample">' + esc(tl("td.sample")) + "</button></div></section>" +
        todayFollowupsCard() +
        dreamsStrip() +
        persCard("top") +
        (showChat ? chatOnboardCard() : "") +
        "</div>";
    }
    var local = T.privacy === "local-only";
    var h = engCard + opsGrid + runBtn + '<p class="muted small" style="margin-bottom:12px">' + esc(t("td.meta", { d: T.generated || T.date, m: T.mode || "", s: T.scorer === "rough" ? tl("td.rough") : (T.scorer || "-"), p: local ? tl("td.local") : tl("td.cloud") })) + "</p>";
    h += '<div class="grid12">';
    if (T.setup_needed) {
      h += '<section class="card c12 callout info"><i>i</i><p>' + esc(tl(srv.token ? "td.setup2" : "td.setup")) + "</p></section>";
    } else {
      var top = T.top || [], body = "";
      var todayStr = todayISO();
      if (!top.length) body = '<p class="muted">' + esc(tl("td.empty")) + "</p>";
      else body = '<p class="muted small" style="margin:0 0 12px">' + esc(state.lang === "es" ? "Revisa cada oferta: abre el anuncio, prepara un borrador de CV con Milo y registra cuando envíes (nunca enviamos automáticamente)." : "Review each role: open the posting, prepare a CV draft with Milo, and log when you apply (nothing is ever submitted automatically).") + '</p><ol class="today-list">' + top.map(function (j, i) {
        var g = String(j.gate_result || ""), gt = g.indexOf("pass") === 0 ? "calm" : g.indexOf("unclear") === 0 ? "caution" : "warn";
        var openCls = (!showChat && i === 0) ? "btn sm accent" : "btn sm ghost";
        var isNew = !!(j.is_new_today || (j.date_found && j.date_found === todayStr));
        var freshTag = '<span class="tag ' + (isNew ? "calm" : "") + '">' + esc(isNew ? (state.lang === "es" ? "Nueva hoy" : "New today") : (state.lang === "es" ? "En lista" : "Shortlisted")) + "</span> ";
        return '<li class="card"><div class="card-head" style="margin:0"><h3 style="margin:0">' + (i + 1) + ". " + esc(j.company) + " · " + esc(j.role) + "</h3><p>" +
          freshTag + '<span class="tag accent">' + esc(j.score || "-") + "</span> " + '<span class="tag ' + gt + '">' + esc(g || "-") + "</span>" + (j.scorer === "rough" ? ' <span class="tag">' + esc(tl("td.rough")) + "</span>" : "") + "</p></div>" +
          (j.match ? "<p><strong>" + esc(tl("td.match")) + ":</strong> " + esc(j.match) + "</p>" : "") + (j.gap ? "<p><strong>" + esc(tl("td.gap")) + ":</strong> " + esc(j.gap) + "</p>" : "") +
          (j.cv ? '<p class="muted small">' + esc(tl("td.cv")) + ": " + esc(j.cv) + (j.status ? " · " + esc(j.status) : "") + "</p>" : "") +
          '<p class="fd-actions">' + (/^https?:\/\//.test(j.url || "") ? '<a class="' + openCls + '" href="' + esc(j.url) + '" data-ext="1" target="_blank" rel="noopener noreferrer">' + esc(tl("td.open")) + '<span class="sr"> ' + esc(j.company) + "</span></a> " : "") +
          (srv.token ? '<button class="btn sm ghost" type="button" data-act="today-prep" data-i="' + i + '">' + esc(state.lang === "es" ? "Preparar CV" : "Prepare CV draft") + '</button> ' : "") +
          '<button class="btn sm ghost" type="button" data-act="today-log" data-i="' + i + '">' + esc(state.lang === "es" ? "Registrar" : "Log applied") + '</button> ' +
          '<button class="btn sm ghost" type="button" data-act="today-skip" data-i="' + i + '">' + esc(state.lang === "es" ? "Descartar" : "Skip") + "</button> " +
          (srv.token ? '<button class="btn sm ghost" type="button" data-act="chat-job" data-i="' + i + '">' + esc(tl("ch.job")) + '<span class="sr"> ' + esc(j.company) + '</span></button> <button class="btn sm ghost" type="button" data-act="chat-job-open" data-i="' + i + '" aria-expanded="' + (state.chatJob === i) + '">' + esc(tl("ch.jobpaste")) + "</button>" : "") + "</p>" +
          (state.chatJob === i ? chatJobPanel(i) : "") + "</li>";
      }).join("") + "</ol>" + '<p class="caveat">' + esc(tl("td.apply")) + "</p>";
      h += card("c12", t("td.top", { n: top.length || (state.settings && state.settings.top_n) || 5 }), tl("td.top.s"), body);
      var sk = T.skills_to_check || [];
      if (sk.length) h += card("c12", tl("td.skills"), tl("td.skills.s"), '<ul class="chips" style="list-style:none;padding:0">' + sk.map(function (k) { return '<li class="chip">' + esc(k.skill) + ' <span class="muted small">' + esc(t("td.skills.n", { n: k.listings })) + "</span></li>"; }).join(" ") + "</ul>");
    }
    var philHtml = "";
    if (window.HireframePhilosophy) {
      var tdSit = persSituation();
      var tdPhCtx = tdSit === "rejections" ? "today_rejections" : tdSit === "overload" ? "today_overload" : "today_steady";
      philHtml = window.HireframePhilosophy.render(tdPhCtx, "conversational");
    }
    h += (philHtml || persCard("top")) + todayFollowupsCard() + dreamsStrip();
    h += (showChat ? chatOnboardCard() : "") + sourcesCard();
    return h + "</div>";
  }
  /* ---------- Chat packs: any chat, by copy and paste (scripts/chatpack.py) ---------- */
  function chatOnboardCard(force) {
    if (!srv.token && !force) return "";
    var c = state.chatOb || {}, hasText = !!String(c.raw || "").trim(), hasBlocks = !!(c.blocks && Object.keys(c.blocks).length);
    var copyCls = (!hasText && !hasBlocks) ? "btn accent" : "btn ghost";
    var checkCls = (hasText && !hasBlocks) ? "btn accent" : "btn ghost";
    var body = '<p class="muted small ch-priv">' + esc(tl("ch.ob.priv")) + '</p>' +
      '<p>' + esc(tl("ch.ob.1")) + '</p><p><button class="' + copyCls + '" type="button" data-act="chat-ob-copy">' + esc(tl("ch.copy")) + "</button></p>" +
      '<div class="fu-panel"><p>' + esc(tl("ch.ob.2")) + '</p><label><span class="label">' + esc(tl("ch.paste")) + '</span><textarea id="chatObText" rows="6">' + esc(c.raw || "") + '</textarea></label><div class="fu-actions"><button class="' + checkCls + '" type="button" data-act="chat-ob-check">' + esc(tl("ch.check")) + "</button></div>";
    if (hasBlocks) {
      var names = Object.keys(c.blocks);
      body += (c.problems && c.problems.length ? '<p class="callout"><i>!</i><span>' + c.problems.map(esc).join("<br>") + "</span></p>" : "") + '<p class="muted">' + esc(tl("ch.review")) + "</p>" +
        names.map(function (n, k) { return '<label><span class="label">' + esc(n) + '</span><textarea class="chat-file" data-name="' + esc(n) + '" rows="' + (n === "career-context.md" ? 12 : 7) + '">' + esc(c.blocks[n]) + "</textarea></label>"; }).join("") +
        '<div class="fu-actions"><button class="btn accent" type="button" data-act="chat-ob-save">' + esc(tl("ch.save")) + "</button></div>";
    }
    return card("c12", tl("ch.ob.t"), tl("ch.ob.s"), body + "</div>");
  }
  function chatJobPanel(i) {
    var r = state.chatJobRes;
    var res = !r ? "" : r.factcheck_ok && !(r.factcheck || []).length ? '<p class="callout"><i>✓</i><span>' + esc(t("ch.jobok", { cv: r.cv, a: r.answers })) + "</span></p>" :
      '<div class="callout"><i>!</i><div><p>' + esc(t("ch.jobflag", { cv: r.cv })) + "</p><ul>" + (r.factcheck || []).map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul></div></div>";
    return '<div class="fu-panel"><p class="muted">' + esc(tl("ch.jobhint")) + '</p><label><span class="label">' + esc(tl("ch.paste")) + '</span><textarea id="chatJobText" rows="7"></textarea></label><div class="fu-actions"><button class="btn accent" type="button" data-act="chat-job-save" data-i="' + i + '">' + esc(tl("ch.jobsave")) + "</button></div>" + res + "</div>";
  }
  function sourcesCard() {
    if (!srv.token) return "";
    return card("c12", tl("src.t"), tl("src.s"), '<div class="fu-panel"><div class="grid"><label><span class="label">' + esc(tl("src.name")) + '</span><input id="srcName" autocomplete="off"></label><label><span class="label">' + esc(tl("src.url")) + '</span><input id="srcUrl" type="url" placeholder="https://" autocomplete="off"></label></div><div class="fu-actions"><button class="btn ghost" type="button" data-act="src-add">' + esc(tl("src.add")) + "</button></div></div>");
  }
  function copyText(txt) {
    var done = function () { toast(tl("ch.copied")); };
    var old = function () { var ta = document.createElement("textarea"); ta.value = txt; document.body.appendChild(ta); ta.select(); try { document.execCommand("copy"); } catch (e) { /* ignore */ } ta.remove(); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(txt).then(done, function () { old(); done(); }); else { old(); done(); }
  }
  function jsonApi(path, body) {
    var o = body === undefined ? {} : { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
    return srvApi(path, o).then(function (r) { return r.json(); });
  }
  function chatAct(act, el) {
    var fail = function (e) { toast(t("ch.err", { e: (e && e.message) || "" })); };
    var i = +el.dataset.i;
    if (act === "chat-ob-copy") return jsonApi("chat/onboarding").then(function (j) { copyText(j.prompt); }, fail);
    if (act === "chat-ob-check") {
      var raw = ($("#chatObText") || {}).value || "";
      return jsonApi("chat/parse", { text: raw, kind: "onboarding" }).then(function (j) {
        if (!Object.keys(j.blocks || {}).length) { toast(tl("ch.none")); return; }
        state.chatOb = { raw: raw, blocks: j.blocks, problems: j.problems }; render();
      }, fail);
    }
    if (act === "chat-ob-save") {
      var blocks = {}; Array.prototype.forEach.call(document.querySelectorAll(".chat-file"), function (x) { blocks[x.dataset.name] = x.value; });
      return jsonApi("chat/onboarding", { blocks: blocks }).then(function (j) { state.chatOb = null; toast(t("ch.saved", { f: (j.written || []).join(", ") || "-", n: j.sources_added || 0 })); render(); }, fail);
    }
    if (act === "chat-job") return jsonApi("chat/job?i=" + i).then(function (j) { copyText(j.prompt); }, fail);
    if (act === "chat-job-open") { state.chatJob = state.chatJob === i ? null : i; state.chatJobRes = null; render(); var ta = $("#chatJobText"); if (ta) ta.focus(); return; }
    if (act === "chat-job-save") {
      var txt = ($("#chatJobText") || {}).value || "";
      return jsonApi("chat/parse", { text: txt, kind: "job" }).then(function (j) {
        if (!Object.keys(j.blocks || {}).length) { toast(tl("ch.none")); return null; }
        return jsonApi("chat/job", { i: i, blocks: j.blocks }).then(function (r) { state.chatJobRes = r; render(); });
      }).catch(fail);
    }
    if (act === "src-add") {
      var nm = ($("#srcName") || {}).value || "", u = ($("#srcUrl") || {}).value || "";
      return jsonApi("sources/add", { name: nm, url: u }).then(function (j) {
        var r = j.row || {};
        toast(!j.added ? t("src.dup", { n: r.name }) : r.type === "browser" ? t("src.manual", { n: r.name }) : t("src.added", { n: r.name, k: r.type }));
        if (j.added) { $("#srcName").value = ""; $("#srcUrl").value = ""; }
      }, fail);
    }
  }
  function persSelect(id) {
    var m = persMode();
    return '<div class="pv-sel"><span class="label" id="' + id + 'L">' + esc(tl("td.mode")) + '</span><details class="pv-dd" id="' + id + '"><summary class="btn sm ghost pv-trigger" aria-labelledby="' + id + 'L ' + id + 'S"><span id="' + id + 'S">' + esc(tl("pm." + m)) + '</span></summary><div class="pv-list" role="listbox" aria-labelledby="' + id + 'L">' +
      PMODES.map(function (x) { return '<button type="button" class="pv-opt" role="option" data-act="pv-mode" data-m="' + x + '" aria-selected="' + (x === m) + '">' + esc(tl("pm." + x)) + "</button>"; }).join("") + "</div></details></div>";
  }
  function persBody(p) {
    return '<p class="pv-meta">' + esc(tl("pm." + p.mode)) + (p.auto ? " · " + esc(tl("pv.auto")) : "") + " · " + esc(tl("ps." + p.situation)) + '</p><p class="pv-line">' + esc(p.line) + '</p><p class="pv-q"><span aria-hidden="true">?</span> ' + esc(p.question) + '</p><p class="pv-a"><span aria-hidden="true">→</span> ' + esc(p.action) + "</p>";
  }
  function persCard(where) {
    loadLines();
    var m = persMode(), p = persPick();
    if (where === "top") {
      var open = persOpen();
      var inner = m === "off" ? '<p class="muted">' + esc(tl("pv.offnote")) + "</p>" : p ? persBody(p) : '<p class="muted">' + esc(tl("pv.loading")) + "</p>";
      return '<section class="card c12 pv pv-top" aria-labelledby="pvTop"><div class="pv-head' + (open ? " open" : "") + '"><h2 id="pvTop">' + esc(tl("td.persp")) + "</h2>" + (open ? persSelect("persMode") : "") + '<div class="pv-head-actions">' + (open ? '<a class="pv-more" href="#steady">' + esc(tl("pv.more")) + "</a>" : "") + '<button type="button" class="btn sm ghost pv-toggle" data-act="pv-toggle" aria-expanded="' + open + '" aria-controls="pvBody">' + esc(tl(open ? "pv.hide" : "pv.show")) + "</button></div></div>" + (open ? '<div id="pvBody">' + inner + "</div>" : "") + "</section>";
    }
    var avoid = persAvoid();
    var h = '<section class="card c12 pv" aria-labelledby="pvFull"><span class="label" style="color:var(--calm)">' + esc(tl("pv.k")) + '</span><div class="card-head" style="margin:8px 0 0"><h2 id="pvFull">' + esc(tl("td.persp")) + "</h2></div><p>" + esc(tl("pv.intro")) + "</p>" +
      '<div class="pv-grid"><div>' + persSelect("persMode2") + '<p class="pv-desc">' + esc(tl("pd." + m)) + "</p>";
    if (m !== "off") h += p ? '<div class="pv-now">' + persBody(p) + "</div>" : '<p class="muted">' + esc(tl("pv.loading")) + "</p>";
    h += '</div><div><p class="label" id="pvAvoidL">' + esc(tl("pv.avoid")) + '</p><p class="small muted">' + esc(tl("pv.avoid.s")) + '</p><div class="chips" role="group" aria-labelledby="pvAvoidL">' + PMODES.filter(function (x) { return x !== "auto" && x !== "off"; }).map(function (x) {
      return '<button type="button" class="chip" data-act="pv-avoid" data-m="' + x + '" aria-pressed="' + (avoid.indexOf(x) >= 0) + '">' + esc(tl("pm." + x)) + "</button>";
    }).join("") + '</div><p class="small muted" style="margin-top:16px">' + esc(tl("pv.how")) + "</p></div></div>" +
      '<p class="caveat">' + esc(tl("td.persp.note")) + "</p></section>";
    return h;
  }
  function persInline(sit) {
    loadLines();
    var p = persPick(sit); if (!p) return "";
    return '<div class="row pv-inline"><span class="label">' + esc(tl("td.persp")) + " · " + esc(tl("pm." + p.mode)) + "</span><p>" + esc(p.line) + '</p><p class="small"><span aria-hidden="true">?</span> ' + esc(p.question) + "</p></div>";
  }

  /* ---------- Activity ---------- */
  var _tasksPoll = null;
  function loadTasks() {
    if (!(state.dir && state.dir.server)) return;
    srvApi("tasks").then(function (r) { return r.json(); }).then(function (d) {
      state.tasks = Array.isArray(d.tasks) ? d.tasks : [];
      state.tasksAttention = Number(d.attention_count || 0);
      state.tasksCorrupted = !!d.corrupted;
      state.tasksError = d.error || "";
      if (window.HireframeWorkspaceSurface) window.HireframeWorkspaceSurface.syncTasks(state.tasks);
      renderNav();
      if (state.view === "home") {
        if (window.HireframeHome) window.HireframeHome.update();
        if (d.running_count > 0 && !_tasksPoll) _tasksPoll = setTimeout(function () { _tasksPoll = null; loadTasks(); }, 3000);
        return;
      }
      if (state.view === "activity" || state.view === "office" || state.view === "settings") {
        if (state.view === "office" && window.HireframeReception && window.HireframeReception.isInputFocused()) {
          if (d.running_count > 0 && !_tasksPoll) {
            _tasksPoll = setTimeout(function () { _tasksPoll = null; if (state.view === "activity" || state.view === "office" || state.view === "settings") loadTasks(); }, 3000);
          }
          return;
        }
        if (state.view === "office" && window.HireframeReception) window.HireframeReception.syncDraftFromDom();
        $("#view").innerHTML = state.view === "office" ? viewOffice() : (state.view === "settings" ? settingsViewHtml() : viewActivity());
        if (d.running_count > 0 && !_tasksPoll) {
          _tasksPoll = setTimeout(function () { _tasksPoll = null; if (state.view === "activity" || state.view === "office" || state.view === "settings") loadTasks(); }, 3000);
        }
      }
    }).catch(function () {});
  }
  function wfLabel(wf) {
    var k = "act.wf." + wf, v = tl(k);
    return v === k ? wf : v;
  }
  function draftBase(rel) {
    var s = String(rel || "");
    var i = s.lastIndexOf("/");
    return i >= 0 ? s.slice(i + 1) : s;
  }
  function taskStatusTag(tk) {
    var st = tk.status;
    var appSt = tk.approval && tk.approval.state;
    if (st === "paused_for_approval" && appSt === "expired") return '<span class="tag attn-soft">' + esc(tl("act.app.expired")) + "</span>";
    if (st === "paused_for_approval") return '<span class="tag attn-decision">' + esc(tl("act.st.paused_for_approval")) + "</span>";
    if (st === "completed" && appSt === "approved") return '<span class="tag calm">' + esc(tl("act.app.approved")) + "</span>";
    if (st === "cancelled" && appSt === "rejected") return '<span class="tag">' + esc(tl("act.app.rejected")) + "</span>";
    var cls = st === "running" ? "live" : (st === "fact_check_failed" || st === "error") ? "attn-err" : st === "interrupted" ? "attn-soft" : st === "completed" ? "calm" : "";
    var label = tl("act.st." + st);
    return '<span class="tag ' + cls + '">' + esc(label === "act.st." + st ? st : label) + "</span>";
  }
  function openTaskDraft(tid) {
    state.openDraft = { taskId: tid, loading: true, error: "", data: null };
    state.taskNote = "";
    $("#view").innerHTML = viewActivity();
    srvApi("tasks/" + encodeURIComponent(tid) + "/draft").then(function (r) { return r.json(); }).then(function (d) {
      state.openDraft = { taskId: tid, loading: false, error: "", data: d };
      if (state.view === "activity") {
        $("#view").innerHTML = viewActivity();
        var item = $('[data-task-id="' + tid + '"]');
        if (item && item.scrollIntoView) item.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    }).catch(function (e) {
      state.openDraft = { taskId: tid, loading: false, error: e.message || "Error", data: null };
      if (state.view === "activity") $("#view").innerHTML = viewActivity();
    });
  }
  function renderDraftReview() {
    var od = state.openDraft;
    if (!od) return "";
    if (od.loading) return '<div class="task-review"><p class="muted">' + esc(tl("act.loading")) + "</p></div>";
    if (od.error) return '<div class="task-review"><div class="task-review-head"><h3>' + esc(tl("act.review")) + '</h3><button type="button" class="btn ghost small" data-act="task-close">' + esc(tl("act.close")) + '</button></div><p class="muted">' + esc(od.error) + "</p></div>";
    var d = od.data || {};
    var freshTag = d.freshness === "fresh" ? '<span class="tag calm">' + esc(tl("act.fresh")) + "</span>" : '<span class="tag attn-soft">' + esc(tl("act.stale")) + "</span>";
    var canDecide = d.status === "paused_for_approval" && d.approval && (d.approval.state === "pending" || d.approval.state === "expired");
    var actions = canDecide
      ? '<div class="fu-actions" style="margin-top:10px">' +
        '<input type="text" id="taskNoteIn" placeholder="' + esc(tl("act.note")) + '" value="' + esc(state.taskNote || "") + '" style="flex:1;min-width:180px">' +
        (d.freshness === "fresh" ? '<button type="button" class="btn accent" data-act="task-approve" data-id="' + esc(od.taskId) + '">' + esc(tl("act.approve")) + "</button>" : "") +
        '<button type="button" class="btn ghost" data-act="task-reject" data-id="' + esc(od.taskId) + '">' + esc(tl("act.reject")) + "</button>" +
        "</div>"
      : "";
    return '<div class="task-review"><div class="task-review-head"><div><h3>' + esc(d.target_label || "") + '</h3><p class="muted small"><span title="' + esc(d.draft_file || "") + '">' + esc(draftBase(d.draft_file || "")) + "</span> · " + esc(tl("act.manual")) + '</p></div><div class="task-review-head-actions">' + freshTag + '<button type="button" class="btn ghost small" data-act="task-close">' + esc(tl("act.close")) + "</button></div></div>" +
      (d.freshness_reason ? '<p class="muted small" style="margin:6px 0">' + esc(d.freshness_reason) + "</p>" : "") +
      '<pre class="draft-pre">' + esc(d.content || "") + "</pre>" + actions + "</div>";
  }
  function renderTaskItem(tk, isAttn) {
    var detail = tk.summary || tk.error || (tk.result && tk.result.message) || "";
    var draftRel = tk.result && tk.result.draft_file;
    var draftChip = draftRel ? '<span class="tag" title="' + esc(draftRel) + '">' + esc(draftBase(draftRel)) + "</span>" : "";
    var prov = (tk.provider_name && tk.provider_name !== "none") ? '<span class="tag">' + esc(tk.provider_name) + "</span>" : "";
    var parent = tk.parent_task_id ? '<span class="muted small" title="' + esc(tk.parent_task_id) + '">' + esc(tl("act.retryof")) + "</span>" : "";
    var btns = [];
    if (tk.status === "running") btns.push('<button type="button" class="btn ghost small" data-act="task-cancel" data-id="' + esc(tk.id) + '">' + esc(tl("act.cancel")) + "</button>");
    if (draftRel) {
      var revCls = (isAttn && tk.status === "paused_for_approval" && (!tk.approval || tk.approval.state === "pending")) ? "btn accent small" : "btn ghost small";
      btns.push('<button type="button" class="' + revCls + '" data-act="task-review" data-id="' + esc(tk.id) + '">' + esc(tl("act.review")) + "</button>");
      btns.push('<button type="button" class="btn ghost small" data-act="ws-surf-draft" data-id="' + esc(tk.id) + '">' + esc(state.lang === "es" ? "Espacio" : "Workspace") + "</button>");
    }
    if (tk.status === "interrupted" || tk.status === "error" || tk.status === "fact_check_failed" || tk.status === "cancelled") {
      if (!(tk.approval && tk.approval.state === "rejected")) {
        btns.push('<button type="button" class="btn ghost small" data-act="task-resume" data-id="' + esc(tk.id) + '">' + esc(tl("act.retry")) + "</button>");
      }
    }
    var itemCls = "act-item";
    if (isAttn) {
      if (tk.status === "fact_check_failed" || tk.status === "error") itemCls += " is-err";
      else if (tk.status === "paused_for_approval" && (!tk.approval || tk.approval.state === "pending")) itemCls += " is-decision";
      else itemCls += " is-soft";
    }
    var inlineReview = (state.openDraft && state.openDraft.taskId === tk.id) ? renderDraftReview() : "";
    return '<div class="' + itemCls + '" data-task-id="' + esc(tk.id) + '"><div class="act-row"><div class="act-main"><div class="act-head">' + taskStatusTag(tk) + "<strong>" + esc(tk.target_label || wfLabel(tk.workflow)) + '</strong></div><div class="act-meta"><span>' + esc(wfLabel(tk.workflow)) + "</span>" + prov + draftChip + parent + '</div>' + (detail ? '<p class="act-summary">' + esc(detail) + "</p>" : "") + '</div><div class="act-side"><span class="act-time">' + esc(tk.updated_at || tk.started_at || "") + '</span><div class="fu-actions">' + btns.join("") + "</div></div></div>" + inlineReview + "</div>";
  }
  function renderTasksCard() {
    if (state.tasksCorrupted) {
      return '<section class="card c12"><div class="card-head"><h2>' + esc(tl("act.work.h")) + '</h2></div><p class="muted">' + esc(tl("act.tasks.corrupt")) + "</p></section>";
    }
    var tasks = state.tasks || [];
    if (!tasks.length) {
      return '<section class="card c12"><div class="card-head"><h2>' + esc(tl("act.work.h")) + '</h2></div><p class="muted">' + esc(tl("act.tasks.none")) + "</p></section>";
    }
    var retried = {};
    tasks.forEach(function (t) { if (t.parent_task_id) retried[t.parent_task_id] = 1; });
    var attnSet = { paused_for_approval: 1, fact_check_failed: 1, interrupted: 1 };
    var attn = [], recent = [];
    tasks.forEach(function (t) {
      if (attnSet[t.status] && !retried[t.id]) attn.push(t);
      else recent.push(t);
    });
    var rank = function (t) {
      if (t.status === "paused_for_approval" && (!t.approval || t.approval.state === "pending")) return 0;
      if (t.status === "fact_check_failed") return 1;
      if (t.status === "paused_for_approval") return 2;
      return 3;
    };
    attn.sort(function (a, b) { return rank(a) - rank(b); });
    recent.sort(function (a, b) { return (a.status === "running" ? 0 : 1) - (b.status === "running" ? 0 : 1); });

    var out = "";
    if (attn.length) {
      var attnBadge = attn.length === 1 ? tl("act.attn.one") : t("act.attn.many", { n: attn.length });
      out += '<section class="card c12"><div class="card-head"><h2>' + esc(tl("act.attn.h")) + '</h2><span class="tag attn-decision">' + esc(attnBadge) + '</span></div><div class="act-list">' +
        attn.map(function (tk) { return renderTaskItem(tk, true); }).join("") + "</div></section>";
    }
    out += '<section class="card c12"><div class="card-head"><h2>' + esc(tl("act.work.h")) + '</h2></div>' +
      (recent.length ? '<div class="act-list">' + recent.slice(0, 50).map(function (tk) { return renderTaskItem(tk, false); }).join("") + "</div>" : '<p class="muted">' + esc(tl("act.tasks.none")) + "</p>") +
      "</section>";
    return out;
  }
  function actObjs(text) { return parseCSV(text).map(function (r) { var o = {}; Object.keys(r).forEach(function (k) { o[k.trim()] = String(r[k] || "").trim(); }); return o; }).filter(function (o) { return o.time || o.action; }); }
  function viewActivity() {
    var es = state.lang === "es";
    var tab = state.actTab || "tasks";
    var pendProps = state.props.filter(function (p) { return p.status === "pending"; }).length;
    var tabBar = '<div style="margin-bottom:16px"><div class="view-tabs" role="tablist">' +
      '<button type="button" role="tab" aria-selected="' + (tab === "tasks") + '" data-act="act-tab" data-tab="tasks">' + esc(es ? "Tareas y registro" : "Tasks & Log") + '</button>' +
      '<button type="button" role="tab" aria-selected="' + (tab === "proposals") + '" data-act="act-tab" data-tab="proposals">' + esc(es ? "Propuestas pendientes" : "Proposed Updates") + (pendProps ? " (" + pendProps + ")" : "") + '</button>' +
      '</div></div>';
    if (tab === "proposals") {
      return tabBar + viewInbox();
    }
    if (!state.activity.length && state.isSample && state.dirState !== "ready" && window.SAMPLE_ACTIVITY) state.activity = actObjs(window.SAMPLE_ACTIVITY);
    var tasksHtml = (state.dir && state.dir.server) ? renderTasksCard() : "";
    var rows = (state.activity || []).slice().reverse();
    if (!rows.length) return tabBar + '<div class="grid12">' + tasksHtml + '<section class="card c12"><p class="muted">' + esc(tl("act.none")) + "</p></section></div>";
    var who = {}; rows.forEach(function (r) { who[r.actor || "-"] = 1; });
    var list = state.actWho === "all" ? rows : rows.filter(function (r) { return (r.actor || "-") === state.actWho; });
    var chips = '<div class="chips" role="group" aria-label="' + esc(tl("act.th.a")) + '">' + ["all"].concat(Object.keys(who)).map(function (w) { return '<button type="button" class="chip" data-act="act-who" data-w="' + esc(w) + '" aria-pressed="' + (state.actWho === w) + '">' + esc(w === "all" ? tl("act.all") : w) + "</button>"; }).join("") + "</div>";
    var tb = '<div class="table-wrap"><table class="craft-table"><caption class="sr">' + esc(tl("title.activity")) + "</caption><thead><tr><th>" + ["act.th.t", "act.th.a", "act.th.x", "act.th.d", "act.th.f"].map(function (k) { return esc(tl(k)); }).join("</th><th>") + "</th></tr></thead><tbody>" +
      list.slice(0, 300).map(function (r) { return "<tr><td>" + esc(r.time) + "</td><td>" + (window.HFAgents ? HFAgents.portrait(r.actor, 3) : "") + esc(r.actor) + "</td><td>" + esc(r.action) + "</td><td>" + esc(r.detail) + "</td><td>" + esc(r.file) + "</td></tr>"; }).join("") + "</tbody></table></div>";
    return tabBar + '<div class="grid12">' + tasksHtml + '<section class="card c12"><div class="card-head"><h2>' + esc(tl("act.audit.h")) + '</h2></div>' + chips + '<p class="muted small" style="margin:12px 0">' + esc(t("act.count", { n: list.length })) + "</p>" + tb + "</section></div>";
  }

  function viewOffice() {
    if (!window.HireframeOffice) return "";
    return window.HireframeOffice.view({ state: state, stats: stats(), followups: followList(), philosophyMode: persMode(), perspective: persPick(), tl: tl, t: t, esc: esc });
  }
  function selectOfficeAgent(agId, triggerEl) {
    if (state.view === "home" && window.HireframeHome) { window.HireframeHome.selectAgent(agId || "scout"); return; }
    state.officeAgent = agId || "scout";
    var fromRoster = !!(triggerEl && triggerEl.classList && triggerEl.classList.contains("off-card"));
    if (state.view === "office") {
      $("#view").innerHTML = viewOffice();
      var sel = (fromRoster ? "button.off-card" : "g.iso-station") + '[data-agent="' + state.officeAgent + '"]';
      var nextEl = document.querySelector(sel);
      if (nextEl) nextEl.focus({ preventScroll: true });
    }
  }

  function viewAbout() {
    var es = state.lang === "es";
    var modeTxt = state.dirState === "ready" ? (es ? "Carpeta privada conectada" : "Connected private folder") : (es ? "Modo de ejemplo / archivo local" : "Sample / local file mode");
    var specs = [
      ["Scout", es ? "Descubrimiento de oportunidades y evaluación de encaje." : "Opportunity discovery and fit evaluation."],
      ["Milo", es ? "CV, portafolio y casos de estudio verificados con tus hechos." : "CV, portfolio, and case studies fact-checked against your career context."],
      ["Iris", es ? "Organización del espacio, comunicación y cambios propuestos." : "Workspace organisation, communication, and proposed changes."],
      ["Echo", es ? "Reflexión, alternativas y preparación de entrevistas." : "Reflection, alternatives, and interview preparation."],
      ["Piper", es ? "Métricas del embudo, seguimientos y repasos semanales." : "Pipeline metrics, follow-up monitoring, and weekly reviews."]
    ];
    return '<div class="grid12">' +
      '<section class="card c12"><div class="card-head"><h2>Hireframe ' + esc(appVersion()) + '</h2><p>' + esc(APP_META.date) + " · " + esc(modeTxt) + "</p></div>" +
      "<p>" + esc(es ? "Tu oficina personal de búsqueda de empleo, local en tu ordenador. Tú eres quien dirige y aprueba cada candidatura; los agentes preparan borradores sin enviar nada por su cuenta." : "Your personal job-search office, running locally on your computer. You stay in control and approve every application; agents prepare drafts without ever submitting on your behalf.") + "</p>" +
      '<p class="fd-actions" style="margin-top:12px"><a class="btn accent" href="#office">' + esc(tl("nav.office")) + '</a> <a class="btn ghost" href="#tracker">' + esc(tl("nav.tracker")) + '</a> <a class="btn ghost" href="#settings">' + esc(tl("nav.settings")) + "</a></p></section>" +
      '<section class="card c6"><div class="card-head"><h2>' + esc(es ? "Principios" : "Principles") + '</h2></div><ul class="muted" style="margin:0;padding-left:18px;display:grid;gap:8px">' +
      "<li>" + esc(es ? "Local primero: tus datos y tu tracker.csv viven en tu carpeta privada." : "Local-first: your facts and canonical tracker.csv live in your private folder.") + "</li>" +
      "<li>" + esc(es ? "Aprobación humana: ninguna candidatura ni mensaje se envía sin tu revisión." : "Human-in-the-loop: nothing is submitted or sent without your explicit approval.") + "</li>" +
      "<li>" + esc(es ? "Cero invención: los borradores de CV se verifican contra career-context.md." : "Zero fabrication: CV drafts are fact-checked against career-context.md.") + "</li>" +
      "</ul></section>" +
      '<section class="card c6"><div class="card-head"><h2>' + esc(es ? "Tu equipo" : "Your team") + '</h2></div><ul style="margin:0;padding-left:18px;display:grid;gap:8px">' +
      specs.map(function (s) { return "<li><strong>" + esc(s[0]) + ":</strong> " + esc(s[1]) + "</li>"; }).join("") +
      "</ul></section></div>";
  }

  /* ---------- Soon ---------- */
  function viewSoon(v) {
    var p = tl("soon.p." + v);
    return '<div class="card soon"><span class="tag">' + esc(tl("soon.status")) + " · " + esc(tl("soon.dash")) + '</span><h2>' + esc(tl("nav." + v)) + '</h2><p class="lede">' + esc(tl("soon." + v + ".l")) + "</p><ul>" + I["soon." + v + ".b"][state.lang === "es" ? 1 : 0].map(function (b) { return "<li>" + esc(b) + "</li>"; }).join("") + '</ul><div class="soon-try"><p class="label" id="soonLbl-' + v + '">' + esc(tl("soon.try")) + '</p><div class="prompt-text" id="soonText-' + v + '" aria-labelledby="soonLbl-' + v + '">' + esc(p) + '</div><button class="btn" type="button" data-act="soon-copy" data-k="' + v + '">' + esc(tl("soon.copy")) + "</button></div></div>";
  }
  function soonCopy(v) {
    var txt = tl("soon.p." + v);
    var done = function () { toast(tl("craft.copied")); };
    var old = function () { var ta = document.createElement("textarea"); ta.value = txt; document.body.appendChild(ta); ta.select(); try { document.execCommand("copy"); } catch (e) { /* ignore */ } ta.remove(); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(txt).then(done, function () { old(); done(); }); else { old(); done(); }
  }

  /* ---------- Step forms ---------- */
  var O = [["rejected", "o.rejected"], ["auto", "o.auto"], ["interview", "o.interview"], ["offer", "o.offer"], ["silent", "o.silent"], ["withdrawn", "o.withdrawn"]];
  var STAGE = [["recruiter", "stg.recruiter"], ["manager", "stg.manager"], ["exercise", "stg.exercise"], ["panel", "stg.panel"], ["final", "stg.final"], ["other", "stg.other"]];
  var FLOWS = {
    reply: { steps: [
      { key: "row", type: "pick", q: "q.which", h: "h.which" },
      { key: "reply", type: "choice", q: "q.reply", opts: O.map(function (o) { return [o[0], o[1], o[1] + ".d"]; }) },
      { key: "date", type: "date", q: "q.when", h: "h.when" },
      { key: "note", type: "text", q: "q.note", h: "h.note", optional: true, long: true }] },
    apply: { steps: [
      { key: "company", type: "text", q: "q.company", required: true },
      { key: "role", type: "text", q: "q.role", required: true },
      { key: "source", type: "choice", q: "q.source", two: true, opts: SOURCES.map(function (s) { return [s, null]; }) },
      { key: "date", type: "date", q: "q.applied", h: "h.when" },
      { key: "score", type: "choice", q: "q.score", h: "h.score", two: true, optional: true, opts: [["1"], ["2"], ["3"], ["4"], ["5"]].map(function (s) { return [s[0], null]; }) },
      { key: "note", type: "text", q: "q.note", h: "h.note", optional: true, long: true }] },
    interview: { steps: [
      { key: "row", type: "pick", q: "q.which", h: "h.which" },
      { key: "stage", type: "choice", q: "q.stage", two: true, opts: STAGE.map(function (o) { return [o[0], o[1]]; }) },
      { key: "date", type: "date", q: "q.date.int", h: "h.when" },
      { key: "note", type: "text", q: "q.note.int", h: "h.note.int", optional: true, long: true }] }
  };
  function optLabel(o) { return o[1] ? tl(o[1]) : o[0]; }
  function viewLog() {
    var w = state.wiz;
    if (!w) return '<p class="muted" style="margin:0 0 16px">' + esc(tl("log.lede")) + '</p><div class="start-grid">' + ["reply", "apply", "interview"].map(function (f) {
      return '<button class="start" type="button" data-act="wiz-start" data-flow="' + f + '"><strong class="start-t">' + esc(tl("flow." + f)) + "</strong><p>" + esc(tl("flow." + f + ".d")) + "</p></button>";
    }).join("") + "</div>";
    if (w.done) return '<div class="wiz-wrap"><div class="wiz"><span class="label">' + esc(tl("done.sub")) + "</span><h2>" + esc(tl("done.title")) + "</h2>" + (w.steady ? w.steady : "") + '<div class="wiz-nav"><button class="btn ghost" type="button" data-act="wiz-again">' + esc(tl("btn.another")) + '</button><a class="btn" href="#tracker">' + esc(tl("btn.totracker")) + "</a></div></div></div>";
    var steps = FLOWS[w.flow].steps, n = steps.length, i = w.step, h = '<div class="wiz-wrap"><div class="wiz" role="group" aria-live="polite">';
    h += '<div class="prog" role="img" aria-label="' + esc(t("step.of", { a: Math.min(i + 1, n + 1), b: n + 1 })) + '">' + steps.concat([0]).map(function (_, k) { return "<i" + (k <= i ? ' class="on"' : "") + "></i>"; }).join("") + "</div>";
    h += '<span class="label">' + esc(i >= n ? tl("step.review") : t("step.of", { a: i + 1, b: n + 1 })) + "</span>";
    if (i >= n) {
      h += "<h2>" + esc(tl("step.review")) + '</h2><ul class="review">' + reviewItems(w).map(function (x) { return "<li><span class=\"label\">" + esc(x[0]) + "</span><span>" + esc(x[1]) + "</span></li>"; }).join("") + "</ul>";
      h += '<div class="wiz-nav"><button class="btn ghost" type="button" data-act="wiz-back">' + esc(tl("btn.back")) + '</button><button class="btn accent" type="button" data-act="wiz-save">' + esc(tl("btn.save")) + "</button></div></div></div>";
      return h;
    }
    var st = steps[i], val = w.data[st.key];
    h += "<h2>" + esc(tl(st.q)) + "</h2>" + (st.h ? '<p class="hint">' + esc(tl(st.h)) + "</p>" : '<p class="hint"></p>');
    if (st.type === "choice") {
      h += '<div class="opts' + (st.two ? " two" : "") + '">' + st.opts.map(function (o) {
        return '<button class="opt" type="button" data-act="wiz-opt" data-v="' + esc(o[0]) + '" aria-pressed="' + (val === o[0]) + '"><strong>' + esc(optLabel(o)) + "</strong>" + (o[2] ? "<small>" + esc(tl(o[2])) + "</small>" : "") + "</button>";
      }).join("") + "</div>";
    } else if (st.type === "date") {
      h += '<input class="big-input" id="wizIn" type="date" value="' + esc(val || todayISO()) + '">';
    } else if (st.type === "text") {
      h += st.long ? '<textarea class="big-input" id="wizIn" rows="4">' + esc(val || "") + "</textarea>" : '<input class="big-input" id="wizIn" type="text" value="' + esc(val || "") + '" autocomplete="off">';
    } else if (st.type === "pick") {
      h += '<input type="search" class="input" id="wizQ" style="width:100%" placeholder="' + esc(tl("search")) + '" value="' + esc(w.q || "") + '" aria-label="' + esc(tl("search")) + '"><div class="pick-list" id="pickList">' + pickHTML(w) + "</div>";
    }
    h += '<div class="wiz-nav"><button class="btn ghost" type="button" data-act="wiz-back">' + esc(i === 0 ? tl("btn.cancel") : tl("btn.back")) + "</button>" + (st.type === "choice" && !st.optional ? "" : '<button class="btn" type="button" data-act="wiz-next">' + esc(st.optional && !val ? tl("btn.skip") : tl("btn.continue")) + "</button>") + "</div></div></div>";
    return h;
  }
  function pickCandidates(w) {
    var q = (w.q || "").toLowerCase();
    var rows = state.rows.filter(function (r) { return r.applied; });
    if (w.flow === "reply") rows.sort(function (a, b) { return (a.outcome ? 1 : 0) - (b.outcome ? 1 : 0) || (b.dApplied ? b.dApplied.getTime() : 0) - (a.dApplied ? a.dApplied.getTime() : 0); });
    else rows.sort(function (a, b) { return (b.dApplied ? b.dApplied.getTime() : 0) - (a.dApplied ? a.dApplied.getTime() : 0); });
    return rows.filter(function (r) { return !q || (r.company + " " + r.role).toLowerCase().indexOf(q) >= 0; }).slice(0, 60);
  }
  function pickHTML(w) {
    var rows = pickCandidates(w);
    return rows.map(function (r) { var i = state.rows.indexOf(r); return '<button class="opt" type="button" data-act="wiz-pick" data-i="' + i + '" aria-pressed="' + (w.data.row === i) + '"><strong>' + esc(r.company) + "</strong><small>" + esc(r.role) + " · " + esc(r.stateText) + "</small></button>"; }).join("") || '<p class="empty">' + esc(tl("nomatch")) + "</p>";
  }
  function reviewItems(w) {
    var d = w.data, out = [];
    if (w.flow === "apply") {
      out = [[tl("r.company"), d.company], [tl("r.role"), d.role], [tl("r.source"), d.source], [tl("r.date"), d.date || todayISO()]];
      if (d.score) out.push([tl("r.score"), d.score]);
    } else {
      var r = state.rows[d.row];
      out.push([tl("r.application"), r ? r.company + ", " + r.role : ""]);
      if (w.flow === "reply") out.push([tl("r.reply"), tl(O.filter(function (o) { return o[0] === d.reply; })[0][1])]);
      else out.push([tl("r.stage"), tl(STAGE.filter(function (o) { return o[0] === d.stage; })[0][1])]);
      out.push([tl("r.date"), d.date || todayISO()]);
    }
    if (d.note) out.push([tl("r.note"), d.note]);
    return out;
  }
  function wizCapture() { var el = $("#wizIn"); if (el && state.wiz) state.wiz.data[FLOWS[state.wiz.flow].steps[state.wiz.step].key] = el.value.trim(); }
  function wizValid() {
    var w = state.wiz, st = FLOWS[w.flow].steps[w.step], v = w.data[st.key];
    if (st.type === "date" && !v) { w.data[st.key] = todayISO(); return true; }
    if ((st.required || st.type === "pick" || st.type === "choice") && !st.optional && (v == null || v === "")) { toast(tl("toast.need")); return false; }
    return true;
  }
  function wizNext() {
    var w = state.wiz; if (!w || w.done) return;
    if (w.step < FLOWS[w.flow].steps.length) { wizCapture(); if (!wizValid()) return; }
    w.step++; render(); focusWiz();
  }
  function focusWiz() { var el = $("#wizIn") || $("#wizQ"); if (el) el.focus(); }
  function wizSave() {
    var w = state.wiz, d = w.data, today = todayISO(), date = d.date || today, steady = "";
    var MAP = { rejected: "rejected", auto: "rejected-auto", interview: "interview", offer: "offer", silent: "no-response", withdrawn: "withdrawn" };
    function addNote(raw, text) { if (text) raw.notes = (raw.notes ? raw.notes + " " : "") + "[" + date + "] " + text; }
    if (w.flow === "apply") {
      var raw = {}; state.head.forEach(function (h) { raw[h] = ""; });
      raw.date_found = date; raw.company = d.company; raw.role = d.role; raw.source = d.source || ""; raw.score = d.score || ""; raw.gate_result = "pass"; raw.status = "applied"; raw.date_applied = date; raw.notes = d.note || "";
      state.rows.push(normalise(raw));
    } else {
      var row = state.rows[d.row], rw = row.raw, idx = d.row;
      if (w.flow === "reply") {
        rw.outcome = MAP[d.reply]; rw.date_outcome = date; rw.status = rw.status || "applied"; addNote(rw, d.note);
        if (window.HireframeEligibility) window.HireframeEligibility.latchMilestones(rw, date);
      } else {
        var sl = tl(STAGE.filter(function (o) { return o[0] === d.stage; })[0][1]);
        if (!rw.outcome || rw.outcome === "no-response") { rw.outcome = "interview"; rw.date_outcome = date; }
        rw.reached_interview = "1"; rw.reached_response = "1";
        if (!rw.date_interview) rw.date_interview = date;
        if (!rw.date_responded) rw.date_responded = date;
        addNote(rw, "Interview, " + sl + "." + (d.note ? " " + d.note : ""));
      }
      state.rows[idx] = normalise(rw);
      if (w.flow === "reply" && (d.reply === "rejected" || d.reply === "auto")) steady = steadyCardFor(state.rows[idx]);
    }
    state.dirty = true; w.done = true; w.steady = steady;
    render(); persist();
  }

  /* ---------- Edit dialog ---------- */
  var EDIT_ES = { Company: "Empresa", Role: "Puesto", Source: "Fuente", "Score (1 to 5)": "Puntuación (1 a 5)", Status: "Estado", Outcome: "Resultado", Found: "Encontrada", Applied: "Enviada", "Outcome date": "Fecha del resultado", "Gate result": "Filtro", Domain: "Ámbito", Skills: "Habilidades", Level: "Nivel", Evidence: "Evidencia", Terms: "Condiciones", Notes: "Notas", "CV version": "Versión del CV", "Portfolio lead": "Portafolio principal", "Why it matters (your words)": "Por qué te importa (tus palabras)" };
  function labelsLang() {
    document.querySelectorAll("#editForm label").forEach(function (l) {
      var n = l.firstChild; if (!n || n.nodeType !== 3) return;
      if (!l.dataset.en) l.dataset.en = n.nodeValue;
      n.nodeValue = state.lang === "es" ? (EDIT_ES[l.dataset.en] || l.dataset.en) : l.dataset.en;
    });
    $("#fitLegend").textContent = tl("edit.legend"); $("#editCancel").textContent = tl("btn.cancel"); $("#editSave").textContent = tl("btn.save");
  }
  function fillSelect(sel, values, current) {
    var list = values.slice(); if (current && list.indexOf(current) < 0) list.push(current);
    sel.innerHTML = list.map(function (v) { return '<option value="' + esc(v) + '"' + (v === current ? " selected" : "") + ">" + (v || tl("none.yet")) + "</option>"; }).join("");
  }
  function openEditor(i) {
    var isNew = i < 0, r = isNew ? { raw: { date_found: todayISO(), status: "found" } } : state.rows[i], f = r.raw;
    state.editing = isNew ? null : r;
    var form = $("#editForm");
    $("#editTitle").textContent = isNew ? tl("edit.new") : f.company;
    $("#editSub").textContent = isNew ? tl("edit.newsub") : f.role;
    ["company", "role", "source", "date_found", "date_applied", "date_outcome", "gate_result", "score", "notes"].concat(DIMS, EXTRA).forEach(function (k) { if (form.elements[k]) { if (form.elements[k].type === "checkbox") form.elements[k].checked = /^(1|true|yes)$/i.test(String(f[k] || "")); else form.elements[k].value = f[k] || ""; } });
    fillSelect(form.elements.status, STATUSES, isNew ? "found" : (f.status || ""));
    fillSelect(form.elements.outcome, OUTCOMES, f.outcome || "");
    labelsLang(); $("#editor").showModal();
  }
  function saveEditor() {
    var form = $("#editForm"), raw = state.editing ? state.editing.raw : {}, isNew = !state.editing;
    var prevSt = String(raw.status || "").trim().toLowerCase(), prevOut = String(raw.outcome || "").trim().toLowerCase();
    ["company", "role", "source", "date_found", "date_applied", "date_outcome", "gate_result", "score", "status", "outcome", "notes"].concat(DIMS, EXTRA).forEach(function (k) { if (form.elements[k]) { if (form.elements[k].type === "checkbox") raw[k] = form.elements[k].checked ? "1" : ""; else raw[k] = form.elements[k].value.trim(); } });
    if (raw.outcome && !raw.date_outcome && raw.outcome !== "no-response") raw.date_outcome = todayISO();
    var rawStLower = String(raw.status || "").trim().toLowerCase();
    if ((rawStLower === "applied" || rawStLower === "submitted") && !raw.date_applied) raw.date_applied = todayISO();
    if (raw.date_responded) raw.reached_response = "1";
    if (raw.date_interview) { raw.reached_interview = "1"; raw.reached_response = "1"; }
    if (raw.date_offer) { raw.reached_offer = "1"; raw.reached_interview = "1"; raw.reached_response = "1"; }
    var nextSt = String(raw.status || "").trim().toLowerCase(), nextOut = String(raw.outcome || "").trim().toLowerCase();
    if (isNew || nextSt !== prevSt || nextOut !== prevOut) {
      if (window.HireframeEligibility) window.HireframeEligibility.latchMilestones(raw, raw.date_outcome);
    }
    if (isNew) { state.head.forEach(function (h) { if (raw[h] == null) raw[h] = ""; }); state.rows.push(normalise(raw)); }
    else { var idx = state.rows.indexOf(state.editing), sel = state.selected === state.editing; state.rows[idx] = normalise(raw); if (sel) state.selected = state.rows[idx]; }
    state.dirty = true; render(); persist();
  }

  /* ---------- Files ---------- */
  function toast(msg) { var el = $("#toast"); el.textContent = msg; el.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(function () { el.hidden = true; }, 4200); }
  function writeTo(h, text) { return h.createWritable().then(function (w) { return w.write(text).then(function () { return w.close(); }); }); }
  function askConflict(name) {
    return new Promise(function (res) {
      state.cfResolve = res;
      $("#cfTitle").textContent = tl("cf.title"); $("#cfBody").textContent = t("cf.body", { f: name });
      $("#cfReload").textContent = tl("cf.reload"); $("#cfKeep").textContent = tl("cf.keep"); $("#cfNote").textContent = tl("cf.note");
      $("#conflict").showModal();
    });
  }
  function backupOnce(h) {
    var day = todayISO();
    if (!state.dir || state.backed === day) return Promise.resolve();
    return h.getFile().then(function (f) { return f.text(); }).then(function (old) {
      return state.dir.getFileHandle("tracker.before-dashboard-" + day + ".csv", { create: true }).then(function (bh) { return writeTo(bh, old); });
    }).then(function () { state.backed = day; });
  }
  function afterWrite(h) {
    return h.getFile().then(function (f) {
      state.trackerMtime = f.lastModified; state.fstat[h.name] = { found: true, mtime: f.lastModified };
      state.dirty = false; state.stale = false; renderTop(); renderFolder(); toast(t("toast.saved", { f: h.name }));
    });
  }
  function reloadTracker(h) {
    return h.getFile().then(function (f) { return f.text().then(function (txt) {
      state.handle = h; load(txt, h.name, true); state.trackerMtime = f.lastModified; state.fstat[h.name] = { found: true, mtime: f.lastModified }; state.stale = false; renderFolder();
    }); });
  }
  function persist() {
    if (!state.handle) { toast(tl("toast.pagecopy")); return Promise.resolve(); }
    var h = state.handle;
    return h.getFile().then(function (f) {
      if (state.trackerMtime && f.lastModified !== state.trackerMtime) return askConflict(h.name);
      return "keep";
    }).then(function (choice) {
      if (choice === "reload") { toast(t("toast.refreshed", { f: h.name })); return reloadTracker(h); }
      if (state.head.indexOf("company") < 0 || state.head.indexOf("status") < 0) { toast(t("toast.fail", { e: "tracker columns look wrong, not saved" })); return; }
      return backupOnce(h).then(function () { return writeTo(h, serialise()); }).then(function () { return afterWrite(h); });
    }).catch(function (err) { if (err && err.name === "NotAllowedError" && state.dir) { state.dirState = "needs"; renderFolder(); toast(tl("toast.lost")); } else toast(t("toast.fail", { e: err && err.message })); });
  }
  function download() {
    var blob = new Blob([serialise()], { type: "text/csv" }), a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = (state.handle && state.handle.name) || "tracker.csv";
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
    state.dirty = false; renderTop();
  }
  function openWithHandle() {
    window.showOpenFilePicker({ types: [{ description: "Tracker CSV", accept: { "text/csv": [".csv"] } }] }).then(function (hs) {
      var h = hs[0];
      return h.getFile().then(function (file) { return file.text().then(function (text) { state.handle = h; load(text, h.name, true); state.trackerMtime = file.lastModified; toast(t("toast.editing", { f: h.name })); }); });
    }).catch(function (e) { if (e && e.name !== "AbortError") toast(e.message); });
  }
  function readFile(file) { if (!file) return; var fr = new FileReader(); fr.onload = function () { load(String(fr.result), file.name); toast(t("toast.loaded", { f: file.name, n: state.rows.length })); }; fr.readAsText(file); }


  /* ---------- Folder ---------- */
  var FILES = [["tracker.csv", "tracker"], ["proposals.csv", "props"], ["fit-proposals.csv", "props"], ["career-vault.md", "vault"], ["hooks.csv", "hooks"], ["today.json", "today"], ["activity.csv", "activity"], ["settings.json", "settings"], ["dreams.csv", "dreams"]];
  var OPTIONAL = { "fit-proposals.csv": 1, "hooks.csv": 1, "today.json": 1, "activity.csv": 1, "settings.json": 1, "dreams.csv": 1 };
  var canDir = typeof window.showDirectoryPicker === "function";
  function idb(mode, fn) {
    return new Promise(function (res, rej) {
      var rq; try { rq = indexedDB.open("jobops", 1); } catch (e) { rej(e); return; }
      rq.onupgradeneeded = function () { rq.result.createObjectStore("kv"); };
      rq.onerror = function () { rej(rq.error); };
      rq.onsuccess = function () {
        var db = rq.result, tx = db.transaction("kv", mode), r = fn(tx.objectStore("kv"));
        tx.oncomplete = function () { db.close(); res(r && r.result); };
        tx.onerror = function () { rej(tx.error); };
      };
    });
  }
  function idbGet(k) { return idb("readonly", function (st) { return st.get(k); }); }
  function idbSet(k, v) { return idb("readwrite", function (st) { return st.put(v, k); }); }
  function idbDel(k) { return idb("readwrite", function (st) { return st["delete"](k); }); }
  function ago(ms) {
    var m = Math.floor((Date.now() - ms) / 60000);
    return !ms || m < 1 ? tl("fd.now") : m < 60 ? t("fd.min", { n: m }) : t("fd.hour", { n: Math.floor(m / 60) });
  }
  function getNamed(name) {
    return state.dir.getFileHandle(name).then(function (h) { return h.getFile().then(function (f) { return { h: h, f: f }; }); }, function (e) { if (e && e.name === "NotFoundError") return null; throw e; });
  }
  function scanFolder(force) {
    if (!state.dir || state.scanning) return Promise.resolve();
    state.scanning = true;
    var first = !Object.keys(state.fstat).length;
    return Promise.all(FILES.map(function (d) { return getNamed(d[0]).then(function (r) { return { d: d, r: r }; }); })).then(function (list) {
      var todo = [], missingTracker = false, clearedSample = false;
      list.forEach(function (x) {
        var name = x.d[0], prev = state.fstat[name];
        if (!x.r) {
          state.fstat[name] = { found: false };
          if (x.d[1] === "vault" && state.proof.vault) { state.proof.vault = null; state.proof.vl = ""; }
          if (x.d[1] === "hooks" && state.proof.hooks) { state.proof.hooks = null; state.proof.hl = ""; }
          if (x.d[1] === "dreams" && state.dreams.length) { state.dreams = []; clearedSample = true; }
          if (x.d[1] === "today" && state.today) { state.today = null; clearedSample = true; }
          if (x.d[1] === "activity" && state.activity.length) { state.activity = []; clearedSample = true; }
          if (x.d[1] === "tracker") {
            missingTracker = true; state.handle = null;
            if (state.isSample) { state.rows = []; state.head = []; state.isSample = false; state.label = state.dirName || ""; state.selected = null; clearedSample = true; }
          }
          return;
        }
        var mt = x.r.f.lastModified;
        if (force || !prev || !prev.found || prev.mtime !== mt) {
          if (x.d[1] === "tracker" && !force && prev && prev.found && (state.dirty || (state.wiz && !state.wiz.done))) { state.stale = true; return; }
          todo.push(x);
        } else state.fstat[name] = prev;
      });
      return Promise.all(todo.map(function (x) { return x.r.f.text().then(function (txt) { x.text = txt; return x; }); })).then(function (done) {
        var propsChanged = false, names = [];
        done.forEach(function (x) {
          var name = x.d[0], role = x.d[1], mt = x.r.f.lastModified;
          state.fstat[name] = { found: true, mtime: mt }; names.push(name);
          if (role === "tracker") { state.handle = x.r.h; load(x.text, name, true); state.trackerMtime = mt; state.stale = false; }
          else if (role === "vault") loadVault(x.text, name);
          else if (role === "hooks") loadHooks(x.text, name);
          else if (role === "today") { try { state.today = JSON.parse(x.text); } catch (e) { state.today = null; } render(); }
          else if (role === "activity") { state.activity = actObjs(x.text); render(); }
          else if (role === "settings") { try { state.settings = JSON.parse(x.text) || {}; } catch (e) { state.settings = {}; } render(); }
          else if (role === "dreams") { loadDreams(x.text); render(); }
          else propsChanged = true;
        });
        if (propsChanged) {
          var need = list.filter(function (x) { return x.d[1] === "props" && x.r; });
          return Promise.all(need.map(function (x) { return x.r.f.text(); })).then(function (texts) {
            var all = []; texts.forEach(function (tx) { all = all.concat(parseCSV(tx)); });
            loadPropsRaw(all, false);
          }).then(function () { return names; });
        }
        return names;
      }).then(function (names) {
        state.lastScan = Date.now();
        if (names.length) {
          if (first && state.dir && state.dir.server) { /* the app opened its own folder: nothing to announce */ }
          else if (first) toast(t("toast.connected", { d: state.dirName, f: names.join(", ") }));
          else if (state.view !== "home") toast(t("toast.refreshed", { f: names.join(", ") })); // Home already shows what changed
        } else if (clearedSample) {
          render();
        }
        renderNav(); renderTop();
      });
    }).catch(function (e) {
      if (e && (e.name === "NotAllowedError" || e.name === "NotFoundError" || e.name === "SecurityError")) { state.dirState = "needs"; toast(tl("toast.lost")); renderFolder(); }
      else toast(e && e.message ? e.message : String(e));
    }).then(function () { state.scanning = false; renderFolder(); });
  }
  /* ---------- Local server (scripts/serve.py) ----------
     Same shape as a FileSystemDirectoryHandle, so scanFolder, persist and backupOnce
     work unchanged. Used only on http://127.0.0.1 or localhost with a token from the
     launcher, so the demo and file:// make no requests. */
  var srv = { token: null, local: location.protocol === "http:" && /^(127\.0\.0\.1|localhost)$/.test(location.hostname) };
  if (srv.local) {
    var tm = /[?&]token=([A-Za-z0-9_-]+)/.exec(location.search);
    if (tm) {
      srv.token = tm[1];
      try { sessionStorage.setItem("hf.token", srv.token); } catch (e) { /* ignore */ }
      history.replaceState(null, "", location.pathname + location.hash);
    } else { try { srv.token = sessionStorage.getItem("hf.token"); } catch (e) { /* ignore */ } }
  }
  function srvErr(name, msg) { var e = new Error(msg || name); e.name = name; return e; }
  function srvApi(path, opts) {
    opts = opts || {};
    var hd = opts.headers || {}; hd["X-Hireframe-Token"] = srv.token; opts.headers = hd; opts.cache = "no-store";
    return fetch("/api/" + path, opts).then(function (r) {
      if (r.status === 404) throw srvErr("NotFoundError");
      if (r.status === 401 || r.status === 403) throw srvErr("NotAllowedError", tl("fd.srvlost"));
      if (r.status === 409) return r.text().then(function (x) { throw srvErr("ConflictError", x || "Changed on disk. Reload before saving."); });
      if (!r.ok) return r.text().then(function (x) { throw new Error(x || r.statusText); });
      return r;
    }, function () { throw srvErr("NotAllowedError", tl("fd.srvlost")); });
  }
  function srvFile(name, stat) {
    var p = "file/" + encodeURIComponent(name);
    state.fileFingerprints = state.fileFingerprints || {};
    function recordFp(r) {
      var fp = r && r.headers && r.headers.get("X-File-Fingerprint");
      if (fp) state.fileFingerprints[name] = fp;
      return r;
    }
    function asFile(mt) {
      return { name: name, lastModified: mt, text: function () { return srvApi(p).then(recordFp).then(function (r) { return r.text(); }); } };
    }
    return {
      kind: "file", name: name,
      getFile: function () {
        if (stat) { var s = stat; stat = null; return Promise.resolve(asFile(s)); }
        return srvApi(p, { method: "HEAD" }).then(function (r) { return asFile(Number(r.headers.get("X-Mtime")) || 0); });
      },
      createWritable: function () {
        var buf = "";
        return Promise.resolve({
          write: function (s) { buf += s; return Promise.resolve(); },
          close: function () {
            var hd = { "Content-Type": "text/plain; charset=utf-8" };
            var fp = state.fileFingerprints && state.fileFingerprints[name];
            if (fp && name.indexOf(".before-") === -1) hd["X-Expected-Fingerprint"] = fp;
            return srvApi(p, { method: "PUT", headers: hd, body: buf }).then(recordFp).then(function () {});
          }
        });
      }
    };
  }
  function srvDir(name) {
    return {
      kind: "directory", name: name, server: true,
      getFileHandle: function (n, o) {
        if (o && o.create) return Promise.resolve(srvFile(n));
        return srvApi("file/" + encodeURIComponent(n), { method: "HEAD" }).then(function (r) { return srvFile(n, Number(r.headers.get("X-Mtime")) || 0); });
      },
      requestPermission: function () { return srvApi("ping").then(function () { return "granted"; }, function () { return "denied"; }); },
      queryPermission: function () { return this.requestPermission(); }
    };
  }
  function loadInstalledVersion() {
    var t = window.__TAURI__;
    if (!t || !t.core || typeof t.core.invoke !== "function") return;
    t.core.invoke("get_update_status").then(function (u) {
      if (u && u.installed_version) { state.installedVersion = u.installed_version; render(); }
    }).catch(function () {});
  }

  function srvConnect() {
    loadInstalledVersion();
    return srvApi("ping").then(function (r) { return r.json(); }).then(function (j) {
      srvApi("workspace/state").then(function (r) { return r.json(); }).then(function (ws) {
        state.workspace = ws;
        if ((ws.experience_state === "first_time_user" || ws.experience_state === "not_started") && (!location.hash || location.hash === "#today")) {
          location.hash = "#home";
        }
      }).catch(function () {});
      srvApi("profile").then(function (r) { return r.json(); }).then(function (p) { state.profileCache = p; }).catch(function () {});
      srvApi("system/status").then(function (r) { return r.json(); }).then(function (st) { state.sysStatus = st; render(); }).catch(function () {});
      return setDir(srvDir(j.name || "hireframe"));
    }, function () {
      state.dir = srvDir(""); state.dirName = "hireframe"; state.dirState = "needs"; renderFolder();
    });
  }

  function setDir(h) { state.dir = h; state.dirName = h.name; state.dirState = "ready"; state.fstat = {}; if (!h.server) idbSet("dir", h).catch(function () {}); else loadTasks(); return scanFolder(true); }
  function connectDir() { window.showDirectoryPicker({ id: "jobops", mode: "readwrite" }).then(setDir).catch(function (e) { if (e && e.name !== "AbortError") toast(e.message); }); }
  function reconnectDir() {
    if (state.dir && state.dir.server) { srvConnect(); return; }
    state.dir.requestPermission({ mode: "readwrite" }).then(function (p) { if (p === "granted") { state.dirState = "ready"; state.fstat = {}; return scanFolder(true); } toast(tl("toast.lost")); }).catch(function () { toast(tl("toast.lost")); });
  }
  function disconnectDir() { state.dir = null; state.dirName = ""; state.dirState = "none"; state.fstat = {}; state.stale = false; idbDel("dir").catch(function () {}); renderNav(); renderTop(); }
  function createTracker() {
    var head = "date_found,company,role,source,score,gate_result,status,date_applied,date_outcome,outcome,notes,domain,skill,level,evidence,terms,cv_version,portfolio_lead,url,dream,dream_why,reached_response,date_responded,reached_interview,date_interview,reached_offer,date_offer\n";
    state.dir.getFileHandle("tracker.csv", { create: true }).then(function (h) { return writeTo(h, head); }).then(function () { toast(t("toast.created", { d: state.dirName })); return scanFolder(true); }).catch(function (e) { toast(e.message); });
  }
  function autoScan() { if (state.dirState === "ready" && !document.hidden) scanFolder(false); }
  function folderHtml() {
    var h = '<p class="label">' + esc(tl("fd.title")) + "</p>";
    if (state.dirState === "ready") {
      h += '<p class="fd-name"><span class="dot"></span><span>' + esc(state.dirName) + "</span></p><ul class=\"fd-files\">";
      FILES.forEach(function (d) {
        var st = state.fstat[d[0]], on = st && st.found;
        if (!on && OPTIONAL[d[0]] && d[0] === "fit-proposals.csv") return;
        h += '<li class="' + (on ? "on" : "off") + '"><span aria-hidden="true">' + (on ? "✓" : "–") + "</span><span>" + esc(d[0]) + (!on && OPTIONAL[d[0]] ? ' <em>' + esc(tl("fd.optional")) + "</em>" : "") + "</span></li>";
      });
      h += "</ul>";
      if (state.fstat["tracker.csv"] && !state.fstat["tracker.csv"].found) h += '<p class="fd-note">' + esc(tl("fd.notracker")) + '</p><button class="btn" type="button" data-act="fd-create">' + esc(tl("fd.create")) + "</button>";
      if (state.stale) h += '<p class="fd-note"><span class="tag warn">' + esc(tl("fd.stale")) + '</span></p><button class="btn" type="button" data-act="fd-refresh-force">' + esc(tl("fd.reload")) + "</button>";
      var isSrv = state.dir && state.dir.server;
      if (isSrv) h += '<p class="fd-note muted">' + esc(tl("fd.server")) + "</p>";
      h += '<p class="fd-note muted">' + esc(t("fd.checked", { t: ago(state.lastScan) })) + '</p><div class="fd-actions"><button class="btn ghost" type="button" data-act="fd-refresh">' + esc(tl("fd.refresh")) + "</button>" + (isSrv ? "" : '<button class="btn ghost" type="button" data-act="fd-off">' + esc(tl("fd.disconnect")) + "</button>") + "</div>";
    } else if (state.dirState === "needs" && state.dir && state.dir.server) {
      h += '<p class="fd-name"><span class="dot off"></span><span>' + esc(state.dirName) + '</span></p><p class="fd-note">' + esc(tl("fd.srvlost")) + '</p><button class="btn accent" type="button" data-act="fd-reconnect">' + esc(tl("fd.retry")) + "</button>";
    } else if (state.dirState === "needs") {
      h += '<p class="fd-name"><span class="dot off"></span><span>' + esc(state.dirName) + '</span></p><p class="fd-note">' + esc(tl("fd.needs")) + '</p><button class="btn accent" type="button" data-act="fd-reconnect">' + esc(t("fd.reconnect", { n: state.dirName })) + '</button><div class="fd-actions"><button class="btn ghost" type="button" data-act="fd-off">' + esc(tl("fd.disconnect")) + "</button></div>";
    } else if (canDir) {
      h += '<p class="fd-note">' + esc(tl("fd.lede")) + "</p>" + (/sample/i.test(state.label || "") ? '<p class="fd-note"><span class="tag calm">' + esc(tl("fd.sample")) + "</span></p>" : "") + '<button class="btn accent" type="button" data-act="fd-connect">' + esc(tl("fd.connect")) + "</button>";
    } else {
      h += '<p class="fd-note">' + esc(tl("fd.nobrowser")) + "</p>";
    }
    return h;
  }
  function renderFolder() {
    var el = $("#settingsFolderHost") || $("#folder");
    if (!el) return;
    el.innerHTML = folderHtml();
  }

  /* ---------- Events ---------- */
  function route() {
    var v = (location.hash || "#home").slice(1), ok = ["home", "dashboard", "opportunities", "today", "activity", "office", "overview", "tracker", "board", "log", "inbox", "review", "followups", "steady", "craft", "proof", "prepare", "settings", "onboarding", "about", "dreams"];
    if (v === "scout" || v === "apply") v = "opportunities";
    if (v === "overview") v = "dashboard";
    if (v === "today") v = "opportunities";
    if (v === "dreams") { v = "opportunities"; state.oppTab = "dreams"; }
    if (v === "inbox") { v = "activity"; state.actTab = "proposals"; }
    if (v === "followups") { v = "prepare"; state.prepTab = "followups"; }
    if (v === "workspace") v = (state.wsView === "tracker" || state.wsView === "board") ? state.wsView : "office";
    state.view = ok.indexOf(v) >= 0 ? v : "home";
    if (state.view === "office" || state.view === "tracker" || state.view === "board") {
      state.wsView = state.view;
      store("jo.wsView", state.wsView);
    }
    if (state.view !== "log") state.wiz = state.wiz && state.wiz.done ? null : state.wiz;
    if (state.view === "settings" && window.HireframeSettings && window.HireframeSettings.refresh) {
      window.HireframeSettings.refresh();
    }
    render(); window.scrollTo(0, 0);
    if (state.view === "activity" && state.pendingDraftId) {
      var pid = state.pendingDraftId;
      state.pendingDraftId = null;
      openTaskDraft(pid);
    }
  }
  window.addEventListener("hashchange", function () { route(); if (state.view === "home") return; var h1 = $("#title"); h1.setAttribute("tabindex", "-1"); h1.focus({ preventScroll: true }); });

  document.addEventListener("click", function (e) {
    var th = e.target.closest("[data-theme-set]");
    if (th) { state.theme = th.dataset.themeSet; document.documentElement.dataset.theme = state.theme; store("jo.theme", state.theme); renderNav(); return; }
    var lg = e.target.closest("[data-lang-set]");
    if (lg) {
      state.lang = lg.dataset.langSet;
      store("jo.lang", state.lang);
      if (srv.local && srv.token) {
        srvApi("general", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ lang: state.lang }) }).catch(function () {});
      }
      renorm(); render(); return;
    }
    if (!e.target.closest || !e.target.closest("details.pv-dd")) {
      document.querySelectorAll("details.pv-dd[open]").forEach(function (d) { d.removeAttribute("open"); });
    }
    var extA = e.target.closest && e.target.closest('a[data-ext="1"], #view a[target="_blank"]');
    if (extA && /^https?:\/\//i.test(extA.getAttribute("href") || "") && window.__TAURI__ && window.__TAURI__.core && window.__TAURI__.core.invoke) {
      e.preventDefault();
      window.__TAURI__.core.invoke("open_external_url", { url: extA.href }).catch(function (err) {
        toast(err && err.message ? err.message : String(err));
      });
      return;
    }
    var el = e.target.closest("[data-act]"); if (!el) return;
    var act = el.dataset.act, i = +el.dataset.i;
    var mo = el.closest("details.more"); if (mo) mo.removeAttribute("open");
    if (/^(home-|ai-)/.test(act) && window.HireframeHome && window.HireframeHome.handleAction(act, el)) { if (el.tagName === "A") e.preventDefault(); return; }
    var jd = document.getElementById("jumpDialog"); if (jd && jd.open) jd.close();
    if (act.indexOf("ob-") === 0 && window.HireframeOnboarding && window.HireframeOnboarding.handleAction(act, el)) return;
    if (act.indexOf("eng-") === 0 && window.HireframeEngine && window.HireframeEngine.handleAction(act, el)) return;
    if (act.indexOf("st-") === 0 && window.HireframeSettings && window.HireframeSettings.handleAction(act, el)) return;
    if (act.indexOf("ph-") === 0 && window.HireframePhilosophy && window.HireframePhilosophy.handleAction(act, el)) return;
    if ((act.indexOf("ws-surf-") === 0 || act.indexOf("ws-br-") === 0) && window.HireframeWorkspaceSurface && window.HireframeWorkspaceSurface.handleAction(act, el)) return;
    if (act.indexOf("rec-") === 0) {
      if (act === "rec-goto") {
        location.hash = "#home";
        setTimeout(function () { if (window.HireframeHome) window.HireframeHome.focus(); }, 60);
        return;
      }
      if (window.HireframeReception && window.HireframeReception.handleAction(act, el)) return;
    }
    if (act === "ws-switch") {
      var rawWs = el.getAttribute("data-ws");
      var nextWs = (rawWs === "tracker" || rawWs === "board") ? rawWs : "office";
      state.wsView = nextWs;
      store("jo.wsView", nextWs);
      if (location.hash === "#" + nextWs) route();
      else location.hash = "#" + nextWs;
      return;
    }
    if (act === "office-select") {
      selectOfficeAgent(el.getAttribute("data-agent") || "scout", el);
      return;
    }
    if (act === "office-review-draft") {
      var tidOff = el.getAttribute("data-id") || "";
      if (tidOff && window.HireframeWorkspaceSurface) {
        window.HireframeWorkspaceSurface.openTaskDraft(tidOff);
        return;
      }
      if (state.view === "activity") {
        if (tidOff) openTaskDraft(tidOff);
      } else {
        state.pendingDraftId = tidOff || null;
        location.hash = "#activity";
      }
      return;
    }
    if (act === "run-discovery") {
      srvApi("tasks/run", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ workflow: "daily_scout" }) })
        .then(function (r) { return r.json(); })
        .then(function () { toast(state.lang === "es" ? "Búsqueda iniciada en segundo plano." : "Discovery started in background."); loadTasks(); setTimeout(function () { scanFolder(true); }, 2500); })
        .catch(function (err) { toast((err && err.message) || "Error"); });
      return;
    }
    if (act === "today-prep") {
      var tjP = (state.today && state.today.top && state.today.top[i]) || null;
      if (!tjP) return;
      srvApi("tasks/run", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ workflow: "prepare_application", params: { company: tjP.company || "", role: tjP.role || "", url: tjP.url || "", text: tjP.match || "" } }) })
        .then(function (r) { return r.json(); })
        .then(function () { toast(state.lang === "es" ? "Borrador de CV iniciado en Actividad." : "CV draft started in Activity."); loadTasks(); })
        .catch(function (err) { toast((err && err.message) || "Error"); });
      return;
    }
    if (act === "today-log") {
      var tjL = (state.today && state.today.top && state.today.top[i]) || null;
      var idxL = matchTodayRow(tjL);
      if (idxL >= 0) openEditor(idxL);
      else toast(state.lang === "es" ? "No se encontró una coincidencia exacta en el registro; no se modificó ninguna fila." : "No exact match found in tracker; no row was modified.");
      return;
    }
    if (act === "today-skip") {
      var tjS = (state.today && state.today.top && state.today.top[i]) || null;
      var idxS = matchTodayRow(tjS);
      if (idxS >= 0 && state.rows[idxS]) {
        state.rows[idxS].raw.status = "skipped";
        state.rows[idxS] = normalise(state.rows[idxS].raw);
        if (state.today && Array.isArray(state.today.top)) state.today.top.splice(i, 1);
        state.dirty = true;
        render();
        persist();
        toast(state.lang === "es" ? "Oferta descartada." : "Listing skipped.");
      } else {
        toast(state.lang === "es" ? "No se encontró una coincidencia exacta en el registro; no se modificó ninguna fila." : "No exact match found in tracker; no row was modified.");
      }
      return;
    }
    if (act === "select") { state.selected = state.rows[i]; $("#view").innerHTML = viewOverview(); var sb = $('.fit-item[data-i="' + i + '"]'); if (sb) sb.focus({ preventScroll: true }); }
    else if (/^(chat-|src-add$)/.test(act)) chatAct(act, el);
    else if (act === "task-cancel") { srvApi("tasks/cancel", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: el.getAttribute("data-id") || "" }) }).then(function () { loadTasks(); }); }
    else if (act === "task-review") { openTaskDraft(el.getAttribute("data-id") || ""); }
    else if (act === "task-close") { state.openDraft = null; $("#view").innerHTML = viewActivity(); }
    else if (act === "task-approve") {
      if (el.disabled) return;
      el.disabled = true;
      var tidA = el.getAttribute("data-id") || "";
      var nInA = $("#taskNoteIn");
      srvApi("tasks/" + encodeURIComponent(tidA) + "/approve", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ note: nInA ? nInA.value : "" }) })
        .then(function () { el.disabled = false; state.openDraft = null; toast(tl("act.app.approved")); loadTasks(); })
        .catch(function (e) { el.disabled = false; toast(e.message || "Error"); loadTasks(); if (state.openDraft) openTaskDraft(tidA); });
    }
    else if (act === "task-reject") {
      if (el.disabled) return;
      el.disabled = true;
      var tidR = el.getAttribute("data-id") || "";
      var nInR = $("#taskNoteIn");
      srvApi("tasks/" + encodeURIComponent(tidR) + "/reject", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ note: nInR ? nInR.value : "" }) })
        .then(function () { el.disabled = false; state.openDraft = null; toast(tl("act.app.rejected")); loadTasks(); })
        .catch(function (e) { el.disabled = false; toast(e.message || "Error"); loadTasks(); });
    }
    else if (act === "task-resume") {
      if (el.disabled) return;
      el.disabled = true;
      var tidS = el.getAttribute("data-id") || "";
      srvApi("tasks/" + encodeURIComponent(tidS) + "/resume", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" })
        .then(function () { el.disabled = false; loadTasks(); })
        .catch(function (e) { el.disabled = false; toast(e.message || "Error"); loadTasks(); });
    }
    else if (act === "today-sample") { try { state.today = JSON.parse(window.SAMPLE_TODAY || "null"); state.activity = actObjs(window.SAMPLE_ACTIVITY || ""); } catch (er) { state.today = null; } render(); }
    else if (act === "pv-avoid") { toggleAvoid(el.dataset.m); var pb = document.querySelector('[data-act="pv-avoid"][data-m="' + el.dataset.m + '"]'); if (pb) pb.focus(); }
    else if (act === "pv-toggle") { togglePersOpen(); }
    else if (act === "pv-mode") {
      var dd = el.closest("details.pv-dd"), ddId = dd ? dd.id : "";
      saveMode(el.dataset.m);
      var trig = ddId ? document.querySelector("#" + ddId + " > summary") : null;
      if (trig) trig.focus({ preventScroll: true });
    }
    else if (act === "craft-rebuild") {
      state.craftChatOpen = !state.craftChatOpen;
      render();
      var rb = document.querySelector('[data-act="craft-rebuild"]');
      if (rb) rb.focus({ preventScroll: true });
    }
    else if (act === "act-who") { state.actWho = el.dataset.w; render(); }
    else if (act === "welcome-off") { state.welcomeOff = true; store("jo.welcome", "off"); render(); var tt = $("#title"); if (tt) tt.focus({ preventScroll: true }); }
    else if (act === "edit") openEditor(i);
    else if (act === "add") openEditor(-1);
    else if (act === "sample") load(window.SAMPLE_CSV, "Sample data (fictional)");
    else if (act === "download") download();
    else if (act === "open") openWithHandle();
    else if (act === "fd-connect") connectDir();
    else if (act === "fd-reconnect") reconnectDir();
    else if (act === "fd-off") disconnectDir();
    else if (act === "fd-create") createTracker();
    else if (act === "fd-refresh") scanFolder(false).then(function () { toast(t("fd.checked", { t: ago(state.lastScan) })); });
    else if (act === "fd-refresh-force") scanFolder(true);
    else if (act === "cf-keep" || act === "cf-reload") { $("#conflict").close(); var rs = state.cfResolve; state.cfResolve = null; if (rs) rs(act === "cf-keep" ? "keep" : "reload"); }
    else if (act === "filter") { state.filter = el.dataset.f; render(); }
    else if (act === "sort") { var k = el.dataset.sort; if (state.sortKey === k) state.sortDir *= -1; else { state.sortKey = k; state.sortDir = (k === "score" || k === "date_found") ? -1 : 1; } render(); var tb2 = $('.th-btn[data-sort="' + k + '"]'); if (tb2) tb2.focus({ preventScroll: true }); }
    else if (act === "wiz-start") { state.wiz = { flow: el.dataset.flow, step: 0, data: {}, q: "", done: false }; render(); focusWiz(); }
    else if (act === "wiz-again") { state.wiz = null; render(); }
    else if (act === "wiz-back") { var w = state.wiz; if (w.step === 0) state.wiz = null; else { if (w.step < FLOWS[w.flow].steps.length) wizCapture(); w.step--; } render(); focusWiz(); }
    else if (act === "wiz-next") wizNext();
    else if (act === "wiz-opt") { var wz = state.wiz, st = FLOWS[wz.flow].steps[wz.step]; wz.data[st.key] = st.optional && wz.data[st.key] === el.dataset.v ? "" : el.dataset.v; if (st.optional) render(); else setTimeout(function () { wizNext(); }, 140); render(); }
    else if (act === "wiz-pick") { state.wiz.data.row = i; setTimeout(function () { wizNext(); }, 140); render(); }
    else if (act === "wiz-save") wizSave();
    else if (act === "rev-start") { state.rev = { step: 0, data: {}, done: false }; render(); }
    else if (act === "rev-again") { state.rev = null; render(); }
    else if (act === "rev-back") { if (state.rev.step === 0) state.rev = null; else { revCapture(); state.rev.step--; } render(); }
    else if (act === "rev-next") { revCapture(); state.rev.step++; render(); }
    else if (act === "rev-close") { var rr = state.rows[i]; rr.raw.outcome = "no-response"; rr.raw.date_outcome = ""; state.rows[i] = normalise(rr.raw); state.dirty = true; render(); persist(); }
    else if (act === "rev-focus") { state.rev.data.focus = el.dataset.v; render(); setTimeout(revFinish, 160); }
    else if (act === "craft-by") { state.craft.by = el.dataset.v; render(); }
    else if (act === "craft-copy") craftCopy(el.dataset.k);
    else if (act === "craft-select-cases" || act === "craft-prepare-app") {
      var pk = $("#craftPick");
      var pidx = pk ? parseInt(pk.value, 10) : state.craft.pick;
      var pr = state.rows[pidx];
      var pre = pr ? { opportunity: { company: pr.company, role: pr.role, url: (pr.raw && pr.raw.url) || "", notes: pr.notes || "", portfolio_lead: (pr.raw && pr.raw.portfolio_lead) || "" } } : {};
      if (window.HireframeRecipes) window.HireframeRecipes.open(act === "craft-select-cases" ? "select_case_studies" : "prepare_application", pre, recipeCtx());
    }
    else if (act === "recipe-open") {
      if (window.HireframeRecipes) window.HireframeRecipes.open(el.dataset.recipe, {}, recipeCtx());
    }
    else if (act === "opp-family") { state.oppFamily = el.dataset.f || "all"; render(); }
    else if (act === "opp-closed") { state.oppShowClosed = !state.oppShowClosed; render(); }
    else if (act === "opp-tab") { state.oppTab = el.dataset.tab || "new"; state.oppFamily = "all"; render(); }
    else if (act === "act-tab") { state.actTab = el.dataset.tab || "tasks"; render(); }
    else if (act === "dash-proposals") { state.actTab = "proposals"; location.hash = "#activity"; }
    else if (act === "opp-view-tracker") {
      var vr = state.rows[i];
      state.q = vr ? (vr.company || "") : "";
      state.wsView = "tracker";
      store("jo.wsView", "tracker");
      location.hash = "#tracker";
    }
    else if (act === "mailbox-scan") {
      srvApi("mailbox/scan", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" })
        .then(function (r) { return r.json(); })
        .then(function (res) {
          if (res && !res.configured) { toast(res.guidance || (state.lang === "es" ? "No hay correos en mail-inbox/." : "No emails found in mail-inbox/.")); return; }
          toast((state.lang === "es" ? "Correos escaneados: " : "Scanned emails: ") + (res.scanned || 0) + " · " + (state.lang === "es" ? "Propuestas: " : "Proposals: ") + ((res.proposals || []).length));
          if (typeof loadFromServer === "function") loadFromServer();
        }).catch(function (e) { toast((e && e.message) || "Mailbox scan failed"); });
    }
    else if (act === "opp-prepare" || act === "opp-eval") {
      var orow = state.rows[i];
      var opre = orow ? { opportunity: { company: orow.company, role: orow.role, url: (orow.raw && orow.raw.url) || "", notes: orow.notes || "" } } : {};
      if (window.HireframeRecipes) window.HireframeRecipes.open(act === "opp-prepare" ? "prepare_application" : "evaluate_fit", opre, recipeCtx());
    }
    else if (act === "opp-fill-form") {
      var frow = state.rows[i];
      var furl = (frow && frow.raw && frow.raw.url) || "";
      if (!frow || !furl) { toast(state.lang === "es" ? "Esta oferta no tiene URL de candidatura." : "This opportunity has no application URL."); return; }
      toast(state.lang === "es" ? "Preparando CV, respuestas y formulario..." : "Preparing tailored CV, answers, and form...");
      var provEl = document.getElementById("engPrepProvider");
      var selProv = provEl ? provEl.value : (window.HireframeEngine && window.HireframeEngine.getProvider ? window.HireframeEngine.getProvider() : "");
      if (window.HireframeEngine && window.HireframeEngine.setProvider) window.HireframeEngine.setProvider(selProv);
      srvApi("opportunities/prepare-full-application", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ company: frow.company || "", role: frow.role || "", url: furl, notes: frow.notes || "", provider: selProv, async: true })
      }).then(function (r) { return r.json(); }).then(function (res) {
        if (res && res.started) {
          toast(res.resumed
            ? (state.lang === "es" ? "Reanudando sesión existente en la pestaña abierta..." : "Resuming existing session on the open browser tab...")
            : (state.lang === "es" ? "Preparando CV, respuestas y rellenando en Chrome..." : "Preparing tailored CV, answers, and filling form in Chrome..."));
        } else if (res && res.phase === "waiting_user") {
          toast((state.lang === "es" ? "Necesita tu respuesta: " : "Needs your input: ") + (res.pending_question || ""));
        } else if (res && res.ok) {
          toast(state.lang === "es" ? "Candidatura preparada y lista para revisar." : "Application prepared and ready for review.");
        } else {
          toast((res && (res.error || res.skipped)) || (state.lang === "es" ? "No se pudo completar la preparación." : "Could not complete preparation."));
        }
        if (window.HireframeEngine && window.HireframeEngine.reload) return window.HireframeEngine.reload();
      }).catch(function (e) {
        var msg = (e && e.message) || "Application preparation failed";
        try { var p = JSON.parse(msg); if (p && p.error) msg = p.error; } catch (_) {}
        toast(msg);
      });
    }
    else if (act === "opp-open-review") {
      var rid = el.dataset.id || "";
      srvApi("review/" + encodeURIComponent(rid) + "/open-browser", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}"
      }).then(function (r) { return r.json(); }).then(function (res) {
        if (res && !res.ok && res.error) toast(res.error);
        else toast(state.lang === "es" ? "Formulario abierto en el navegador para revisar." : "Form opened in browser for your review.");
      }).catch(function (e) { toast((e && e.message) || "Could not open browser"); });
    }
    else if (act === "opp-mark-submitted") {
      var mid = el.dataset.id || "";
      if (!confirm(state.lang === "es" ? "¿Confirmas que ya enviaste manualmente esta candidatura?" : "Confirm you have manually submitted this application?")) return;
      srvApi("review/" + encodeURIComponent(mid) + "/approve", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ actor: "user", confirm: true })
      }).then(function () {
        return srvApi("review/" + encodeURIComponent(mid) + "/mark_submitted", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ actor: "user", confirm: true })
        });
      }).then(function (r) { return r.json(); }).then(function (res) {
        if (res && res.ok) {
          toast(state.lang === "es" ? "Marcada como enviada en el tracker." : "Marked as submitted in tracker.");
          if (window.HireframeEngine && window.HireframeEngine.reload) window.HireframeEngine.reload();
          if (typeof loadFromServer === "function") loadFromServer();
        } else {
          toast((res && res.error) || "Could not mark submitted");
        }
      }).catch(function (e) { toast((e && e.message) || "Error"); });
    }
    else if (act === "board-interview" || act === "board-followup") {
      var brow = state.rows[i];
      var bpre = brow ? { opportunity: { company: brow.company, role: brow.role, url: (brow.raw && brow.raw.url) || "", notes: brow.notes || "", cv_version: (brow.raw && brow.raw.cv_version) || "", portfolio_lead: (brow.raw && brow.raw.portfolio_lead) || "", date_applied: (brow.raw && brow.raw.date_applied) || "" } } : {};
      if (window.HireframeRecipes) window.HireframeRecipes.open(act === "board-interview" ? "prepare_interview_brief" : "draft_followup", bpre, recipeCtx());
    }
    else if (act === "prep-tab") { state.prepTab = el.dataset.tab || "interviews"; render(); }
    else if (act === "prep-recipe") {
      var psel = $("#prepOppSel");
      var pid = psel ? parseInt(psel.value, 10) : state.prepIdx;
      var prow = state.rows[pid];
      var ppre = prow ? { opportunity: { company: prow.company, role: prow.role, url: (prow.raw && prow.raw.url) || "", notes: prow.notes || "", cv_version: (prow.raw && prow.raw.cv_version) || "", portfolio_lead: (prow.raw && prow.raw.portfolio_lead) || "" } } : {};
      if (window.HireframeRecipes) window.HireframeRecipes.open(el.dataset.recipe, ppre, recipeCtx());
    }
    else if (act === "soon-copy") soonCopy(el.dataset.k);
    else if (act === "fu-open") { state.fu = { open: i, lang: "", tone: "", text: "", edited: false }; fuRefill(); render(); }
    else if (act === "fu-close") { state.fu.open = -1; render(); }
    else if (act === "fu-lang") { state.fu.lang = el.dataset.v; fuRefill(); render(); }
    else if (act === "fu-tone") { state.fu.tone = el.dataset.v; fuRefill(); render(); }
    else if (act === "fu-copy") fuCopy();
    else if (act === "proof-tick") { var pm = prManual(); pm[el.dataset.k] = !pm[el.dataset.k]; prSave(pm); render(); }
    else if (act === "proof-cases") { var pc = prManual(); pc.cases = Math.max(0, Math.min(3, pc.cases + (+el.dataset.d))); prSave(pc); render(); }
    else if (act === "proof-sample") { loadHooks(window.SAMPLE_HOOKS || "", "Sample data (fictional)"); loadVault(window.SAMPLE_VAULT || "", "Sample data (fictional)"); }
    else if (act === "fb-open") { state.fb = { i: i, lang: "", text: "", edited: false }; fbRefill(); render(); }
    else if (act === "fb-close") { state.fb = null; render(); }
    else if (act === "fb-lang") { state.fb.lang = el.dataset.v; fbRefill(); render(); }
    else if (act === "fb-copy") fbCopy();
    else if (act === "fu-sent") { var fr = state.rows[i]; fr.raw.notes = ((fr.raw.notes || "") + (fr.raw.notes ? " " : "") + "[" + todayISO() + "] Follow-up sent.").trim(); state.rows[i] = normalise(fr.raw); state.fu.open = -1; state.dirty = true; render(); persist(); }
    else if (act === "fu-noreply") { var nr = state.rows[i]; nr.raw.outcome = "no-response"; nr.raw.date_outcome = ""; state.rows[i] = normalise(nr.raw); state.fu.open = -1; state.dirty = true; render(); persist(); }
    else if (act === "prop-accept") { if (applyProp(state.props[i])) { render(); propRemember(); persist(); } }
    else if (act === "prop-skip") { state.props[i].status = "skipped"; propRemember(); render(); }
    else if (act === "prop-acceptall") { var n = 0; state.props.forEach(function (p) { if (p.status === "pending" && (p.kind === "applied" || p.match >= 0) && !p.bad && applyProp(p)) n++; }); render(); propRemember(); if (n) persist(); }
    else if (act === "pick-file") { var pf = document.getElementById(el.getAttribute("data-target")); if (pf) pf.click(); }
    else if (act === "prop-sample") loadProps(window.SAMPLE_PROPOSALS || "", true);
    else if (act === "dream-toggle") {
      var dr = state.rows[i];
      if (dr) {
        dr.raw.dream = dr.dream ? "" : "1";
        state.rows[i] = normalise(dr.raw);
        state.dirty = true;
        render();
        var hb = document.querySelector('.heart-btn[data-act="dream-toggle"][data-i="' + i + '"]');
        if (hb) hb.focus({ preventScroll: true });
        persist();
      }
    }
    else if (act === "dream-co-remove") {
      if (i >= 0 && i < state.dreams.length) {
        state.dreams.splice(i, 1);
        state.dreamsCleared = !state.dreams.length;
        saveDreams();
        render();
      }
    }
    else if (act === "dream-form-open") { state.dreamForm = !state.dreamForm; render(); var dc = $("#drCo"); if (dc) dc.focus(); }
    else if (act === "dream-form-cancel") { state.dreamForm = false; render(); }
    else if (act === "dream-pick-co") {
      var dcIn = $("#drCo"), dm = $("#drMatches");
      if (dcIn) dcIn.value = el.dataset.co || "";
      if (dm) dm.innerHTML = "";
      var dw = $("#drWhy"); if (dw && !dw.value) dw.focus();
    }
    else if (act === "dream-form-save") {
      var co = ($("#drCo") && $("#drCo").value || "").trim();
      if (!co) { toast(tl("toast.need")); return; }
      var newDream = {
        company: co,
        careers_url: ($("#drCar") && $("#drCar").value || "").trim(),
        news_url: ($("#drNews") && $("#drNews").value || "").trim(),
        why: ($("#drWhy") && $("#drWhy").value || "").trim(),
        added: todayISO()
      };
      state.dreams.push(newDream);
      state.dreamForm = false; state.dreamsCleared = false;
      saveDreams(); render();
    }
  });
  document.addEventListener("keydown", function (e) {
    var el = e.target;
    if (e.key === "Escape") {
      var om = document.querySelector("details.more[open]"); if (om) { om.removeAttribute("open"); var sm = om.querySelector("summary"); if (sm) sm.focus(); return; }
      var pv = document.querySelector("details.pv-dd[open]"); if (pv) { pv.removeAttribute("open"); var ps = pv.querySelector("summary"); if (ps) ps.focus(); return; }
    }
    if ((e.key === "ArrowDown" || e.key === "ArrowUp") && el.closest && el.closest("details.pv-dd[open]")) {
      var list = Array.prototype.slice.call(el.closest("details.pv-dd").querySelectorAll(".pv-opt"));
      if (list.length) {
        e.preventDefault();
        var cur = list.indexOf(el), nxt = e.key === "ArrowDown" ? (cur + 1) % list.length : (cur <= 0 ? list.length - 1 : cur - 1);
        list[nxt].focus();
        return;
      }
    }
    if ((e.key === "Enter" || e.key === " ") && el.matches && el.matches("th[data-sort]")) { e.preventDefault(); el.click(); return; }
    if ((e.key === "Enter" || e.key === " ") && el.getAttribute && el.getAttribute("data-act") === "office-select" && el.tagName !== "BUTTON") {
      e.preventDefault();
      selectOfficeAgent(el.getAttribute("data-agent") || "scout", el);
      return;
    }
    if (e.key === "Enter" && state.view === "log" && state.wiz && !state.wiz.done && el.id === "wizIn" && (el.tagName !== "TEXTAREA" || e.metaKey || e.ctrlKey)) { e.preventDefault(); wizNext(); }
  });
  document.addEventListener("input", function (e) {
    if (e.target.id === "q") {
      state.q = e.target.value;
      if (state.view === "board") {
        var pos = e.target.selectionStart;
        render();
        var qEl = $("#q");
        if (qEl) { qEl.focus(); if (pos != null) qEl.setSelectionRange(pos, pos); }
      } else {
        renderTableBody();
      }
    }
    else if (e.target.id === "craftPick") { state.craft.pick = +e.target.value; var tx = $("#craftText-tune"); if (tx) tx.textContent = craftPrompt("tune"); }
    else if (e.target.id === "fuText") { state.fu.text = e.target.value; state.fu.edited = true; }
    else if (e.target.id === "fuName" || e.target.id === "fuLink") { store(e.target.id === "fuName" ? "jo.me.name" : "jo.me.link", e.target.value.trim()); if (!state.fu.edited) { fuRefill(); var ta = $("#fuText"); if (ta) ta.value = state.fu.text; } }
    else if (e.target.id === "fbText") { state.fb.text = e.target.value; state.fb.edited = true; }
    else if (e.target.id === "fbName" || e.target.id === "fbLink") { store(e.target.id === "fbName" ? "jo.me.name" : "jo.me.link", e.target.value.trim()); if (state.fb && !state.fb.edited) { fbRefill(); var tb = $("#fbText"); if (tb) tb.value = state.fb.text; } }
    else if (e.target.id === "wizQ") { state.wiz.q = e.target.value; $("#pickList").innerHTML = pickHTML(state.wiz); }
    else if (e.target.id === "drCo") { var dm = $("#drMatches"); if (dm) dm.innerHTML = dreamMatchesHTML(e.target.value); }
    else if (e.target.id === "chatObText") {
      state.chatOb = state.chatOb || {};
      state.chatOb.raw = e.target.value;
      var hasText = !!e.target.value.trim(), hasBlocks = !!(state.chatOb.blocks && Object.keys(state.chatOb.blocks).length);
      var cBtn = document.querySelector('[data-act="chat-ob-copy"]'), kBtn = document.querySelector('[data-act="chat-ob-check"]');
      if (cBtn && kBtn && !hasBlocks) {
        cBtn.className = hasText ? "btn ghost" : "btn accent";
        kBtn.className = hasText ? "btn accent" : "btn ghost";
      }
    }
  });
  $("#editForm").addEventListener("submit", function (e) { if (e.submitter && e.submitter.value === "cancel") return; e.preventDefault(); saveEditor(); $("#editor").close(); });
  $("#hfile").addEventListener("change", function (e) { var f = e.target.files[0]; if (f) { var fr = new FileReader(); fr.onload = function () { loadHooks(String(fr.result), f.name); }; fr.readAsText(f); } e.target.value = ""; });
  $("#vfile").addEventListener("change", function (e) { var f = e.target.files[0]; if (f) { var fr = new FileReader(); fr.onload = function () { loadVault(String(fr.result), f.name); }; fr.readAsText(f); } e.target.value = ""; });
  document.addEventListener("change", function (e) { if (e.target.id === "prepOppSel") { state.prepIdx = parseInt(e.target.value, 10); render(); return; } if (e.target.getAttribute && e.target.getAttribute("data-pv") === "mode") { var pid = e.target.id; saveMode(e.target.value); var pmEl = $("#" + pid); if (pmEl) pmEl.focus(); return; } if (e.target.id === "proofFmt") { var pm = prManual(); pm.fmt = e.target.value; prSave(pm); render(); } });
  $("#pfile").addEventListener("change", function (e) { var f = e.target.files[0]; if (f) { var fr = new FileReader(); fr.onload = function () { loadProps(String(fr.result)); }; fr.readAsText(f); } e.target.value = ""; });
  $("#file").addEventListener("change", function (e) { readFile(e.target.files[0]); e.target.value = ""; });
  ["dragenter", "dragover"].forEach(function (ev) { document.addEventListener(ev, function (e) { e.preventDefault(); document.body.classList.add("dragging"); }); });
  ["dragleave", "drop"].forEach(function (ev) { document.addEventListener(ev, function (e) { e.preventDefault(); document.body.classList.remove("dragging"); }); });
  document.addEventListener("drop", function (e) { 
    var f = e.dataTransfer && e.dataTransfer.files[0];
    if (!f) return;
    if (/\.csv$/i.test(f.name)) readFile(f); // a table is a tracker, a document is a CV
    else if (window.HireframeHome && window.HireframeHome.isCv(f.name)) window.HireframeHome.attach(f);
    else toast(state.lang === "es" ? "Suelta un CV (PDF, Word o texto) o un tracker en CSV." : "Drop a CV (PDF, Word or text) or a CSV tracker.");
  });
  window.addEventListener("beforeunload", function (e) { if (state.dirty) { e.preventDefault(); e.returnValue = ""; } });

  var sl = fetchStore("jo.lang"), sth = fetchStore("jo.theme");
  if (sl === "es" || sl === "en") state.lang = sl;
  if (sth === "dark" || sth === "light") state.theme = sth;
  document.documentElement.dataset.theme = state.theme;
  state.view = (location.hash || "#home").slice(1);
  if (srv.local && srv.token) {
    state.label = ""; state.isSample = false;
    route();
    srvConnect();
  } else {
    load(window.SAMPLE_CSV || "", "Sample data (fictional)");
    route();
  }
  window.addEventListener("focus", autoScan);
  document.addEventListener("visibilitychange", autoScan);
  setInterval(autoScan, 15000);
  if (srv.local && srv.token) { /* connected above */ }
  else if (canDir) idbGet("dir").then(function (h) {
    if (!h) return;
    state.dir = h; state.dirName = h.name;
    return h.queryPermission({ mode: "readwrite" }).then(function (pm) {
      if (pm === "granted") { state.dirState = "ready"; return scanFolder(true); }
      state.dirState = "needs"; renderNav();
    });
  }).catch(function () { /* no stored folder */ });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && e.target && e.target.id === "recInput") {
      e.preventDefault();
      if (window.HireframeReception) {
        window.HireframeReception.syncDraftFromDom();
        window.HireframeReception.ask(e.target.value);
      }
    } else if (e.key === "Enter" && e.target && e.target.id === "wsBrUrl") {
      e.preventDefault();
      var goBtn = document.querySelector('[data-act="ws-br-go"]');
      if (goBtn) goBtn.click();
    } else if (e.key === "Escape" && window.HireframeWorkspaceSurface && window.HireframeWorkspaceSurface.isOpen() && !window.HireframeWorkspaceSurface.isMinimized()) {
      window.HireframeWorkspaceSurface.minimize();
    }
  });
  window.HireframeCtx = {
    reloadData: function () { if (typeof loadFromServer === "function") loadFromServer(); },
    get lang() { return state.lang; },
    get theme() { return state.theme; },
    get tasks() { return state.tasks || []; },
    hasToken: function () { return !!(srv.local && srv.token); },
    srvApi: srvApi,
    render: render,
    toast: toast,
    setLangTheme: function (lang, theme) {
      if (lang === "en" || lang === "es") { state.lang = lang; store("jo.lang", lang); }
      if (theme === "light" || theme === "dark") { state.theme = theme; document.documentElement.dataset.theme = theme; store("jo.theme", theme); }
      renorm();
      render();
    },
    setOnboardingCompleted: function (v) {
      if (state.sysStatus) state.sysStatus.onboarding_completed = !!v;
    },
    persMode: persMode,
    persAvoid: persAvoid,
    folderHtml: folderHtml,
  };
})();
