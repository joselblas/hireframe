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
  }

  function stopPoll() {
    if (_pollTimer) {
      clearTimeout(_pollTimer);
      _pollTimer = null;
    }
  }

  function schedulePoll() {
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
    }, 2000);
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

  var PLAN_LABEL = {
    ready: ["Ready", "Lista", "attn-decision"], proposed: ["Plan to review", "Plan por revisar", "attn-decision"],
    running: ["Working", "Trabajando", "live"], waiting_user: ["Waiting for you", "Esperando por ti", "attn-decision"],
    completed: ["Completed", "Completado", "calm"], partial_error: ["Partly done", "Hecho en parte", "attn-err"],
    blocked: ["Blocked", "Bloqueado", "attn-err"], error: ["Failed", "Fallido", "attn-err"],
    cancelled: ["Cancelled", "Cancelado", ""], clarification_needed: ["Needs one answer", "Necesita una respuesta", "attn-decision"]
  };
  var STEP_LABEL = {
    pending: ["Queued", "En cola", ""], running: ["Running", "En curso", "live"], completed: ["Done", "Hecho", "calm"],
    waiting_approval: ["Waiting for you", "Esperando por ti", "attn-decision"], waiting_user: ["Waiting for you", "Esperando por ti", "attn-decision"],
    blocked: ["Blocked", "Bloqueado", "attn-err"], error: ["Failed", "Fallido", "attn-err"], fact_check_failed: ["Failed", "Fallido", "attn-err"],
    unavailable: ["Unavailable", "No disponible", "attn-err"], skipped: ["Skipped", "Omitido", ""], cancelled: ["Cancelled", "Cancelado", ""],
    interrupted: ["Interrupted", "Interrumpido", "attn-err"]
  };

  function label(map, key) {
    var m = map[key];
    if (!m) return { text: key || "", cls: "" };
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
        return '<div class="rec-review"><strong>' + escHtml(x.company) + "</strong>, " + escHtml(x.role) +
          ' <span class="tag ' + (x.state === "ready_for_review" ? "attn-decision" : "attn-err") + '">' + escHtml(x.state === "ready_for_review" ? txt("Ready for your review", "Lista para tu revisión") : txt("Not prepared", "Sin preparar")) + "</span>" +
          '<div class="muted small">' + escHtml(txt("CV: ", "CV: ") + (x.cv && x.cv.path ? x.cv.path : txt("not built", "sin generar")) +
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

  function renderPlan(pl) {
    if (!pl) return "";
    var pls = label(PLAN_LABEL, pl.status);
    var clar = pl.status === "clarification_needed" || pl.clarification_needed;
    var warnsHtml = (pl.warnings || []).map(function (w) {
      return '<div class="callout caution" style="margin:8px 0"><div><p>' + escHtml(w) + "</p></div></div>";
    }).join("");

    var intent = pl.intent || {};
    var how = intent.source === "model"
      ? txt("Understood with ", "Interpretado con ") + (intent.provider || txt("a configured model", "un modelo configurado"))
      : txt("Understood with the offline interpreter (no model in use)", "Interpretado con el intérprete sin conexión (sin modelo)");
    var understood = pl.understanding
      ? '<div class="rec-understood"><p>' + escHtml(pl.understanding) + '</p><p class="muted small">' + escHtml(how) + "</p></div>"
      : "";

    var stepsHtml = (pl.steps || []).map(function (s) {
      var spPortrait = (root.HFAgents && root.HFAgents.portrait) ? root.HFAgents.portrait(s.agent_id === "reception" ? "nora" : s.agent_id, 2, s.status === "running" ? "working" : "idle") : "";
      var title = (s.title && (s.title[ctx.lang] || s.title.en)) || s.workflow_or_recipe;
      var depTag = (s.depends_on && s.depends_on.length)
        ? '<span class="tag">' + escHtml(txt("After ", "Tras ") + s.depends_on.join(", ")) + "</span>"
        : '<span class="tag">' + escHtml(txt("Parallel", "Paralelo")) + "</span>";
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
        '<div class="rec-step-main">' + chk + spPortrait +
        '<div><strong>' + escHtml(s.agent_name) + '</strong> · <span>' + escHtml(title) + "</span>" +
        '<div class="rec-step-meta"><span class="tag ' + escHtml(sl.cls) + '">' + escHtml(sl.text) + "</span>" + depTag + routeTag + "</div>" +
        ((s.error || s.reason) && s.status !== "completed" ? '<p class="small" style="color:var(--red-ink);margin-top:4px">' + escHtml(s.error || s.reason) + "</p>" : "") +
        (detail ? "<details" + (s.status === "waiting_approval" || s.status === "completed" ? " open" : "") + "><summary class=\"small\">" + escHtml(txt("What it found", "Qué encontró")) + "</summary>" + detail + "</details>" : "") +
        "</div></div>" +
        (openBtn ? '<div>' + openBtn + "</div>" : "") +
        "</div>";
    }).join("");

    var actionRow = "";
    if (pl.status === "proposed" || pl.status === "ready") {
      actionRow = '<div class="fu-actions" style="margin-top:10px">' +
        '<button type="button" class="btn sm accent" data-act="rec-execute">' + escHtml(txt("Run plan", "Ejecutar plan")) + "</button>" +
        '<button type="button" class="btn sm ghost" data-act="rec-cancel">' + escHtml(txt("Cancel", "Cancelar")) + "</button>" +
        "</div>";
    } else if (pl.status === "running") {
      actionRow = '<div class="fu-actions" style="margin-top:10px">' +
        '<button type="button" class="btn sm caution" data-act="rec-cancel">' + escHtml(txt("Cancel plan", "Cancelar plan")) + "</button>" +
        '<button type="button" class="btn sm ghost" data-act="ws-surf-open" data-mode="context">' + escHtml(txt("Open in Workspace", "Abrir en Espacio")) + "</button>" +
        "</div>";
    }

    // The summary and the clarification are the same sentence in a clarification plan: show it once.
    var summaryHtml = (!clar && pl.consolidated_summary)
      ? '<div class="rec-summary"><p>' + escHtml(pl.consolidated_summary) + "</p></div>"
      : "";
    var clarHtml = clar
      ? '<div class="rec-clar"><p>' + escHtml(pl.clarification_question) + '</p><p class="muted small">' + escHtml(txt("Answer below and I will carry on.", "Responde abajo y sigo.")) + "</p></div>"
      : "";

    var decisionsHtml = (pl.decisions_needed || []).map(function (d) {
      if (d.type === "review_application") {
        return '<div class="rec-decision"><div><span>' + escHtml(d.message) + "</span>" + list(d.open_questions, "rec-sub") +
          '<span class="muted small">' + escHtml(txt("Approve or request changes in Today, under the daily engine review queue.", "Aprueba o pide cambios en Hoy, en la cola de revisión del motor diario.")) + "</span></div></div>";
      }
      var btn = d.task_id
        ? '<button type="button" class="btn sm accent" data-act="ws-surf-draft" data-id="' + escHtml(d.task_id) + '">' + escHtml(txt("Review & Approve", "Revisar y aprobar")) + "</button>"
        : '<button type="button" class="btn sm accent" data-act="ws-surf-open" data-mode="browser">' + escHtml(txt("Open Browser", "Abrir navegador")) + "</button>";
      return '<div class="rec-decision"><span>' + escHtml(d.message) + "</span>" + btn + "</div>";
    }).join("");

    return '<div class="rec-plan">' +
      '<div class="rec-plan-head"><strong>' + escHtml(pl.request) + '</strong><span class="tag ' + escHtml(pls.cls) + '">' + escHtml(pls.text) + "</span></div>" +
      understood + clarHtml + warnsHtml +
      (stepsHtml ? '<div class="rec-steps">' + stepsHtml + "</div>" : "") +
      actionRow + summaryHtml + decisionsHtml +
      "</div>";
  }

  function render() {
    var portrait = (root.HFAgents && root.HFAgents.sprite) ? root.HFAgents.sprite("nora", 3, 0, 13, st.submitting ? "working" : "idle") : "";
    var active = getActivePlan();
    var chips = [
      txt("Apply to the 3 top opportunities", "Prepara las 3 mejores candidaturas"),
      txt("Why am I not getting interviews?", "¿Por qué no consigo entrevistas?"),
      txt("Find better-paid remote jobs and compare them", "Busca ofertas remotas mejor pagadas y compáralas"),
      txt("Prepare everything that needs my attention today", "Prepara todo lo que necesita mi atención hoy")
    ];
    var chipsHtml = '<div class="chips" style="margin-top:10px"><span class="muted small">' + escHtml(txt("Examples, not limits. Say it in your own words:", "Ejemplos, no límites. Dilo con tus palabras:")) + "</span>" +
      chips.map(function (c) {
        return '<button type="button" class="chip" data-act="rec-chip" data-q="' + escHtml(c) + '">' + escHtml(c) + "</button>";
      }).join("") + "</div>";

    var histHtml = "";
    if (st.plans.length > 1) {
      histHtml = '<div style="margin-top:10px"><button type="button" class="btn sm quiet" data-act="rec-hist-toggle">' +
        escHtml(st.showHistory ? txt("Hide recent requests", "Ocultar peticiones recientes") : txt("Recent requests (" + st.plans.length + ")", "Peticiones recientes (" + st.plans.length + ")")) + "</button>";
      if (st.showHistory) {
        var seen = {};
        histHtml += '<div class="rec-hist-list">' + st.plans.filter(function (p) {
          var k = String(p.request || "").trim().toLowerCase();
          if (seen[k]) return false;
          seen[k] = true;
          return true;
        }).map(function (p) {
          return '<button type="button" class="btn sm quiet" data-act="rec-pick-plan" data-id="' + escHtml(p.id) + '">' +
            escHtml(p.request.slice(0, 60)) + ' <span class="tag">' + escHtml(p.status) + "</span></button>";
        }).join("") + "</div>";
      }
      histHtml += "</div>";
    }

    return '<section class="card c12 rec-desk">' +
      '<div class="rec-head">' +
        '<div class="rec-id">' + (portrait ? '<span class="agent-px">' + portrait + "</span>" : "") +
          '<div><h2>' + escHtml(txt("Reception · Nora", "Recepción · Nora")) + '</h2>' +
          '<p class="muted small">' + escHtml(txt("Ask in plain language. Nora coordinates Scout, Milo, Iris, Echo, Piper, and the Agent Browser.", "Pide lo que necesites. Nora coordina a Scout, Milo, Iris, Echo, Piper y el Navegador.")) + "</p></div>" +
        "</div>" +
        '<div style="display:flex;gap:8px;flex-wrap:wrap">' +
          '<button type="button" class="btn sm ghost" data-act="ws-surf-open" data-mode="document">' + escHtml(txt("Open Documents", "Abrir documentos")) + "</button>" +
          '<button type="button" class="btn sm ghost" data-act="ws-surf-open" data-mode="browser">' + escHtml(txt("Open Browser", "Abrir navegador")) + "</button>" +
        "</div>" +
      "</div>" +
      '<div class="rec-form">' +
        '<input type="text" id="recInput" value="' + escHtml(st.draftInput) + '" placeholder="' + escHtml(active ? txt("Refine, redirect or ask a follow-up...", "Afina, redirige o pregunta algo más...") : txt("Tell Nora what you want done, in English or Spanish...", "Dile a Nora qué quieres conseguir, en español o inglés...")) + '">' +
        '<button type="button" class="btn accent" data-act="rec-submit"' + (st.submitting ? " disabled" : "") + '>' + escHtml(st.submitting ? txt("Coordinating...", "Coordinando...") : txt("Ask Nora", "Pedir a Nora")) + "</button>" +
      "</div>" +
      '<label class="small muted" style="display:flex;gap:6px;align-items:center;margin-top:6px"><input type="checkbox" data-act="rec-plan-first"' + (st.planFirst ? " checked" : "") + '> ' + escHtml(txt("Show me the plan first, do not start", "Mostrar el plan primero, sin empezar")) + "</label>" +
      (st.error ? '<p class="muted small" style="color:var(--red-ink);margin-top:6px">' + escHtml(st.error) + "</p>" : "") +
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
    _state: st
  };

  if (root) root.HireframeReception = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);
