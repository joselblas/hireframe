/* Hireframe Reception Desk (Nora): natural-language coordinator for Recruitment Office.
   Distributes work across Scout, Milo, Iris, Echo, Piper, and Agent Browser via /api/reception/*. */
(function (root) {
  "use strict";

  var ctx = {
    lang: "en",
    hasServer: false,
    srvApi: null,
    toast: null,
    esc: null,
    onRefresh: null,
    onViewUpdate: null
  };

  var st = {
    loaded: false,
    loading: false,
    submitting: false,
    draftInput: "",
    capabilities: null,
    plans: [],
    activePlanId: "",
    showHistory: false,
    planFirst: false,
    error: ""
  };

  var _pollTimer = null;

  function escHtml(s) {
    if (ctx.esc) return ctx.esc(s);
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function txt(en, es) {
    return ctx.lang === "es" ? es : en;
  }

  function notify(msg) {
    if (ctx.toast) ctx.toast(msg);
  }

  function getActivePlan() {
    if (!st.activePlanId) return st.plans[0] || null;
    return st.plans.find(function (p) { return p.id === st.activePlanId; }) || st.plans[0] || null;
  }

  function getPlan(id) {
    return st.plans.find(function (p) { return p.id === id; }) || null;
  }

  function upsertPlan(plan) {
    if (!plan || !plan.id) return;
    var rest = st.plans.filter(function (p) { return p.id !== plan.id; });
    rest.unshift(plan);
    st.plans = rest.slice(0, 15);
    st.activePlanId = plan.id;
    if (root.HireframeOffice && root.HireframeOffice.notePlan) root.HireframeOffice.notePlan(plan);
  }

  // A plan started from the Home conversation: follow it here, so there is one poller and one source for the office.
  function track(plan) {
    upsertPlan(plan);
    if (ctx.onViewUpdate) ctx.onViewUpdate();
    schedulePoll(true);
  }

  function stopPoll() {
    if (_pollTimer) {
      clearTimeout(_pollTimer);
      _pollTimer = null;
    }
  }

  function schedulePoll(first) {
    stopPoll();
    var pl = getActivePlan();
    if (!pl || pl.status !== "running" || !ctx.hasServer || !ctx.srvApi) return;
    _pollTimer = setTimeout(function () {
      _pollTimer = null;
      ctx.srvApi("reception/plan/" + encodeURIComponent(pl.id))
        .then(function (r) { return r.json(); })
        .then(function (d) {
          upsertPlan(d);
          if (d.status !== "running" && ctx.onRefresh) ctx.onRefresh();
          if (ctx.onViewUpdate) ctx.onViewUpdate();
          schedulePoll();
        })
        .catch(function () {});
    }, first === true ? 300 : 1200);
  }

  function ensureLoaded(nextCtx) {
    if (nextCtx) {
      Object.keys(nextCtx).forEach(function (k) { ctx[k] = nextCtx[k]; });
    }
    if (!ctx.hasServer || !ctx.srvApi || st.loaded || st.loading) return;
    st.loading = true;
    ctx.srvApi("reception/state").then(function (r) { return r.json(); }).then(function (d) {
      st.loading = false;
      st.loaded = true;
      st.capabilities = d.capabilities || null;
      st.plans = Array.isArray(d.plans) ? d.plans : [];
      if (!st.activePlanId && st.plans.length) st.activePlanId = st.plans[0].id;
      if (ctx.onViewUpdate) ctx.onViewUpdate();
      schedulePoll();
    }).catch(function () {
      st.loading = false;
    });
  }

  function ask(message, opts) {
    var msg = String(message || "").trim();
    if (!msg) return;
    if (st.submitting) return; // one request at a time: Enter plus a click must not send it twice
    if (!ctx.hasServer || !ctx.srvApi) {
      notify(txt("Start the local server (`hireframe serve`) to use Reception.", "Inicia el servidor local (`hireframe serve`) para usar Recepción."));
      return;
    }
    st.submitting = true;
    st.error = "";
    st.draftInput = msg;
    var active = getActivePlan();
    var context = Object.assign({}, opts && opts.context ? opts.context : {});
    if (active && active.id) context.parent_plan_id = active.id; // conversation continuity: refine or follow up
    if (ctx.onViewUpdate) ctx.onViewUpdate();
    ctx.srvApi("reception/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: msg,
        lang: ctx.lang,
        auto_execute: !(st.planFirst || (opts && opts.confirmOnly)),
        context: context
      })
    }).then(function (r) { return r.json(); }).then(function (d) {
      st.submitting = false;
      if (d.plan) {
        upsertPlan(d.plan);
        if (d.plan.status !== "clarification_needed") st.draftInput = "";
      }
      if (d.error) st.error = d.error;
      if (ctx.onRefresh) ctx.onRefresh();
      if (ctx.onViewUpdate) ctx.onViewUpdate();
      schedulePoll();
    }).catch(function (e) {
      st.submitting = false;
      st.error = (e && e.message) || "Error";
      notify(st.error);
      if (ctx.onViewUpdate) ctx.onViewUpdate();
    });
  }

  function executeActivePlan() {
    var pl = getActivePlan();
    if (!pl || !ctx.hasServer || !ctx.srvApi) return;
    var enabledIds = [];
    if (typeof document !== "undefined") {
      var boxes = document.querySelectorAll('.rec-step-chk[data-plan="' + pl.id + '"]');
      if (boxes.length) {
        boxes.forEach(function (b) {
          if (b.checked) enabledIds.push(b.getAttribute("data-step"));
        });
      }
    }
    if (!enabledIds.length) {
      (pl.steps || []).forEach(function (s) {
        if (s.enabled !== false && s.status !== "unavailable") enabledIds.push(s.id);
      });
    }
    st.submitting = true;
    st.error = "";
    if (ctx.onViewUpdate) ctx.onViewUpdate();
    ctx.srvApi("reception/execute", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ plan_id: pl.id, enabled_step_ids: enabledIds })
    }).then(function (r) { return r.json(); }).then(function (d) {
      st.submitting = false;
      if (d.plan) upsertPlan(d.plan);
      if (ctx.onRefresh) ctx.onRefresh();
      if (ctx.onViewUpdate) ctx.onViewUpdate();
      schedulePoll();
    }).catch(function (e) {
      st.submitting = false;
      st.error = (e && e.message) || "Error";
      notify(st.error);
      if (ctx.onViewUpdate) ctx.onViewUpdate();
    });
  }

  function cancelActivePlan() {
    var pl = getActivePlan();
    if (!pl || !ctx.hasServer || !ctx.srvApi) return;
    ctx.srvApi("reception/cancel", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ plan_id: pl.id })
    }).then(function (r) { return r.json(); }).then(function (d) {
      if (d.plan) upsertPlan(d.plan);
      stopPoll();
      if (ctx.onRefresh) ctx.onRefresh();
      if (ctx.onViewUpdate) ctx.onViewUpdate();
    }).catch(function (e) { notify((e && e.message) || "Error"); });
  }

  function focusInput() {
    if (typeof document === "undefined") return;
    setTimeout(function () {
      var el = document.getElementById("recInput");
      if (el) el.focus();
    }, 60);
  }

  function syncDraftFromDom() {
    if (typeof document === "undefined") return;
    var el = document.getElementById("recInput");
    if (el) st.draftInput = el.value;
  }

  function isInputFocused() {
    if (typeof document === "undefined") return false;
    var el = document.getElementById("recInput");
    return !!(el && document.activeElement === el);
  }

  // What the person reads. Internal states never reach the screen as-is.
  var PLAN_LABEL = {
    ready: ["Starting", "Empezando", "live"], proposed: ["Plan ready to start", "Plan listo para empezar", "attn-decision"],
    running: ["Working on it", "Trabajando en ello", "live"], waiting_user: ["Needs you", "Te necesita", "attn-decision"],
    completed: ["Done", "Hecho", "calm"], partial_error: ["Done, with problems", "Hecho, con problemas", "attn-err"],
    blocked: ["Could not finish", "No se pudo terminar", "attn-err"], error: ["Could not finish", "No se pudo terminar", "attn-err"],
    cancelled: ["Cancelled", "Cancelado", ""], clarification_needed: ["One question", "Una pregunta", "attn-decision"]
  };
  var STEP_LABEL = {
    pending: ["Queued", "En cola", ""], running: ["Running", "En curso", "live"], completed: ["Done", "Hecho", "calm"],
    waiting_approval: ["Needs you", "Te necesita", "attn-decision"], waiting_user: ["Needs you", "Te necesita", "attn-decision"],
    blocked: ["Not run", "No ejecutado", "attn-err"], error: ["Failed", "Fallido", "attn-err"], fact_check_failed: ["Failed", "Fallido", "attn-err"],
    unavailable: ["Unavailable", "No disponible", "attn-err"], skipped: ["Skipped", "Omitido", ""], cancelled: ["Cancelled", "Cancelado", ""],
    interrupted: ["Interrupted", "Interrumpido", "attn-err"]
  };
  var FORM_STAGE = {
    filled: ["Form filled", "Formulario rellenado"], partially_filled: ["Form partly filled", "Formulario rellenado en parte"],
    form_found: ["Form found, nothing filled", "Formulario encontrado, sin rellenar"], opened_no_form: ["Page opened, no form found", "Página abierta, sin formulario"],
    needs_login: ["Needs you to sign in", "Necesita que inicies sesión"], not_opened: ["Page not opened", "Página sin abrir"], not_attempted: ["Not tried yet", "Sin intentar"]
  };

  function label(map, key) {
    var m = map[key];
    if (!m) return { text: "", cls: "" };
    return { text: txt(m[0], m[1]), cls: m[2] };
  }

  function list(items, cls) {
    items = (items || []).filter(Boolean);
    if (!items.length) return "";
    return '<ul class="' + (cls || "rec-list") + '">' + items.map(function (x) { return "<li>" + escHtml(x) + "</li>"; }).join("") + "</ul>";
  }

  function renderResult(s) {
    var r = s.result;
    if (!r || typeof r !== "object") return "";
    var out = "";
    if (r.summary) out += '<p class="small" style="margin:6px 0 0">' + escHtml(r.summary) + "</p>";
    if (r.count_note) out += '<p class="muted small">' + escHtml(r.count_note) + "</p>";
    if (Array.isArray(r.selection) && r.selection.length) {
      out += '<ol class="rec-list">' + r.selection.map(function (x) {
        return "<li><strong>" + escHtml(x.company) + "</strong>, " + escHtml(x.role) + " (" + escHtml(x.score) + ")" +
          list(x.reasons, "rec-sub") + (x.uncertainties && x.uncertainties.length ? '<div class="muted small">' + escHtml(txt("Not settled: ", "Sin confirmar: ") + x.uncertainties.join("; ")) + "</div>" : "") + "</li>";
      }).join("") + "</ol>";
    }
    if (Array.isArray(r.review) && r.review.length) {
      out += '<div class="rec-reviews">' + r.review.map(function (x) {
        if (x.state === "excluded") return '<div class="rec-review"><strong>' + escHtml(x.company) + "</strong>, " + escHtml(x.role) + '<div class="muted small">' + escHtml(x.why) + "</div></div>";
        var f = x.form || {};
        var stage = label(FORM_STAGE, f.stage).text;
        var tag = x.state === "ready_for_review" ? txt("Ready for your review", "Lista para tu revisión")
          : x.state === "needs_you" ? txt("Needs you", "Te necesita") : txt("Not prepared", "Sin preparar");
        return '<div class="rec-review"><strong>' + escHtml(x.company) + "</strong>, " + escHtml(x.role) +
          ' <span class="tag ' + (x.state === "ready_for_review" ? "attn-decision" : "attn-err") + '">' + escHtml(tag) + "</span>" +
          '<div class="muted small">' + escHtml(txt("CV: ", "CV: ") + (x.cv && x.cv.path ? x.cv.path : txt("not built", "sin generar")) +
            (stage ? " · " + stage : "") +
            " · " + txt("fields filled ", "campos rellenados ") + (f.filled || 0) + ", " + txt("need you ", "te necesitan ") + (f.needs_you || 0) + ", " + txt("left blank ", "en blanco ") + (f.left_blank || 0)) + "</div>" +
          (x.open_questions && x.open_questions.length ? "<div><span class=\"small\">" + escHtml(txt("Open questions", "Dudas pendientes")) + "</span>" + list(x.open_questions, "rec-sub") + "</div>" : "") +
          '<div class="muted small">' + escHtml(txt("Not submitted. Submitting is your action.", "No enviada. Enviar es cosa tuya.")) + "</div></div>";
      }).join("") + "</div>";
    }
    if (Array.isArray(r.comparison) && r.comparison.length) {
      out += '<table class="rec-table"><thead><tr><th>' + escHtml(txt("Company", "Empresa")) + "</th><th>" + escHtml(txt("Role", "Puesto")) + "</th><th>" + escHtml(txt("Score", "Puntos")) +
        "</th><th>" + escHtml(txt("Place", "Lugar")) + "</th><th>" + escHtml(txt("Pay", "Sueldo")) + "</th><th>" + escHtml(txt("Gaps", "Carencias")) + "</th></tr></thead><tbody>" +
        r.comparison.map(function (x) {
          return "<tr><td>" + escHtml(x.company) + "</td><td>" + escHtml(x.role) + "</td><td>" + escHtml(x.score) + "</td><td>" + escHtml(x.location) + "</td><td>" + escHtml(x.salary) + "</td><td>" + escHtml(x.gaps) + "</td></tr>";
        }).join("") + "</tbody></table>";
    }
    return out;
  }

  // The one answer shown up front. Only text Nora built from confirmed results; raw errors stay in the details.
  function outcomeText(pl) {
    if (pl.headline) return pl.headline;
    var steps = pl.steps || [];
    if (pl.status === "running" || pl.status === "ready") {
      var cur = steps.filter(function (s) { return s.status === "running"; })[0];
      var t = cur && cur.title ? (cur.title[ctx.lang] || cur.title.en) : "";
      return t ? txt("Working on it: ", "Trabajando en ello: ") + t : txt("Working on it.", "Trabajando en ello.");
    }
    if (pl.status === "proposed") return txt("I have a plan. Start it when you are ready; nothing runs until then.", "Tengo un plan. Empieza cuando quieras; no se ejecuta nada hasta entonces.");
    if (pl.status === "cancelled") return txt("Cancelled. Nothing more will run.", "Cancelado. No se ejecutará nada más.");
    if (pl.status === "error" || pl.status === "partial_error") {
      return txt("I could not finish this one. Open the details to see where it stopped.", "No pude terminar esto. Abre los detalles para ver dónde se detuvo.");
    }
    return pl.consolidated_summary || "";
  }

  function renderDecision(d) {
    var link = d.url ? ' <a class="small" href="' + escHtml(d.url) + '" target="_blank" rel="noopener noreferrer">' + escHtml(txt("Open page", "Abrir página")) + "</a>" : "";
    if (d.type === "review_application") {
      return '<li class="rec-decision"><span>' + escHtml(d.message) + link + '</span><span class="muted small">' +
        escHtml(txt("Approve or request changes in Today, in the review queue.", "Aprueba o pide cambios en Hoy, en la cola de revisión.")) + "</span></li>";
    }
    if (d.type === "continue_by_hand") {
      return '<li class="rec-decision"><span>' + escHtml(d.message) + link + "</span></li>";
    }
    var btn = d.task_id
      ? '<button type="button" class="btn sm accent" data-act="ws-surf-draft" data-id="' + escHtml(d.task_id) + '">' + escHtml(txt("Review & Approve", "Revisar y aprobar")) + "</button>"
      : '<button type="button" class="btn sm accent" data-act="ws-surf-open" data-mode="browser">' + escHtml(txt("Open Browser", "Abrir navegador")) + "</button>";
    return '<li class="rec-decision"><span>' + escHtml(d.message) + "</span>" + btn + "</li>";
  }

  function stepsView(pl) {
    return (pl.steps || []).map(function (s) {
      var title = (s.title && (s.title[ctx.lang] || s.title.en)) || s.workflow_or_recipe;
      var routeTag = (s.execution_mode === "deterministic" || !s.provider_name || s.provider_name === "none")
        ? '<span class="tag">' + escHtml(txt("local rules", "reglas locales")) + "</span>"
        : '<span class="tag">' + escHtml(s.provider_name + (s.model ? " · " + s.model : "")) + "</span>";
      var sl = label(STEP_LABEL, s.status);
      var canToggle = (pl.status === "proposed" || pl.status === "ready") && s.status !== "unavailable";
      var chk = canToggle
        ? '<input type="checkbox" class="rec-step-chk" data-plan="' + escHtml(pl.id) + '" data-step="' + escHtml(s.id) + '"' + (s.enabled !== false ? " checked" : "") + ' aria-label="' + escHtml(title) + '">'
        : "";
      var openBtn = "";
      if (s.task_id && (s.status === "waiting_approval" || s.workflow_or_recipe === "prepare_application")) {
        openBtn = '<button type="button" class="btn sm accent" data-act="ws-surf-draft" data-id="' + escHtml(s.task_id) + '">' + escHtml(txt("Open draft", "Abrir borrador")) + "</button>";
      } else if (s.kind === "browser" && s.status !== "unavailable") {
        openBtn = '<button type="button" class="btn sm ghost" data-act="ws-surf-open" data-mode="browser">' + escHtml(txt("Open browser", "Abrir navegador")) + "</button>";
      }
      var detail = renderResult(s);
      return '<div class="rec-step rec-step-' + escHtml(s.status) + '">' +
        '<div class="rec-step-main">' + chk +
        '<div><strong>' + escHtml(s.agent_name) + '</strong> · <span>' + escHtml(title) + "</span>" +
        '<div class="rec-step-meta"><span class="tag ' + escHtml(sl.cls) + '">' + escHtml(sl.text) + "</span>" + routeTag + "</div>" +
        ((s.error || s.reason) && s.status !== "completed" ? '<p class="muted small" style="margin-top:4px">' + escHtml(s.error || s.reason) + "</p>" : "") +
        (detail ? '<details><summary class="small">' + escHtml(txt("What it found", "Qué encontró")) + "</summary>" + detail + "</details>" : "") +
        "</div></div>" +
        (openBtn ? '<div>' + openBtn + "</div>" : "") +
        "</div>";
    }).join("");
  }

  function renderPlan(pl) {
    if (!pl) return "";
    var pls = label(PLAN_LABEL, pl.status);
    var clar = pl.status === "clarification_needed" || pl.clarification_needed;

    var intent = pl.intent || {};
    var how = intent.source === "model"
      ? txt("Understood with ", "Interpretado con ") + (intent.provider || txt("a configured model", "un modelo configurado"))
      : txt("Understood with the offline interpreter (no model in use)", "Interpretado con el intérprete sin conexión (sin modelo)");
    var understood = pl.understanding
      ? '<div class="rec-understood"><p>' + escHtml(pl.understanding) + '</p><p class="muted small">' + escHtml(how) + "</p></div>"
      : "";

    var stepsHtml = stepsView(pl);

    var actionRow = "";
    if (pl.status === "proposed" || pl.status === "ready") {
      actionRow = '<div class="fu-actions">' +
        '<button type="button" class="btn sm accent" data-act="rec-execute">' + escHtml(txt("Start", "Empezar")) + "</button>" +
        '<button type="button" class="btn sm ghost" data-act="rec-cancel">' + escHtml(txt("Cancel", "Cancelar")) + "</button>" +
        "</div>";
    } else if (pl.status === "running") {
      actionRow = '<div class="fu-actions"><button type="button" class="btn sm caution" data-act="rec-cancel">' + escHtml(txt("Cancel", "Cancelar")) + "</button></div>";
    }

    var mainText = clar ? pl.clarification_question : outcomeText(pl);
    var mainHtml = mainText ? '<p class="rec-outcome' + (clar ? " rec-clar" : "") + '">' + escHtml(mainText) + "</p>" : "";
    var warnHtml = (pl.warnings || []).slice(0, 2).map(function (w) { return '<p class="muted small rec-warn">' + escHtml(w) + "</p>"; }).join("");
    var decs = (pl.decisions_needed || []);
    var decisionsHtml = decs.length
      ? '<div class="rec-attn"><span class="small">' + escHtml(txt("Needs your attention", "Necesita tu atención")) + '</span><ul class="rec-decisions">' + decs.map(renderDecision).join("") + "</ul></div>"
      : "";
    var detailsHtml = (stepsHtml || understood)
      ? '<details class="rec-more"><summary class="small">' + escHtml(txt("Details", "Detalles")) + " (" + (pl.steps || []).length + " " + escHtml(txt("steps", "pasos")) + ")</summary>" +
        understood + (stepsHtml ? '<div class="rec-steps">' + stepsHtml + "</div>" : "") +
        '<div class="fu-actions"><button type="button" class="btn sm ghost" data-act="ws-surf-open" data-mode="document">' + escHtml(txt("Open Documents", "Abrir documentos")) + "</button>" +
        '<button type="button" class="btn sm ghost" data-act="ws-surf-open" data-mode="browser">' + escHtml(txt("Open Browser", "Abrir navegador")) + "</button></div></details>"
      : "";

    return '<div class="rec-plan">' +
      '<div class="rec-plan-head"><span class="rec-req">' + escHtml(pl.request) + '</span><span class="tag ' + escHtml(pls.cls) + '">' + escHtml(pls.text) + "</span></div>" +
      mainHtml + warnHtml + decisionsHtml + actionRow + detailsHtml +
      "</div>";
  }

  function render() {
    var portrait = (root.HFAgents && root.HFAgents.sprite) ? root.HFAgents.sprite("nora", 2, 0, 13, st.submitting ? "working" : "idle") : "";
    var active = getActivePlan();
    var chips = [
      txt("Apply to the 3 top opportunities", "Prepara las 3 mejores candidaturas"),
      txt("Why am I not getting interviews?", "¿Por qué no consigo entrevistas?"),
      txt("Find better-paid remote jobs and compare them", "Busca ofertas remotas mejor pagadas y compáralas")
    ];
    // Examples only while there is nothing on screen; they are examples, not limits.
    var chipsHtml = active ? "" : '<div class="chips rec-chips"><span class="muted small">' + escHtml(txt("Examples, not limits:", "Ejemplos, no límites:")) + "</span>" +
      chips.map(function (c) {
        return '<button type="button" class="chip" data-act="rec-chip" data-q="' + escHtml(c) + '">' + escHtml(c) + "</button>";
      }).join("") + "</div>";

    var seen = {};
    var recent = st.plans.filter(function (p) {
      var k = String(p.request || "").trim().toLowerCase();
      if (seen[k]) return false;
      seen[k] = true;
      return true;
    }).slice(0, 6);
    var histHtml = "";
    if (recent.length > 1) {
      histHtml = '<div class="rec-hist"><button type="button" class="btn sm quiet" data-act="rec-hist-toggle">' +
        escHtml(st.showHistory ? txt("Hide recent", "Ocultar recientes") : txt("Recent (" + recent.length + ")", "Recientes (" + recent.length + ")")) + "</button>";
      if (st.showHistory) {
        histHtml += '<div class="rec-hist-list">' + recent.map(function (p) {
          return '<button type="button" class="btn sm quiet" data-act="rec-pick-plan" data-id="' + escHtml(p.id) + '">' +
            escHtml(String(p.request || "").slice(0, 60)) + ' <span class="tag">' + escHtml(label(PLAN_LABEL, p.status).text) + "</span></button>";
        }).join("") + "</div>";
      }
      histHtml += "</div>";
    }

    return '<section class="card c12 rec-desk">' +
      '<div class="rec-form">' +
        (portrait ? '<span class="agent-px rec-sprite" title="Nora">' + portrait + "</span>" : "") +
        '<input type="text" id="recInput" aria-label="' + escHtml(txt("Ask Nora", "Pedir a Nora")) + '" value="' + escHtml(st.draftInput) + '" placeholder="' + escHtml(active ? txt("Nora: refine, redirect or ask a follow-up...", "Nora: afina, redirige o pregunta algo más...") : txt("Nora: tell me what you want done, in English or Spanish...", "Nora: dime qué quieres conseguir, en español o inglés...")) + '">' +
        '<button type="button" class="btn accent" data-act="rec-submit"' + (st.submitting ? " disabled" : "") + '>' + escHtml(st.submitting ? txt("Working...", "Trabajando...") : txt("Ask", "Pedir")) + "</button>" +
      "</div>" +
      '<label class="small muted rec-planfirst"><input type="checkbox" data-act="rec-plan-first"' + (st.planFirst ? " checked" : "") + '> ' + escHtml(txt("Show me the plan first, do not start", "Mostrar el plan primero, sin empezar")) + "</label>" +
      (st.error ? '<p class="muted small rec-warn">' + escHtml(txt("That did not go through. Try again in a moment.", "No se pudo enviar. Inténtalo de nuevo en un momento.")) + "</p>" : "") +
      chipsHtml +
      (active ? renderPlan(active) : "") +
      histHtml +
      "</section>";
  }

  function handleAction(act, el) {
    if (act === "rec-submit") {
      syncDraftFromDom();
      ask(st.draftInput);
      return true;
    }
    if (act === "rec-chip") {
      var q = el.getAttribute("data-q") || "";
      ask(q);
      return true;
    }
    if (act === "rec-execute") {
      executeActivePlan();
      return true;
    }
    if (act === "rec-cancel") {
      cancelActivePlan();
      return true;
    }
    if (act === "rec-plan-first") {
      st.planFirst = !!(el && el.checked);
      return true;
    }
    if (act === "rec-hist-toggle") {
      st.showHistory = !st.showHistory;
      if (ctx.onViewUpdate) ctx.onViewUpdate();
      return true;
    }
    if (act === "rec-pick-plan") {
      st.activePlanId = el.getAttribute("data-id") || "";
      if (ctx.onViewUpdate) ctx.onViewUpdate();
      return true;
    }
    return false;
  }

  var api = {
    ensureLoaded: ensureLoaded,
    render: render,
    handleAction: handleAction,
    ask: ask,
    focusInput: focusInput,
    syncDraftFromDom: syncDraftFromDom,
    isInputFocused: isInputFocused,
    getActivePlan: getActivePlan,
    getPlan: getPlan,
    renderPlan: renderPlan,
    renderSteps: stepsView,
    outcomeText: outcomeText,
    track: track,
    _state: st
  };

  if (root) root.HireframeReception = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);
