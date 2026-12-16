/* Hireframe 2.0 Recipe Catalogue & Guided Execution Runner */
(function () {
  "use strict";

  var cache = { phases: null, recipes: null, providers: null };
  var currentAbort = null;
  var activeTaskPoll = null;
  var activeState = {
    recipe: null,
    prefill: {},
    providerId: "auto",
    running: false,
    taskId: null,
    result: null,
    propDecisions: {},
    editedProps: {},
    ctx: null
  };

  var FALLBACK_PHASES = [
    { id: "discover", title: { en: "Discover", es: "Descubrir" } },
    { id: "prepare", title: { en: "Prepare", es: "Preparar" } },
    { id: "manage", title: { en: "Manage", es: "Gestionar" } },
    { id: "interview", title: { en: "Prepare for interviews", es: "Preparar entrevistas" } },
    { id: "improve", title: { en: "Improve", es: "Mejorar" } }
  ];

  var SPECIALIST_NAMES = {
    scout: "Scout",
    milo: "Milo",
    iris: "Iris",
    echo: "Echo",
    piper: "Piper"
  };

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function lang() {
    return (activeState.ctx && activeState.ctx.lang) || document.documentElement.lang || "en";
  }

  function tObj(obj) {
    if (!obj) return "";
    if (typeof obj === "string") return obj;
    var l = lang() === "es" ? "es" : "en";
    return obj[l] || obj.en || "";
  }

  function txt(en, es) {
    return lang() === "es" ? es : en;
  }

  function ensureLoaded(ctx) {
    if (ctx) activeState.ctx = ctx;
    if (cache.recipes) return Promise.resolve(cache);
    if (!ctx || !ctx.srvApi || !ctx.hasServer) {
      cache = { phases: FALLBACK_PHASES, recipes: [], providers: { providers: [] } };
      return Promise.resolve(cache);
    }
    return ctx.srvApi("recipes")
      .then(function (r) { return r.json(); })
      .then(function (j) {
        cache = {
          phases: j.phases || FALLBACK_PHASES,
          recipes: j.recipes || [],
          providers: j.providers || { providers: [] }
        };
        return cache;
      })
      .catch(function () {
        cache = { phases: FALLBACK_PHASES, recipes: [], providers: { providers: [] } };
        return cache;
      });
  }

  function getRecipes(specialistFilter) {
    var list = cache.recipes || [];
    if (!specialistFilter) return list;
    return list.filter(function (r) { return r.specialist === specialistFilter; });
  }

  function renderCard(r) {
    var sp = SPECIALIST_NAMES[r.specialist] || r.specialist;
    var modeLbl = r.execution_mode === "deterministic"
      ? txt("Local rules", "Reglas locales")
      : r.execution_mode === "ai"
        ? txt("AI assisted", "Asistido por IA")
        : txt("Local + AI", "Local + IA");
    var revLbl = r.requires_review
      ? txt("Review required", "Requiere revisión")
      : txt("Read-only", "Solo lectura");
    return '<article class="recipe-card">' +
      '<div>' +
        '<div class="recipe-card-meta">' +
          '<span class="tag accent">' + esc(sp) + '</span>' +
          '<span>' + esc(modeLbl) + ' · ' + esc(revLbl) + '</span>' +
        '</div>' +
        '<h3 style="margin-top:8px">' + esc(tObj(r.title)) + '</h3>' +
        '<p style="margin-top:4px">' + esc(tObj(r.summary)) + '</p>' +
      '</div>' +
      '<div>' +
        '<button type="button" class="btn sm ghost" data-act="recipe-open" data-recipe="' + esc(r.id) + '">' +
          esc(txt("Start activity", "Iniciar actividad")) +
        '</button>' +
      '</div>' +
    '</article>';
  }

  function renderCatalogue(opts) {
    opts = opts || {};
    var list = getRecipes(opts.specialist);
    if (!list.length) {
      return '<p class="muted">' + esc(txt("Activities load when connected to your local Hireframe server.", "Las actividades se cargan al conectar con tu servidor local de Hireframe.")) + '</p>';
    }
    if (opts.flat || opts.specialist) {
      return '<div class="recipe-grid">' + list.map(renderCard).join("") + '</div>';
    }
    var phases = cache.phases || FALLBACK_PHASES;
    return phases.map(function (ph) {
      var items = list.filter(function (r) { return r.phase === ph.id; });
      if (!items.length) return "";
      return '<section class="recipe-phase">' +
        '<h3 class="recipe-phase-h">' + esc(tObj(ph.title)) + '</h3>' +
        '<div class="recipe-grid">' + items.map(renderCard).join("") + '</div>' +
      '</section>';
    }).join("");
  }

  function renderDialogBody() {
    var body = document.getElementById("recipeBody");
    var dlg = document.getElementById("recipeDialog");
    if (!body || !dlg) return;
    var r = activeState.recipe;
    if (!r) return;

    var sp = SPECIALIST_NAMES[r.specialist] || r.specialist;
    var rows = (activeState.ctx && activeState.ctx.rows) || [];
    var provList = (cache.providers && cache.providers.providers) || [];
    var availableProvs = provList.filter(function (p) {
      return !p.status_honest || p.status_honest.available;
    });

    var h = '<div class="recipe-runner">';
    h += '<div class="recipe-runner-head">';
    h += '<div><span class="tag accent">' + esc(sp) + '</span> <span class="tag">' + esc(r.requires_review ? txt("Review before saving", "Revisión antes de guardar") : txt("Read-only analysis", "Análisis de solo lectura")) + '</span>';
    h += '<h2 id="recTitle" style="margin-top:8px">' + esc(tObj(r.title)) + '</h2>';
    h += '<p class="muted" style="margin-top:4px">' + esc(tObj(r.summary)) + '</p></div>';
    h += '<button type="button" class="btn sm ghost" id="recCloseBtn">' + esc(txt("Close", "Cerrar")) + '</button>';
    h += '</div>';

    h += '<p class="muted" style="font-size:13px"><strong>' + esc(txt("When to use:", "Cuándo usarlo:")) + '</strong> ' + esc(tObj(r.when_to_use)) + ' · <strong>' + esc(txt("Output:", "Resultado:")) + '</strong> ' + esc(tObj(r.expected_output)) + '</p>';

    // Inputs form
    h += '<div class="recipe-runner-body" id="recInputs">';
    (r.inputs || []).forEach(function (inp) {
      var val = activeState.prefill[inp.name];
      if (inp.type === "opportunity") {
        var preOpp = activeState.prefill.opportunity || {};
        var preKey = preOpp.company ? (preOpp.company + "||" + (preOpp.role || "")) : "";
        h += '<div class="recipe-field"><label for="rec-inp-' + esc(inp.name) + '">' + esc(tObj(inp.label)) + '</label>';
        h += '<select id="rec-inp-' + esc(inp.name) + '" data-rec-input="' + esc(inp.name) + '" data-rec-type="opportunity">';
        h += '<option value="">' + esc(txt("Choose an opportunity…", "Elige una oportunidad…")) + '</option>';
        rows.forEach(function (row, idx) {
          var key = row.company + "||" + (row.role || "");
          var isPre = !!(preKey && key === preKey);
          if (!isPre && window.HireframeEligibility && !window.HireframeEligibility.isEligibleForRecipeSelector(row, r.id, { neverApply: activeState.ctx && activeState.ctx.neverApply })) {
            return;
          }
          var sel = isPre ? " selected" : "";
          h += '<option value="' + idx + '"' + sel + '>' + esc(row.company + " · " + row.role + " (" + (row.stateText || row.status || "") + ")") + '</option>';
        });
        h += '</select></div>';
      } else if (inp.type === "textarea") {
        h += '<div class="recipe-field"><label for="rec-inp-' + esc(inp.name) + '">' + esc(tObj(inp.label)) + '</label>';
        h += '<textarea id="rec-inp-' + esc(inp.name) + '" data-rec-input="' + esc(inp.name) + '" rows="4">' + esc(val || "") + '</textarea></div>';
      } else if (inp.type === "select") {
        h += '<div class="recipe-field"><label for="rec-inp-' + esc(inp.name) + '">' + esc(tObj(inp.label)) + '</label>';
        h += '<select id="rec-inp-' + esc(inp.name) + '" data-rec-input="' + esc(inp.name) + '">';
        (inp.options || []).forEach(function (opt) {
          h += '<option value="' + esc(opt) + '"' + (val === opt ? " selected" : "") + '>' + esc(opt) + '</option>';
        });
        h += '</select></div>';
      } else {
        h += '<div class="recipe-field"><label for="rec-inp-' + esc(inp.name) + '">' + esc(tObj(inp.label)) + '</label>';
        h += '<input id="rec-inp-' + esc(inp.name) + '" type="' + esc(inp.type === "url" ? "url" : "text") + '" data-rec-input="' + esc(inp.name) + '" value="' + esc(val || "") + '"></div>';
      }
    });

    if (r.execution_mode !== "deterministic") {
      var selProv = activeState.providerId || "auto";
      h += '<div class="recipe-field"><label for="recProvider">' + esc(txt("Execution provider", "Proveedor de ejecución")) + '</label>';
      h += '<select id="recProvider">';
      h += '<option value="auto"' + (selProv === "auto" ? " selected" : "") + '>' + esc(txt("Auto (follow Usage Level & routing)", "Auto (según nivel de uso y enrutado)")) + '</option>';
      h += '<option value="deterministic"' + (selProv === "deterministic" ? " selected" : "") + '>' + esc(txt("Local deterministic rules (no AI call)", "Reglas locales deterministas (sin llamada IA)")) + '</option>';
      availableProvs.forEach(function (p) {
        var st = p.status_honest && p.status_honest.working ? txt("working", "funciona") : txt("available", "disponible");
        h += '<option value="' + esc(p.id) + '"' + (selProv === p.id ? " selected" : "") + '>' + esc(p.name + (p.model ? " · " + p.model : "") + " (" + st + ")") + '</option>';
      });
      h += '</select></div>';
    }

    h += '<div class="row-actions" style="margin-top:8px">';
    if (activeState.running) {
      h += '<span class="status-pill is-working">' + esc(txt("Running…", "Ejecutando…")) + '</span>';
      h += '<button type="button" class="btn sm caution" id="recCancelBtn">' + esc(txt("Cancel", "Cancelar")) + '</button>';
    } else {
      h += '<button type="button" class="btn accent" id="recRunBtn">' + esc(txt("Run activity", "Ejecutar actividad")) + '</button>';
    }
    h += '</div></div>';

    // Result area
    if (activeState.result) {
      var res = activeState.result;
      h += '<div class="proposal-list" style="border-top:1px solid var(--line);padding-top:16px">';
      if (!res.ok) {
        h += '<div class="callout caution"><i>!</i><p>' + esc(res.error || txt("Execution failed.", "La ejecución falló.")) + '</p></div>';
      } else {
        if (res.mode === "task" && res.task) {
          var tk = res.task;
          var tkCls = tk.status === "running" || tk.status === "queued" ? "is-working" : (tk.status === "paused_for_approval" ? "is-review" : (tk.status === "completed" ? "is-done" : "is-err"));
          var provMeta = [];
          if (tk.provider_name && tk.provider_name !== "none") provMeta.push(tk.provider_name + (tk.model ? " · " + tk.model : ""));
          if (tk.routing_policy) provMeta.push(txt("policy: ", "política: ") + tk.routing_policy + (tk.escalated ? " (" + txt("escalated", "escalado") + ")" : ""));
          var us = tk.usage || {};
          var usageMeta = [];
          if (typeof us.duration_ms === "number") usageMeta.push((us.duration_ms / 1000).toFixed(1) + "s");
          if (us.input_tokens != null || us.output_tokens != null) {
            usageMeta.push(txt("tokens: ", "tokens: ") + (us.input_tokens != null ? us.input_tokens : "?") + " in / " + (us.output_tokens != null ? us.output_tokens : "?") + " out");
          }
          if (us.usage_source) usageMeta.push(txt("usage: ", "uso: ") + us.usage_source);
          h += '<div class="callout info"><i>i</i><div><span class="status-pill ' + tkCls + '">' + esc(tk.status) + '</span> <strong style="margin-left:6px">' + esc(tk.target_label || tk.workflow) + '</strong>' +
            (provMeta.length ? '<p class="muted small" style="margin-top:4px">' + esc(provMeta.join(" · ")) + '</p>' : '') +
            (tk.routing_reason ? '<p class="muted small" style="margin-top:2px">' + esc(tk.routing_reason) + '</p>' : '') +
            (usageMeta.length ? '<p class="muted small" style="margin-top:2px">' + esc(usageMeta.join(" · ")) + '</p>' : '') +
            (tk.summary ? '<p class="muted small" style="margin-top:4px">' + esc(tk.summary) + '</p>' : '') +
            (tk.error ? '<p class="small" style="color:var(--err);margin-top:4px">' + esc(tk.error) + '</p>' : '') +
            (tk.status === "paused_for_approval" ? '<p style="margin-top:6px"><a class="btn sm accent" id="recReviewActivityBtn" href="#activity">' + esc(txt("Review in Activity", "Revisar en Actividad")) + '</a></p>' : '') +
            '</div></div>';
          if (tk.result && typeof tk.result === "object") {
            var tr = tk.result;
            if (tr.summary) {
              h += '<div class="card" style="padding:16px"><strong>' + esc(txt("Result summary", "Resumen del resultado")) + '</strong><p style="margin-top:6px;white-space:pre-wrap">' + esc(tr.summary) + '</p></div>';
            }
            if (Array.isArray(tr.requirements) && tr.requirements.length) {
              h += '<div class="card" style="padding:14px"><strong>' + esc(txt("Key requirements", "Requisitos clave")) + '</strong><ul style="margin:8px 0 0;padding-left:18px">' +
                tr.requirements.map(function (req) { return '<li>' + esc(req) + '</li>'; }).join("") + '</ul></div>';
            }
            if (Array.isArray(tr.missing_info) && tr.missing_info.length) {
              h += '<div class="card" style="padding:14px"><strong>' + esc(txt("Missing / to clarify", "Faltante / por aclarar")) + '</strong><ul style="margin:8px 0 0;padding-left:18px">' +
                tr.missing_info.map(function (mi) { return '<li>' + esc(mi) + '</li>'; }).join("") + '</ul></div>';
            }
            if (tr.notes) {
              h += '<div class="card" style="padding:14px"><strong>' + esc(txt("Notes", "Notas")) + '</strong><p style="margin-top:6px;white-space:pre-wrap">' + esc(tr.notes) + '</p></div>';
            }
            if (tr.draft_file || tr.preview) {
              h += '<div class="card" style="padding:14px"><strong>' + esc(txt("Application draft", "Borrador de solicitud")) + '</strong>' +
                (tr.draft_file ? '<p class="muted small" style="margin-top:4px">' + esc(tr.draft_file) + '</p>' : '') +
                (tr.fact_check_ok === false && Array.isArray(tr.fact_errors) && tr.fact_errors.length ? '<p class="small" style="color:var(--err);margin-top:4px">' + esc(tr.fact_errors.join(" · ")) + '</p>' : '') +
                (tr.message ? '<p class="muted small" style="margin-top:4px">' + esc(tr.message) + '</p>' : '') +
                (tr.preview ? '<pre class="draft-pre" style="margin-top:8px;white-space:pre-wrap">' + esc(tr.preview) + '</pre>' : '') +
                '</div>';
            }
          }
        }
        if (res.summary) {
          h += '<div class="card" style="padding:16px"><strong>' + esc(txt("Summary", "Resumen")) + '</strong><p style="margin-top:6px;white-space:pre-wrap">' + esc(res.summary) + '</p></div>';
        }
        if (res.findings) {
          ["mandatory", "recommended", "optional"].forEach(function (lvl) {
            var arr = res.findings[lvl] || [];
            if (!arr.length) return;
            h += '<div class="card" style="padding:14px"><span class="tag ' + (lvl === "mandatory" ? "caution" : lvl === "recommended" ? "accent" : "") + '">' + esc(lvl) + '</span><ul style="margin:8px 0 0;padding-left:18px">' +
              arr.map(function (f) { return '<li>' + esc(f) + '</li>'; }).join("") + '</ul></div>';
          });
        }
        if (Array.isArray(res.talking_points) && res.talking_points.length) {
          h += '<div class="card" style="padding:14px"><strong>' + esc(txt("Grounded talking points", "Puntos clave verificados")) + '</strong><ul style="margin:8px 0 0;padding-left:18px">' +
            res.talking_points.map(function (tp) { return '<li>' + esc(tp) + '</li>'; }).join("") + '</ul></div>';
        }
        if (Array.isArray(res.case_studies) && res.case_studies.length) {
          h += '<div class="card" style="padding:14px"><strong>' + esc(txt("Ranked portfolio case studies", "Casos de portafolio ordenados")) + '</strong><ul style="margin:8px 0 0;padding-left:18px">' +
            res.case_studies.map(function (cs) { return '<li><strong>' + esc(cs.title) + '</strong>' + (cs.claim ? ' — ' + esc(cs.claim) : '') + '</li>'; }).join("") + '</ul></div>';
        }
        var props = res.proposals || [];
        if (props.length) {
          h += '<h3>' + esc(txt("Proposed changes (review before saving)", "Cambios propuestos (revisa antes de guardar)")) + '</h3>';
          var accCount = 0;
          props.forEach(function (pr) {
            var dec = activeState.propDecisions[pr.id] || "pending";
            if (dec === "accepted") accCount++;
            var isMod = activeState.editedProps[pr.id] != null;
            var stCls = dec === "accepted" ? "is-done" : (dec === "rejected" ? "is-err" : "is-waiting");
            var stTxt = dec === "accepted"
              ? (isMod ? txt("Accepted (modified)", "Aceptado (modificado)") : txt("Accepted", "Aceptado"))
              : dec === "rejected"
                ? txt("Rejected", "Rechazado")
                : (isMod ? txt("Modified · pending", "Modificado · pendiente") : txt("Pending review", "Pendiente de revisión"));
            h += '<div class="proposal-item">';
            h += '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">' +
              '<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap"><strong>' + esc(pr.title || pr.section || pr.kind) + '</strong>' +
              '<span class="status-pill ' + stCls + '">' + esc(stTxt) + '</span></div>' +
              '<div style="display:flex;gap:6px">' +
                '<button type="button" class="btn sm ' + (dec === "accepted" ? "accent" : "ghost") + '" data-prop-accept="' + esc(pr.id) + '" aria-pressed="' + (dec === "accepted") + '">' + esc(txt("Accept", "Aceptar")) + '</button>' +
                '<button type="button" class="btn sm ' + (dec === "rejected" ? "caution" : "ghost") + '" data-prop-reject="' + esc(pr.id) + '" aria-pressed="' + (dec === "rejected") + '">' + esc(txt("Reject", "Rechazar")) + '</button>' +
              '</div></div>';
            if (pr.rationale || pr.why) h += '<p class="muted" style="font-size:13px">' + esc(pr.rationale || pr.why) + '</p>';
            if (pr.evidence) h += '<p class="muted" style="font-size:12px"><em>"' + esc(pr.evidence) + '"</em></p>';
            if (pr.before || pr.after) {
              var afterObj = Object.assign({}, pr.after || {});
              var hasNotesEdit = pr.after && Object.prototype.hasOwnProperty.call(pr.after, "notes");
              var notesVal = isMod ? activeState.editedProps[pr.id] : (afterObj.notes || "");
              h += '<div class="diff-block"><div class="diff-before"><strong>' + esc(txt("Before", "Antes")) + '</strong>\n' + esc(JSON.stringify(pr.before || {}, null, 2)) + '</div>' +
                '<div class="diff-after"><strong>' + esc(txt("After", "Después")) + '</strong>\n' + esc(JSON.stringify(afterObj, null, 2)) +
                (hasNotesEdit ? '<label style="display:block;margin-top:8px;font-family:var(--sans)">' + esc(txt("Edit proposed note (keeps pending until accepted):", "Editar nota propuesta (queda pendiente hasta aceptar):")) + '<textarea data-prop-edit="' + esc(pr.id) + '" rows="2" style="width:100%;margin-top:4px">' + esc(notesVal) + '</textarea></label>' : '') +
                '</div></div>';
            } else if (pr.original || pr.proposed) {
              h += '<div class="diff-block"><div class="diff-before">' + esc(pr.original || "") + '</div>' +
                '<div class="diff-after"><textarea data-prop-edit="' + esc(pr.id) + '" rows="2" style="width:100%">' + esc(isMod ? activeState.editedProps[pr.id] : (pr.proposed || "")) + '</textarea></div></div>';
            }
            h += '</div>';
          });
          h += '<div class="row-actions"><button type="button" class="btn accent" id="recApplyBtn"' + (accCount === 0 ? " disabled" : "") + '>' + esc(txt("Apply accepted changes (" + accCount + ")", "Aplicar cambios aceptados (" + accCount + ")")) + '</button></div>';
        }
      }
      h += '</div>';
    }

    h += '</div>';
    body.innerHTML = h;

    var closeBtn = document.getElementById("recCloseBtn");
    if (closeBtn) closeBtn.onclick = closeDialog;
    var revActBtn = document.getElementById("recReviewActivityBtn");
    if (revActBtn) revActBtn.onclick = function () { closeDialog(); };
    var provSelEl = document.getElementById("recProvider");
    if (provSelEl) provSelEl.onchange = function () { activeState.providerId = provSelEl.value || "auto"; };
    var runBtn = document.getElementById("recRunBtn");
    if (runBtn) runBtn.onclick = executeActive;
    var cancelBtn = document.getElementById("recCancelBtn");
    if (cancelBtn) cancelBtn.onclick = cancelActive;
    var applyBtn = document.getElementById("recApplyBtn");
    if (applyBtn) applyBtn.onclick = applySelected;

    body.querySelectorAll("[data-prop-accept]").forEach(function (el) {
      el.onclick = function () { activeState.propDecisions[el.dataset.propAccept] = "accepted"; renderDialogBody(); };
    });
    body.querySelectorAll("[data-prop-reject]").forEach(function (el) {
      el.onclick = function () { activeState.propDecisions[el.dataset.propReject] = "rejected"; renderDialogBody(); };
    });
    body.querySelectorAll("[data-prop-edit]").forEach(function (el) {
      el.oninput = function () {
        activeState.editedProps[el.dataset.propEdit] = el.value;
        activeState.propDecisions[el.dataset.propEdit] = "pending";
      };
    });
  }

  function collectParams() {
    var params = {};
    var rows = (activeState.ctx && activeState.ctx.rows) || [];
    document.querySelectorAll("[data-rec-input]").forEach(function (el) {
      var name = el.dataset.recInput;
      if (el.dataset.recType === "opportunity") {
        var idx = el.value === "" ? -1 : parseInt(el.value, 10);
        if (idx >= 0 && rows[idx]) {
          var r = rows[idx];
          params.opportunity = {
            company: r.company,
            role: r.role,
            url: (r.raw && r.raw.url) || r.url || "",
            notes: r.notes || "",
            cv_version: (r.raw && r.raw.cv_version) || r.cv_version || "",
            portfolio_lead: (r.raw && r.raw.portfolio_lead) || r.portfolio_lead || "",
            date_applied: (r.raw && r.raw.date_applied) || ""
          };
        }
      } else {
        params[name] = el.value;
      }
    });
    return params;
  }

  function startTaskPolling(taskId) {
    if (activeTaskPoll) { clearInterval(activeTaskPoll); activeTaskPoll = null; }
    var ctx = activeState.ctx;
    if (!ctx || !ctx.srvApi || !taskId) return;
    activeTaskPoll = setInterval(function () {
      ctx.srvApi("tasks/" + encodeURIComponent(taskId))
        .then(function (r) { return r.json(); })
        .then(function (tk) {
          if (!activeState.result) activeState.result = { ok: true, mode: "task", task: tk };
          else activeState.result.task = tk;
          var done = tk.status !== "running" && tk.status !== "queued";
          if (done) {
            clearInterval(activeTaskPoll);
            activeTaskPoll = null;
            activeState.running = false;
            if (ctx.onApplied) ctx.onApplied();
          }
          renderDialogBody();
        })
        .catch(function () {
          clearInterval(activeTaskPoll);
          activeTaskPoll = null;
          activeState.running = false;
          renderDialogBody();
        });
    }, 1500);
  }

  function executeActive() {
    var ctx = activeState.ctx;
    if (!ctx || !ctx.srvApi || !ctx.hasServer) {
      activeState.result = { ok: false, error: txt("Connect to the local Hireframe server to run activities.", "Conecta con el servidor local de Hireframe para ejecutar actividades.") };
      renderDialogBody();
      return;
    }
    var params = collectParams();
    Object.keys(params).forEach(function (k) { activeState.prefill[k] = params[k]; });
    var provEl = document.getElementById("recProvider");
    var providerId = provEl ? provEl.value : (activeState.providerId || "auto");
    activeState.providerId = providerId;

    activeState.running = true;
    activeState.result = null;
    activeState.propDecisions = {};
    activeState.editedProps = {};
    renderDialogBody();

    currentAbort = typeof AbortController !== "undefined" ? new AbortController() : null;
    ctx.srvApi("recipes/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ recipe_id: activeState.recipe.id, params: params, provider_id: providerId }),
      signal: currentAbort ? currentAbort.signal : undefined
    })
      .then(function (r) { return r.json(); })
      .then(function (j) {
        activeState.result = j;
        if (j.mode === "task" && j.task && j.task.id && (j.task.status === "queued" || j.task.status === "running")) {
          activeState.taskId = j.task.id;
          activeState.running = true;
          startTaskPolling(j.task.id);
        } else {
          activeState.running = false;
        }
        renderDialogBody();
      })
      .catch(function (e) {
        activeState.running = false;
        if (e && e.name === "AbortError") {
          activeState.result = { ok: false, error: txt("Cancelled.", "Cancelado.") };
        } else {
          activeState.result = { ok: false, error: (e && e.message) || txt("Request failed.", "La petición falló.") };
        }
        renderDialogBody();
      });
  }

  function cancelActive() {
    if (activeTaskPoll) { clearInterval(activeTaskPoll); activeTaskPoll = null; }
    if (currentAbort) currentAbort.abort();
    if (activeState.taskId && activeState.ctx && activeState.ctx.srvApi) {
      activeState.ctx.srvApi("tasks/cancel", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: activeState.taskId })
      }).catch(function () {});
    }
    if (activeState.result && activeState.result.task) {
      activeState.result.task.status = "cancelled";
      activeState.result.task.summary = txt("Cancelled by user.", "Cancelado por el usuario.");
    } else if (!activeState.result) {
      activeState.result = { ok: false, error: txt("Cancelled.", "Cancelado.") };
    }
    activeState.running = false;
    renderDialogBody();
  }

  function applySelected() {
    var res = activeState.result;
    var ctx = activeState.ctx;
    if (!res || !Array.isArray(res.proposals) || !ctx || !ctx.srvApi) return;
    var chosen = res.proposals
      .filter(function (pr) { return activeState.propDecisions[pr.id] === "accepted"; })
      .map(function (pr) {
        var copy = Object.assign({}, pr);
        if (activeState.editedProps[pr.id] != null) {
          if (copy.after && typeof copy.after === "object") {
            copy.after = Object.assign({}, copy.after, { notes: activeState.editedProps[pr.id] });
          } else {
            copy.proposed = activeState.editedProps[pr.id];
          }
        }
        return copy;
      });
    if (!chosen.length) return;
    ctx.srvApi("recipes/apply", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ recipe_id: activeState.recipe.id, approved_items: chosen })
    })
      .then(function (r) { return r.json(); })
      .then(function (j) {
        if (j.ok) {
          if (ctx.toast) ctx.toast(txt("Applied " + j.applied_count + " change(s).", "Se aplicaron " + j.applied_count + " cambio(s)."));
          closeDialog();
          if (ctx.onApplied) ctx.onApplied();
        }
      });
  }

  function closeDialog() {
    if (activeTaskPoll) { clearInterval(activeTaskPoll); activeTaskPoll = null; }
    var dlg = document.getElementById("recipeDialog");
    if (dlg && dlg.open) dlg.close();
  }

  function open(recipeId, prefill, ctx) {
    ensureLoaded(ctx).then(function () {
      var r = (cache.recipes || []).find(function (x) { return x.id === recipeId; });
      if (!r) {
        if (ctx && ctx.toast) ctx.toast(txt("Activity not available in offline sample mode.", "Actividad no disponible en modo ejemplo sin servidor."));
        return;
      }
      activeState.recipe = r;
      activeState.prefill = prefill || {};
      activeState.providerId = "auto";
      activeState.running = false;
      activeState.result = null;
      activeState.taskId = null;
      renderDialogBody();
      var dlg = document.getElementById("recipeDialog");
      if (dlg && !dlg.open) dlg.showModal();
    });
  }

  window.HireframeRecipes = {
    ensureLoaded: ensureLoaded,
    renderCatalogue: renderCatalogue,
    getRecipes: getRecipes,
    open: open
  };
})();
