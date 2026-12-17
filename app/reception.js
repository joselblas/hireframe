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
    if (!ctx.hasServer || !ctx.srvApi) {
      notify(txt("Start the local server (`hireframe serve`) to use Reception.", "Inicia el servidor local (`hireframe serve`) para usar Recepción."));
      return;
    }
    st.submitting = true;
    st.error = "";
    st.draftInput = msg;
    if (ctx.onViewUpdate) ctx.onViewUpdate();
    ctx.srvApi("reception/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: msg,
        lang: ctx.lang,
        auto_execute: !(opts && opts.confirmOnly),
        context: opts && opts.context ? opts.context : undefined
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

  function renderPlan(pl) {
    if (!pl) return "";
    var stCls = pl.status === "running" ? "live"
      : (pl.status === "proposed" || pl.status === "waiting_user") ? "attn-decision"
      : pl.status === "completed" ? "calm"
      : (pl.status === "error" || pl.status === "partial_error") ? "attn-err" : "";

    var warnsHtml = (pl.warnings || []).map(function (w) {
      return '<div class="callout caution" style="margin:8px 0"><div><p>' + escHtml(w) + "</p></div></div>";
    }).join("");

    var stepsHtml = (pl.steps || []).map(function (s) {
      var spPortrait = (root.HFAgents && root.HFAgents.portrait) ? root.HFAgents.portrait(s.agent_id, 2, s.status === "running" ? "working" : "idle") : "";
      var title = (s.title && (s.title[ctx.lang] || s.title.en)) || s.workflow_or_recipe;
      var depTag = (s.depends_on && s.depends_on.length)
        ? '<span class="tag">' + escHtml(txt("After ", "Tras ") + s.depends_on.join(", ")) + "</span>"
        : '<span class="tag">' + escHtml(txt("Parallel", "Paralelo")) + "</span>";
      var routeTag = '<span class="tag">' + escHtml(s.provider_name && s.provider_name !== "none" ? (s.provider_name + (s.model ? " · " + s.model : "")) : s.execution_mode) + "</span>";
      var canToggle = pl.status === "proposed" && s.status !== "unavailable";
      var chk = canToggle
        ? '<input type="checkbox" class="rec-step-chk" data-plan="' + escHtml(pl.id) + '" data-step="' + escHtml(s.id) + '"' + (s.enabled !== false ? " checked" : "") + ' aria-label="' + escHtml(title) + '">'
        : "";
      var openBtn = "";
      if (s.task_id && (s.status === "waiting_approval" || s.workflow_or_recipe === "prepare_application")) {
        openBtn = '<button type="button" class="btn sm accent" data-act="ws-surf-draft" data-id="' + escHtml(s.task_id) + '">' + escHtml(txt("Open draft", "Abrir borrador")) + "</button>";
      } else if (s.kind === "browser" && s.status !== "unavailable") {
        openBtn = '<button type="button" class="btn sm ghost" data-act="ws-surf-open" data-mode="browser">' + escHtml(txt("Open browser", "Abrir navegador")) + "</button>";
      }
      return '<div class="rec-step">' +
        '<div class="rec-step-main">' + chk + spPortrait +
        '<div><strong>' + escHtml(s.agent_name) + '</strong> · <span>' + escHtml(title) + "</span>" +
        '<div class="rec-step-meta">' + depTag + routeTag + '<span class="tag">' + escHtml(s.status) + "</span></div>" +
        (s.error ? '<p class="muted small" style="color:var(--red-ink);margin-top:4px">' + escHtml(s.error) + "</p>" : "") +
        "</div></div>" +
        (openBtn ? '<div>' + openBtn + "</div>" : "") +
        "</div>";
    }).join("");

    var actionRow = "";
    if (pl.status === "proposed") {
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

    var summaryHtml = pl.consolidated_summary
      ? '<div class="rec-summary"><p>' + escHtml(pl.consolidated_summary) + "</p></div>"
      : "";

    var decisionsHtml = (pl.decisions_needed || []).map(function (d) {
      var btn = d.task_id
        ? '<button type="button" class="btn sm accent" data-act="ws-surf-draft" data-id="' + escHtml(d.task_id) + '">' + escHtml(txt("Review & Approve", "Revisar y aprobar")) + "</button>"
        : '<button type="button" class="btn sm accent" data-act="ws-surf-open" data-mode="browser">' + escHtml(txt("Open Browser", "Abrir navegador")) + "</button>";
      return '<div class="rec-decision"><span>' + escHtml(d.message) + "</span>" + btn + "</div>";
    }).join("");

    return '<div class="rec-plan">' +
      '<div class="rec-plan-head"><strong>' + escHtml(pl.request) + '</strong><span class="tag ' + escHtml(stCls) + '">' + escHtml(pl.status) + "</span></div>" +
      warnsHtml +
      (pl.clarification_needed ? '<p class="muted" style="margin:8px 0">' + escHtml(pl.clarification_question) + "</p>" : "") +
      (stepsHtml ? '<div class="rec-steps">' + stepsHtml + "</div>" : "") +
      actionRow + summaryHtml + decisionsHtml +
      "</div>";
  }

  function render() {
    var portrait = (root.HFAgents && root.HFAgents.sprite) ? root.HFAgents.sprite("nora", 3, 0, 13, st.submitting ? "working" : "idle") : "";
    var active = getActivePlan();
    var chips = [
      txt("Check what new opportunities are available today", "Comprueba qué oportunidades nuevas hay hoy"),
      txt("Review my CV", "Revisa mi CV"),
      txt("Review pipeline metrics", "Revisa las métricas del embudo"),
      txt("Analyze bottlenecks", "Analiza cuellos de botella")
    ];
    var chipsHtml = '<div class="chips" style="margin-top:10px">' +
      chips.map(function (c) {
        return '<button type="button" class="chip" data-act="rec-chip" data-q="' + escHtml(c) + '">' + escHtml(c) + "</button>";
      }).join("") + "</div>";

    var histHtml = "";
    if (st.plans.length > 1) {
      histHtml = '<div style="margin-top:10px"><button type="button" class="btn sm quiet" data-act="rec-hist-toggle">' +
        escHtml(st.showHistory ? txt("Hide recent requests", "Ocultar peticiones recientes") : txt("Recent requests (" + st.plans.length + ")", "Peticiones recientes (" + st.plans.length + ")")) + "</button>";
      if (st.showHistory) {
        histHtml += '<div class="rec-hist-list">' + st.plans.map(function (p) {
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
        '<input type="text" id="recInput" value="' + escHtml(st.draftInput) + '" placeholder="' + escHtml(txt("e.g. Check today's opportunities, or Analyze this job and prepare my application...", "ej. Comprueba qué oportunidades hay hoy, o Analiza esta oferta y prepara la candidatura...")) + '">' +
        '<button type="button" class="btn accent" data-act="rec-submit"' + (st.submitting ? " disabled" : "") + '>' + escHtml(st.submitting ? txt("Coordinating...", "Coordinando...") : txt("Ask Nora", "Pedir a Nora")) + "</button>" +
      "</div>" +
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
    getPlan: getPlan
  };

  if (root) root.HireframeReception = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);
