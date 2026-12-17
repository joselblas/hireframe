/* Hireframe Workspace Surface: reusable ~80% viewport overlay for Agent Browser,
   Document Viewer, and Task/Agent Context. Preserves active task & session across views. */
(function (root) {
  "use strict";

  var STORAGE_KEY = "hf.wsSurface";
  var ctx = {
    lang: "en",
    hasServer: false,
    srvApi: null,
    toast: null,
    esc: null,
    rows: [],
    tasks: [],
    activity: [],
    onRefresh: null,
    onEditRow: null,
    onAskReception: null
  };

  var ws = {
    open: false,
    minimized: false,
    maximized: false,
    mode: "document", // document | browser | context
    agentId: "nora",
    title: "",
    subtitle: "",
    taskId: "",
    planId: "",
    docsLoading: false,
    docsLoaded: false,
    docs: [],
    drawerOpen: true,
    docPath: "",
    docData: null,
    docError: "",
    virtualDoc: null, // { type: 'opportunity'|'draft'|'result', title, subtitle, meta, content, rowIdx, url, taskId, draftData }
    draftNote: "",
    pdfBlobUrl: "",
    browserLoading: false,
    browserRuntime: null,
    browserSession: null,
    fillPermission: "disabled",
    browserUrl: "",
    snapshotUrl: "",
    autoRefresh: false,
    inspectorOpen: true,
    blockedNotice: ""
  };

  var _snapTimer = null;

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

  function saveSession() {
    try {
      if (typeof sessionStorage === "undefined") return;
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify({
        mode: ws.mode,
        minimized: ws.minimized,
        docPath: ws.docPath,
        url: ws.browserUrl,
        taskId: ws.taskId
      }));
    } catch (e) { /* ignore */ }
  }

  function loadSession() {
    try {
      if (typeof sessionStorage === "undefined") return;
      var raw = sessionStorage.getItem(STORAGE_KEY);
      if (!raw) return;
      var d = JSON.parse(raw);
      if (d && typeof d === "object") {
        if (d.mode === "document" || d.mode === "browser" || d.mode === "context") ws.mode = d.mode;
        if (d.docPath) ws.docPath = String(d.docPath);
        if (d.url) ws.browserUrl = String(d.url);
        if (d.taskId) ws.taskId = String(d.taskId);
      }
    } catch (e) { /* ignore */ }
  }

  /* ---------- Strict HTML-escaping Markdown Renderer ---------- */
  function formatInline(raw) {
    var s = escHtml(raw);
    // Inline code first
    var codeSlots = [];
    s = s.replace(/`([^`]+)`/g, function (_m, inner) {
      var id = "@@CODE" + codeSlots.length + "@@";
      codeSlots.push("<code>" + inner + "</code>");
      return id;
    });
    // Safe https?:// links only
    s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, function (_m, label, href) {
      return '<a href="' + href + '" target="_blank" rel="noopener noreferrer">' + label + "</a>";
    });
    s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    s = s.replace(/\*([^*]+)\*/g, "<em>$1</em>");
    codeSlots.forEach(function (html, idx) {
      s = s.replace("@@CODE" + idx + "@@", html);
    });
    return s;
  }

  function renderMarkdown(md) {
    var lines = String(md || "").replace(/\r\n/g, "\n").split("\n");
    var out = [];
    var inCode = false;
    var codeBuf = [];
    var listType = "";
    var para = [];

    function flushPara() {
      if (!para.length) return;
      out.push("<p>" + formatInline(para.join(" ")) + "</p>");
      para = [];
    }
    function closeList() {
      if (!listType) return;
      out.push(listType === "ol" ? "</ol>" : "</ul>");
      listType = "";
    }

    for (var i = 0; i < lines.length; i++) {
      var ln = lines[i];
      if (/^```/.test(ln.trim())) {
        flushPara();
        closeList();
        if (!inCode) {
          inCode = true;
          codeBuf = [];
        } else {
          out.push("<pre><code>" + escHtml(codeBuf.join("\n")) + "</code></pre>");
          inCode = false;
        }
        continue;
      }
      if (inCode) {
        codeBuf.push(ln);
        continue;
      }
      var tr = ln.trim();
      if (!tr) {
        flushPara();
        closeList();
        continue;
      }
      if (/^(-{3,}|\*{3,})$/.test(tr)) {
        flushPara();
        closeList();
        out.push("<hr>");
        continue;
      }
      var hm = /^(#{1,4})\s+(.+)$/.exec(tr);
      if (hm) {
        flushPara();
        closeList();
        var lvl = hm[1].length;
        out.push("<h" + lvl + ">" + formatInline(hm[2]) + "</h" + lvl + ">");
        continue;
      }
      if (/^>\s?/.test(tr)) {
        flushPara();
        closeList();
        out.push("<blockquote>" + formatInline(tr.replace(/^>\s?/, "")) + "</blockquote>");
        continue;
      }
      var ulm = /^[-*+]\s+(.+)$/.exec(tr);
      if (ulm) {
        flushPara();
        if (listType !== "ul") {
          closeList();
          listType = "ul";
          out.push("<ul>");
        }
        out.push("<li>" + formatInline(ulm[1]) + "</li>");
        continue;
      }
      var olm = /^\d+\.\s+(.+)$/.exec(tr);
      if (olm) {
        flushPara();
        if (listType !== "ol") {
          closeList();
          listType = "ol";
          out.push("<ol>");
        }
        out.push("<li>" + formatInline(olm[1]) + "</li>");
        continue;
      }
      closeList();
      para.push(tr);
    }
    if (inCode) out.push("<pre><code>" + escHtml(codeBuf.join("\n")) + "</code></pre>");
    flushPara();
    closeList();
    return '<div class="ws-md">' + out.join("\n") + "</div>";
  }

  function renderCsvTable(rawText) {
    var rows = String(rawText || "").replace(/\r\n/g, "\n").split("\n").filter(Boolean).slice(0, 120);
    if (!rows.length) return '<p class="muted">' + escHtml(txt("Empty CSV file.", "Archivo CSV vacío.")) + "</p>";
    function splitCsv(line) {
      var res = [], cur = "", q = false;
      for (var i = 0; i < line.length; i++) {
        var ch = line[i];
        if (ch === '"') { q = !q; continue; }
        if (ch === "," && !q) { res.push(cur); cur = ""; continue; }
        cur += ch;
      }
      res.push(cur);
      return res;
    }
    var head = splitCsv(rows[0]);
    var body = rows.slice(1).map(splitCsv);
    return '<div class="table-wrap"><table class="craft-table"><thead><tr>' +
      head.map(function (c) { return "<th>" + escHtml(c) + "</th>"; }).join("") +
      "</tr></thead><tbody>" +
      body.map(function (r) {
        return "<tr>" + head.map(function (_h, idx) { return "<td>" + escHtml(r[idx] || "") + "</td>"; }).join("") + "</tr>";
      }).join("") +
      "</tbody></table></div>";
  }

  /* ---------- Data Fetching ---------- */
  function revokePdf() {
    if (ws.pdfBlobUrl && typeof URL !== "undefined" && URL.revokeObjectURL) {
      try { URL.revokeObjectURL(ws.pdfBlobUrl); } catch (e) {}
    }
    ws.pdfBlobUrl = "";
  }

  function revokeSnapshot() {
    if (ws.snapshotUrl && typeof URL !== "undefined" && URL.revokeObjectURL) {
      try { URL.revokeObjectURL(ws.snapshotUrl); } catch (e) {}
    }
    ws.snapshotUrl = "";
  }

  function stopAutoRefresh() {
    if (_snapTimer) {
      clearTimeout(_snapTimer);
      _snapTimer = null;
    }
  }

  function scheduleAutoRefresh() {
    stopAutoRefresh();
    if (!ws.open || ws.minimized || ws.mode !== "browser" || !ws.autoRefresh) return;
    if (!ws.browserSession || !ws.browserSession.active) return;
    _snapTimer = setTimeout(function () {
      _snapTimer = null;
      refreshBrowserStatus(true);
    }, 2500);
  }

  function loadDocsList() {
    if (!ctx.hasServer || !ctx.srvApi) return;
    ws.docsLoading = true;
    render();
    ctx.srvApi("workspace/docs").then(function (r) { return r.json(); }).then(function (d) {
      ws.docsLoading = false;
      ws.docsLoaded = true;
      ws.docs = Array.isArray(d.documents) ? d.documents : [];
      if (!ws.virtualDoc && !ws.docPath && ws.docs.length) {
        openDocPath(ws.docs[0].path);
        return;
      }
      render();
    }).catch(function (e) {
      ws.docsLoading = false;
      ws.docError = (e && e.message) || "Could not load workspace documents.";
      render();
    });
  }

  function openDocPath(relPath) {
    if (!relPath) return;
    ws.virtualDoc = null;
    ws.docPath = relPath;
    ws.docError = "";
    ws.docData = null;
    revokePdf();
    saveSession();
    render();
    if (!ctx.hasServer || !ctx.srvApi) return;
    ctx.srvApi("workspace/docs/read?path=" + encodeURIComponent(relPath))
      .then(function (r) { return r.json(); })
      .then(function (d) {
        ws.docData = d;
        ws.title = d.name || relPath;
        ws.subtitle = d.category || "";
        if (d.is_binary && d.ext === ".pdf") {
          return ctx.srvApi("workspace/docs/raw?path=" + encodeURIComponent(relPath))
            .then(function (rr) { return rr.blob(); })
            .then(function (blob) {
              if (typeof URL !== "undefined" && URL.createObjectURL) {
                ws.pdfBlobUrl = URL.createObjectURL(blob);
              }
              render();
            });
        }
        render();
      })
      .catch(function (e) {
        ws.docError = (e && e.message) || "Failed to read document.";
        render();
      });
  }

  function refreshBrowserStatus(withSnapshot) {
    if (!ctx.hasServer || !ctx.srvApi) return;
    ctx.srvApi("browser/status").then(function (r) { return r.json(); }).then(function (d) {
      ws.browserRuntime = d.runtime || null;
      ws.browserSession = d.session || null;
      ws.fillPermission = d.fill_permission || "disabled";
      if (ws.browserSession && ws.browserSession.url && !ws.browserUrl) {
        ws.browserUrl = ws.browserSession.url;
      }
      if (withSnapshot && ws.browserSession && ws.browserSession.active) {
        fetchSnapshot();
      } else {
        render();
      }
      scheduleAutoRefresh();
    }).catch(function () {
      render();
    });
  }

  function fetchSnapshot() {
    if (!ctx.hasServer || !ctx.srvApi) return;
    ctx.srvApi("browser/snapshot").then(function (r) { return r.blob(); }).then(function (blob) {
      revokeSnapshot();
      if (typeof URL !== "undefined" && URL.createObjectURL) {
        ws.snapshotUrl = URL.createObjectURL(blob);
      }
      render();
    }).catch(function () {
      render();
    });
  }

  function browserPost(endpoint, payload, thenInspect) {
    if (!ctx.hasServer || !ctx.srvApi) return;
    ws.browserLoading = true;
    ws.blockedNotice = "";
    render();
    ctx.srvApi("browser/" + endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload || {})
    }).then(function (r) { return r.json(); }).then(function (d) {
      ws.browserLoading = false;
      if (d.session) ws.browserSession = d.session;
      if (ws.browserSession && ws.browserSession.url) ws.browserUrl = ws.browserSession.url;
      if (thenInspect && ws.browserSession && ws.browserSession.active) {
        return browserPost("inspect", { actor: "user" }, false);
      }
      if (ws.browserSession && ws.browserSession.active) {
        fetchSnapshot();
      }
      render();
      scheduleAutoRefresh();
    }).catch(function (e) {
      ws.browserLoading = false;
      var msg = (e && e.message) || "Browser action failed.";
      try {
        var parsed = JSON.parse(msg);
        if (parsed && parsed.error) msg = parsed.error;
      } catch (_ignore) {}
      ws.blockedNotice = msg;
      notify(msg);
      refreshBrowserStatus(false);
    });
  }

  /* ---------- Public API ---------- */
  function setContext(nextCtx) {
    if (!nextCtx) return;
    Object.keys(nextCtx).forEach(function (k) {
      ctx[k] = nextCtx[k];
    });
    if (ws.open && !ws.minimized) render();
  }

  function syncTasks(tasks) {
    ctx.tasks = Array.isArray(tasks) ? tasks : [];
    if (ws.open && ws.taskId && ws.virtualDoc && ws.virtualDoc.type === "draft") {
      var tk = ctx.tasks.find(function (t) { return t.id === ws.taskId; });
      if (tk && ws.virtualDoc.draftData) {
        ws.virtualDoc.draftData.status = tk.status;
        ws.virtualDoc.draftData.approval = tk.approval;
      }
    }
    if (ws.open) render();
  }

  function open(opts) {
    opts = opts || {};
    ws.open = true;
    ws.minimized = false;
    if (opts.mode) ws.mode = opts.mode;
    if (opts.agentId) ws.agentId = opts.agentId;
    if (opts.title) ws.title = opts.title;
    if (opts.subtitle != null) ws.subtitle = opts.subtitle;
    if (opts.taskId != null) ws.taskId = opts.taskId;
    if (opts.planId != null) ws.planId = opts.planId;
    if (opts.virtualDoc) ws.virtualDoc = opts.virtualDoc;
    if (opts.docPath) {
      openDocPath(opts.docPath);
    } else if (ws.mode === "document" && !ws.docsLoaded && ctx.hasServer) {
      loadDocsList();
    }
    if (ws.mode === "browser" && ctx.hasServer) {
      refreshBrowserStatus(true);
    }
    saveSession();
    render();
  }

  function openOpportunity(rowIdx, opts) {
    opts = opts || {};
    var r = (ctx.rows && ctx.rows[rowIdx]) || null;
    if (!r) return;
    var raw = r.raw || {};
    var url = raw.url || "";
    var lines = [
      "# " + (r.company || "Company") + " — " + (r.role || "Role"),
      "",
      "- **Status:** " + (r.stateText || raw.status || "new"),
      "- **Score:** " + (r.score != null ? r.score.toFixed(1) : "—"),
      "- **Source:** " + (r.source || "—"),
      "- **Gate:** " + (r.gate || (r.gated ? "fail" : "pass")),
      (url ? "- **URL:** [" + url + "](" + url + ")" : ""),
      "",
      "## Notes & Evidence",
      r.notes ? r.notes : txt("No notes recorded yet.", "Sin notas registradas todavía.")
    ].filter(Boolean).join("\n");

    open({
      mode: opts.mode || "document",
      agentId: "scout",
      title: (r.company || "") + " · " + (r.role || ""),
      subtitle: txt("Opportunity", "Oportunidad"),
      virtualDoc: {
        type: "opportunity",
        title: (r.company || "") + " — " + (r.role || ""),
        subtitle: txt("Opportunity record", "Ficha de oportunidad"),
        content: lines,
        rowIdx: rowIdx,
        url: url
      }
    });
    if (!ws.docsLoaded && ctx.hasServer) loadDocsList();
  }

  function openTaskDraft(taskId) {
    if (!taskId) return;
    ws.taskId = taskId;
    ws.draftNote = "";
    open({
      mode: "document",
      agentId: "milo",
      taskId: taskId,
      title: txt("Application draft review", "Revisión de borrador"),
      subtitle: taskId,
      virtualDoc: {
        type: "draft",
        title: txt("Loading draft...", "Cargando borrador..."),
        subtitle: taskId,
        content: "",
        taskId: taskId,
        loading: true
      }
    });
    if (!ws.docsLoaded && ctx.hasServer) loadDocsList();
    if (!ctx.hasServer || !ctx.srvApi) return;
    ctx.srvApi("tasks/" + encodeURIComponent(taskId) + "/draft")
      .then(function (r) { return r.json(); })
      .then(function (d) {
        ws.title = d.target_label || txt("Draft review", "Revisión de borrador");
        ws.subtitle = d.draft_file || taskId;
        ws.virtualDoc = {
          type: "draft",
          title: d.target_label || d.draft_file || taskId,
          subtitle: d.draft_file || "",
          content: d.content || "",
          taskId: taskId,
          draftData: d,
          loading: false
        };
        render();
      })
      .catch(function (e) {
        ws.virtualDoc = {
          type: "draft",
          title: txt("Could not load draft", "No se pudo cargar el borrador"),
          subtitle: taskId,
          content: (e && e.message) || "Error",
          taskId: taskId,
          loading: false
        };
        render();
      });
  }

  function openBrowser(url, meta) {
    meta = meta || {};
    if (url) ws.browserUrl = url;
    open({
      mode: "browser",
      agentId: meta.agentId || "scout",
      title: meta.title || txt("Agent Browser", "Navegador de agente"),
      subtitle: url || txt("Controlled workspace browser", "Navegador controlado del espacio"),
      taskId: meta.taskId || ws.taskId
    });
    if (ctx.hasServer && ctx.srvApi && url) {
      browserPost("start", {
        headless: false,
        url: url,
        agent_id: meta.agentId || "scout",
        task_id: meta.taskId || ""
      }, true);
    }
  }

  function minimize() {
    if (!ws.open) return;
    ws.minimized = true;
    stopAutoRefresh();
    saveSession();
    render();
  }

  function restore() {
    ws.open = true;
    ws.minimized = false;
    saveSession();
    render();
    scheduleAutoRefresh();
  }

  function close() {
    ws.open = false;
    ws.minimized = false;
    stopAutoRefresh();
    saveSession();
    render();
  }

  function isOpen() { return ws.open; }
  function isMinimized() { return ws.open && ws.minimized; }
  function getState() { return Object.assign({}, ws); }

  /* ---------- Rendering ---------- */
  function statusBadge() {
    if (ws.mode === "browser" && ws.browserSession) {
      var st = ws.browserSession.status || "idle";
      var cls = st === "ready" || st === "busy" ? "live" : st === "waiting_user" ? "attn-decision" : st === "error" ? "attn-err" : "";
      return '<span class="tag ' + cls + '">' + escHtml("Browser: " + st) + "</span>";
    }
    if (ws.taskId && ctx.tasks) {
      var tk = ctx.tasks.find(function (t) { return t.id === ws.taskId; });
      if (tk) {
        var c = tk.status === "running" ? "live" : tk.status === "paused_for_approval" ? "attn-decision" : tk.status === "completed" ? "calm" : "";
        return '<span class="tag ' + c + '">' + escHtml(tk.status) + "</span>";
      }
    }
    return '<span class="tag">' + escHtml(txt("Workspace", "Espacio")) + "</span>";
  }

  function renderDocTab() {
    var cats = {};
    ws.docs.forEach(function (d) {
      var c = d.category || "workspace";
      if (!cats[c]) cats[c] = [];
      cats[c].push(d);
    });
    var listHtml = "";
    if (!ctx.hasServer) {
      listHtml = '<p class="muted small">' + escHtml(txt("Connect local server to browse workspace files.", "Conecta el servidor local para listar documentos.")) + "</p>";
    } else if (ws.docsLoading && !ws.docs.length) {
      listHtml = '<p class="muted small">' + escHtml(txt("Loading documents...", "Cargando documentos...")) + "</p>";
    } else {
      Object.keys(cats).forEach(function (cat) {
        listHtml += '<div class="ws-doc-group"><span class="label">' + escHtml(cat) + "</span>";
        cats[cat].forEach(function (d) {
          var active = !ws.virtualDoc && ws.docPath === d.path;
          listHtml += '<button type="button" class="ws-doc-item' + (active ? " is-active" : "") + '" data-act="ws-surf-doc" data-path="' + escHtml(d.path) + '">' +
            '<strong>' + escHtml(d.name) + '</strong><span class="muted small">' + escHtml(d.updated_at.slice(0, 10)) + "</span></button>";
        });
        listHtml += "</div>";
      });
      if (!ws.docs.length) {
        listHtml = '<p class="muted small">' + escHtml(txt("No documents found in workspace yet.", "Aún no hay documentos en el espacio.")) + "</p>";
      }
    }

    var viewerHtml = "";
    if (ws.virtualDoc) {
      var vd = ws.virtualDoc;
      var actBar = "";
      if (vd.type === "opportunity") {
        actBar = '<div class="fu-actions" style="margin-bottom:14px">' +
          (vd.url ? '<button type="button" class="btn sm accent" data-act="ws-surf-url" data-url="' + escHtml(vd.url) + '">' + escHtml(txt("Open in Agent Browser", "Abrir en Navegador")) + "</button>" : "") +
          '<button type="button" class="btn sm ghost" data-act="ws-surf-edit-row" data-i="' + escHtml(vd.rowIdx) + '">' + escHtml(txt("Edit record", "Editar ficha")) + "</button>" +
          "</div>";
      } else if (vd.type === "draft" && vd.draftData) {
        var dd = vd.draftData;
        var canDecide = dd.status === "paused_for_approval" && dd.approval && (dd.approval.state === "pending" || dd.approval.state === "expired");
        var fresh = dd.freshness === "fresh"
          ? '<span class="tag calm">' + escHtml(txt("Verified fresh", "Verificado")) + "</span>"
          : '<span class="tag attn-soft">' + escHtml(txt("Stale / expired", "Caducado")) + "</span>";
        actBar = '<div class="ws-draft-bar">' + fresh +
          '<span class="muted small">' + escHtml(dd.freshness_reason || txt("Manual submission only.", "Envío manual obligatorio.")) + "</span></div>";
        if (canDecide) {
          actBar += '<div class="fu-actions" style="margin:10px 0 14px">' +
            '<input type="text" id="wsDraftNote" placeholder="' + escHtml(txt("Optional decision note", "Nota opcional")) + '" value="' + escHtml(ws.draftNote || "") + '" style="flex:1;min-width:180px">' +
            (dd.freshness === "fresh" ? '<button type="button" class="btn sm accent" data-act="ws-surf-approve" data-id="' + escHtml(vd.taskId) + '">' + escHtml(txt("Approve (manual submit)", "Aprobar (envío manual)")) + "</button>" : "") +
            '<button type="button" class="btn sm ghost" data-act="ws-surf-reject" data-id="' + escHtml(vd.taskId) + '">' + escHtml(txt("Reject", "Rechazar")) + "</button>" +
            "</div>";
        }
      }
      viewerHtml = '<div class="ws-doc-head"><h2>' + escHtml(vd.title) + '</h2>' + (vd.subtitle ? '<p class="muted small">' + escHtml(vd.subtitle) + "</p>" : "") + "</div>" +
        actBar +
        (vd.loading ? '<p class="muted">' + escHtml(txt("Loading...", "Cargando...")) + "</p>" : renderMarkdown(vd.content || ""));
    } else if (ws.docError) {
      viewerHtml = '<div class="callout caution"><div><p>' + escHtml(ws.docError) + "</p></div></div>";
    } else if (ws.docData) {
      var doc = ws.docData;
      var body = "";
      if (doc.is_binary && doc.ext === ".pdf") {
        body = ws.pdfBlobUrl
          ? '<iframe class="ws-pdf-frame" src="' + escHtml(ws.pdfBlobUrl) + '" title="' + escHtml(doc.name) + '"></iframe>'
          : '<p class="muted">' + escHtml(txt("Loading PDF...", "Cargando PDF...")) + "</p>";
      } else if (doc.ext === ".md") {
        body = renderMarkdown(doc.content);
      } else if (doc.ext === ".json") {
        var pretty = doc.content;
        try { pretty = JSON.stringify(JSON.parse(doc.content), null, 2); } catch (_e) {}
        body = '<pre class="draft-pre">' + escHtml(pretty) + "</pre>";
      } else if (doc.ext === ".csv") {
        body = renderCsvTable(doc.content);
      } else {
        body = '<pre class="draft-pre">' + escHtml(doc.content) + "</pre>";
      }
      var docActs = (doc.category === "cv" || doc.category === "profile")
        ? '<button type="button" class="btn sm ghost" data-act="ws-surf-ask-cv" data-path="' + escHtml(doc.path) + '">' + escHtml(txt("Ask Nora to review", "Pedir revisión a Nora")) + "</button>"
        : "";
      viewerHtml = '<div class="ws-doc-head"><div><h2>' + escHtml(doc.name) + '</h2><p class="muted small">' + escHtml(doc.path + " · " + doc.updated_at) + (doc.truncated ? " · truncated" : "") + "</p></div>" + docActs + "</div>" + body;
    } else {
      viewerHtml = '<p class="muted">' + escHtml(txt("Select a document from the left or open an opportunity/draft.", "Elige un documento de la izquierda o abre una oferta o borrador.")) + "</p>";
    }

    return '<div class="ws-doc-layout' + (ws.drawerOpen ? "" : " is-collapsed") + '">' +
      '<aside class="ws-doc-drawer">' +
      '<div class="ws-drawer-head"><strong>' + escHtml(txt("Documents", "Documentos")) + '</strong>' +
      (ctx.hasServer ? '<button type="button" class="btn sm quiet" data-act="ws-surf-docs-refresh">' + escHtml(txt("Refresh", "Actualizar")) + "</button>" : "") +
      "</div>" +
      '<div class="ws-doc-list">' + listHtml + "</div>" +
      "</aside>" +
      '<section class="ws-doc-pane">' +
      '<div style="margin-bottom:8px"><button type="button" class="btn sm quiet" data-act="ws-surf-drawer-toggle">' + escHtml(ws.drawerOpen ? txt("Hide list", "Ocultar lista") : txt("Show list", "Mostrar lista")) + "</button></div>" +
      '<div class="ws-reading-col">' + viewerHtml + "</div>" +
      "</section></div>";
  }

  function renderBrowserTab() {
    if (!ctx.hasServer) {
      return '<div class="callout"><div><p>' + escHtml(txt("Start the Hireframe local server (`hireframe serve`) to use the Agent Browser.", "Inicia el servidor local de Hireframe (`hireframe serve`) para usar el Navegador de agente.")) + "</p></div></div>";
    }
    var rt = ws.browserRuntime || {};
    var sess = ws.browserSession || {};
    var active = !!sess.active;
    var rtBanner = rt.available === false
      ? '<div class="callout caution" style="margin-bottom:12px"><div><strong>' + escHtml(txt("Playwright browser runtime unavailable", "Runtime de navegador Playwright no disponible")) + '</strong><p class="muted small">' + escHtml(rt.reason || "") + " " + escHtml(rt.install_hint || "") + "</p></div></div>"
      : '<div class="ws-rt-bar"><span class="tag calm">' + escHtml(rt.engine || "playwright-chromium") + '</span><span class="muted small">' + escHtml(txt("Isolated profile (cookies/passwords never sent to AI models). Submit always requires your action.", "Perfil aislado (cookies/contraseñas nunca se envían a modelos). Enviar siempre requiere tu acción.")) + "</span></div>";

    var attnBanner = "";
    if (ws.blockedNotice) {
      attnBanner += '<div class="callout caution" style="margin-bottom:10px"><div><p>' + escHtml(ws.blockedNotice) + "</p></div></div>";
    }
    if (sess.status === "waiting_user" || sess.attention_reason) {
      attnBanner += '<div class="callout" style="margin-bottom:10px"><div><strong>' + escHtml(txt("Manual step required", "Intervención manual requerida")) + '</strong><p class="muted small">' + escHtml(sess.attention_reason || txt("Complete the step in the browser window, then return control.", "Completa el paso en la ventana del navegador y devuelve el control.")) + "</p></div></div>";
    }

    var toolbar = '<div class="ws-br-toolbar">' +
      (!active
        ? '<button type="button" class="btn sm accent" data-act="ws-br-start" data-headless="0"' + (rt.available === false ? " disabled" : "") + '>' + escHtml(txt("Start Browser", "Iniciar navegador")) + '</button>' +
          '<button type="button" class="btn sm ghost" data-act="ws-br-start" data-headless="1"' + (rt.available === false ? " disabled" : "") + '>' + escHtml(txt("Start Headless", "Iniciar sin ventana")) + "</button>"
        : '<button type="button" class="btn sm caution" data-act="ws-br-stop">' + escHtml(txt("Stop", "Detener")) + "</button>" +
          '<button type="button" class="btn sm ghost" data-act="ws-br-nav" data-nav="back">←</button>' +
          '<button type="button" class="btn sm ghost" data-act="ws-br-nav" data-nav="forward">→</button>' +
          '<button type="button" class="btn sm ghost" data-act="ws-br-nav" data-nav="reload">↻</button>') +
      '<input type="url" id="wsBrUrl" value="' + escHtml(ws.browserUrl || sess.url || "") + '" placeholder="https://..." style="flex:1;min-width:220px">' +
      '<button type="button" class="btn sm accent" data-act="ws-br-go"' + (rt.available === false ? " disabled" : "") + '>' + escHtml(txt("Go", "Ir")) + "</button>" +
      "</div>";

    var ctrlBar = active
      ? '<div class="ws-br-controls">' +
        '<span class="tag">' + escHtml(txt("Control: ", "Control: ") + (sess.control_mode || "user")) + "</span>" +
        (sess.status === "paused"
          ? '<button type="button" class="btn sm accent" data-act="ws-br-resume">' + escHtml(txt("Resume", "Reanudar")) + "</button>"
          : '<button type="button" class="btn sm ghost" data-act="ws-br-pause">' + escHtml(txt("Pause", "Pausar")) + "</button>") +
        (sess.control_mode === "user"
          ? '<button type="button" class="btn sm accent" data-act="ws-br-return">' + escHtml(txt("Return control to agent", "Devolver control al agente")) + "</button>"
          : '<button type="button" class="btn sm ghost" data-act="ws-br-take">' + escHtml(txt("Take manual control", "Tomar control manual")) + "</button>") +
        '<button type="button" class="btn sm ghost" data-act="ws-br-inspect">' + escHtml(txt("Inspect page", "Inspeccionar")) + "</button>" +
        '<button type="button" class="btn sm ghost" data-act="ws-br-snap">' + escHtml(txt("Refresh view", "Refrescar vista")) + "</button>" +
        '<button type="button" class="btn sm ' + (ws.autoRefresh ? "accent" : "quiet") + '" data-act="ws-br-auto">' + escHtml(txt("Auto", "Auto")) + "</button>" +
        "</div>"
      : "";

    var insp = sess.last_inspect || null;
    var inspHtml = '<div class="ws-br-inspector">';
    if (!insp) {
      inspHtml += '<p class="muted small">' + escHtml(txt("Navigate to a page and click Inspect to extract headings, text, links, and form fields.", "Navega a una página y pulsa Inspeccionar para extraer encabezados, texto, enlaces y formularios.")) + "</p>";
    } else {
      inspHtml += '<h3>' + escHtml(insp.title || "(untitled)") + '</h3><p class="muted small" style="word-break:break-all">' + escHtml(insp.url || "") + "</p>";
      if (Array.isArray(insp.forms) && insp.forms.length) {
        inspHtml += '<h4 class="sub-h">' + escHtml(txt("Detected form fields", "Campos de formulario")) + '</h4><div class="ws-form-list">';
        insp.forms.forEach(function (fm) {
          (fm.fields || []).forEach(function (f) {
            if (f.is_submit) {
              inspHtml += '<div class="ws-form-row"><span class="tag caution">' + escHtml(txt("Submit locked", "Envío bloqueado")) + '</span><span>' + escHtml(f.label || f.selector) + "</span></div>";
            } else if (f.type === "password") {
              inspHtml += '<div class="ws-form-row"><span class="tag caution">' + escHtml(txt("Password blocked", "Contraseña bloqueada")) + '</span><span>' + escHtml(f.label || f.selector) + "</span></div>";
            } else {
              inspHtml += '<div class="ws-form-row"><span class="muted small">' + escHtml(f.label || f.name || f.selector) + '</span>' +
                '<div style="display:flex;gap:6px"><input type="text" class="ws-fill-in" data-sel="' + escHtml(f.selector) + '" value="' + escHtml(f.value || "") + '" placeholder="' + escHtml(f.placeholder || "") + '">' +
                '<button type="button" class="btn sm ghost" data-act="ws-br-fill" data-sel="' + escHtml(f.selector) + '"' + (ws.fillPermission === "disabled" ? " disabled" : "") + '>' + escHtml(txt("Fill", "Rellenar")) + "</button></div></div>";
            }
          });
        });
        inspHtml += "</div>";
      }
      if (insp.text_excerpt) {
        inspHtml += '<h4 class="sub-h">' + escHtml(txt("Page excerpt", "Extracto de página")) + '</h4><pre class="draft-pre" style="max-height:220px">' + escHtml(insp.text_excerpt) + "</pre>";
      }
      if (Array.isArray(insp.links) && insp.links.length) {
        inspHtml += '<h4 class="sub-h">' + escHtml(txt("Links", "Enlaces")) + ' (' + insp.links.length + ')</h4><div class="ws-links-list">' +
          insp.links.slice(0, 15).map(function (lk) {
            return '<button type="button" class="btn sm quiet" style="justify-content:flex-start;text-align:left" data-act="ws-surf-url" data-url="' + escHtml(lk.href) + '">' + escHtml(lk.text) + "</button>";
          }).join("") + "</div>";
      }
    }
    inspHtml += "</div>";

    var viewportHtml = '<div class="ws-br-viewport">' +
      (ws.snapshotUrl
        ? '<img src="' + escHtml(ws.snapshotUrl) + '" alt="' + escHtml(txt("Browser viewport preview", "Vista previa del navegador")) + '">'
        : '<div class="ws-br-empty"><p class="muted">' + escHtml(active ? txt("Click Refresh view to capture the live page.", "Pulsa Refrescar vista para capturar la página.") : txt("Browser is not running.", "El navegador está detenido.")) + "</p></div>") +
      "</div>";

    return rtBanner + attnBanner + toolbar + ctrlBar + '<div class="ws-br-split">' + viewportHtml + inspHtml + "</div>";
  }

  function renderContextTab() {
    var tk = ws.taskId && ctx.tasks ? ctx.tasks.find(function (t) { return t.id === ws.taskId; }) : null;
    var plan = (root.HireframeReception && ws.planId) ? root.HireframeReception.getPlan(ws.planId) : null;
    var out = '<div class="ws-ctx-grid">';
    if (tk) {
      out += '<section class="card"><h3>' + escHtml(tk.target_label || tk.workflow) + '</h3>' +
        '<p class="muted small">' + escHtml("Status: " + tk.status + " · Provider: " + (tk.provider_name || "none") + (tk.model ? " (" + tk.model + ")" : "")) + "</p>" +
        (tk.routing_reason ? '<p class="muted small">' + escHtml("Routing: " + tk.routing_reason) + "</p>" : "") +
        (tk.summary ? '<p style="margin-top:8px">' + escHtml(tk.summary) + "</p>" : "") +
        "</section>";
    }
    if (plan) {
      out += '<section class="card"><h3>' + escHtml(txt("Reception Plan", "Plan de Recepción")) + '</h3>' +
        '<p class="muted small">' + escHtml(plan.request) + "</p>" +
        '<ul class="ob-points">' + (plan.steps || []).map(function (s) {
          return "<li><strong>" + escHtml(s.agent_name) + "</strong>: " + escHtml((s.title && (s.title[ctx.lang] || s.title.en)) || s.workflow_or_recipe) + ' <span class="tag">' + escHtml(s.status) + "</span></li>";
        }).join("") + "</ul></section>";
    }
    var recent = (ctx.activity || []).slice(-8).reverse();
    out += '<section class="card"><h3>' + escHtml(txt("Recent workspace activity", "Actividad reciente")) + '</h3>' +
      (recent.length
        ? '<ul class="ob-points">' + recent.map(function (r) { return "<li><strong>" + escHtml(r.actor) + "</strong> · " + escHtml(r.action) + ' <span class="muted small">' + escHtml(r.detail || r.time) + "</span></li>"; }).join("") + "</ul>"
        : '<p class="muted small">' + escHtml(txt("No activity logged yet.", "Sin actividad registrada.")) + "</p>") +
      "</section></div>";
    return out;
  }

  function render() {
    if (typeof document === "undefined") return;
    var mount = document.getElementById("wsSurfaceRoot");
    if (!mount) return;
    if (!ws.open) {
      mount.innerHTML = "";
      return;
    }
    var portrait = (root.HFAgents && root.HFAgents.portrait) ? root.HFAgents.portrait(ws.agentId || "nora", 3, "idle") : "";
    var agentName = (root.HFAgents && root.HFAgents.names && root.HFAgents.names[ws.agentId]) || "Nora";

    if (ws.minimized) {
      mount.innerHTML = '<div class="ws-pill" role="region" aria-label="' + escHtml(txt("Minimized Workspace", "Espacio minimizado")) + '">' +
        portrait +
        '<div class="ws-pill-info"><strong>' + escHtml(ws.title || txt("Workspace Surface", "Espacio de trabajo")) + '</strong><span class="muted small">' + escHtml(agentName) + "</span></div>" +
        '<button type="button" class="btn sm accent" data-act="ws-surf-restore">' + escHtml(txt("Restore", "Abrir")) + "</button>" +
        '<button type="button" class="btn sm quiet" data-act="ws-surf-close" aria-label="' + escHtml(txt("Close", "Cerrar")) + '">×</button>' +
        "</div>";
      return;
    }

    var bodyHtml = ws.mode === "browser" ? renderBrowserTab() : (ws.mode === "context" ? renderContextTab() : renderDocTab());
    mount.innerHTML = '<div class="ws-backdrop" role="dialog" aria-modal="true" aria-label="' + escHtml(ws.title || txt("Workspace Surface", "Espacio de trabajo")) + '">' +
      '<div class="ws-surface' + (ws.maximized ? " is-max" : "") + '">' +
        '<header class="ws-head">' +
          '<div class="ws-head-id">' + portrait +
            '<div><h2>' + escHtml(ws.title || txt("Workspace Surface", "Espacio de trabajo")) + '</h2>' +
            '<p class="muted small">' + escHtml(agentName + (ws.subtitle ? " · " + ws.subtitle : "")) + "</p></div>" +
          "</div>" +
          '<div class="ws-head-tabs" role="tablist">' +
            '<button type="button" role="tab" aria-selected="' + (ws.mode === "document") + '" data-act="ws-surf-mode" data-mode="document">' + escHtml(txt("Document", "Documento")) + "</button>" +
            '<button type="button" role="tab" aria-selected="' + (ws.mode === "browser") + '" data-act="ws-surf-mode" data-mode="browser">' + escHtml(txt("Agent Browser", "Navegador")) + "</button>" +
            '<button type="button" role="tab" aria-selected="' + (ws.mode === "context") + '" data-act="ws-surf-mode" data-mode="context">' + escHtml(txt("Context", "Contexto")) + "</button>" +
          "</div>" +
          '<div class="ws-head-ctrls">' + statusBadge() +
            '<button type="button" class="btn sm quiet" data-act="ws-surf-min" title="' + escHtml(txt("Minimize", "Minimizar")) + '">—</button>' +
            '<button type="button" class="btn sm quiet" data-act="ws-surf-max" title="' + escHtml(txt("Maximize", "Maximizar")) + '">' + (ws.maximized ? "❐" : "□") + "</button>" +
            '<button type="button" class="btn sm ghost" data-act="ws-surf-close">' + escHtml(txt("Close", "Cerrar")) + "</button>" +
          "</div>" +
        "</header>" +
        '<div class="ws-body">' + bodyHtml + "</div>" +
      "</div></div>";
  }

  function handleAction(act, el) {
    if (act === "ws-surf-open") {
      var reqMode = el && el.getAttribute ? el.getAttribute("data-mode") : "";
      if (ws.open && ws.minimized) {
        if (reqMode) ws.mode = reqMode;
        restore();
      } else {
        open({ mode: reqMode || ws.mode || "document" });
      }
      return true;
    }
    if (act === "ws-surf-min") { minimize(); return true; }
    if (act === "ws-surf-restore") { restore(); return true; }
    if (act === "ws-surf-max") { ws.maximized = !ws.maximized; render(); return true; }
    if (act === "ws-surf-close") { close(); return true; }
    if (act === "ws-surf-mode") {
      var m = el.getAttribute("data-mode") || "document";
      ws.mode = m;
      saveSession();
      if (m === "document" && !ws.docsLoaded && ctx.hasServer) loadDocsList();
      if (m === "browser" && ctx.hasServer) refreshBrowserStatus(true);
      render();
      return true;
    }
    if (act === "ws-surf-doc") { openDocPath(el.getAttribute("data-path") || ""); return true; }
    if (act === "ws-surf-docs-refresh") { loadDocsList(); return true; }
    if (act === "ws-surf-drawer-toggle") { ws.drawerOpen = !ws.drawerOpen; render(); return true; }
    if (act === "ws-surf-opp") {
      var idx = parseInt(el.getAttribute("data-i"), 10);
      if (!isNaN(idx)) openOpportunity(idx);
      return true;
    }
    if (act === "ws-surf-draft") {
      openTaskDraft(el.getAttribute("data-id") || "");
      return true;
    }
    if (act === "ws-surf-url") {
      var u = el.getAttribute("data-url") || "";
      if (u) openBrowser(u);
      return true;
    }
    if (act === "ws-surf-edit-row") {
      var ri = parseInt(el.getAttribute("data-i"), 10);
      if (!isNaN(ri) && ctx.onEditRow) { minimize(); ctx.onEditRow(ri); }
      return true;
    }
    if (act === "ws-surf-ask-cv") {
      var dp = el.getAttribute("data-path") || "";
      minimize();
      if (ctx.onAskReception) ctx.onAskReception(txt("Review my CV (" + dp + ")", "Revisa mi CV (" + dp + ")"));
      return true;
    }
    if (act === "ws-surf-approve" || act === "ws-surf-reject") {
      var tid = el.getAttribute("data-id") || "";
      var noteEl = typeof document !== "undefined" ? document.getElementById("wsDraftNote") : null;
      var note = noteEl ? noteEl.value : (ws.draftNote || "");
      var op = act === "ws-surf-approve" ? "approve" : "reject";
      if (ctx.srvApi) {
        ctx.srvApi("tasks/" + encodeURIComponent(tid) + "/" + op, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ note: note })
        }).then(function (r) { return r.json(); }).then(function () {
          notify(op === "approve" ? txt("Draft approved for manual submission.", "Borrador aprobado para envío manual.") : txt("Draft rejected.", "Borrador rechazado."));
          if (ctx.onRefresh) ctx.onRefresh();
          openTaskDraft(tid);
        }).catch(function (e) { notify((e && e.message) || "Error"); });
      }
      return true;
    }
    if (act === "ws-br-start") {
      var hl = el.getAttribute("data-headless") === "1";
      var urlEl = typeof document !== "undefined" ? document.getElementById("wsBrUrl") : null;
      var u0 = urlEl ? urlEl.value.trim() : ws.browserUrl;
      browserPost("start", { headless: hl, url: u0 || undefined, agent_id: ws.agentId || "user" }, !!u0);
      return true;
    }
    if (act === "ws-br-stop") { browserPost("stop", {}, false); return true; }
    if (act === "ws-br-nav") { browserPost("nav-action", { action: el.getAttribute("data-nav") || "reload" }, false); return true; }
    if (act === "ws-br-go") {
      var uIn = typeof document !== "undefined" ? document.getElementById("wsBrUrl") : null;
      var nextUrl = uIn ? uIn.value.trim() : "";
      if (!nextUrl) return true;
      ws.browserUrl = nextUrl;
      saveSession();
      if (ws.browserSession && ws.browserSession.active) browserPost("navigate", { url: nextUrl, actor: "user" }, true);
      else browserPost("start", { headless: false, url: nextUrl, agent_id: ws.agentId || "user" }, true);
      return true;
    }
    if (act === "ws-br-pause") { browserPost("pause", {}, false); return true; }
    if (act === "ws-br-resume") { browserPost("resume", {}, false); return true; }
    if (act === "ws-br-take") { browserPost("take-control", {}, false); return true; }
    if (act === "ws-br-return") { browserPost("return-control", {}, false); return true; }
    if (act === "ws-br-inspect") { browserPost("inspect", { actor: "user" }, false); return true; }
    if (act === "ws-br-snap") { fetchSnapshot(); return true; }
    if (act === "ws-br-auto") { ws.autoRefresh = !ws.autoRefresh; render(); scheduleAutoRefresh(); return true; }
    if (act === "ws-br-fill") {
      var sel = el.getAttribute("data-sel") || "";
      var rowEl = el.parentNode && el.parentNode.querySelector(".ws-fill-in");
      var val = rowEl ? rowEl.value : "";
      browserPost("fill", { selector: sel, value: val, actor: "agent" }, true);
      return true;
    }
    return false;
  }

  loadSession();

  var api = {
    setContext: setContext,
    syncTasks: syncTasks,
    open: open,
    openOpportunity: openOpportunity,
    openTaskDraft: openTaskDraft,
    openBrowser: openBrowser,
    minimize: minimize,
    restore: restore,
    close: close,
    isOpen: isOpen,
    isMinimized: isMinimized,
    getState: getState,
    render: render,
    renderMarkdown: renderMarkdown,
    handleAction: handleAction
  };

  if (root) root.HireframeWorkspaceSurface = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);
