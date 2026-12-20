/* Hireframe daily engine panel: status, progress, funnel, review queue, OS schedule.
   Loaded before app.js. Talks to /api/engine/*, /api/review and /api/schedule.
   It only reports what the server says happened. */
(function () {
  "use strict";

  var S = { status: null, review: [], busy: false, err: "", confirming: "", timer: null, loaded: false, sched: { time: "", freq: "" } };

  function esc(s) { return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); }
  function txt(en, es) { return (window.HireframeCtx && window.HireframeCtx.lang) === "es" ? es : en; }
  function api(path, opts) { return window.HireframeCtx.srvApi(path, opts); }
  function post(path, body) {
    return api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) }).then(function (r) { return r.json(); });
  }
  var STAGE_LABEL = {
    preflight: ["Preflight", "Comprobación"], discover: ["Discovery", "Búsqueda"], verify_filter: ["Filters", "Filtros"],
    fit_assessment: ["Fit scoring", "Encaje"], cv_generation: ["CV drafts", "Borradores de CV"],
    form_preparation: ["Form preparation", "Preparar formularios"], record_and_notify: ["Tracker and report", "Tracker e informe"]
  };
  function stageName(k) { var v = STAGE_LABEL[k]; return v ? txt(v[0], v[1]) : k; }
  function when(s) { return s ? esc(String(s).replace("T", " ").slice(0, 16)) : "-"; }

  function load() {
    if (!window.HireframeCtx || !window.HireframeCtx.hasToken()) return Promise.resolve();
    return Promise.all([
      api("engine/status").then(function (r) { return r.json(); }),
      api("review").then(function (r) { return r.json(); })
    ]).then(function (res) {
      S.status = res[0]; S.review = (res[1] && res[1].items) || []; S.loaded = true; S.err = "";
      if (!S.sched.time && S.status.schedule) { S.sched.time = S.status.schedule.time || "08:30"; S.sched.freq = S.status.schedule.frequency || "daily"; }
    }).catch(function (e) { S.err = (e && e.message) || "Error"; S.loaded = true; }).then(function () {
      clearTimeout(S.timer);
      if (S.status && S.status.state === "running") S.timer = setTimeout(function () { load().then(rerender); }, 2500);
      rerender();
    });
  }
  function rerender() { if (window.HireframeCtx) window.HireframeCtx.render(); }

  function funnelRow(f, reviewed, submitted) {
    var cells = [
      [txt("Discovered", "Encontradas"), f.discovered], [txt("Evaluated", "Evaluadas"), f.evaluated],
      [txt("Shortlisted", "Preseleccionadas"), f.shortlisted], [txt("CV prepared", "CV preparado"), f.prepared],
      [txt("Ready for your review", "Listas para revisar"), f.ready_for_review], [txt("Reviewed by you", "Revisadas por ti"), reviewed],
      [txt("Submitted by you", "Enviadas por ti"), submitted]
    ];
    return '<ol class="eng-funnel" style="list-style:none;display:flex;flex-wrap:wrap;gap:8px 18px;padding:0;margin:8px 0">' + cells.map(function (c) {
      return '<li><strong style="font-size:1.3em">' + esc(c[1] == null ? 0 : c[1]) + '</strong><br><span class="muted small">' + esc(c[0]) + '</span></li>';
    }).join("") + '</ol>';
  }

  function progress(run) {
    if (!run) return "";
    var p = run.progress, pct = Math.round(100 * p.done / p.total);
    return '<div role="progressbar" aria-valuemin="0" aria-valuemax="' + p.total + '" aria-valuenow="' + p.done + '" style="background:var(--surface-sunken);border-radius:99px;height:8px;margin:8px 0">' +
      '<div style="width:' + pct + '%;height:8px;border-radius:99px;background:var(--accent-graphic)"></div></div>' +
      '<p class="muted small">' + esc(txt("Stage", "Etapa")) + ' ' + (p.done + (p.current && run.status === "running" ? 1 : 0)) + '/' + p.total + (p.current ? ': ' + esc(stageName(p.current)) : "") + '</p>';
  }

  function reviewCard(it) {
    var cf = S.confirming, id = it.id, tagCls = it.status === "approved" ? "calm" : it.status === "submitted" ? "calm" : "";
    var h = '<li class="card" style="margin-bottom:10px"><div class="card-head" style="margin:0"><h3 style="margin:0">' + esc(it.company) + ' · ' + esc(it.role) + '</h3>' +
      '<p><span class="tag ' + tagCls + '">' + esc(it.status.replace(/_/g, " ")) + '</span></p></div>';
    if (it.handoff) h += '<p><strong>' + esc(txt("Manual handoff", "Hazlo tú")) + ':</strong> ' + esc(it.handoff) + '</p>';
    if ((it.filled || []).length) h += '<p class="small"><strong>' + esc(txt("Filled", "Rellenado")) + ':</strong> ' + it.filled.map(function (f) { return esc(f.field) + ' <span class="muted">(' + esc(f.source) + ')</span>'; }).join(", ") + '</p>';
    if ((it.needs_you || []).length) h += '<p class="small"><strong>' + esc(txt("Needs you", "Te toca")) + ':</strong> ' + it.needs_you.map(function (f) { return esc(f.field) + ' <span class="muted">(' + esc(f.reason) + ')</span>'; }).join("; ") + '</p>';
    if ((it.left_blank || []).length) h += '<p class="muted small">' + esc(txt("Left blank", "En blanco")) + ': ' + it.left_blank.map(function (f) { return esc(f.field); }).join(", ") + '</p>';
    if (it.cv) h += '<p class="muted small">CV: ' + esc(it.cv) + '</p>';
    h += '<p class="fd-actions">';
    if (/^https?:\/\//.test(it.url || "")) h += '<a class="btn sm ghost" href="' + esc(it.url) + '" data-ext="1" target="_blank" rel="noopener noreferrer">' + esc(txt("Open application", "Abrir candidatura")) + '</a> ';
    function btn(act, label, primary) {
      var key = act + ":" + id, isC = cf === key;
      return '<button type="button" class="btn sm ' + (primary || isC ? "accent" : "ghost") + '" data-act="eng-review" data-id="' + esc(id) + '" data-do="' + act + '">' +
        esc(isC ? txt("Confirm: ", "Confirmar: ") + label : label) + '</button> ';
    }
    if (it.status === "ready_for_review" || it.status === "changes_requested") {
      h += btn("approve", txt("Approve", "Aprobar"), false) + btn("request_changes", txt("Needs changes", "Pide cambios"), false) + btn("dismiss", txt("Dismiss", "Descartar"), false);
    } else if (it.status === "approved") {
      h += btn("mark_submitted", txt("I submitted it", "Ya la envié"), false) + btn("dismiss", txt("Dismiss", "Descartar"), false);
    }
    return h + '</p></li>';
  }

  function card() {
    if (!window.HireframeCtx || !window.HireframeCtx.hasToken()) return "";
    if (!S.loaded) { load(); return '<section class="card c12"><p class="muted">' + esc(txt("Loading engine status...", "Cargando estado del motor...")) + '</p></section>'; }
    var st = S.status;
    if (!st) return '<section class="card c12"><p class="muted">' + esc(S.err || txt("Engine status unavailable.", "Estado del motor no disponible.")) + '</p></section>';
    var run = st.current || st.last_run, sch = st.schedule || {};
    var stateTag = st.state === "running" ? '<span class="tag accent">' + esc(txt("Running", "En marcha")) + '</span>'
      : st.state === "needs_attention" ? '<span class="tag caution">' + esc(txt("Needs attention", "Requiere atención")) + '</span>'
      : '<span class="tag calm">' + esc(txt("Idle", "En reposo")) + '</span>';
    var submitted = S.review.filter(function (i) { return i.status === "submitted"; }).length;
    var reviewed = S.review.filter(function (i) { return i.status !== "ready_for_review"; }).length;
    var h = '<section class="card c12 eng-card" aria-label="' + esc(txt("Daily engine", "Motor diario")) + '"><div class="card-head"><h2>' + esc(txt("Daily engine", "Motor diario")) + '</h2><p>' + stateTag + '</p></div>';
    h += '<p class="muted small">' + esc(txt("Hireframe finds, filters, scores and prepares. You review and send. It never submits an application, accepts a declaration or answers a judgement question for you.",
      "Hireframe busca, filtra, puntúa y prepara. Tú revisas y envías. Nunca envía una candidatura, acepta una declaración ni responde por ti preguntas de criterio.")) + '</p>';
    // schedule line
    var next = sch.active ? esc(sch.next_run || "-") + (sch.next_run_source && sch.next_run_source !== "os" ? ' <span class="muted">(' + esc(txt("computed", "calculado")) + ')</span>' : "") : esc(txt("not scheduled", "sin programar"));
    h += '<div class="st-kv"><span>' + esc(txt("Next run", "Próxima ejecución")) + '</span><span>' + next + '</span></div>';
    if (run) {
      h += '<div class="st-kv"><span>' + esc(st.current ? txt("Current run", "Ejecución actual") : txt("Last run", "Última ejecución")) + '</span><span>' + when(run.created_at) + ' · ' +
        esc((run.outcome || run.status).replace(/_/g, " ")) + ' · ' + esc(run.trigger || "") + '</span></div>';
      if (run.status === "running" || st.state === "running") h += progress(run);
      h += funnelRow(run.funnel, reviewed, submitted);
      if (run.error) h += '<p class="callout caution"><strong>' + esc(txt("Stopped", "Detenida")) + ':</strong> ' + esc(run.error) + '</p>';
      if ((run.warnings || []).length) h += '<div class="callout info"><strong>' + esc(txt("Needs your attention", "Requiere tu atención")) + '</strong><ul>' + run.warnings.map(function (w) { return '<li>' + esc(w) + '</li>'; }).join("") + '</ul></div>';
      var srcBad = (run.sources || []).filter(function (s) { return s.status && s.status !== "ok"; });
      if (srcBad.length) h += '<p class="muted small">' + esc(txt("Sources with problems", "Fuentes con problemas")) + ': ' + srcBad.map(function (s) { return esc(s.name + " (" + (s.status || "") + ")"); }).join(", ") + '</p>';
      if ((run.shortlist || []).length) h += '<details open><summary>' + esc(txt("Shortlisted", "Preseleccionadas")) + ' (' + run.shortlist.length + ')</summary><ul>' + run.shortlist.map(function (j) {
        return '<li>' + esc(j.company) + ' · ' + esc(j.role) + ' <span class="tag accent">' + esc(j.score) + '</span> <span class="muted small">' + esc(j.source || "") + ' · ' + esc(j.gate_result || "") + '</span></li>'; }).join("") + '</ul></details>';
      if ((run.cvs || []).length) h += '<details><summary>' + esc(txt("Prepared CVs", "CV preparados")) + ' (' + run.cvs.filter(function (c) { return c.ok; }).length + '/' + run.cvs.length + ')</summary><ul>' + run.cvs.map(function (c) {
        return '<li>' + esc(c.company) + ' · ' + esc(c.role) + ': ' + (c.ok ? esc(c.pdf || c.path) : '<span class="tag caution">' + esc(c.error || "failed") + '</span>') + '</li>'; }).join("") + '</ul></details>';
      if ((run.rejected || []).length) h += '<details><summary>' + esc(txt("Not shortlisted", "No preseleccionadas")) + ' (' + run.rejected.length + ')</summary><ul>' + run.rejected.slice(0, 40).map(function (r) {
        return '<li>' + esc(r.company) + ' · ' + esc(r.role) + ' <span class="muted small">' + esc(r.reason) + '</span></li>'; }).join("") + '</ul></details>';
    } else {
      h += '<p class="muted">' + esc(txt("No run yet.", "Aún no hay ejecuciones.")) + '</p>';
    }
    h += '<p class="fd-actions">';
    var dis = st.state === "running" || S.busy ? " disabled" : "";
    h += '<button type="button" class="btn accent" data-act="eng-run"' + dis + '>' + esc(txt("Run now", "Ejecutar ahora")) + '</button> ';
    h += '<button type="button" class="btn ghost" data-act="eng-run-forms"' + dis + '>' + esc(txt("Run and prepare forms", "Ejecutar y preparar formularios")) + '</button> ';
    if (st.resumable_run_id) h += '<button type="button" class="btn accent" data-act="eng-resume"' + dis + '>' + esc(txt("Resume interrupted run", "Reanudar ejecución interrumpida")) + '</button> ';
    h += '</p>';
    if (S.err) h += '<p class="callout caution">' + esc(S.err) + '</p>';
    var pending = S.review.filter(function (i) { return i.status !== "dismissed" && i.status !== "submitted"; });
    h += '<h3 class="sub-h">' + esc(txt("Applications awaiting your review", "Candidaturas pendientes de tu revisión")) + ' (' + pending.length + ')</h3>';
    h += pending.length ? '<ul style="list-style:none;padding:0">' + pending.map(reviewCard).join("") + '</ul>'
      : '<p class="muted small">' + esc(txt("Nothing waiting. Prepared forms appear here; nothing is sent until you do it.", "Nada pendiente. Los formularios preparados aparecen aquí; no se envía nada hasta que lo hagas tú.")) + '</p>';
    return h + '</section>';
  }

  function scheduleCard() {
    if (!window.HireframeCtx || !window.HireframeCtx.hasToken()) return "";
    if (!S.loaded) { load(); return ""; }
    var s = (S.status && S.status.schedule) || null;
    if (!s) return "";
    var on = s.active;
    var h = '<section class="card c12"><div class="card-head"><h2>' + esc(txt("Daily schedule (operating system)", "Programación diaria (sistema operativo)")) + '</h2><p><span class="tag ' + (on ? "calm" : "caution") + '">' +
      esc(on ? txt("Active, confirmed", "Activa, confirmada") : txt("Not active", "No activa")) + '</span></p></div>';
    h += '<p class="muted small">' + esc(txt("Runs exactly `hireframe daily --engine` for this workspace, even when the app is closed. It skips if today already ran, never overlaps a run in progress, and waits when there is no network.",
      "Ejecuta exactamente `hireframe daily --engine` para este espacio, aunque la app esté cerrada. Se salta si hoy ya se ejecutó, nunca se solapa y espera si no hay red.")) + '</p>';
    h += '<div class="st-kv"><span>' + esc(txt("Scheduler", "Programador")) + '</span><span>' + esc(s.backend) + (s.confirmed_by ? ' · ' + esc(s.confirmed_by) : "") + '</span></div>';
    h += '<div class="st-kv"><span>' + esc(txt("Workspace", "Espacio")) + '</span><span><code>' + esc(s.workspace) + '</code></span></div>';
    h += '<div class="st-kv"><span>' + esc(txt("Next run", "Próxima ejecución")) + '</span><span>' + esc(on ? (s.next_run || "-") : "-") + (on && s.next_run_source ? ' <span class="muted small">(' + esc(s.next_run_source) + ')</span>' : "") + '</span></div>';
    if (s.last_event) h += '<div class="st-kv"><span>' + esc(txt("Last scheduled event", "Último evento programado")) + '</span><span>' + when(s.last_event.at) + ' · ' + esc(s.last_event.event) + ' · ' + esc(s.last_event.detail) + '</span></div>';
    h += '<div class="st-kv"><span>' + esc(txt("Log", "Registro")) + '</span><span><code>' + esc(s.log_path) + '</code></span></div>';
    if ((s.diagnostics || []).length) h += '<div class="callout caution"><ul>' + s.diagnostics.map(function (d) { return '<li>' + esc(d) + '</li>'; }).join("") + '</ul></div>';
    h += '<div class="st-form"><div class="grid"><label><span>' + esc(txt("Time", "Hora")) + '</span><input id="engSchedTime" type="time" value="' + esc(S.sched.time || "08:30") + '"></label>' +
      '<label><span>' + esc(txt("Frequency", "Frecuencia")) + '</span><select id="engSchedFreq"><option value="daily"' + (S.sched.freq !== "weekdays" ? " selected" : "") + '>' + esc(txt("Every day", "Cada día")) + '</option><option value="weekdays"' + (S.sched.freq === "weekdays" ? " selected" : "") + '>' + esc(txt("Weekdays", "Laborables")) + '</option></select></label></div>' +
      '<div class="fu-actions"><button type="button" class="btn accent" data-act="eng-sched-install">' + esc(on ? txt("Update schedule", "Actualizar programación") : txt("Enable schedule", "Activar programación")) + '</button>' +
      (s.installed || s.enabled ? '<button type="button" class="btn ghost" data-act="eng-sched-remove">' + esc(txt("Disable schedule", "Desactivar programación")) + '</button>' : "") + '</div></div></section>';
    return h;
  }

  function handleAction(act, el) {
    function done(p) { return p.then(function () { S.busy = false; return load(); }).catch(function (e) { S.busy = false; S.err = (e && e.message) || "Error"; rerender(); }); }
    if (act === "eng-run" || act === "eng-run-forms") {
      S.busy = true; S.err = "";
      done(post("engine/run", { prepare_forms: act === "eng-run-forms" })); return true;
    }
    if (act === "eng-resume") { S.busy = true; S.err = ""; done(post("engine/resume", {})); return true; }
    if (act === "eng-review") {
      var key = el.dataset.do + ":" + el.dataset.id;
      if (S.confirming !== key) { S.confirming = key; rerender(); return true; }
      S.confirming = "";
      done(post("review/" + encodeURIComponent(el.dataset.id) + "/" + el.dataset.do, { actor: "user", confirm: true })); return true;
    }
    if (act === "eng-sched-install" || act === "eng-sched-remove") {
      var t = document.getElementById("engSchedTime"), f = document.getElementById("engSchedFreq");
      if (t) S.sched.time = t.value; if (f) S.sched.freq = f.value;
      var body = act === "eng-sched-remove" ? { action: "remove" } : { time: S.sched.time, frequency: S.sched.freq };
      done(post("schedule", body).then(function (r) {
        if (r && r.error) throw new Error(r.error);
        if (window.HireframeCtx.toast) window.HireframeCtx.toast(r.active ? txt("Schedule confirmed by the system.", "Programación confirmada por el sistema.") : txt("Schedule is NOT active. See the diagnostics.", "La programación NO está activa. Mira el diagnóstico."));
      })); return true;
    }
    return false;
  }

  window.HireframeEngine = { card: card, scheduleCard: scheduleCard, handleAction: handleAction, reload: load };
})();
