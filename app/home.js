/* Hireframe Home: one conversation with Nora, next to the office where the work happens.
   Everything here is a view of /api/nora/*. Plans are followed by HireframeReception and the room is drawn by
   HireframeOffice, so an animated desk always has a real step behind it. The page is patched, never rebuilt:
   the text you are typing, the form you are filling and the running animations survive every refresh. */
(function (root) {
  "use strict";

  var ctx = { lang: "en", hasServer: false, srvApi: null, toast: null, esc: null, state: null, tl: null, t: null };
  var st = {
    loaded: false, loading: false, busy: "", turns: [], needs: [], ai: null, options: null, counts: null, ready: null, name: "",
    draft: "", planFirst: false, agent: "", confirmAi: null, aiBusy: "", failed: null, last: [], lang: ""
  };
  var drawn = {};

  function esc(v) { return ctx.esc ? ctx.esc(v) : String(v == null ? "" : v).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function txt(en, es) { return ctx.lang === "es" ? es : en; }
  function $(s, el) { return (el || document).querySelector(s); }
  function R() { return root.HireframeReception; }
  function officeCtx() { return { state: ctx.state, tl: ctx.tl, t: ctx.t, esc: ctx.esc, followups: ctx.followups ? ctx.followups() : [], stats: ctx.stats ? ctx.stats() : {}, philosophyMode: ctx.philosophyMode ? ctx.philosophyMode() : "auto", perspective: null, selected: st.agent }; }
  function sprite(id, sc, state) { return root.HFAgents ? '<span class="agent-px" aria-hidden="true">' + root.HFAgents.sprite(id, sc || 2, 0, 6, state || "idle") + "</span>" : ""; }
  function api(path, body) {
    var q = "nora/" + path + "?lang=" + (ctx.lang === "es" ? "es" : "en");
    var o = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
    return ctx.srvApi(q, o).then(function (r) { return r.json(); });
  }
  function problem(e) {
    var m = (e && e.message) || "";
    try { m = JSON.parse(m).error || m; } catch (x) { /* plain text */ }
    return m || txt("That did not work. Try again.", "No ha funcionado. Inténtalo otra vez.");
  }
  function say2(en, es) { if (ctx.toast) ctx.toast(txt(en, es)); }
  function local(who, text, extra) { return Object.assign({ id: "l-" + Date.now() + "-" + Math.random().toString(36).slice(2, 6), who: who, text: text || "" }, extra || {}); }

  /* ---------- Icons ---------- */
  var ICON = {
    clip: '<path d="m21 11-8.6 8.6a5.5 5.5 0 0 1-7.8-7.8l8.6-8.6a3.7 3.7 0 0 1 5.2 5.2l-8.6 8.6a1.8 1.8 0 0 1-2.6-2.6l7.9-7.9"/>',
    send: '<path d="M12 20V5"/><path d="m5.5 11.5 6.5-6.5 6.5 6.5"/>', plus: '<path d="M12 5v14M5 12h14"/>', check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>', file: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/>'
  };
  function icon(k) { return '<svg class="hm-ico" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + ICON[k] + "</svg>"; }

  /* ---------- Small pieces ---------- */
  function button(a, cls) {
    var c = cls || ("btn sm " + (a.primary ? "accent" : "ghost"));
    if (a.href) return '<a class="' + c + '" href="' + esc(a.href) + '"' + (a.ext ? ' data-ext="1" target="_blank" rel="noopener noreferrer"' : "") + ">" + esc(a.label) + "</a>";
    if (a.say) return '<button type="button" class="' + c + '" data-act="home-say" data-q="' + esc(a.say) + '">' + esc(a.label) + "</button>";
    return '<button type="button" class="' + c + '" data-act="' + esc(a.act) + '"' + (a.id ? ' data-id="' + esc(a.id) + '"' : "") + ">" + esc(a.label) + "</button>";
  }
  function paragraphs(s) { return String(s || "").split(/\n{2,}/).filter(Boolean).map(function (x) { return "<p>" + esc(x).replace(/\n/g, "<br>") + "</p>"; }).join(""); }
  function langText(list) { return (list || []).map(function (l) { return typeof l === "string" ? l : l.lang + (l.level ? " (" + l.level + ")" : ""); }).join(", "); }
  function langParse(s) {
    return String(s || "").split(",").map(function (x) {
      var m = /^\s*([^(]+?)\s*(?:\(([^)]*)\))?\s*$/.exec(x);
      return m ? { lang: m[1], level: (m[2] || "professional").trim() } : null;
    }).filter(Boolean);
  }

  /* ---------- Cards that wait for a yes ---------- */
  var DONE = { saved: ["Saved", "Guardado"], dismissed: ["Not saved", "Sin guardar"], replaced: ["Replaced by a newer one below", "Sustituido por uno más reciente"] };
  function doneLine(c) { var d = DONE[c.done] || DONE.saved; return '<p class="hm-done">' + (c.done === "saved" ? icon("check") : "") + esc(txt(d[0], d[1])) + "</p>"; }

  function profileCard(c) {
    var f = c.fields || {}, miss = c.missing || [], conf = c.conflicts || {};
    function row(k, en, es, val, o) {
      o = o || {};
      var need = miss.indexOf(k) >= 0 && !val, was = conf[k];
      return '<label class="hm-f' + (o.wide ? " wide" : "") + (need ? " need" : "") + '"><span>' + esc(txt(en, es)) + (need ? " <em>" + esc(txt("not in your CV", "no está en tu CV")) + "</em>" : "") + "</span>" +
        (o.area ? '<textarea name="' + k + '" rows="2">' + esc(val) + "</textarea>" : '<input name="' + k + '" value="' + esc(val) + '"' + (o.type ? ' type="' + o.type + '"' : "") + (o.ph ? ' placeholder="' + esc(o.ph) + '"' : "") + (o.req ? " required" : "") + ' autocomplete="off">') +
        (was ? '<small>' + esc(txt("Before: ", "Antes: ") + (Array.isArray(was) ? was.join(", ") : was)) + ' <button type="button" class="hm-link" data-act="home-keep" data-k="' + k + '" data-v="' + esc(Array.isArray(was) ? was.join(", ") : was) + '">' + esc(txt("Keep that", "Dejar ese")) + "</button></small>" : "") + "</label>";
    }
    var modes = [["any", "Remote or on-site", "Remoto o presencial"], ["remote_or_hybrid", "Remote or hybrid", "Remoto o híbrido"], ["remote_only", "Remote only", "Solo remoto"]];
    var mode = f.work_mode || "any";
    var hist = [c.experience, c.education].filter(Boolean).join("\n\n");
    return '<form class="hm-card hm-profile" data-card="profile" novalidate><div class="hm-fields">' +
      row("name", "Name", "Nombre", f.name || "", { req: 1 }) + row("target_roles", "Job I want", "Trabajo que busco", (f.target_roles || []).join(", "), { ph: txt("Nurse, Care manager", "Enfermera, Supervisora"), req: 1 }) +
      row("location", "Where I live", "Dónde vivo", f.location || "", { ph: txt("City, country", "Ciudad, país") }) +
      '<label class="hm-f"><span>' + esc(txt("Way of working", "Modalidad")) + '</span><select name="work_mode">' + modes.map(function (m) { return '<option value="' + m[0] + '"' + (m[0] === mode ? " selected" : "") + ">" + esc(txt(m[1], m[2])) + "</option>"; }).join("") + "</select></label>" +
      row("current_role", "Current or last job", "Trabajo actual o último", f.current_role || "") + row("salary_expectation", "Pay I want (optional)", "Sueldo que busco (opcional)", f.salary_expectation || "", { ph: "€45,000" }) +
      row("email", "Email", "Correo", f.email || "", { type: "email" }) + row("phone", "Phone", "Teléfono", f.phone || "", { type: "tel" }) +
      row("languages", "Languages", "Idiomas", langText(f.languages), { wide: 1, ph: txt("Spanish (native), English (professional)", "Español (nativo), inglés (profesional)") }) +
      row("skills", "Skills", "Habilidades", (f.skills || []).join(", "), { wide: 1, area: 1 }) + "</div>" +
      (hist ? '<details class="hm-more"><summary>' + esc(txt("Work history I found", "Experiencia que he encontrado")) + "</summary><pre>" + esc(hist) + "</pre></details>" : "") +
      '<p class="hm-err" role="alert" hidden></p><div class="hm-acts"><button type="submit" class="btn accent" data-act="home-profile-save" data-go="1">' + esc(txt("Looks right, find jobs", "Está bien, busca ofertas")) + "</button>" +
      '<button type="button" class="btn ghost" data-act="home-profile-save">' + esc(txt("Only save", "Solo guardar")) + '</button><button type="button" class="btn quiet" data-act="home-dismiss" data-card="profile">' + esc(txt("Discard", "Descartar")) + "</button></div></form>";
  }

  function prefsCard(c) {
    return '<div class="hm-card" data-card="prefs"><dl class="hm-changes">' + (c.changes || []).map(function (x) {
      return "<div><dt>" + esc(x.label) + "</dt><dd>" + (x.from ? "<s>" + esc(x.from) + "</s> " : "") + "<strong>" + esc(x.to) + "</strong></dd></div>";
    }).join("") + '</dl><div class="hm-acts"><button type="button" class="btn sm accent" data-act="home-prefs">' + esc(txt("Yes, use this", "Sí, usa esto")) + '</button><button type="button" class="btn sm ghost" data-act="home-dismiss" data-card="prefs">' + esc(txt("No", "No")) + "</button></div></div>";
  }

  function portfolioCard(c) {
    return '<div class="hm-card" data-card="portfolio" data-url="' + esc(c.url) + '"><p class="hm-ptitle"><strong>' + esc(c.title || c.url) + "</strong>" + (c.description ? "<br><span class=\"muted small\">" + esc(c.description) + "</span>" : "") + "</p>" +
      ((c.projects || []).length ? '<ul class="hm-picks">' + c.projects.map(function (p, i) { return '<li><label><input type="checkbox" checked data-i="' + i + '" data-title="' + esc(p.title) + '" data-href="' + esc(p.url) + '"> <span>' + esc(p.title) + "</span></label></li>"; }).join("") + "</ul>" : "") +
      '<div class="hm-acts"><button type="button" class="btn sm accent" data-act="home-portfolio">' + esc(txt("Save", "Guardar")) + '</button><button type="button" class="btn sm ghost" data-act="home-dismiss" data-card="portfolio">' + esc(txt("Not now", "Ahora no")) + "</button></div></div>";
  }

  /* ---------- The AI switch ---------- */
  var KIND = { local: ["Free, stays on this computer", "Gratis, no sale de este ordenador"], included: ["Included in your plan", "Incluida en tu plan"], free: ["Free plan", "Plan gratuito"], account: ["Uses your account", "Usa tu cuenta"], paid: ["Paid per use", "Pago por uso"] };
  var NEXT = { start: ["Open the app first", "Abre antes la aplicación"], model: ["Needs a model", "Falta un modelo"], install: ["Not installed", "No instalada"], key: ["Needs a key", "Falta la clave"], wait: ["Waiting", "En espera"] };
  function aiName() {
    var c = st.ai && st.ai.current;
    if (!c || !st.ai) return "";
    if (st.ai.applying) return txt("Setting up...", "Preparando...");
    if (!c.choice) return txt("Choose an AI", "Elegir IA");
    if (c.choice === "none") return txt("No AI", "Sin IA");
    if (c.choice === "auto") return txt("Automatic", "Automática");
    return c.name;
  }
  function aiList(suggest) {
    var cur = st.ai ? st.ai.current.choice : "", opts = st.options;
    if (!opts) return '<p class="muted small">' + esc(txt("Looking at what is on this computer...", "Mirando qué hay en este ordenador...")) + "</p>";
    function item(id, name, note, ready, next) {
      var on = cur === id, busy = st.aiBusy === id || (st.ai.applying && id === "auto");
      var side = busy ? txt("Setting up...", "Preparando...") : on ? txt("In use", "En uso") : ready ? "" : (NEXT[next] ? txt(NEXT[next][0], NEXT[next][1]) : txt("Needs setup", "Falta configurar"));
      var inner = '<span class="hm-ai-n"><strong>' + esc(name) + '</strong><span class="muted small">' + esc(note) + "</span></span>" + (side ? '<span class="tag' + (on ? " calm" : "") + '">' + esc(side) + "</span>" : "");
      return '<li><button type="button" class="hm-ai-row' + (on ? " on" : "") + (suggest === id ? " hint" : "") + '" data-act="' + (ready ? "home-ai-pick" : "home-ai-setup") + '" data-id="' + esc(id) + '"' + (on ? ' aria-current="true"' : "") + ">" + inner + "</button></li>";
    }
    var ready = opts.filter(function (o) { return o.ready; }), rest = opts.filter(function (o) { return !o.ready; });
    var h = '<ul class="hm-ai">' + item("auto", txt("Automatic", "Automática"), txt("Best free or included option for each task. If one fails, the next takes over.", "La mejor opción gratis o incluida para cada tarea. Si una falla, sigue la siguiente."), true) +
      ready.map(function (o) { var k = KIND[o.kind] || KIND.account; return item(o.id, o.name, txt(k[0], k[1]) + (o.kind === "local" && o.detail ? " · " + o.detail : ""), true); }).join("") +
      (st.ai.has_custom ? item("custom", txt("My own routing", "Mi configuración"), txt("The per-task setup from Settings", "La asignación por tarea de Ajustes"), true) : "") +
      item("none", txt("No AI", "Sin IA"), txt("Search, filters and tracking still work. CVs follow fixed rules.", "La búsqueda, los filtros y el seguimiento funcionan. Los CV siguen reglas fijas."), true) + "</ul>";
    if (rest.length) h += '<details class="hm-more"' + (ready.length ? "" : " open") + "><summary>" + esc(txt("Not ready yet", "Aún sin preparar")) + " (" + rest.length + ')</summary><ul class="hm-ai">' + rest.map(function (o) { var k = KIND[o.kind] || KIND.account; return item(o.id, o.name, txt(k[0], k[1]), false, o.next); }).join("") + "</ul></details>";
    var c = st.confirmAi;
    if (c) {
      h = '<div class="hm-ask" role="alert"><p><strong>' + esc(c.needs === "paid" ? txt("This one charges per use.", "Esta cobra por uso.") : txt("This AI runs online.", "Esta IA funciona en línea.")) + "</strong></p><p>" +
        esc(c.needs === "paid" ? txt("Every task with " + c.who + " costs money on your account there.", "Cada tarea con " + c.who + " tiene un coste en tu cuenta.")
          : txt("For each task, the parts of your CV and the job it needs will be sent to " + c.who + ". Your files stay on this computer.", "En cada tarea se enviará a " + c.who + " lo que haga falta de tu CV y de la oferta. Tus archivos siguen en este ordenador.")) +
        '</p><div class="hm-acts"><button type="button" class="btn sm accent" data-act="home-ai-yes">' + esc(txt("Allow and use it", "Permitir y usarla")) + '</button><button type="button" class="btn sm ghost" data-act="home-ai-no">' + esc(txt("Go back", "Volver")) + "</button></div></div>";
    }
    return h + (st.ai.error ? '<p class="hm-err">' + esc(st.ai.error) + "</p>" : "");
  }

  function loadAi() {
    if (!ctx.hasServer) return;
    api("ai").then(function (d) {
      st.ai = d; st.options = d.options || [];
      update();
      if (d.applying) setTimeout(loadAi, 1500);
    }).catch(function () { st.options = st.options || []; update(); });
  }
  function pickAi(id, allow) {
    st.aiBusy = id; st.confirmAi = null; update();
    api("ai", Object.assign({ choice: id }, allow || {})).then(function (d) {
      st.aiBusy = "";
      if (d.needs) { st.confirmAi = Object.assign({ id: id }, d); update(); return; }
      if (!d.ok && d.error && ctx.toast) ctx.toast(d.error);
      loadAi(); reload();
    }).catch(function (e) { st.aiBusy = ""; if (ctx.toast) ctx.toast(problem(e)); update(); });
  }

  /* ---------- Plans: what the team is doing, in the conversation ---------- */
  function jobRow(j, i) {
    var score = Number(j.score);
    var why = j.match ? txt("Matches: ", "Coincide: ") + String(j.match).replace(/;/g, ",") : "";
    var gap = j.gap ? txt("Not in your CV: ", "No está en tu CV: ") + String(j.gap).replace(/^missing: /, "").replace(/;/g, ",") : "";
    var label = (j.role || "") + txt(" at ", " en ") + (j.company || "");
    return '<li class="hm-job"><div><a href="' + esc(j.url) + '" data-ext="1" target="_blank" rel="noopener noreferrer"><strong>' + esc(j.role) + "</strong></a><span>" + esc([j.company, j.location].filter(Boolean).join(" · ")) + "</span>" +
      (why ? '<span class="muted small">' + esc(why) + "</span>" : "") + (gap ? '<span class="muted small">' + esc(gap) + "</span>" : "") + "</div>" + (score ? '<span class="hm-fit" title="' + esc(txt("Fit, out of 5", "Encaje, sobre 5")) + '">' + esc(score.toFixed(1)) + "<small>/5</small></span>" : "") +
      '<button type="button" class="btn sm ' + (i === 0 ? "accent" : "ghost") + '" data-act="home-prepare" data-company="' + esc(j.company) + '" data-role="' + esc(j.role) + '" data-url="' + esc(j.url) + '" aria-label="' + esc(txt("Prepare ", "Preparar ") + label) + '">' + esc(txt("Prepare", "Preparar")) + "</button></li>";
  }
  function planResults(pl) {
    var h = "";
    (pl.steps || []).forEach(function (s) {
      var r = s.result;
      if (!r || typeof r !== "object" || s.status === "running") return;
      if (s.workflow_or_recipe === "daily_scout" && (r.candidates || []).length) {
        var c = r.candidates.slice().sort(function (a, b) { return (Number(b.score) || 0) - (Number(a.score) || 0); });
        h += '<ul class="hm-jobs">' + c.slice(0, 3).map(jobRow).join("") + "</ul>" + (c.length > 3 ? '<p class="hm-acts">' + button({ label: txt("See all " + c.length, "Ver las " + c.length), href: "#opportunities" }) + "</p>" : "");
      }
      if ((r.near || []).length) h += '<ul class="hm-jobs">' + r.near.map(jobRow).join("") + "</ul>";
      if ((r.comparison || []).length) {
        h += '<ul class="hm-jobs">' + r.comparison.slice(0, 5).map(function (x, i) {
          function said(v) { return v && v !== "not stated" ? v : ""; }
          return jobRow({ company: x.company, role: x.role, url: x.url, score: x.score, location: [said(x.location), said(x.salary) || txt("pay not stated", "sin sueldo indicado")].filter(Boolean).join(" · "), match: x.strengths, gap: x.gaps }, i);
        }).join("") + "</ul>";
      }
    });
    return h;
  }
  function decision(d, pl) {
    var b = "", cv = "";
    (pl.steps || []).forEach(function (s) { ((s.result || {}).review || []).forEach(function (r) { if (r.company === d.company && r.role === d.role && r.cv && r.cv.ok) cv = r.cv.path; }); });
    if (cv) b += '<button type="button" class="btn sm ' + (d.type === "continue_by_hand" ? "accent" : "ghost") + '" data-act="home-cv" data-path="' + esc(cv) + '">' + esc(txt("Read the CV", "Leer el CV")) + "</button>";
    if (d.type === "review_application") b += button({ label: txt("Review", "Revisar"), href: "#today", primary: true });
    else if (d.type === "continue_by_hand") b += d.url ? button({ label: txt("Open page", "Abrir página"), href: d.url, ext: true }) : "";
    else if (d.task_id) b += button({ label: txt("Read the draft", "Leer el borrador"), act: "ws-surf-draft", id: d.task_id, primary: true });
    else b += '<button type="button" class="btn sm accent" data-act="ws-surf-open" data-mode="browser">' + esc(txt("Open browser", "Abrir navegador")) + "</button>";
    var what = d.company ? [d.role, d.company].filter(Boolean).join(", ") : d.message;
    return '<li class="hm-job"><div><strong>' + esc(what) + "</strong>" + (d.company && (d.open_questions || []).length ? '<span class="muted small">' + esc(d.open_questions[d.open_questions.length - 1]) + "</span>" : "") + "</div>" + b + "</li>";
  }
  function planHtml(pl) {
    if (!pl) return "";
    var steps = pl.steps || [], run = pl.status === "running" || pl.status === "ready", h = "";
    var clar = pl.status === "clarification_needed" || pl.clarification_needed;
    var text = clar ? pl.clarification_question : (R() && R().outcomeText ? R().outcomeText(pl) : pl.headline) || "";
    if (!pl.headline && !clar && !run) text = text.split(" | ").map(function (x) { return x.replace(/^(Scout|Milo|Iris|Echo|Piper|Nora): /, ""); }).filter(function (x) { return x !== "completed"; }).join("\n\n") || txt("Done.", "Hecho.");
    var listed = steps.some(function (s) { return s.workflow_or_recipe === "daily_scout" && s.result && (s.result.candidates || []).length; });
    if (listed) text = text.replace(/ (Best so far|Lo mejor por ahora): .*$/, ""); // the list below says it
    if (!run) h += paragraphs(text);
    if (run || pl.status === "proposed") {
      if (pl.status === "proposed") h = "<p>" + esc(txt("This is what I would do. Nothing starts until you say so.", "Esto es lo que haría. No empieza nada hasta que lo digas.")) + "</p>";
      h += '<ol class="hm-steps">' + steps.map(function (s) {
        var a = root.HFAgents ? root.HFAgents.key(s.agent_id) : "", t = (s.title && (s.title[ctx.lang === "es" ? "es" : "en"] || s.title.en)) || "";
        return '<li class="is-' + esc(s.status) + '">' + sprite(a || "nora", 2, s.status === "running" ? "working" : "idle") + "<span><strong>" + esc(s.agent_name) + "</strong> " + esc(t) + "</span>" +
          (s.status === "completed" || s.status === "waiting_approval" ? icon("check") : s.status === "running" ? '<i class="hm-dots" aria-hidden="true"><b></b><b></b><b></b></i>' : s.status === "unavailable" ? '<span class="muted small">' + esc(txt("not available", "no disponible")) + "</span>" : "") + "</li>";
      }).join("") + "</ol>";
    }
    h += planResults(pl);
    if ((pl.decisions_needed || []).length) h += '<ul class="hm-jobs">' + pl.decisions_needed.map(function (d) { return decision(d, pl); }).join("") + "</ul>";
    if (pl.status === "proposed" || pl.status === "ready") h += '<div class="hm-acts"><button type="button" class="btn sm accent" data-act="home-plan" data-do="execute" data-id="' + esc(pl.id) + '">' + esc(txt("Start", "Empezar")) + '</button><button type="button" class="btn sm ghost" data-act="home-plan" data-do="cancel" data-id="' + esc(pl.id) + '">' + esc(txt("Cancel", "Cancelar")) + "</button></div>";
    if (pl.status === "running") h += '<div class="hm-acts"><button type="button" class="btn sm ghost" data-act="home-plan" data-do="cancel" data-id="' + esc(pl.id) + '">' + esc(txt("Stop", "Parar")) + "</button></div>";
    if (!run && !clar && steps.length && R() && R().renderSteps) h += '<details class="hm-more"><summary>' + esc(txt("How this was done", "Cómo se ha hecho")) + "</summary>" + (pl.warnings || []).slice(0, 2).map(function (w) { return '<p class="muted small">' + esc(w) + "</p>"; }).join("") + '<div class="rec-steps">' + R().renderSteps(pl) + "</div></details>";
    return h;
  }

  /* ---------- The thread ---------- */
  function turnHtml(t) {
    var c = t.card, body = "";
    if (t.who === "you") return '<div class="hm-you">' + (c && c.type === "file" ? icon("file") : "") + "<span>" + esc(t.text).replace(/\n/g, "<br>") + "</span></div>";
    body += paragraphs(t.text);
    if (t.plan_id) body += planHtml(R() && R().getPlan(t.plan_id));
    if (c) {
      if (c.done) body += doneLine(c);
      else if (c.type === "profile") body += profileCard(c);
      else if (c.type === "prefs") body += prefsCard(c);
      else if (c.type === "portfolio") body += portfolioCard(c);
      else if (c.type === "ai") body += '<div class="hm-card">' + aiList(c.suggest) + "</div>";
    }
    if ((t.actions || []).length) body += '<div class="hm-acts">' + t.actions.map(function (a) { return button(a); }).join("") + "</div>";
    if (t.retry) body += '<div class="hm-acts">' + button({ label: txt("Try again", "Reintentar"), act: "home-retry", primary: true }) + "</div>";
    return '<div class="hm-nora">' + sprite("nora", 3, "idle") + '<div class="hm-say">' + body + "</div></div>";
  }
  function typingHtml() {
    return '<div class="hm-nora">' + sprite("nora", 3, "working") + '<div class="hm-say"><p class="muted">' + esc(st.busy === "file" ? txt("Reading your CV", "Leyendo tu CV") : txt("One moment", "Un momento")) + ' <i class="hm-dots" aria-hidden="true"><b></b><b></b><b></b></i></p></div></div>';
  }
  function demoTurns() {
    return [local("nora", txt("This is the demo, with a made-up person's search. In the installed app you talk to me here: drop your CV and my team finds jobs, adapts your CV and fills in the forms. You press submit.", "Esto es la demo, con la búsqueda de una persona inventada. En la aplicación instalada hablas conmigo aquí: sueltas tu CV y mi equipo busca ofertas, adapta tu CV y rellena los formularios. Enviar lo haces tú."),
      { id: "demo", actions: [{ label: txt("See the example jobs", "Ver las ofertas de ejemplo"), href: "#opportunities", primary: true }, { label: txt("See the numbers", "Ver los números"), href: "#dashboard" }] })];
  }

  // Keyed update: a node is replaced only when its own content changed.
  function patchThread() {
    var box = $("#hmThread");
    if (!box) return;
    var list = (ctx.hasServer ? st.turns : demoTurns()).slice();
    if (st.busy) list.push({ id: "typing", typing: true });
    var stick = nearEnd(), added = false, ids = {};
    list.forEach(function (t, i) {
      ids[t.id] = 1;
      var html = t.typing ? typingHtml() : turnHtml(t), el = box.querySelector('[data-turn="' + t.id + '"]');
      if (!el) {
        el = document.createElement("div");
        el.className = "hm-turn"; el.setAttribute("data-turn", t.id);
        drawn[t.id] = null; added = true;
      }
      if (box.children[i] !== el) box.insertBefore(el, box.children[i] || null);
      if (drawn[t.id] !== html) {
        var open = Array.prototype.map.call(el.querySelectorAll("details"), function (d) { return d.open; });
        el.innerHTML = html; drawn[t.id] = html;
        el.querySelectorAll("details").forEach(function (d, k) { if (open[k] !== undefined) d.open = open[k]; });
      }
    });
    Array.prototype.slice.call(box.children).forEach(function (el) { var k = el.getAttribute("data-turn"); if (!ids[k]) { el.remove(); delete drawn[k]; } });
    if (added || stick) toEnd();
  }
  function scroller() { var b = $("#hmScroll"); return b && b.scrollHeight > b.clientHeight + 4 && getComputedStyle(b).overflowY !== "visible" ? b : document.scrollingElement; }
  function nearEnd() { var b = scroller(); return b.scrollHeight - b.scrollTop - b.clientHeight < 90; }
  function toEnd() {
    requestAnimationFrame(function () {
      var b = scroller(), last = $("#hmThread") && $("#hmThread").lastElementChild;
      if (!last || (st.turns.length <= 1 && !st.busy)) return;
      // A long card starts at its top, so the first field is what you see
      if (b !== document.scrollingElement && last.offsetHeight > b.clientHeight - 40) { b.scrollTop = last.offsetTop - 12; return; }
      b.scrollTop = b.scrollHeight;
    });
  }

  /* ---------- Office side ---------- */
  var ASK = {
    scout: [["Find new jobs", "Busca ofertas nuevas", "Find new jobs that fit me", "Busca ofertas nuevas que encajen conmigo"], ["Compare the best", "Comparar las mejores", "Compare my best matches", "Compara mis mejores ofertas"]],
    milo: [["Review my CV", "Revisa mi CV", "Review my CV", "Revisa mi CV"], ["Prepare applications", "Preparar candidaturas", "Prepare applications for my 3 best matches", "Prepara candidaturas para mis 3 mejores ofertas"]],
    iris: [["What needs me?", "¿Qué necesita de mí?", "What needs my attention?", "¿Qué necesita mi atención?"]],
    piper: [["Who should I follow up with?", "¿A quién escribo?", "Who should I follow up with?", "¿A quién debería escribir para hacer seguimiento?"], ["Why no interviews?", "¿Por qué no hay entrevistas?", "Why am I not getting interviews?", "¿Por qué no consigo entrevistas?"]],
    echo: [["Prepare an interview", "Preparar una entrevista", "Help me prepare an interview", "Ayúdame a preparar una entrevista"]],
    nora: [["How is it going?", "¿Cómo va todo?", "How is my search going?", "¿Cómo va mi búsqueda?"]]
  };
  function sideInfo(states) {
    var O = root.HireframeOffice, es = ctx.lang === "es";
    if (!O || !states) return "";
    var on = O.agents.filter(function (a) { return a.id !== "nora" && states[a.id].status === "working"; });
    var a = O.agents.filter(function (x) { return x.id === st.agent; })[0];
    var live = on.map(function (x) { return '<li><b style="background:var(--agent-' + x.id + ')"></b><span><strong>' + esc(x.name) + "</strong> " + esc(states[x.id].summary) + "</span></li>"; }).join("");
    if (a) {
      var s = states[a.id];
      return (live ? '<ul class="hm-live">' + live + "</ul>" : "") + '<div class="hm-agent"><p><strong>' + esc(a.name) + "</strong> · " + esc(a.role[es ? 1 : 0]) + '</p><p class="muted small">' + esc([s.tagLabel, s.summary].filter(Boolean).join(": ")) + "</p>" +
        (ctx.hasServer ? '<div class="hm-acts">' + (ASK[a.id] || []).map(function (q) { return button({ label: es ? q[1] : q[0], say: es ? q[3] : q[2] }); }).join("") + button({ label: txt("More", "Más"), href: "#office" }, "btn sm quiet") + "</div>" : "") + "</div>";
    }
    return live ? '<ul class="hm-live">' + live + "</ul>" : '<p class="muted small">' + esc(txt("Everyone is free. Pick someone to see what they do.", "Todo el equipo está libre. Elige a alguien para ver qué hace.")) + "</p>";
  }
  function needsHtml() {
    if (!st.needs.length) return "";
    return "<h2>" + esc(txt("Needs you", "Te necesita")) + '</h2><ul class="hm-needs">' + st.needs.map(function (n) {
      return "<li><div><strong>" + esc(n.title) + "</strong>" + (n.detail ? '<span class="muted small">' + esc(n.detail) + "</span>" : "") + "</div>" + button(n.action) + "</li>";
    }).join("") + "</ul>";
  }
  function countsHtml() {
    var c = st.counts;
    if (!c || !c.tracked) return "";
    return '<a href="#dashboard"><b class="num">' + c.tracked + "</b> " + esc(txt("seen", "vistas")) + '</a><a href="#tracker"><b class="num">' + c.applied + "</b> " + esc(txt("applied", "enviadas")) + '</a><a href="#prepare"><b class="num">' + c.interviews + "</b> " + esc(txt(c.interviews === 1 ? "interview" : "interviews", c.interviews === 1 ? "entrevista" : "entrevistas")) + "</a>";
  }
  function setHtml(sel, html) { var el = $(sel); if (el && el._h !== html) { el.innerHTML = html; el._h = html; } }

  function update() {
    if ($("#aiDialog") && $("#aiDialog").open) setHtml("#aiBody", aiList());
    if (!$("#hmThread")) return;
    if (st.lang !== ctx.lang) { mount($("#view")); return; }
    patchThread();
    var O = root.HireframeOffice, states = O ? O.patchScene($("#hmScene"), officeCtx()) : null;
    setHtml("#hmTeam", sideInfo(states));
    setHtml("#hmNeeds", needsHtml());
    setHtml("#hmCounts", countsHtml());
    var ai = $("#hmAi");
    if (ai) { ai.hidden = !ctx.hasServer || !st.ai; setHtml("#hmAiName", (st.ai && st.ai.current.choice && st.ai.current.choice !== "none" ? '<span class="muted">' + esc(txt("AI", "IA")) + "</span> " : "") + esc(aiName())); }
  }

  function view() {
    var off = !ctx.hasServer;
    return '<div class="hm"><section class="hm-chat" data-drop="' + esc(txt("Drop your CV here", "Suelta aquí tu CV")) + '" aria-label="' + esc(txt("Conversation with Nora", "Conversación con Nora")) + '">' +
      '<header class="hm-head"><h1>Nora</h1><div><button type="button" id="hmAi" class="hm-pill" data-act="ai-open" hidden><span id="hmAiName"></span></button>' +
      (off ? "" : '<button type="button" class="btn sm quiet" data-act="home-new">' + esc(txt("New chat", "Chat nuevo")) + "</button>") + "</div></header>" +
      '<div class="hm-scroll" id="hmScroll" tabindex="0" role="region" aria-label="' + esc(txt("Conversation", "Conversación")) + '"><div id="hmThread" class="hm-thread" role="log" aria-live="polite"></div></div>' +
      '<form class="hm-composer" id="hmForm"><textarea id="hmInput" rows="1" aria-label="' + esc(txt("Message to Nora", "Mensaje para Nora")) + '" placeholder="' + esc(off ? txt("The chat works in the installed app", "El chat funciona en la aplicación instalada") : txt("Tell me what you need, or paste a job link", "Dime qué necesitas o pega el enlace de una oferta")) + '"' + (off ? " disabled" : "") + ">" + esc(st.draft) + "</textarea>" +
      '<div class="hm-tools"><button type="button" class="hm-tool" data-act="home-attach"' + (off ? " disabled" : "") + ">" + icon("clip") + "<span>" + esc(txt("Add CV", "Añadir CV")) + "</span></button>" +
      '<label class="hm-tool hm-check"><input type="checkbox" id="hmPlanFirst"' + (st.planFirst ? " checked" : "") + (off ? " disabled" : "") + "><span>" + esc(txt("Show me the plan first", "Enséñame antes el plan")) + "</span></label>" +
      '<button type="submit" class="hm-send" aria-label="' + esc(txt("Send", "Enviar mensaje")) + '"' + (off ? " disabled" : "") + ">" + icon("send") + "</button></div></form></section>" +
      '<aside class="hm-side"><section class="hm-office" aria-label="' + esc(txt("Your team at work", "Tu equipo trabajando")) + '"><div class="iso-wrap" id="hmScene"></div><div id="hmTeam" class="hm-team"></div></section>' +
      '<section id="hmNeeds" class="hm-needs-box"></section><nav id="hmCounts" class="hm-counts" aria-label="' + esc(txt("Your search so far", "Tu búsqueda hasta ahora")) + '"></nav></aside></div>';
  }

  function mount(box) {
    if (!box) return;
    drawn = {}; st.lang = ctx.lang;
    box.innerHTML = view();
    if (root.HireframeOffice) {
      $("#hmScene").innerHTML = root.HireframeOffice.scene(officeCtx());
      root.HireframeOffice.onReplay(update);
    }
    grow();
    update();
    if (ctx.hasServer && !st.loaded) load();
    if (root.matchMedia && root.matchMedia("(pointer: fine)").matches) focus();
  }
  function focus() { var i = $("#hmInput"); if (i && !i.disabled) i.focus({ preventScroll: true }); }
  function grow() { var i = $("#hmInput"); if (!i) return; i.style.height = "auto"; i.style.height = Math.min(i.scrollHeight, 180) + "px"; }

  /* ---------- Talking to the server ---------- */
  function take(d, first) {
    var plans = d.plans || {};
    Object.keys(plans).forEach(function (k) { if (R() && !R().getPlan(k)) R()._state.plans.push(plans[k]); });
    st.needs = d.needs_you || []; st.counts = d.counts; st.ready = d.ready; st.name = d.name;
    st.ai = Object.assign({}, st.ai, d.ai);
    if (first) {
      st.turns = d.turns || [];
      var run = st.turns.filter(function (t) { return t.plan_id && plans[t.plan_id] && plans[t.plan_id].status === "running"; }).pop();
      if (run && R()) R().track(plans[run.plan_id]);
    }
  }
  function load() {
    if (st.loading || !ctx.hasServer) return;
    st.loading = true;
    api("home").then(function (d) { st.loading = false; st.loaded = true; take(d, true); update(); }).catch(function (e) {
      st.loading = false;
      st.turns = [local("nora", problem(e), { retry: true })]; st.failed = { load: true }; update();
    });
  }
  function reload() { if (ctx.hasServer && st.loaded) api("home").then(function (d) { take(d, false); update(); }).catch(function () { /* the next refresh will do it */ }); }

  function arrive(d, mineId) {
    st.busy = "";
    st.turns = st.turns.filter(function (t) { return t.id !== mineId; }).concat(d.turns || []);
    st.turns.forEach(function (t) { // one open card of each kind, as the server keeps it
      if (t.card && !t.card.done && (d.turns || []).some(function (n) { return n !== t && n.card && n.card.type === t.card.type; })) t.card.done = "replaced";
    });
    if (d.plan) {
      var pid = d.plan.id;
      st.turns = st.turns.filter(function (t) { return t.plan_id !== pid || (d.turns || []).indexOf(t) >= 0; });
      if (R()) R().track(d.plan);
    }
    if ((d.turns || []).some(function (t) { return t.card && t.card.type === "ai"; })) loadAi();
    update();
    var go = (d.turns || []).reduce(function (h, t) { return (t.actions || []).filter(function (a) { return a.go; }).map(function (a) { return a.href; })[0] || h; }, "");
    if (go) setTimeout(function () { location.hash = go; }, 250);
    reload();
    if (ctx.onRefresh) ctx.onRefresh();
  }
  function broken(e, mineId, again) {
    st.busy = ""; st.failed = again;
    st.turns = st.turns.concat([local("nora", problem(e), { retry: true })]);
    update();
  }
  function send(text, pick) {
    var msg = String(text || "").trim();
    if (!msg || st.busy) return;
    if (!ctx.hasServer) { say2("The chat works in the installed app.", "El chat funciona en la aplicación instalada."); return; }
    if (location.hash !== "#home" && location.hash !== "") location.hash = "#home";
    st.last.push(msg); st.agent = "";
    var mine = local("you", msg.length > 600 ? msg.slice(0, 180) + "..." : msg);
    st.turns = st.turns.filter(function (t) { return !t.retry; }).concat([mine]);
    st.busy = "say"; update();
    api("say", Object.assign({ message: msg, auto_execute: !st.planFirst }, pick ? { pick: pick } : {})).then(function (d) { arrive(d, mine.id); }).catch(function (e) { broken(e, mine.id, { say: msg, pick: pick }); });
  }
  function attach(file) {
    if (!file || st.busy) return;
    if (!ctx.hasServer) { say2("Install Hireframe to read your CV.", "Instala Hireframe para leer tu CV."); return; }
    if (location.hash !== "#home") location.hash = "#home";
    var mine = local("you", file.name, { card: { type: "file" } });
    st.turns = st.turns.filter(function (t) { return !t.retry; }).concat([mine]);
    st.busy = "file"; update();
    ctx.srvApi("nora/cv?lang=" + ctx.lang, { method: "POST", headers: { "Content-Type": "application/octet-stream", "X-File-Name": encodeURIComponent(file.name) }, body: file }).then(function (r) { return r.json(); })
      .then(function (d) { arrive(d, mine.id); }).catch(function (e) { broken(e, mine.id, { file: file }); });
  }
  function closeCard(kind, how) { st.turns.forEach(function (t) { if (t.card && t.card.type === kind && !t.card.done) t.card.done = how; }); }

  function saveProfile(form, go) {
    var open = st.turns.filter(function (t) { return t.card && t.card.type === "profile" && !t.card.done; }).pop();
    var f = Object.assign({}, open ? open.card.fields : {}), err = $(".hm-err", form);
    form.querySelectorAll("input[name],textarea[name],select[name]").forEach(function (i) { f[i.name] = i.value.trim(); });
    ["skills", "target_roles"].forEach(function (k) { f[k] = String(f[k] || "").split(/[,;\n]/).map(function (x) { return x.trim(); }).filter(Boolean); });
    f.languages = langParse(f.languages);
    var bad = !f.name ? "name" : !f.target_roles.length ? "target_roles" : "";
    err.hidden = !bad;
    if (bad) { err.textContent = bad === "name" ? txt("Add your name. It goes at the top of your CV.", "Pon tu nombre. Va al principio de tu CV.") : txt("Write at least one job you would take.", "Escribe al menos un trabajo que aceptarías."); form.querySelector('[name="' + bad + '"]').focus(); return; }
    st.busy = "save"; update();
    api("confirm-profile", { fields: f }).then(function (d) {
      closeCard("profile", "saved"); arrive(d, "");
      if (go && d.feeds) send(txt("Find new jobs that fit me", "Busca ofertas nuevas que encajen conmigo"));
    }).catch(function (e) { st.busy = ""; update(); err.textContent = problem(e); err.hidden = false; });
  }

  /* ---------- Quick jump: Cmd or Ctrl + K ---------- */
  function places() {
    return [["#home", "Home", "Inicio"], ["#opportunities", "Jobs", "Ofertas"], ["#craft", "CV and portfolio", "CV y portafolio"], ["#prepare", "Interviews and follow-ups", "Entrevistas y seguimientos"], ["#tracker", "Tracker", "Seguimiento"], ["#board", "Board", "Tablero"],
      ["#dashboard", "Numbers", "Números"], ["#office", "Office", "Oficina"], ["#activity", "Activity", "Actividad"], ["#steady", "Steady", "Calma"], ["#settings", "Settings", "Ajustes"]].map(function (p) { return { href: p[0], label: txt(p[1], p[2]) }; })
      .concat([{ act: "ai-open", label: txt("Change AI", "Cambiar de IA") }, { act: "home-attach", label: txt("Add a CV", "Añadir un CV") }, { act: "home-new", label: txt("New chat", "Chat nuevo") }]);
  }
  function plain(s) { return String(s).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, ""); }
  function jumpList(q) {
    var n = plain(q).trim(), hit = places().filter(function (p) { return !n || plain(p.label).indexOf(n) >= 0; });
    if (n && ctx.hasServer) hit.push({ say: q.trim(), label: txt("Ask Nora: ", "Pedir a Nora: ") + q.trim() });
    return hit.map(function (p, i) { return '<li role="option" id="jp' + i + '" aria-selected="' + (i === 0) + '">' + button(p, "hm-jump") + "</li>"; }).join("");
  }
  function openJump() {
    var d = dialog("jumpDialog", '<input type="text" id="jumpIn" role="combobox" aria-expanded="true" aria-controls="jumpList" aria-activedescendant="jp0" autocomplete="off"><ul id="jumpList" role="listbox"></ul>');
    $("#jumpIn").placeholder = txt("Go somewhere, or ask Nora", "Ir a un sitio o pedir algo a Nora");
    $("#jumpIn").setAttribute("aria-label", $("#jumpIn").placeholder);
    $("#jumpIn").value = ""; $("#jumpList").innerHTML = jumpList("");
    if (!d.open) d.showModal();
    $("#jumpIn").focus();
  }
  function moveJump(step) {
    var li = Array.prototype.slice.call(document.querySelectorAll("#jumpList li")), i = li.findIndex(function (x) { return x.getAttribute("aria-selected") === "true"; });
    if (!li.length) return;
    li[i].setAttribute("aria-selected", "false");
    var n = li[(i + step + li.length) % li.length];
    n.setAttribute("aria-selected", "true"); n.scrollIntoView({ block: "nearest" }); $("#jumpIn").setAttribute("aria-activedescendant", n.id);
  }
  function dialog(id, html) {
    var d = document.getElementById(id);
    if (!d) {
      d = document.createElement("dialog"); d.id = id; d.className = "hm-dialog"; d.innerHTML = html;
      d.addEventListener("click", function (e) { if (e.target === d) d.close(); });
      document.body.appendChild(d);
    }
    return d;
  }
  function openAi() {
    if (!ctx.hasServer) return;
    st.confirmAi = null;
    var d = dialog("aiDialog", '<div class="hm-dlg"><header><h2 id="aiTitle"></h2><button type="button" class="btn sm quiet" data-act="ai-close"></button></header><p class="muted small" id="aiLede"></p><div id="aiBody"></div><p class="hm-acts"><a class="btn sm quiet" href="#settings" data-act="ai-advanced"></a></p></div>');
    d.setAttribute("aria-labelledby", "aiTitle");
    $("#aiTitle").textContent = txt("Which AI should the team use?", "¿Qué IA usa el equipo?");
    $("#aiLede").textContent = txt("Change it whenever you like. Your profile, history and drafts stay the same.", "Cámbiala cuando quieras. Tu perfil, tu historial y tus borradores no cambian.");
    d.querySelector('[data-act="ai-close"]').textContent = txt("Close", "Cerrar"); d.querySelector('[data-act="ai-advanced"]').textContent = txt("Advanced AI settings", "Ajustes avanzados de IA");
    if (!d.open) d.showModal();
    $("#aiBody")._h = null; update(); loadAi();
  }

  /* ---------- Events ---------- */
  function handleAction(act, el) {
    var id = el.getAttribute("data-id") || "";
    var jd = $("#jumpDialog"); if (jd && jd.open && jd.contains(el)) jd.close();
    if (act === "ai-open") { openAi(); return true; }
    if (act === "ai-close") { $("#aiDialog").close(); return true; }
    if (act === "ai-advanced" || act === "home-ai-setup") {
      if ($("#aiDialog") && $("#aiDialog").open) $("#aiDialog").close();
      if (root.HireframeSettings) root.HireframeSettings.handleAction("st-tab", { dataset: { tab: act === "ai-advanced" ? "routing" : "providers" } });
      location.hash = "#settings"; return true;
    }
    if (act === "home-ai-pick") { pickAi(id); return true; }
    if (act === "home-ai-yes") { var c = st.confirmAi; if (c) pickAi(c.id, c.needs === "paid" ? { allow_paid: true, allow_cloud: true } : { allow_cloud: true }); return true; }
    if (act === "home-ai-no") { st.confirmAi = null; update(); return true; }
    if (act === "home-say") { send(el.getAttribute("data-q")); return true; }
    if (act === "home-attach") { if (location.hash !== "#home") location.hash = "#home"; var fi = $("#cvfile"); if (fi) fi.click(); return true; }
    if (act === "home-retry") {
      var f = st.failed || {}; st.failed = null; st.turns = st.turns.filter(function (t) { return !t.retry; });
      if (f.load) { load(); return true; }
      st.turns.pop();
      if (f.file) attach(f.file); else send(f.say, f.pick);
      return true;
    }
    if (act === "home-prepare") {
      var co = el.getAttribute("data-company"), ro = el.getAttribute("data-role"), u = el.getAttribute("data-url");
      send(txt("Prepare my application for " + ro + " at " + co, "Prepara mi candidatura para " + ro + " en " + co), { company: co, role: ro, url: u });
      return true;
    }
    if (act === "home-cv") {
      var W = root.HireframeWorkspaceSurface, doc = { getAttribute: function (k) { return k === "data-mode" ? "document" : el.getAttribute(k); } };
      if (W) { W.handleAction("ws-surf-open", doc); W.handleAction("ws-surf-doc", doc); }
      return true;
    }
    if (act === "home-plan") {
      if (R()) { R()._state.activePlanId = id; R().handleAction(el.getAttribute("data-do") === "execute" ? "rec-execute" : "rec-cancel", el); }
      return true;
    }
    if (act === "home-profile-save") { saveProfile(el.closest("form"), el.getAttribute("data-go") === "1"); return true; }
    if (act === "home-keep") { var inp = el.closest("form").querySelector('[name="' + el.getAttribute("data-k") + '"]'); if (inp) { inp.value = el.getAttribute("data-v"); inp.focus(); } return true; }
    if (act === "home-prefs") {
      var t = st.turns.filter(function (x) { return x.card && x.card.type === "prefs" && !x.card.done; }).pop(), ch = {};
      if (!t) return true;
      t.card.changes.forEach(function (x) { ch[x.field] = x.value; });
      el.disabled = true;
      api("prefs", { changes: ch }).then(function (d) { closeCard("prefs", "saved"); arrive(d, ""); }).catch(function (e) { el.disabled = false; if (ctx.toast) ctx.toast(problem(e)); });
      return true;
    }
    if (act === "home-portfolio") {
      var card = el.closest(".hm-card"), pick = Array.prototype.filter.call(card.querySelectorAll("input[type=checkbox]"), function (x) { return x.checked; }).map(function (x) { return { title: x.getAttribute("data-title"), url: x.getAttribute("data-href") }; });
      el.disabled = true;
      api("portfolio", { url: card.getAttribute("data-url"), projects: pick }).then(function (d) { closeCard("portfolio", "saved"); arrive(d, ""); }).catch(function (e) { el.disabled = false; if (ctx.toast) ctx.toast(problem(e)); });
      return true;
    }
    if (act === "home-dismiss") { var k = el.getAttribute("data-card"); closeCard(k, "dismissed"); api("dismiss", { card: k }).catch(function () { /* stays open on the server, asked again next time */ }); update(); return true; }
    if (act === "home-new") {
      if (location.hash !== "#home") location.hash = "#home";
      api("new", {}).then(function () { st.loaded = false; st.turns = []; load(); focus(); }).catch(function (e) { if (ctx.toast) ctx.toast(problem(e)); });
      return true;
    }
    return false;
  }

  if (root.document && root.document.addEventListener) {
    document.addEventListener("submit", function (e) {
      if (e.target.id === "hmForm") { e.preventDefault(); var i = $("#hmInput"), v = i.value; if (!v.trim() || st.busy) return; i.value = ""; st.draft = ""; grow(); send(v); }
      else if (e.target.classList && e.target.classList.contains("hm-profile")) e.preventDefault();
    });
    document.addEventListener("input", function (e) {
      if (e.target.id === "hmInput") { st.draft = e.target.value; grow(); }
      if (e.target.id === "jumpIn") { $("#jumpList").innerHTML = jumpList(e.target.value); e.target.setAttribute("aria-activedescendant", "jp0"); }
    });
    document.addEventListener("change", function (e) {
      if (e.target.id === "hmPlanFirst") st.planFirst = e.target.checked;
      if (e.target.id === "cvfile") { var f = e.target.files[0]; e.target.value = ""; attach(f); }
    });
    document.addEventListener("keydown", function (e) {
      if ((e.metaKey || e.ctrlKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "k") { e.preventDefault(); openJump(); return; }
      if (e.target.id === "jumpIn") {
        if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); moveJump(e.key === "ArrowDown" ? 1 : -1); }
        else if (e.key === "Enter") { e.preventDefault(); var b = $('#jumpList [aria-selected="true"] .hm-jump'); if (b) { $("#jumpDialog").close(); b.click(); } }
        return;
      }
      if (e.target.id !== "hmInput" || e.isComposing) return;
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#hmForm").requestSubmit(); }
      else if (e.key === "ArrowUp" && !e.target.value && st.last.length) { e.preventDefault(); e.target.value = st.last[st.last.length - 1]; st.draft = e.target.value; grow(); }
    });
  }

  root.HireframeHome = {
    setContext: function (c) { Object.keys(c).forEach(function (k) { ctx[k] = c[k]; }); },
    mount: mount, update: update, reload: reload, send: send, attach: attach, focus: focus, handleAction: handleAction, openJump: openJump,
    selectAgent: function (id) { st.agent = st.agent === id ? "" : id; update(); },
    isCv: function (name) { return /\.(pdf|docx|txt|md|markdown|doc|rtf|odt|pages)$/i.test(name || ""); },
    aiName: aiName, _state: st, _planHtml: planHtml, _turnHtml: turnHtml
  };
})(typeof window !== "undefined" ? window : globalThis);
