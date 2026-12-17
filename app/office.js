/* hireframe Recruitment Office: isometric ZX Spectrum-inspired 5-character workspace.
   All character states are derived strictly from real application state (tasks, today, props, followups, stats, settings). */
(function () {
  "use strict";

  var AGENTS = [
    {
      id: "echo",
      actor: "perspective",
      name: "Echo",
      gx: 1.3,
      gy: 1.2,
      role: ["Reflection, alternatives & interview prep", "Reflexión, alternativas y preparación de entrevistas"],
      workflows: "perspective · steady · interview_prep",
      pal: { h: "#CFD8DC", s: "#E8B995", m: "#B8725A", a: "#1D5F6B", d: "#17313E", k: "#0B171E", w: "#FFFFFF", p: "#D6AA58" },
      ov: { 3: ".hwkwwkwsh" }
    },
    {
      id: "scout",
      actor: "scout",
      name: "Scout",
      gx: 5.4,
      gy: 1.1,
      role: ["Opportunity discovery & fit", "Descubrimiento de ofertas y encaje"],
      workflows: "daily_scout · analyze_job · evaluate_fit",
      pal: { h: "#17313E", s: "#E8B995", m: "#B8725A", a: "#477A91", d: "#17313E", k: "#0B171E", w: "#FFFFFF", p: "#D6AA58" },
      ov: { 0: "..aaaaaa..", 1: ".aaaaaaaaa" }
    },
    {
      id: "iris",
      actor: "inbox",
      name: "Iris",
      gx: 1.3,
      gy: 4.5,
      role: ["Workspace organisation, comms & proposals", "Organización, comunicación y propuestas"],
      workflows: "inbox · proposals · record_update",
      pal: { h: "#D6AA58", s: "#EAC3A3", m: "#B8725A", a: "#A9CDD4", d: "#477A91", k: "#0B171E", w: "#FFFFFF", p: "#8A5D0A" },
      ov: { 7: ".aaaaaapa.", 8: "saaaaapaas", 9: "wwaaaaaaas", 10: "wwaaaaaaa." }
    },
    {
      id: "milo",
      actor: "craft",
      name: "Milo",
      gx: 5.8,
      gy: 4.5,
      role: ["CV, portfolio & case studies", "CV, portafolio y casos de estudio"],
      workflows: "prepare_application · cv_review · case_studies",
      pal: { h: "#7A3B22", s: "#D9A27F", m: "#9A5A44", a: "#2E5C72", d: "#244757", k: "#0B171E", w: "#FFFFFF", p: "#D6AA58" },
      ov: { 2: "hhssssssh.", 3: "hhsksskssh", 4: "hhssssssh.", 7: ".apppppaa.", 8: "saapaaaaas" }
    },
    {
      id: "piper",
      actor: "review",
      name: "Piper",
      gx: 3.5,
      gy: 6.2,
      role: ["Pipeline metrics, follow-ups & reviews", "Métricas del embudo, seguimientos y repasos"],
      workflows: "review · followups · bottlenecks",
      pal: { h: "#2B2B3A", s: "#B9805C", m: "#8A4F3A", a: "#A8553F", d: "#244757", k: "#0B171E", w: "#FFFFFF", p: "#D6AA58" },
      ov: { 1: "hhhhhhhhhh", 2: ".hhsssshh.", 7: ".aaapaapaa", 8: "saaappapas", 9: "saaaaaaaas" }
    },
    {
      id: "nora",
      actor: "reception",
      name: "Nora",
      gx: 3.5,
      gy: 3.2,
      role: ["Reception & task coordinator", "Recepción y coordinación de tareas"],
      workflows: "reception · routing · coordination",
      pal: { h: "#3730A3", s: "#EAC3A3", m: "#B8725A", a: "#4F46E5", d: "#1E1B4B", k: "#0B171E", w: "#FFFFFF", p: "#818CF8" },
      ov: { 2: "hhsssssshh", 3: "phsksskssh", 4: "phssssssh.", 7: ".aaappaaa.", 8: "saaappaaas" }
    }
  ];

  var BASE_GRID = [
    "..hhhhhh..", ".hhhhhhhh.", ".hssssssh.", ".hsksskssh", ".hssssssh.",
    "..sssmss..", "..aaaaaa..", ".aaaaaaaa.", "saaaaaaaas", "saaaaaaaas",
    ".aaaaaaaa.", "..dd..dd..", "..dd..dd..", ".kkk..kkk."
  ];

  function agentById(id) {
    for (var i = 0; i < AGENTS.length; i++) {
      if (AGENTS[i].id === id) return AGENTS[i];
    }
    return AGENTS[1]; // scout default
  }

  function retriedSet(tasks) {
    var m = {};
    (tasks || []).forEach(function (tk) {
      if (tk && tk.parent_task_id) m[tk.parent_task_id] = 1;
    });
    return m;
  }

  function tasksFor(tasks, wfs) {
    return (tasks || []).filter(function (tk) { return wfs.indexOf(tk.workflow) >= 0; }).sort(function (a, b) {
      var ta = a.updated_at || a.started_at || "";
      var tb = b.updated_at || b.started_at || "";
      return tb.localeCompare(ta);
    });
  }

  function deriveAgentState(id, ctx) {
    var s = ctx.state || {};
    var es = s.lang === "es";
    var tasks = s.tasks || [];
    var retried = retriedSet(tasks);
    var tl = ctx.tl;
    var t = ctx.t;

    if (id === "scout") {
      var stks = tasksFor(tasks, ["daily_scout", "analyze_job"]);
      var running = stks.find(function (tk) { return tk.status === "running"; });
      var inter = stks.find(function (tk) { return !retried[tk.id] && tk.status === "interrupted"; });
      var err = stks.find(function (tk) { return !retried[tk.id] && tk.status === "error"; });
      var done = stks.find(function (tk) { return tk.status === "completed"; });
      var topN = (s.today && !s.today.setup_needed && Array.isArray(s.today.top)) ? s.today.top.length : 0;

      if (running) {
        return {
          status: "working",
          tagCls: "live",
          tagLabel: tl("off.st.working"),
          summary: running.target_label || tl("act.wf." + running.workflow),
          detail: running.summary || tl("off.scout.working"),
          actions: [{ type: "link", href: "#activity", label: tl("nav.activity"), cls: "btn ghost sm" }]
        };
      }
      if (inter || err) {
        var tk = inter || err;
        return {
          status: "interrupted",
          tagCls: "attn-soft",
          tagLabel: tl(inter ? "off.st.interrupted" : "off.st.failed"),
          summary: tk.target_label || tl("act.wf." + tk.workflow),
          detail: tk.error || tk.summary || tl("off.scout.interrupted"),
          actions: [
            { type: "act", act: "task-resume", id: tk.id, label: tl("act.retry"), cls: "btn accent sm" },
            { type: "link", href: "#activity", label: tl("nav.activity"), cls: "btn ghost sm" }
          ]
        };
      }
      var drep = s.today && s.today.discovery_report;
      var srcErrs = (s.today && Array.isArray(s.today.source_errors) && s.today.source_errors.length)
        ? s.today.source_errors
        : ((done && done.result && Array.isArray(done.result.errors)) ? done.result.errors : []);
      if (srcErrs.length || (drep && (drep.status === "partial" || drep.status === "failed"))) {
        var failN = srcErrs.length || ((drep && drep.totals && drep.totals.sources_failed) || 1);
        var errSum = topN > 0
          ? (topN === 1 ? tl("off.scout.top1") : t("off.scout.top", { n: topN })) + " · " + failN + " " + (s.lang === "es" ? "fuente(s) con error" : "source error(s)")
          : failN + " " + (s.lang === "es" ? "fuente(s) con error en la última búsqueda" : "source error(s) in latest discovery");
        var errDet = (s.lang === "es"
          ? "Algunas fuentes fallaron; las demás se procesaron. Las ofertas que no cumplen tus filtros quedan paradas en el filtro sin perderse."
          : "Some feeds failed while other sources ran normally. Listings that miss your gates are stopped at a gate (logged, not shortlisted).") + (srcErrs[0] ? " " + srcErrs[0] : "");
        return {
          status: "needs_attention",
          tagCls: "attn-soft",
          tagLabel: tl("off.st.partial"),
          summary: errSum,
          detail: errDet,
          actions: [
            { type: "link", href: "#opportunities", label: tl("nav.opportunities"), cls: "btn accent sm" },
            { type: "link", href: "#activity", label: tl("nav.activity"), cls: "btn ghost sm" }
          ]
        };
      }
      if (drep && drep.totals) {
        var dtot = drep.totals;
        return {
          status: "completed",
          tagCls: "calm",
          tagLabel: tl("off.st.completed"),
          summary: (dtot.sources_ok || 0) + " " + (s.lang === "es" ? "fuentes OK" : "sources OK") + " · " + (dtot.new || 0) + " " + (s.lang === "es" ? "nuevas" : "new"),
          detail: (dtot.passed || 0) + " " + (s.lang === "es" ? "superaron filtros" : "passed gates") + ", " + (dtot.duplicates || 0) + " " + (s.lang === "es" ? "duplicadas" : "duplicates"),
          actions: [
            { type: "link", href: "#opportunities", label: tl("nav.opportunities"), cls: "btn accent sm" },
            { type: "link", href: "#tracker", label: tl("nav.tracker"), cls: "btn ghost sm" }
          ]
        };
      }
      if (topN > 0) {
        return {
          status: "completed",
          tagCls: "calm",
          tagLabel: tl("off.st.completed"),
          summary: topN === 1 ? tl("off.scout.top1") : t("off.scout.top", { n: topN }),
          detail: tl("off.scout.top_d"),
          actions: [
            { type: "link", href: "#today", label: tl("nav.today"), cls: "btn accent sm" },
            { type: "link", href: "#tracker", label: tl("nav.tracker"), cls: "btn ghost sm" }
          ]
        };
      }
      if (done) {
        return {
          status: "completed",
          tagCls: "calm",
          tagLabel: tl("off.st.completed"),
          summary: done.target_label || tl("act.wf." + done.workflow),
          detail: done.summary || tl("off.scout.done_d"),
          actions: [{ type: "link", href: "#today", label: tl("nav.today"), cls: "btn ghost sm" }]
        };
      }
      var idleActs = [{ type: "link", href: "#today", label: tl("nav.today"), cls: "btn ghost sm" }];
      if (s.dir && s.dir.server) idleActs.unshift({ type: "act", act: "run-discovery", label: tl("off.scout.run"), cls: "btn accent sm" });
      return {
        status: "idle",
        tagCls: "",
        tagLabel: tl("off.st.idle"),
        summary: tl("off.scout.idle"),
        detail: tl("off.scout.idle_d"),
        actions: idleActs
      };
    }

    if (id === "milo") {
      var mtks = tasksFor(tasks, ["prepare_application"]);
      var mRun = mtks.find(function (tk) { return tk.status === "running"; });
      var mPending = mtks.find(function (tk) { return !retried[tk.id] && tk.status === "paused_for_approval" && (!tk.approval || tk.approval.state === "pending"); });
      var mFail = mtks.find(function (tk) { return !retried[tk.id] && tk.status === "fact_check_failed"; });
      var mExpired = mtks.find(function (tk) { return !retried[tk.id] && tk.status === "paused_for_approval" && tk.approval && tk.approval.state === "expired"; });
      var mInt = mtks.find(function (tk) { return !retried[tk.id] && (tk.status === "interrupted" || tk.status === "error"); });
      var mDone = mtks.find(function (tk) { return tk.status === "completed"; });

      if (mRun) {
        return {
          status: "working",
          tagCls: "live",
          tagLabel: tl("off.st.working"),
          summary: mRun.target_label || tl("act.wf.prepare_application"),
          detail: mRun.summary || tl("off.milo.work_d"),
          actions: [{ type: "link", href: "#activity", label: tl("nav.activity"), cls: "btn ghost sm" }]
        };
      }
      if (mPending) {
        var pActs = [];
        if (mPending.result && mPending.result.draft_file) {
          pActs.push({ type: "act", act: "office-review-draft", id: mPending.id, label: tl("act.review"), cls: "btn accent sm" });
        }
        pActs.push({ type: "link", href: "#craft", label: tl("nav.craft"), cls: "btn ghost sm" });
        return {
          status: "waiting_approval",
          tagCls: "attn-decision",
          tagLabel: tl("off.st.waiting_approval"),
          summary: mPending.target_label || tl("act.wf.prepare_application"),
          detail: tl("off.milo.wait_d"),
          actions: pActs
        };
      }
      if (mFail) {
        return {
          status: "fact_check_failed",
          tagCls: "attn-err",
          tagLabel: tl("off.st.fact_check_failed"),
          summary: mFail.target_label || tl("act.wf.prepare_application"),
          detail: mFail.error || mFail.summary || tl("off.milo.fail_d"),
          actions: [
            { type: "act", act: "task-resume", id: mFail.id, label: tl("act.retry"), cls: "btn accent sm" },
            { type: "link", href: "#activity", label: tl("nav.activity"), cls: "btn ghost sm" }
          ]
        };
      }
      if (mExpired) {
        var eActs = [];
        if (mExpired.result && mExpired.result.draft_file) {
          eActs.push({ type: "act", act: "office-review-draft", id: mExpired.id, label: tl("act.review"), cls: "btn accent sm" });
        }
        eActs.push({ type: "link", href: "#activity", label: tl("nav.activity"), cls: "btn ghost sm" });
        return {
          status: "interrupted",
          tagCls: "attn-soft",
          tagLabel: tl("act.app.expired"),
          summary: mExpired.target_label || tl("act.wf.prepare_application"),
          detail: tl("off.milo.exp_d"),
          actions: eActs
        };
      }
      if (mInt) {
        return {
          status: "interrupted",
          tagCls: "attn-soft",
          tagLabel: tl("off.st.interrupted"),
          summary: mInt.target_label || tl("act.wf.prepare_application"),
          detail: mInt.error || mInt.summary || tl("off.milo.int_d"),
          actions: [
            { type: "act", act: "task-resume", id: mInt.id, label: tl("act.retry"), cls: "btn accent sm" },
            { type: "link", href: "#activity", label: tl("nav.activity"), cls: "btn ghost sm" }
          ]
        };
      }
      if (mDone) {
        return {
          status: "completed",
          tagCls: "calm",
          tagLabel: tl("off.st.completed"),
          summary: mDone.target_label || tl("act.wf.prepare_application"),
          detail: tl("off.milo.done_d"),
          actions: [
            { type: "link", href: "#craft", label: tl("nav.craft"), cls: "btn ghost sm" },
            { type: "link", href: "#proof", label: tl("nav.proof"), cls: "btn ghost sm" }
          ]
        };
      }
      return {
        status: "idle",
        tagCls: "",
        tagLabel: tl("off.st.idle"),
        summary: tl("off.milo.idle"),
        detail: tl("off.milo.idle_d"),
        actions: [
          { type: "link", href: "#craft", label: tl("nav.craft"), cls: "btn ghost sm" },
          { type: "link", href: "#proof", label: tl("nav.proof"), cls: "btn ghost sm" }
        ]
      };
    }

    if (id === "iris") {
      var pend = (s.props || []).filter(function (p) { return p.status === "pending"; });
      if (pend.length > 0) {
        return {
          status: "needs_attention",
          tagCls: "attn-decision",
          tagLabel: tl("off.st.review_proposals"),
          summary: pend.length === 1 ? tl("off.iris.pend1") : t("off.iris.pend", { n: pend.length }),
          detail: tl("off.iris.pend_d"),
          attention: true,
          actions: [{ type: "link", href: "#inbox", label: tl("nav.inbox"), cls: "btn accent sm" }]
        };
      }
      return {
        status: "idle",
        tagCls: "",
        tagLabel: tl("off.st.idle"),
        summary: tl("off.iris.idle"),
        detail: tl("off.iris.idle_d"),
        actions: [{ type: "link", href: "#inbox", label: tl("nav.inbox"), cls: "btn ghost sm" }]
      };
    }

    if (id === "echo") {
      var mode = ctx.philosophyMode || "auto";
      if (mode === "off") {
        return {
          status: "idle",
          tagCls: "",
          tagLabel: tl("off.st.idle"),
          summary: tl("off.echo.off"),
          detail: tl("off.echo.off_d"),
          actions: [{ type: "link", href: "#steady", label: tl("nav.steady"), cls: "btn ghost sm" }]
        };
      }
      var modeLabel = tl("pm." + mode);
      if (modeLabel === "pm." + mode) modeLabel = mode;
      var p = ctx.perspective;
      return {
        status: "completed",
        tagCls: "calm",
        tagLabel: tl("off.st.ready"),
        summary: modeLabel,
        detail: p ? "" : tl("off.echo.loading"),
        quote: p ? p.line : "",
        question: p ? p.question : "",
        actions: [
          { type: "link", href: "#prepare", label: tl("nav.prepare"), cls: "btn ghost sm" },
          { type: "link", href: "#steady", label: tl("nav.steady"), cls: "btn ghost sm" }
        ]
      };
    }

    if (id === "nora") {
      var rec = window.HireframeReception ? window.HireframeReception.getActivePlan() : null;
      if (rec && rec.status === "running") {
        return {
          status: "working",
          tagCls: "live",
          tagLabel: tl("off.st.working"),
          summary: rec.request,
          detail: es ? "Coordinando especialistas en segundo plano." : "Coordinating specialists in background.",
          actions: [{ type: "act", act: "ws-surf-open", label: es ? "Ver contexto" : "Open Workspace", cls: "btn ghost sm" }]
        };
      }
      if (rec && (rec.status === "proposed" || rec.status === "waiting_user")) {
        return {
          status: "waiting_approval",
          tagCls: "attn-decision",
          tagLabel: tl("off.st.waiting_approval"),
          summary: rec.request,
          detail: rec.consolidated_summary || (es ? "Plan listo para revisar o confirmar." : "Plan ready to confirm or review."),
          attention: true,
          actions: [{ type: "act", act: "ws-surf-open", label: es ? "Abrir espacio" : "Open Workspace", cls: "btn accent sm" }]
        };
      }
      if (rec && rec.status === "completed") {
        return {
          status: "completed",
          tagCls: "calm",
          tagLabel: tl("off.st.completed"),
          summary: rec.request,
          detail: rec.consolidated_summary || "",
          actions: [{ type: "act", act: "ws-surf-open", label: es ? "Abrir espacio" : "Open Workspace", cls: "btn ghost sm" }]
        };
      }
      return {
        status: "idle",
        tagCls: "",
        tagLabel: tl("off.st.idle"),
        summary: es ? "Recepción lista para coordinar" : "Reception ready to coordinate",
        detail: es ? "Pide cualquier tarea arriba para delegarla en el equipo." : "Ask for any job-search task above to coordinate the team.",
        actions: [{ type: "act", act: "ws-surf-open", label: es ? "Abrir espacio" : "Open Workspace", cls: "btn ghost sm" }]
      };
    }

    // piper
    var fu = ctx.followups || [];
    var rems = (s.today && Array.isArray(s.today.reminders)) ? s.today.reminders : [];
    var stObj = ctx.stats || {};
    var totalRows = Array.isArray(stObj.rows) ? stObj.rows.length : (s.rows || []).length;
    var interCount = Array.isArray(stObj.inter) ? stObj.inter.length : 0;
    var pipeMetrics = [
      { label: tl("off.piper.k.tracked"), value: totalRows },
      { label: tl("off.piper.k.inter"), value: interCount },
      { label: tl("off.piper.k.fu"), value: fu.length }
    ];
    if (fu.length > 0 || rems.length > 0) {
      var pSum = fu.length > 0
        ? (fu.length === 1 ? tl("off.piper.fu1") : t("off.piper.fu", { n: fu.length }))
        : (rems.length === 1 ? tl("off.piper.rem1") : t("off.piper.rem", { n: rems.length }));
      return {
        status: "needs_attention",
        tagCls: "attn-soft",
        tagLabel: tl("off.st.followup_due"),
        summary: pSum,
        detail: tl("off.piper.attn_d"),
        attention: true,
        metrics: pipeMetrics,
        actions: [
          { type: "link", href: "#followups", label: tl("nav.followups"), cls: "btn accent sm" },
          { type: "link", href: "#review", label: tl("nav.review"), cls: "btn ghost sm" }
        ]
      };
    }
    return {
      status: "idle",
      tagCls: "",
      tagLabel: tl("off.st.idle"),
      summary: totalRows > 0 ? (totalRows === 1 ? tl("off.piper.tracked1") : t("off.piper.tracked", { n: totalRows })) : tl("off.piper.idle"),
      detail: tl("off.piper.idle_d"),
      metrics: pipeMetrics,
      actions: [
        { type: "link", href: "#overview", label: tl("nav.overview"), cls: "btn ghost sm" },
        { type: "link", href: "#review", label: tl("nav.review"), cls: "btn ghost sm" }
      ]
    };
  }

  /* ---------- 2:1 Isometric SVG Primitives ---------- */
  var TW = 16, TH = 8, OX = 176, OY = 68;

  function iso(gx, gy, gz) {
    return [Math.round(OX + (gx - gy) * TW), Math.round(OY + (gx + gy) * TH - (gz || 0))];
  }

  function ptsStr(arr) {
    return arr.map(function (p) { return p[0] + "," + p[1]; }).join(" ");
  }

  function svgPoly(pts, fill, stroke, cls) {
    return '<polygon' + (cls ? ' class="' + cls + '"' : "") + ' points="' + ptsStr(pts) + '"' + (fill ? ' fill="' + fill + '"' : "") + (stroke ? ' stroke="' + stroke + '" stroke-width="1"' : "") + "/>";
  }

  function svgRect(x, y, w, h, fill, cls) {
    return '<rect' + (cls ? ' class="' + cls + '"' : "") + ' x="' + Math.round(x) + '" y="' + Math.round(y) + '" width="' + Math.round(w) + '" height="' + Math.round(h) + '"' + (fill ? ' fill="' + fill + '"' : "") + "/>";
  }

  function isoDiamond(gx, gy, gz, w, d, fill, stroke, cls) {
    return svgPoly([iso(gx, gy, gz), iso(gx + w, gy, gz), iso(gx + w, gy + d, gz), iso(gx, gy + d, gz)], fill, stroke, cls);
  }

  function isoBox(gx, gy, gz, w, d, h, cTop, cLeft, cRight, cInk) {
    var t0 = iso(gx, gy, gz + h), t1 = iso(gx + w, gy, gz + h), t2 = iso(gx + w, gy + d, gz + h), t3 = iso(gx, gy + d, gz + h);
    var b1 = iso(gx + w, gy, gz), b2 = iso(gx + w, gy + d, gz), b3 = iso(gx, gy + d, gz);
    return svgPoly([t3, t2, b2, b3], cLeft, cInk) +
      svgPoly([t1, t2, b2, b1], cRight, cInk) +
      svgPoly([t0, t1, t2, t3], cTop, cInk);
  }

  function spriteAt(cx, cy, ag, st) {
    var g = BASE_GRID.slice();
    for (var r in ag.ov) g[r] = ag.ov[r];
    if (st.status === "working") { g[3] = ".hssssssh."; g[4] = ".hsksskssh"; }
    if (st.status === "completed") { g[5] = "..ssmmss.."; }
    var out = "";
    // Shadow
    out += svgRect(cx - 4, cy - 1, 8, 2, "var(--px-dark)");
    for (var y = 0; y < 14; y++) {
      for (var x = 0; x < 10; x++) {
        var c = g[y][x];
        if (c !== ".") {
          out += svgRect(cx - 5 + x, cy - 14 + y, 1, 1, ag.pal[c] || "#000");
        }
      }
    }
    // Actionable status badge above head
    if (st.status === "waiting_approval" || st.status === "needs_attention") {
      out += '<g class="iso-badge">' + svgRect(cx - 2, cy - 20, 4, 4, "var(--gold-fill)") + svgRect(cx - 1, cy - 19, 2, 2, "var(--px-dark)") + "</g>";
    } else if (st.status === "fact_check_failed" || st.status === "interrupted") {
      out += '<g class="iso-badge">' + svgRect(cx - 2, cy - 20, 4, 4, "var(--caution)") + svgRect(cx - 1, cy - 19, 2, 2, "#fff") + "</g>";
    }
    return out;
  }

  function renderIsometricSvg(agentStates, selectedId, lang, tl) {
    var ink = "var(--px-dark)";
    var wallL = "var(--px-wall)";
    var wallR = "var(--px-floor)";
    var floorA = "var(--surface-raised)";
    var floorB = "var(--px-floor)";
    var deskTop = "var(--px-desk)";
    var deskSide = "var(--px-dark)";
    var s = "";

    // Cutaway 9x8 floor slab
    var f0 = iso(0, 8, 0), f1 = iso(9, 8, 0), f2 = iso(9, 0, 0);
    var fb0 = iso(0, 8, -7), fb1 = iso(9, 8, -7), fb2 = iso(9, 0, -7);
    s += svgPoly([f0, f1, fb1, fb0], "var(--px-desk)", ink);
    s += svgPoly([f1, f2, fb2, fb1], "var(--px-dark)", ink);

    // Checkered 9x8 diamond floor
    for (var gx = 0; gx < 9; gx++) {
      for (var gy = 0; gy < 8; gy++) {
        s += isoDiamond(gx, gy, 0, 1, 1, (gx + gy) % 2 === 0 ? floorA : floorB, "var(--line)");
      }
    }

    // Back-Left Wall (gx = 0, gy = 0..8, h = 48)
    var wl0 = iso(0, 0, 0), wl1 = iso(0, 8, 0), wl2 = iso(0, 8, 48), wl3 = iso(0, 0, 48);
    s += svgPoly([wl0, wl1, wl2, wl3], wallL, ink);
    s += isoBox(0, 0, 48, 0.25, 8, 2, "var(--surface-raised)", wallL, wallR, ink);

    // Back-Right Wall (gy = 0, gx = 0..9, h = 48)
    var wr0 = iso(0, 0, 0), wr1 = iso(9, 0, 0), wr2 = iso(9, 0, 48), wr3 = iso(0, 0, 48);
    s += svgPoly([wr0, wr1, wr2, wr3], wallR, ink);
    s += isoBox(0, 0, 48, 9, 0.25, 2, "var(--surface-raised)", wallL, wallR, ink);

    // Window (gy = 0, gx = 1.2..3.2, gz = 18..40)
    s += svgPoly([iso(1.2, 0.05, 40), iso(3.2, 0.05, 40), iso(3.2, 0.05, 18), iso(1.2, 0.05, 18)], "var(--accent-soft)", ink);
    var wc = iso(1.7, 0.05, 33);
    s += svgRect(wc[0], wc[1], 7, 2, "var(--surface-raised)");

    // Framed Blueprint Hireframe mark on Back-Right Wall (gx = 3.8..4.6, gz = 26..36)
    s += svgPoly([iso(3.8, 0.05, 36), iso(4.6, 0.05, 36), iso(4.6, 0.05, 26), iso(3.8, 0.05, 26)], "var(--surface-raised)", ink);
    var mk = iso(4.1, 0.05, 32);
    s += svgRect(mk[0], mk[1], 3, 3, "var(--gold-fill)");

    // Scout's Corkboard (gy = 0, gx = 5.2..7.8, gz = 20..38)
    s += svgPoly([iso(5.2, 0.05, 38), iso(7.8, 0.05, 38), iso(7.8, 0.05, 20), iso(5.2, 0.05, 20)], "#C9A56B", ink);
    [[5.5, 33, "var(--gold-fill)"], [6.3, 32, "var(--calm)"], [7.1, 34, "var(--caution)"], [5.9, 26, "var(--surface-raised)"]].forEach(function (c) {
      var cp = iso(c[0], 0.05, c[1]);
      s += svgRect(cp[0], cp[1], 4, 4, c[2]);
    });

    // Director's Whiteboard on Back-Left Wall (gx = 0.05, gy = 1.4..3.6, gz = 19..39)
    s += svgPoly([iso(0.05, 1.4, 39), iso(0.05, 3.6, 39), iso(0.05, 3.6, 19), iso(0.05, 1.4, 19)], "var(--surface-raised)", ink);
    var wb = iso(0.05, 1.7, 33);
    s += svgRect(wb[0] + 2, wb[1], 9, 2, "var(--calm)") + svgRect(wb[0] + 2, wb[1] + 4, 6, 2, "var(--gold-fill)");

    // Wall Clock & Calendar
    var ck = iso(0.05, 4.4, 35);
    s += svgRect(ck[0] - 3, ck[1] - 3, 6, 6, "var(--surface-raised)") + svgRect(ck[0], ck[1] - 1, 1, 2, ink);

    // Depth-sorted items (props + 5 stations + 5 characters)
    var items = [];
    var plates = [];
    // Corner plant
    items.push({
      depth: 0.6,
      draw: function () {
        var p = iso(0.35, 0.35, 6);
        return isoBox(0.15, 0.15, 0, 0.5, 0.5, 5, "#A8553F", "#8A3F33", "#6B2E24", ink) +
          svgRect(p[0] - 3, p[1] - 4, 7, 3, "#2E8B57") + svgRect(p[0] - 1, p[1] - 7, 3, 3, "#3B8C68");
      }
    });
    // Filing cabinet
    items.push({
      depth: 8.2,
      draw: function () {
        return isoBox(7.8, 0.3, 0, 0.8, 0.8, 15, "var(--line-strong)", "var(--px-desk)", "var(--px-dark)", ink);
      }
    });

    AGENTS.forEach(function (ag) {
      var st = agentStates[ag.id];
      var isSel = ag.id === selectedId;
      var cgx = ag.gx - 0.45, cgy = ag.gy + 0.55;
      items.push({
        depth: ag.gx + ag.gy,
        draw: function () {
          // 1. Whole-workstation floor tile (interactive hit area + hover/selected highlight)
          var tile = isoDiamond(ag.gx - 0.65, ag.gy - 0.55, 0.4, 2.0, 1.85, "transparent", isSel ? "var(--gold-fill)" : "transparent", "iso-tile");
          // 2. Furniture + signature props
          var furn = "";
          if (ag.id === "echo") {
            furn = isoBox(ag.gx - 0.3, ag.gy - 0.3, 0, 0.9, 0.9, 5, "var(--calm)", "var(--px-desk)", "var(--px-dark)", ink) +
              isoBox(ag.gx + 0.7, ag.gy - 0.2, 0, 0.5, 0.5, 6, "#C9A56B", "#9B6D38", "#785125", ink);
            var bk = iso(ag.gx + 0.85, ag.gy - 0.05, 6.5);
            furn += svgRect(bk[0] - 2, bk[1] - 1, 4, 2, "var(--surface-raised)");
          } else {
            var desk = isoBox(ag.gx - 0.4, ag.gy - 0.35, 0, 1.3, 0.85, 8, "#C79658", "#9B6D38", "#785125", ink);
            var crt = isoBox(ag.gx - 0.15, ag.gy - 0.2, 8, 0.5, 0.4, 5, "var(--surface-raised)", "var(--line-strong)", "var(--px-dark)", ink);
            var scr = iso(ag.gx - 0.05, ag.gy + 0.21, 11);
            var scrCol = st.status === "working" ? "var(--calm)" : (st.status === "fact_check_failed" ? "var(--caution)" : "var(--px-dark)");
            var prop = "";
            if (ag.id === "scout") {
              var mg = iso(ag.gx + 0.55, ag.gy + 0.1, 9);
              prop = svgRect(mg[0], mg[1] - 2, 2, 2, "var(--gold-fill)");
            } else if (ag.id === "iris") {
              prop = isoBox(ag.gx + 0.45, ag.gy - 0.15, 8, 0.35, 0.35, 2, "var(--surface-raised)", "var(--line-strong)", "var(--px-dark)", ink);
            } else if (ag.id === "milo") {
              var lp = iso(ag.gx + 0.6, ag.gy - 0.2, 8);
              prop = svgRect(lp[0], lp[1] - 4, 2, 4, "var(--gold-fill)") + svgRect(lp[0] - 1, lp[1] - 5, 4, 2, "var(--accent)");
              if (st.status === "waiting_approval") {
                prop += isoDiamond(ag.gx + 0.2, ag.gy + 0.05, 8.2, 0.4, 0.3, "var(--gold-fill)", ink);
              } else if (st.status === "fact_check_failed") {
                prop += isoDiamond(ag.gx + 0.2, ag.gy + 0.05, 8.2, 0.4, 0.3, "var(--caution)", ink);
              }
            } else if (ag.id === "piper") {
              prop = isoBox(ag.gx + 0.45, ag.gy - 0.2, 8, 0.3, 0.3, 3, "var(--calm)", "var(--accent)", "var(--px-dark)", ink);
            } else if (ag.id === "nora") {
              prop = isoBox(ag.gx + 0.45, ag.gy - 0.15, 8, 0.35, 0.35, 2, "var(--accent)", "var(--accent-soft)", "var(--px-dark)", ink);
            }
            furn = desk + crt + svgRect(scr[0], scr[1], 4, 2, scrCol) + prop;
          }
          // 3. Character sprite
          var pos = iso(cgx, cgy, 0);
          var needsAttn = st.status === "waiting_approval" || st.status === "review_proposals" || st.status === "followup_due" || st.status === "fact_check_failed";
          var spCls = st.status === "working" ? "is-working" : (needsAttn ? "iso-badge" : "");
          var spHtml = '<g class="' + spCls + '">' + spriteAt(pos[0], pos[1], ag, st) + "</g>";
          // 3b. Contextual speech/status bubble for active or attention states
          var bubble = "";
          if (st.status === "working" || needsAttn || st.status === "completed") {
            var bTxt = st.status === "working" ? (ag.name + ": …") : (needsAttn ? "!" : "✓");
            var bFill = needsAttn ? "var(--gold-soft)" : (st.status === "working" ? "var(--accent-soft)" : "var(--calm-soft)");
            var bStroke = needsAttn ? "var(--gold-fill)" : (st.status === "working" ? "var(--accent)" : "var(--calm)");
            var bx = Math.round(pos[0] + 6), by = Math.round(pos[1] - 24);
            bubble = '<g class="iso-bubble"><rect x="' + bx + '" y="' + by + '" width="' + (bTxt.length * 4 + 6) + '" height="8" rx="1" fill="' + bFill + '" stroke="' + bStroke + '" stroke-width="0.8"/>' +
              '<text x="' + (bx + 3) + '" y="' + (by + 6) + '" font-family="var(--mono)" font-size="5.5" font-weight="700" fill="var(--ink)">' + bTxt + '</text></g>';
          }
          // 4. Subtle in-room nameplate
          var np = iso(ag.gx + 0.35, ag.gy + 0.95, 0);
          var npW = ag.name.length * 4 + 8;
          plates.push('<g class="iso-nameplate' + (isSel ? " is-selected" : "") + '">' +
            '<rect x="' + Math.round(np[0] - npW / 2) + '" y="' + Math.round(np[1] - 3) + '" width="' + npW + '" height="9" rx="1"/>' +
            '<text class="iso-name" x="' + np[0] + '" y="' + Math.round(np[1] + 4) + '" text-anchor="middle">' + ag.name + "</text></g>");
          var cls = "iso-station" + (isSel ? " is-selected" : "");
          var lbl = ag.name + ", " + st.tagLabel;
          return '<g class="' + cls + '" role="button" tabindex="0" data-act="office-select" data-agent="' + ag.id + '" aria-label="' + lbl.replace(/"/g, "&quot;") + '" aria-pressed="' + isSel + '">' +
            tile + furn + spHtml + bubble + "</g>";
        }
      });
    });

    items.sort(function (a, b) { return a.depth - b.depth; });
    items.forEach(function (it) { s += it.draw(); });
    s += plates.join("");

    var alt = tl("act.office.alt");
    return '<svg class="iso-office-svg px" viewBox="36 8 296 214" role="group" aria-label="' + alt.replace(/"/g, "&quot;") + '">' + s + "</svg>";
  }

  function countActionableItems(ctx) {
    var s = ctx.state || {};
    var tasks = s.tasks || [];
    var retried = retriedSet(tasks);
    var miloItems = tasks.filter(function (tk) {
      if (retried[tk.id] || tk.workflow !== "prepare_application") return false;
      if (tk.status === "paused_for_approval") return !tk.approval || tk.approval.state === "pending";
      return tk.status === "fact_check_failed" || tk.status === "interrupted" || tk.status === "error";
    }).length;
    var scoutItems = tasks.filter(function (tk) {
      if (retried[tk.id] || (tk.workflow !== "daily_scout" && tk.workflow !== "analyze_job")) return false;
      return tk.status === "interrupted" || tk.status === "error";
    }).length;
    var irisItems = (s.props || []).filter(function (p) { return p.status === "pending"; }).length;
    var fuList = ctx.followups || [];
    var rems = (s.today && Array.isArray(s.today.reminders)) ? s.today.reminders : [];
    var nonFuRems = rems.filter(function (r) { return r && r.kind !== "follow-up"; }).length;
    return miloItems + scoutItems + irisItems + fuList.length + nonFuRems;
  }

  /* ---------- Public View ---------- */
  function view(ctx) {
    var s = ctx.state || {};
    var es = s.lang === "es";
    var tl = ctx.tl;
    var esc = ctx.esc;
    var selectedId = s.officeAgent || "scout";

    var agentStates = {};
    AGENTS.forEach(function (ag) {
      agentStates[ag.id] = deriveAgentState(ag.id, ctx);
    });

    var selAg = agentById(selectedId);
    var selSt = agentStates[selAg.id];
    var portraitHtml = window.HFAgents ? window.HFAgents.sprite(selAg.id, 4, 0, 13, selSt.status === "working" ? "working" : (selSt.status === "completed" ? "pleased" : "idle")) : "";

    var recentRows = (s.activity || []).filter(function (r) {
      return window.HFAgents ? window.HFAgents.key(r.actor) === selAg.id : (r.actor || "").toLowerCase() === selAg.actor;
    }).slice(-3).reverse();

    var actionsHtml = selSt.actions.map(function (a) {
      if (a.type === "link") return '<a class="' + a.cls + '" href="' + esc(a.href) + '">' + esc(a.label) + "</a>";
      return '<button type="button" class="' + a.cls + '" data-act="' + esc(a.act) + '"' + (a.id ? ' data-id="' + esc(a.id) + '"' : "") + ">" + esc(a.label) + "</button>";
    }).join("");

    var recentHtml = recentRows.length
      ? '<div class="off-recent"><span class="label">' + esc(tl("off.recent")) + '</span><ul>' +
        recentRows.map(function (r) { return '<li><strong class="off-act-lbl">' + esc(r.action) + '</strong><span class="muted">' + esc(r.detail || r.time) + "</span></li>"; }).join("") +
        "</ul></div>"
      : "";

    var attnCount = countActionableItems(ctx);
    var teamSub = attnCount === 0 ? tl("off.team.quiet") : (attnCount === 1 ? tl("off.team.one") : ctx.t("off.team.many", { n: attnCount }));

    var quoteHtml = selSt.quote
      ? '<blockquote class="off-quote"><p>' + esc(selSt.quote) + "</p>" + (selSt.question ? '<p class="muted small">' + esc(selSt.question) + "</p>" : "") + "</blockquote>"
      : "";
    var metricsHtml = selSt.metrics
      ? '<div class="off-stats">' + selSt.metrics.map(function (m) {
        return '<div class="off-stat"><strong class="num">' + esc(m.value) + '</strong><span class="muted small">' + esc(m.label) + "</span></div>";
      }).join("") + "</div>"
      : "";

    var specRecipes = window.HireframeRecipes
      ? window.HireframeRecipes.getRecipes(selAg.id)
      : [];
    var specRecHtml = specRecipes.length
      ? '<div class="off-recent"><span class="label">' + esc(es ? "Actividades de " + selAg.name : selAg.name + " activities") + '</span><div style="display:grid;gap:6px">' +
        specRecipes.map(function (rc) {
          var title = rc.title ? (rc.title[es ? "es" : "en"] || rc.title.en) : rc.id;
          return '<button type="button" class="btn sm ghost" style="text-align:left;justify-content:flex-start" data-act="recipe-open" data-recipe="' + esc(rc.id) + '">' + esc(title) + '</button>';
        }).join("") + '</div></div>'
      : "";

    var inspectorHtml = '<aside class="card c4 office-inspector" aria-live="polite">' +
      '<div class="off-insp-head">' +
      '<div class="off-insp-id">' + (portraitHtml ? '<span class="agent-px">' + portraitHtml + "</span>" : "") +
      '<div><h2>' + esc(selAg.name) + '</h2><p class="muted small">' + esc(selAg.role[es ? 1 : 0]) + "</p></div></div>" +
      '<span class="tag ' + esc(selSt.tagCls) + '">' + esc(selSt.tagLabel) + "</span>" +
      "</div>" +
      '<div class="off-work-box"><strong>' + esc(selSt.summary) + "</strong>" + (selSt.detail ? '<p class="muted small">' + esc(selSt.detail) + "</p>" : "") + quoteHtml + metricsHtml + "</div>" +
      '<div class="fu-actions">' + actionsHtml + "</div>" +
      specRecHtml +
      recentHtml +
      "</aside>";

    var stationBar = '<div class="iso-a11y-stations" role="group" aria-label="' + esc(tl("off.roster.h")) + '">' +
      AGENTS.map(function (ag) {
        var st = agentStates[ag.id];
        var isSel = ag.id === selAg.id;
        return '<button type="button" class="iso-station-btn" data-act="office-select" data-agent="' + ag.id + '" aria-pressed="' + isSel + '">' +
          '<strong>' + esc(ag.name) + '</strong> <span class="muted">' + esc(st.tagLabel) + '</span></button>';
      }).join("") + '</div>';

    var stageHtml = '<section class="card c8 iso-stage">' +
      '<div class="card-head"><h2>' + esc(tl("off.room.h")) + '</h2><p>' + esc(teamSub) + "</p></div>" +
      '<div class="iso-wrap">' + renderIsometricSvg(agentStates, selAg.id, s.lang, tl) + stationBar + "</div>" +
      "</section>";

    var rosterHtml = '<section class="card c12"><div class="card-head"><h2>' + esc(tl("off.roster.h")) + '</h2></div>' +
      '<div class="office-roster" role="group" aria-label="' + esc(tl("off.roster.h")) + '">' +
      AGENTS.map(function (ag) {
        var st = agentStates[ag.id];
        var isSel = ag.id === selAg.id;
        var sp = window.HFAgents ? window.HFAgents.sprite(ag.id, 3, 0, 10, st.status === "working" ? "working" : "idle") : "";
        return '<button type="button" class="off-card" data-act="office-select" data-agent="' + ag.id + '" aria-pressed="' + isSel + '">' +
          '<div class="off-card-top">' + (sp ? '<span class="agent-px">' + sp + "</span>" : "") +
          '<div><strong>' + esc(ag.name) + '</strong><span class="tag ' + esc(st.tagCls) + '">' + esc(st.tagLabel) + "</span></div></div>" +
          '<p class="muted small">' + esc(st.summary) + "</p>" +
          "</button>";
      }).join("") +
      "</div></section>";

    var corruptHtml = s.tasksCorrupted
      ? '<div class="callout caution c12"><i>!</i><div><p>' + esc(tl("act.tasks.corrupt")) + "</p></div></div>"
      : "";

    var receptionHtml = window.HireframeReception
      ? window.HireframeReception.render()
      : "";

    var catalogueHtml = window.HireframeRecipes
      ? '<section class="card c12"><div class="card-head"><h2>' + esc(es ? "Catálogo de actividades" : "Guided activities") + '</h2><p>' + esc(es ? "Elige una actividad para iniciarla con contexto real y revisar el resultado antes de guardar." : "Choose an activity to run with your real workspace context and review before saving.") + '</p></div>' + window.HireframeRecipes.renderCatalogue() + '</section>'
      : "";

    return '<div class="grid12">' + corruptHtml + receptionHtml + stageHtml + inspectorHtml + rosterHtml + catalogueHtml + "</div>";
  }

  window.HireframeOffice = {
    agents: AGENTS,
    deriveAgentState: deriveAgentState,
    view: view
  };
})();
