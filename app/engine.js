/* Hireframe daily engine panel: status, progress, funnel, review queue, OS schedule.
   Loaded before app.js. Talks to /api/engine/*, /api/review and /api/schedule.
   It only reports what the server says happened. */
(function () {
  "use strict";

  var S = { status: null, review: [], sessions: [], busy: false, err: "", confirming: "", timer: null, loaded: false, sched: { time: "", freq: "" }, prepProvider: "" };
  try { S.prepProvider = (typeof localStorage !== "undefined" && localStorage.getItem("hf.prepProvider")) || ""; } catch (_) {}
  function setProvider(v) {
    S.prepProvider = String(v || "");
    try { if (typeof localStorage !== "undefined") localStorage.setItem("hf.prepProvider", S.prepProvider); } catch (_) {}
  }
  function getProvider() { return S.prepProvider || ""; }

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
      api("review").then(function (r) { return r.json(); }),
      api("agent-sessions").then(function (r) { return r.json(); }).catch(function () { return { sessions: [] }; })
    ]).then(function (res) {
      var wasRunning = !!(S.status && S.status.state === "running");
      S.status = res[0]; S.review = (res[1] && res[1].items) || []; S.sessions = (res[2] && res[2].sessions) || []; S.loaded = true; S.err = "";
      if (wasRunning && S.status && S.status.state !== "running" && window.HireframeCtx && window.HireframeCtx.reloadData) {
        window.HireframeCtx.reloadData();
      }
      if (!S.sched.time && S.status.schedule) { S.sched.time = S.status.schedule.time || "08:30"; S.sched.freq = S.status.schedule.frequency || "daily"; }
    }).catch(function (e) { S.err = (e && e.message) || "Error"; S.loaded = true; }).then(function () {
      clearTimeout(S.timer);
      var hasRunningSess = (S.sessions || []).some(function (s) { return s.status === "running"; });
      if (S.status && S.status.state === "running") S.timer = setTimeout(function () { load().then(rerender); }, 2500);
      else if (hasRunningSess) S.timer = setTimeout(function () { load().then(rerender); }, 3500);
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
    var rLabel = {
      ready_to_review_and_send: txt("Ready to review and send", "Lista para revisar y enviar"),
      partially_completed: txt("Partially completed", "Completada parcialmente"),
      form_found_needs_input: txt("Form found — needs your input", "Formulario encontrado — faltan datos"),
      cv_ready_form_not_opened: txt("CV ready — form not opened", "CV listo — formulario sin abrir"),
      manual_step_required: txt("Manual step required", "Requiere paso manual")
    }[it.readiness || ""] || it.status.replace(/_/g, " ");
    var bm = it.browser_mode === "user_chrome_extension" || it.browser_mode === "claude_in_chrome"
      ? txt("Your Chrome (Extension)", "Tu Chrome (Extensión)")
      : it.browser_mode === "user_chrome_cdp"
        ? txt("Your Chrome (CDP)", "Tu Chrome (CDP)")
        : (it.browser_mode === "hireframe_managed_browser" ? txt("Hireframe browser", "Navegador Hireframe") : "");
    var provTxt = (it.agent_id || it.provider_id || "") + (bm ? " · " + bm : "");
    var h = '<li class="card"><div class="card-head"><h3>' + esc(it.company) + ' · ' + esc(it.role) + (provTxt ? ' <span class="muted small">(' + esc(provTxt) + ')</span>' : '') + '</h3>' +
      '<p><span class="tag ' + tagCls + '">' + esc(rLabel) + '</span></p></div>';
    if (it.handoff) h += '<p><strong>' + esc(txt("Manual handoff", "Hazlo tú")) + ':</strong> ' + esc(it.handoff) + '</p>';
    if ((it.filled || []).length) h += '<p class="small"><strong>' + esc(it.verified ? txt("Verified", "Verificado") : txt("Filled", "Rellenado")) + ':</strong> ' + it.filled.map(function (f) { return esc(f.field) + ' <span class="muted">(' + esc(f.source) + ')</span>'; }).join(", ") + '</p>';
    if ((it.needs_you || []).length) h += '<p class="small"><strong>' + esc(txt("Needs you", "Te toca")) + ':</strong> ' + it.needs_you.map(function (f) { return esc(f.field) + ' <span class="muted">(' + esc(f.reason) + ')</span>'; }).join("; ") + '</p>';
    if ((it.left_blank || []).length) h += '<p class="muted small">' + esc(txt("Left blank", "En blanco")) + ': ' + it.left_blank.map(function (f) { return esc(f.field); }).join(", ") + '</p>';
    if (it.cv) h += '<p class="muted small">CV: <a href="/api/file?name=' + encodeURIComponent(it.cv) + '" target="_blank" rel="noopener noreferrer">' + esc(it.cv) + '</a>' + (it.pdf_valid ? ' <span class="tag calm">' + esc(txt("PDF verified", "PDF verificado")) + '</span>' : '') + '</p>';
    if (it.answers_file) h += '<p class="muted small">' + esc(txt("Answers", "Respuestas")) + ': <a href="/api/file?name=' + encodeURIComponent(it.answers_file) + '" target="_blank" rel="noopener noreferrer">' + esc(it.answers_file) + '</a></p>';
    h += '<p class="fd-actions">';
    if (/^https?:\/\//.test(it.url || "")) h += '<button type="button" class="btn sm accent" data-act="eng-open-browser" data-id="' + esc(id) + '">' + esc(txt("Review and send", "Revisar y enviar")) + '</button> ';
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
    if (act === "eng-adaptive" || act === "eng-adaptive-browser") {
      var actName = act === "eng-adaptive-browser" ? "search_with_browser" : (el.dataset.action || "");
      var srcIds = el.dataset.sourceId ? el.dataset.sourceId.split(",").filter(Boolean) : [];
      S.busy = true; S.err = ""; S.adaptiveNotice = ""; S.adaptiveResult = null;
      if (act === "eng-adaptive-browser") {
        S.adaptiveNotice = txt("Searching in your browser...", "Buscando en tu navegador...");
        rerender();
      }
      done(post("engine/adaptive-search", {
        action: actName,
        source_ids: srcIds,
        authorized: act === "eng-adaptive-browser",
        provider: S.prepProvider || ""
      }).then(function (r) {
        if (r && (r.status === "needs_user_intervention" || r.status === "authentication_required" || r.status === "human_verification_required")) {
          S.adaptiveNotice = r.reason || txt("Complete login or verification in your browser, then retry.", "Completa el acceso o verificación en tu navegador y reintenta.");
          S.adaptiveResult = { status: r.status, tab_id: r.tab_id, browser_mode: r.browser_mode, source: r.source };
        } else if (r && r.status === "timeout") {
          S.adaptiveNotice = txt("Browser search timed out", "La búsqueda en el navegador superó el tiempo límite") + (r.accepted ? (" (" + r.accepted + " " + txt("partial listing(s) saved", "oferta(s) parcial(es) guardada(s)") + ").") : ". ") + txt("You can retry or search another source.", "Puedes reintentar o buscar en otra fuente.");
          S.adaptiveResult = r;
        } else if (r && (r.status === "browser_disconnected" || r.status === "provider_error" || r.status === "search_not_executed")) {
          S.adaptiveNotice = r.reason || txt("Browser connection interrupted. Reconnect and retry, or search another source.", "Conexión del navegador interrumpida. Reconecta y reintenta, o busca en otra fuente.");
          S.adaptiveResult = r;
        } else if (r && (r.status === "completed" || r.status === "no_results")) {
          S.adaptiveNotice = r.status === "no_results" ? txt("Search completed with 0 matching listings.", "Búsqueda completada con 0 ofertas.") : "";
          S.adaptiveResult = r;
        }
      }));
      return true;
    }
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
    if (act === "eng-session-reply") {
      var inp = document.getElementById("engSessReply-" + el.dataset.id);
      var val = inp ? inp.value.trim() : "";
      if (!val) return true;
      S.busy = true;
      done(post("agent-sessions/" + encodeURIComponent(el.dataset.id) + "/reply", { reply: val }));
      return true;
    }
    if (act === "eng-session-cancel") {
      S.busy = true;
      done(post("agent-sessions/" + encodeURIComponent(el.dataset.id) + "/cancel", {}));
      return true;
    }
    if (act === "eng-session-resume") {
      S.busy = true;
      done(post("agent-sessions/" + encodeURIComponent(el.dataset.id) + "/reply", {
        reply: "Human verification completed in Chrome. Continue on the same open tab without opening duplicate tabs."
      }));
      return true;
    }
    if (act === "eng-prepare-opp") {
      var shortlist = (S.status && (S.status.current || S.status.last_run) && (S.status.current || S.status.last_run).shortlist) || [];
      var idx = Number(el.dataset.idx);
      var job = (!isNaN(idx) && shortlist[idx]) ? shortlist[idx] : {};
      var company = el.dataset.company || job.company || "";
      var role = el.dataset.role || job.role || "";
      var url = el.dataset.url || job.url || "";
      var notes = el.dataset.notes || job.match || job.notes || "";
      if (!url) {
        if (window.HireframeCtx && window.HireframeCtx.toast) window.HireframeCtx.toast(txt("This opportunity has no application URL.", "Esta oferta no tiene URL de candidatura."));
        return true;
      }
      var provSel = document.getElementById("engPrepProvider");
      var provider = provSel ? provSel.value : getProvider();
      setProvider(provider);
      S.busy = true; S.err = "";
      done(post("opportunities/prepare-full-application", { company: company, role: role, url: url, notes: notes, provider: provider, async: true }).then(function (r) {
        if (r && r.error) throw new Error(r.error);
        if (window.HireframeCtx && window.HireframeCtx.toast) {
          window.HireframeCtx.toast(r && r.resumed
            ? txt("Resuming existing session on the open browser tab...", "Reanudando sesión existente en la pestaña abierta...")
            : txt("Preparing tailored CV, answers, and filling form...", "Preparando CV, respuestas y rellenando formulario..."));
        }
      }));
      return true;
    }
    if (act === "eng-open-browser") {
      S.busy = true; S.err = "";
      done(post("review/" + encodeURIComponent(el.dataset.id) + "/open-browser", {}).then(function (r) {
        if (r && !r.ok && r.error) throw new Error(r.error);
        if (window.HireframeCtx.toast) window.HireframeCtx.toast(txt("Opened in browser for your review.", "Abierto en el navegador para tu revisión."));
      })); return true;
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

  function actionCentreCard() {
    if (!window.HireframeCtx || !window.HireframeCtx.hasToken()) return "";
    if (!S.loaded) { load(); return '<section class="card c12"><p class="muted">' + esc(txt("Loading application workflow...", "Cargando flujo de candidaturas...")) + '</p></section>'; }
    var st = S.status || {};
    var run = st.current || st.last_run || null;
    var sch = st.schedule || {};
    var f = (run && run.funnel) || {};
    var ready = (S.review || []).filter(function (i) { return i.status === "ready_for_review" || i.status === "approved"; }).length;
    var needsInput = (S.review || []).filter(function (i) { return (i.needs_you || []).length > 0 || !!i.handoff; }).length;
    var submitted = (S.review || []).filter(function (i) { return i.status === "submitted"; }).length;
    var running = st.state === "running";
    var dis = running || S.busy ? " disabled" : "";
    var modeTxt = sch.active
      ? txt("Scheduler active · Next run: ", "Programador activo · Próxima ejecución: ") + esc(sch.next_run || "-")
      : txt("Manual mode · Scheduler is off", "Modo manual · Programador desactivado");
    var nextAct = ready > 0
      ? txt("Review " + ready + " prepared application(s) and send manually.", "Revisa " + ready + " candidatura(s) preparada(s) y envíala(s) manualmente.")
      : needsInput > 0
        ? txt("Complete missing answers on " + needsInput + " application(s).", "Completa los datos pendientes en " + needsInput + " candidatura(s).")
        : txt("Start the workflow to discover, score, and prepare applications.", "Inicia el flujo para descubrir, evaluar y preparar candidaturas.");

    var h = '<section class="card c12 eng-action-centre" aria-label="' + esc(txt("Application workflow", "Flujo de candidaturas")) + '">';
    h += '<div class="card-head"><div><h2>' + esc(txt("Application workflow", "Flujo de candidaturas")) + '</h2><p class="muted small">' + modeTxt + '</p></div>';
    h += '<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">' +
      '<label class="muted small">' + esc(txt("Agent", "Agente")) + ': <select id="engPrepProvider" onchange="window.HireframeEngine&&window.HireframeEngine.setProvider(this.value)" style="font-size:12px;padding:4px 8px">' +
      '<option value=""' + (!S.prepProvider ? ' selected' : '') + '>' + esc(txt("Auto (Claude · User Chrome)", "Auto (Claude · Chrome usuario)")) + '</option>' +
      '<option value="claude"' + (S.prepProvider === "claude" ? ' selected' : '') + '>' + esc(txt("Claude Code (User Chrome)", "Claude Code (Chrome usuario)")) + '</option>' +
      '<option value="codex"' + (S.prepProvider === "codex" ? ' selected' : '') + '>' + esc(txt("Codex CLI (Managed Browser)", "Codex CLI (Navegador Hireframe)")) + '</option>' +
      '</select></label>' +
      '<button type="button" class="btn accent" data-act="eng-run-forms"' + dis + '>' + esc(running ? txt("Workflow running...", "Flujo en marcha...") : txt("Start application workflow", "Iniciar flujo de candidaturas")) + '</button></div></div>';
    if (S.err) h += '<p class="callout warn" style="margin:8px 0"><i>!</i><span>' + esc(S.err) + '</span></p>';
    if (running && run) h += progress(run);
    h += '<div class="kpis">' +
      '<div class="card kpi"><div class="n">' + esc(f.discovered || 0) + '</div><div class="label">' + esc(txt("Found", "Encontradas")) + '</div></div>' +
      '<div class="card kpi"><div class="n">' + esc(f.shortlisted || 0) + '</div><div class="label">' + esc(txt("Worth applying", "Preseleccionadas")) + '</div></div>' +
      '<div class="card kpi"><div class="n">' + esc(ready) + '</div><div class="label">' + esc(txt("Ready to review", "Listas para revisar")) + '</div></div>' +
      '<div class="card kpi"><div class="n">' + esc(needsInput) + '</div><div class="label">' + esc(txt("Needs your input", "Requiere tus datos")) + '</div></div>' +
      '<div class="card kpi"><div class="n">' + esc(submitted) + '</div><div class="label">' + esc(txt("Submitted", "Enviadas")) + '</div></div>' +
      '</div>';
    h += '<p class="callout info"><i>→</i><span><strong>' + esc(txt("Next action", "Siguiente paso")) + ':</strong> ' + esc(nextAct) + '</span></p>';
    var adp = st.adaptive || null;
    if (adp && (adp.sources || []).length) {
      var adpSum = txt(adp.summary || "", adp.summary_es || adp.summary || "");
      h += '<div style="margin-top:10px;padding:10px 12px;border:1px solid var(--line);border-radius:8px">';
      h += '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">' +
        '<strong>' + esc(txt("Search coverage & sources", "Cobertura de búsqueda y fuentes")) + '</strong>' +
        '<span class="tag ' + (adp.coverage === "sufficient" ? "calm" : "caution") + '">' + esc(adp.coverage || "incomplete") + '</span></div>';
      if (adp.coverage !== "sufficient" && adpSum) {
        h += '<p class="muted small" style="margin:6px 0">' + esc(adpSum) + '</p>';
      }
      if (S.adaptiveNotice) {
        h += '<p class="callout warn" style="margin:6px 0"><i>!</i><span>' + esc(S.adaptiveNotice) + '</span></p>';
      }
      if (S.adaptiveResult && S.adaptiveResult.status === "completed" && S.adaptiveResult.listings_extracted !== undefined) {
        var ar = S.adaptiveResult;
        h += '<p class="callout info" style="margin:6px 0"><i>✓</i><span>' + esc(txt(
          "Browser search (" + (ar.source || "Browser") + (ar.tab_id ? " · Tab #" + ar.tab_id : "") + "): " +
          (ar.listings_observed || 0) + " observed, " + (ar.listings_extracted || 0) + " extracted, " +
          (ar.accepted || 0) + " added to shortlist, " + (ar.duplicates || 0) + " duplicate(s).",
          "Búsqueda en navegador (" + (ar.source || "Navegador") + (ar.tab_id ? " · Pestaña #" + ar.tab_id : "") + "): " +
          (ar.listings_observed || 0) + " vistas, " + (ar.listings_extracted || 0) + " extraídas, " +
          (ar.accepted || 0) + " añadidas, " + (ar.duplicates || 0) + " duplicada(s)."
        )) + '</span></p>';
      }
      h += '<div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px">';
      (adp.sources || []).slice(0, 6).forEach(function (src) {
        var outLbl = src.outcome === "source_unavailable" ? txt("Unavailable", "No disponible")
          : src.outcome === "zero_results" ? txt("Zero results", "Sin resultados")
          : src.outcome === "filtered_out" ? txt("Filtered out", "Filtradas")
          : src.outcome === "requires_browser" ? txt("Requires browser", "Requiere navegador")
          : src.outcome === "standby" ? txt("Available", "Disponible")
          : src.outcome === "ok_with_matches" ? txt("Matched", "Con resultados")
          : src.outcome;
        h += '<span class="tag" title="' + esc(src.reason || "") + '">' + esc(src.name + ": " + outLbl) + '</span>';
      });
      h += '</div>';
      if (adp.coverage !== "sufficient" && (adp.actions || []).length) {
        h += '<div class="fd-actions" style="margin-top:8px">';
        (adp.actions || []).forEach(function (a) {
          var lbl = txt(a.label || a.action, a.label_es || a.label || a.action);
          if (a.action === "search_with_browser") {
            h += '<button type="button" class="btn sm ghost" data-act="eng-adaptive-browser" data-source-id="' + esc((a.source_ids || []).join(",")) + '"' + dis + '>' + esc(lbl) + '</button> ';
          } else if (a.action === "retry_unavailable" || a.action === "expand_public_sources") {
            h += '<button type="button" class="btn sm accent" data-act="eng-adaptive" data-action="' + esc(a.action) + '" data-source-id="' + esc((a.source_ids || []).join(",")) + '"' + dis + '>' + esc(lbl) + '</button> ';
          }
        });
        h += '</div>';
      }
      h += '</div>';
    }
    var shortlist = (run && run.shortlist) || [];
    if (shortlist.length) {
      h += '<div style="margin-top:12px"><h4>' + esc(txt("Discovered & worth applying", "Descubiertas y preseleccionadas")) + '</h4><ul style="list-style:none;margin:6px 0 0;padding:0">';
      shortlist.slice(0, 5).forEach(function (j, idx) {
        var jUrl = j.url || "";
        var rev = findReviewItem(j.company, j.role, jUrl);
        var sess = (S.sessions || []).slice().reverse().find(function (s) {
          var m = s.metadata || {};
          return (jUrl && m.url === jUrl) || (String(m.company || "").toLowerCase() === String(j.company || "").toLowerCase() && String(m.role || "").toLowerCase() === String(j.role || "").toLowerCase());
        });
        var stTag = rev ? '<span class="tag calm">' + esc(rev.status.replace(/_/g, " ")) + '</span>'
          : (sess ? '<span class="tag ' + (sess.status === "waiting_user" ? "caution" : "accent") + '">' + esc((sess.phase || sess.status).replace(/_/g, " ")) + '</span>' : "");
        h += '<li style="display:flex;justify-content:space-between;align-items:center;gap:12px;padding:8px 0;border-bottom:1px solid var(--line)">' +
          '<div><strong>' + esc(j.company) + ' · ' + esc(j.role) + '</strong> <span class="tag accent">' + esc(j.score != null ? j.score : "—") + '</span> ' + stTag +
          '<br><span class="muted small">' + esc(j.source || "") + (j.gate_result ? " · " + esc(j.gate_result) : "") + '</span></div>' +
          '<div class="fd-actions" style="margin:0">' +
          (jUrl && j.readiness !== "needs_url" && (!rev || rev.status !== "submitted")
            ? (sess && sess.status === "running"
                ? '<button type="button" class="btn sm ghost" disabled>' + esc(txt("In progress...", "En curso...")) + '</button> '
                : '<button type="button" class="btn sm accent" data-act="eng-prepare-opp" data-idx="' + idx + '" data-company="' + esc(j.company || "") + '" data-role="' + esc(j.role || "") + '" data-url="' + esc(jUrl) + '">' +
                  esc(sess && (sess.status === "waiting_user" || sess.status === "failed") ? txt("Resume preparation", "Reanudar preparación") : txt("Prepare & fill", "Preparar y rellenar")) + '</button> ')
            : "") +
          (rev && rev.status !== "submitted"
            ? '<button type="button" class="btn sm ghost" data-act="eng-open-browser" data-id="' + esc(rev.id) + '">' + esc(txt("Review and send", "Revisar y enviar")) + '</button> '
            : "") +
          (/^https?:\/\//.test(jUrl)
            ? '<a class="btn sm ghost" href="' + esc(jUrl) + '" target="_blank" rel="noopener noreferrer">' + esc(txt("Open form", "Abrir")) + '</a>'
            : "") +
          '</div></li>';
      });
      h += '</ul></div>';
    }
    if (run && (run.needs_url || []).length) {
      h += '<details style="margin-top:8px"><summary class="muted small">' + esc(txt(
        run.needs_url.length + " matching opportunity(ies) need an original URL before Prepare & fill",
        run.needs_url.length + " oferta(s) compatible(s) necesitan URL original antes de Preparar y rellenar"
      )) + '</summary><ul style="margin:6px 0 0;padding-left:18px">' + run.needs_url.slice(0, 10).map(function (nu) {
        return '<li class="muted small">' + esc((nu.company || "") + " · " + (nu.role || "")) + ' — ' + esc(nu.reason || "Needs URL") + '</li>';
      }).join("") + '</ul></details>';
    }
    if (run && (run.rejected || []).length) {
      h += '<details style="margin-top:8px"><summary class="muted small">' + esc(txt(
        run.rejected.length + " discovered opportunity(ies) below fit threshold",
        run.rejected.length + " oferta(s) descubierta(s) por debajo del umbral"
      )) + '</summary><ul style="margin:6px 0 0;padding-left:18px">' + run.rejected.slice(0, 10).map(function (rj) {
        return '<li class="muted small">' + esc((rj.company || "") + " · " + (rj.role || "")) + ' — ' + esc(rj.reason || "") +
          (/^https?:\/\//.test(rj.url || "") ? ' <a href="' + esc(rj.url) + '" target="_blank" rel="noopener noreferrer">' + esc(txt("Open", "Abrir")) + '</a>' : '') + '</li>';
      }).join("") + '</ul></details>';
    }
    var revIds = {};
    (S.review || []).forEach(function (i) { if (i.status !== "submitted" && i.status !== "dismissed" && i.id) revIds[i.id] = true; });
    var activeSess = (S.sessions || []).filter(function (s) {
      if (s.status === "cancelled") return false;
      if (s.status === "completed" && s.review_id && revIds[s.review_id]) return false;
      return true;
    }).slice(-3);
    if (activeSess.length) {
      h += '<div style="margin-top:12px"><h4>' + esc(txt("Preparation sessions", "Sesiones de preparación")) + '</h4><ul style="list-style:none;padding:0;margin:6px 0 0">' + activeSess.map(sessionCard).join("") + '</ul></div>';
    }
    var readyItems = (S.review || []).filter(function (i) { return i.status !== "submitted" && i.status !== "dismissed"; }).slice(0, 3);
    if (readyItems.length) {
      h += '<div style="margin-top:12px"><h4>' + esc(txt("Ready for your review", "Listas para tu revisión")) + '</h4><ul style="list-style:none;padding:0;margin:6px 0 0">' + readyItems.map(reviewCard).join("") + '</ul></div>';
    }
    h += '</section>';
    return h;
  }

  function schedulerSummaryCard() {
    if (!window.HireframeCtx || !window.HireframeCtx.hasToken()) return "";
    if (!S.loaded) { load(); return ""; }
    var st = S.status || {};
    var sch = st.schedule || {};
    var run = st.current || st.last_run || null;
    var on = !!sch.active;
    var dis = st.state === "running" || S.busy ? " disabled" : "";
    var h = '<section class="card eng-sched-summary" aria-label="' + esc(txt("Scheduler", "Programador")) + '">';
    h += '<div class="card-head"><h3>' + esc(txt("Scheduler", "Programador")) + '</h3><span class="tag ' + (on ? "calm" : "") + '">' + esc(on ? txt("Enabled", "Activo") : txt("Paused", "Pausado")) + '</span></div>';
    h += '<div class="st-kv"><span>' + esc(txt("Next run", "Próxima ejecución")) + '</span><span>' + esc(on ? (sch.next_run || "-") : txt("Not scheduled", "Sin programar")) + '</span></div>';
    if (run) h += '<div class="st-kv"><span>' + esc(txt("Last run", "Última ejecución")) + '</span><span>' + when(run.created_at) + ' · ' + esc((run.outcome || run.status || "").replace(/_/g, " ")) + '</span></div>';
    if (run && run.error) h += '<p class="callout caution" style="margin-top:8px">' + esc(run.error) + '</p>';
    h += '<p class="fd-actions"><button type="button" class="btn sm accent" data-act="eng-run-forms"' + dis + '>' + esc(txt("Run now", "Ejecutar ahora")) + '</button> ' +
      '<a class="btn sm ghost" href="#settings">' + esc(txt("Configure schedule", "Configurar horario")) + '</a></p>';
    h += '</section>';
    return h;
  }

  function sessionCard(s) {
    var phaseKey = s.phase || s.status;
    var stCls = (s.status === "waiting_user" || phaseKey === "human_verification_required") ? "caution" : (s.status === "completed" ? "calm" : "");
    var stLabel = {
      generating_cv: txt("Preparing CV", "Preparando CV"),
      validating_docs: txt("Preparing CV", "Preparando CV"),
      drafting_answers: txt("Preparing answers", "Preparando respuestas"),
      connecting_browser: txt("Reconnecting to browser", "Conectando al navegador"),
      inspecting_tabs: txt("Finding application form", "Buscando formulario"),
      locating_application_form: txt("Finding application form", "Buscando formulario"),
      human_verification_required: txt("Waiting for browser verification", "Esperando verificación en navegador"),
      waiting_browser: txt("Reconnecting to browser", "Conectando al navegador"),
      filling_form: txt("Filling application", "Rellenando candidatura"),
      verifying: txt("Verifying application", "Verificando candidatura"),
      running: txt("Preparing", "Preparando"),
      waiting_user: txt("Waiting for your information", "Esperando tu información"),
      ready_for_review: txt("Ready for review", "Lista para revisar"),
      completed: txt("Ready for review", "Lista para revisar"),
      cancelled: txt("Cancelled", "Cancelada"),
      blocked: txt("Unable to continue", "No se puede continuar"),
      failed: txt("Unable to continue", "No se puede continuar")
    }[phaseKey] || String(phaseKey).replace(/_/g, " ");
    var meta = s.metadata || {};
    var docs = s.documents || {};
    var bc = s.browser_context || {};
    var tabId = bc.attention_tab_id != null ? bc.attention_tab_id : bc.form_tab_id;
    var tabTxt = tabId != null ? (" · Tab #" + tabId) : "";
    var resTxt = (bc.resumed_count && Number(bc.resumed_count) > 0) ? (" · " + txt("Resumed", "Reanudada") + " ×" + bc.resumed_count) : "";
    var docLink = docs.pdf || docs.docx || meta.out_pdf || meta.out_docx || meta.cv || "";
    var ansLink = s.answers_file || meta.answers_file || "";
    var costTxt = (s.cost_usd && Number(s.cost_usd) > 0) ? ' · $' + Number(s.cost_usd).toFixed(3) : "";
    var h = '<li class="card"><div class="card-head"><h4>' + esc(meta.company || s.task_kind) + ' · ' + esc((s.agent_id || s.provider_id || "") + costTxt + tabTxt + resTxt) + '</h4>' +
      '<span class="tag ' + stCls + '">' + esc(stLabel) + '</span></div>';
    if (bc.mode && bc.mode !== "none") {
      var modeLbl = bc.mode === "claude_in_chrome" || bc.mode === "user_chrome_extension"
        ? txt("User Chrome (Extension)", "Chrome del usuario (Extensión)")
        : bc.mode === "user_chrome_cdp"
          ? txt("User Chrome (CDP)", "Chrome del usuario (CDP)")
          : txt("Hireframe Managed Browser", "Navegador gestionado de Hireframe");
      var persLbl = bc.session_lost
        ? '<span class="tag caution">' + esc(txt("Session lost", "Sesión perdida")) + '</span>'
        : '<span class="tag calm">' + esc(txt("Persistent", "Persistente")) + '</span>';
      h += '<p class="muted small">' + esc(txt("Browser", "Navegador")) + ': ' + esc(modeLbl) + ' · ' + persLbl + (tabId != null ? (' · Tab #' + esc(tabId)) : '') + '</p>';
    }
    if (docLink) h += '<p class="muted small">' + esc(txt("Document", "Documento")) + ': <a href="/api/file?name=' + encodeURIComponent(docLink) + '" target="_blank" rel="noopener noreferrer">' + esc(docLink) + '</a></p>';
    if (ansLink) h += '<p class="muted small">' + esc(txt("Answers", "Respuestas")) + ': <a href="/api/file?name=' + encodeURIComponent(ansLink) + '" target="_blank" rel="noopener noreferrer">' + esc(ansLink) + '</a></p>';
    if (phaseKey === "human_verification_required") {
      var hvUrl = bc.attention_url || bc.form_url || meta.url || "";
      h += '<p class="callout caution"><strong>' + esc(txt("Complete verification in Chrome", "Completa la verificación en Chrome")) + (tabId != null ? (" (Tab #" + esc(tabId) + ")") : "") + ':</strong> ' +
        esc(s.pending_question || s.blocked_reason || txt("Complete the security check in your open browser tab, then resume.", "Completa la verificación de seguridad en tu pestaña abierta y reanuda.")) +
        (hvUrl ? ' <span class="muted small">(' + esc(hvUrl) + ')</span>' : '') + '</p>';
      h += '<div class="fd-actions"><button type="button" class="btn sm accent" data-act="eng-session-resume" data-id="' + esc(s.id) + '">' + esc(txt("I completed verification — Resume", "Ya completé la verificación — Reanudar")) + '</button> ' +
        '<button type="button" class="btn sm ghost" data-act="eng-session-cancel" data-id="' + esc(s.id) + '">' + esc(txt("Cancel", "Cancelar")) + '</button></div>';
    } else {
      if (s.blocked_reason) {
        h += '<p class="callout caution">' + esc(s.blocked_reason) + '</p>';
        h += '<div class="fd-actions"><button type="button" class="btn sm accent" data-act="eng-session-resume" data-id="' + esc(s.id) + '">' + esc(txt("Resume / Retry", "Reanudar / Reintentar")) + '</button> ' +
          '<button type="button" class="btn sm ghost" data-act="eng-session-cancel" data-id="' + esc(s.id) + '">' + esc(txt("Cancel", "Cancelar")) + '</button></div>';
      } else if (s.pending_question) {
        h += '<p class="callout info"><strong>' + esc(txt("Question", "Pregunta")) + ':</strong> ' + esc(s.pending_question) + '</p>';
        h += '<div class="fd-actions"><input type="text" id="engSessReply-' + esc(s.id) + '" placeholder="' + esc(txt("Your answer...", "Tu respuesta...")) + '" /> ' +
          '<button type="button" class="btn sm accent" data-act="eng-session-reply" data-id="' + esc(s.id) + '">' + esc(txt("Send reply", "Enviar respuesta")) + '</button> ' +
          '<button type="button" class="btn sm ghost" data-act="eng-session-cancel" data-id="' + esc(s.id) + '">' + esc(txt("Cancel", "Cancelar")) + '</button></div>';
      } else if (s.last_output) {
        var cleanOut = String(s.last_output).replace(/VERIFIED_FORM_FILL:\s*\{[\s\S]*$/m, "").trim();
        if (cleanOut) h += '<p class="muted small">' + esc(cleanOut.slice(0, 180)) + '</p>';
      }
    }
    return h + '</li>';
  }

  function reviewQueueCard() {
    if (!window.HireframeCtx || !window.HireframeCtx.hasToken()) return "";
    if (!S.loaded) { load(); return ""; }
    var items = (S.review || []).filter(function (i) { return i.status !== "submitted" && i.status !== "dismissed"; });
    var activeSess = (S.sessions || []).filter(function (s) { return s.status !== "cancelled"; }).slice(-5);
    var h = '<section class="card eng-review-queue" aria-label="' + esc(txt("Human review queue", "Cola de revisión")) + '">';
    h += '<div class="card-head"><h3>' + esc(txt("Ready for your review", "Listas para tu revisión")) + '</h3><span class="tag ' + (items.length ? "accent" : "") + '">' + items.length + '</span></div>';
    if (activeSess.length) {
      h += '<ul style="list-style:none;padding:0;margin:0 0 10px">' + activeSess.map(sessionCard).join("") + '</ul>';
    }
    if (!items.length) {
      h += '<p class="muted small">' + esc(txt("No applications waiting for review. Start the workflow to prepare new ones.", "No hay candidaturas esperando revisión. Inicia el flujo para preparar nuevas.")) + '</p>';
    } else {
      h += '<ul style="list-style:none;padding:0;margin:0">' + items.slice(0, 8).map(reviewCard).join("") + '</ul>';
    }
    h += '</section>';
    return h;
  }

  function getReviewItems() { return S.review || []; }
  function findReviewItem(company, role, url) {
    var c = String(company || "").trim().toLowerCase(), ro = String(role || "").trim().toLowerCase(), u = String(url || "").trim();
    return (S.review || []).find(function (it) {
      if (u && it.url && it.url === u) return true;
      return String(it.company || "").trim().toLowerCase() === c && String(it.role || "").trim().toLowerCase() === ro;
    }) || null;
  }

  window.HireframeEngine = {
    card: card, scheduleCard: scheduleCard, actionCentreCard: actionCentreCard,
    schedulerSummaryCard: schedulerSummaryCard, reviewQueueCard: reviewQueueCard,
    handleAction: handleAction, reload: load, getReviewItems: getReviewItems, findReviewItem: findReviewItem,
    setProvider: setProvider, getProvider: getProvider
  };
})();
