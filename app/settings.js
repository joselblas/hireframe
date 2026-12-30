/* Hireframe Settings Hub (7 sections). Loaded before app.js. */
(function () {
  "use strict";

  var st = {
    tab: "providers", // routing | general | profile | providers | browser | automation | notifications | usage | privacy
    loaded: false,
    loading: false,
    status: null,
    profile: null,
    providers: null,
    browserAgents: null,
    browserPref: null,
    automation: null,
    usage: null,
    efficiency: null,
    privacy: null,
    controlCentre: null,
    scheduler: null,
    notifications: null,
    simResult: null,
    simOpen: false,
    browserTestResult: null,
    browserTesting: false,
    addFormOpen: false,
    addTpl: "ollama",
    addDraft: { name: "My Ollama", model: "", url: "http://127.0.0.1:11434/v1", key: "" },
    setupChkSkip: (function () { try { return localStorage.getItem("hf.setup_chk_skip") !== "0"; } catch (e) { return true; } })(),
    editProvider: null,
    testingId: "",
    errors: {},
    updater: { checking: false, installing: false, status: null }
  };

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function txt(en, es) {
    var lang = (window.HireframeCtx && window.HireframeCtx.lang) || "en";
    return lang === "es" ? es : en;
  }

  function api(path, opts) {
    return window.HireframeCtx.srvApi(path, opts);
  }

  function jsonPut(path, body) {
    return api(path, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then(function (r) { return r.json(); });
  }

  function fetchSection(key, path) {
    return api(path).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    }).then(function (data) {
      delete st.errors[key];
      return data;
    }).catch(function (err) {
      st.errors[key] = (err && err.message) ? err.message : "Request failed";
      return null;
    });
  }

  function refreshAll() {
    if (!window.HireframeCtx || !window.HireframeCtx.hasToken()) return Promise.resolve();
    st.loading = true;
    return Promise.all([
      fetchSection("status", "system/status"),
      fetchSection("profile", "profile"),
      fetchSection("providers", "providers"),
      fetchSection("browserAgents", "browser-agents"),
      fetchSection("browserPref", "browser/preference"),
      fetchSection("automation", "automation"),
      fetchSection("usage", "usage"),
      fetchSection("efficiency", "efficiency"),
      fetchSection("privacy", "privacy"),
      fetchSection("controlCentre", "control-centre"),
      fetchSection("scheduler", "scheduler"),
      fetchSection("notifications", "notifications/prefs"),
    ]).then(function (res) {
      if (res[0] !== null) st.status = res[0];
      if (res[1] !== null) st.profile = res[1];
      if (res[2] !== null) st.providers = res[2];
      if (res[3] !== null) st.browserAgents = res[3];
      if (res[4] !== null) st.browserPref = res[4];
      if (res[5] !== null) st.automation = res[5];
      if (res[6] !== null) st.usage = res[6];
      if (res[7] !== null) st.efficiency = res[7];
      if (res[8] !== null) st.privacy = res[8];
      if (res[9] !== null) st.controlCentre = res[9];
      if (res[10] !== null) st.scheduler = res[10];
      if (res[11] !== null) st.notifications = res[11];
      st.loaded = true;
      st.loading = false;
      var invR = tauriInvoke();
      if (invR) {
        invR("get_update_status").then(function (u) {
          if (u) { st.updater.status = u; window.HireframeCtx.render(); }
        }).catch(function () {});
      }
      window.HireframeCtx.render();
    });
  }

  function renderNotifications() {
    var n = st.notifications || { enabled: true, run_completed: true, new_opportunity: true, failure: true, action_required: true, background_banners: "important" };
    function row(id, on, title, hint, dis) {
      return '<label class="st-notif-row" style="display:flex;align-items:flex-start;gap:10px;margin:10px 0"><input id="' + id + '" type="checkbox" style="width:auto;margin-top:3px"' + (on ? " checked" : "") + (dis ? " disabled" : "") + '>' +
        '<span><strong>' + esc(title) + '</strong><span class="muted small" style="display:block">' + esc(hint) + '</span></span></label>';
    }
    var off = !n.enabled;
    var banner = n.background_banners || "important";
    return '<section class="card"><div class="card-head"><h2>' + esc(txt("Notifications", "Notificaciones")) + '</h2>' +
      '<p>' + esc(txt("At most one notification per daily run, with counts only: no company names, roles or CV content.", "Como máximo una notificación por ejecución diaria, solo con cifras: sin empresas, puestos ni contenido del CV.")) + '</p></div>' +
      '<div class="st-body">' +
      row("stNotifEnabled", n.enabled, txt("Notifications", "Notificaciones"), txt("Master switch. Off means Hireframe never notifies you.", "Interruptor general. Apagado, Hireframe nunca te notifica."), false) +
      row("stNotifCompleted", n.run_completed, txt("Daily search finished", "Búsqueda diaria terminada"), txt("A short summary when the daily run completes.", "Un resumen breve cuando termina la ejecución diaria."), off) +
      row("stNotifOpp", n.new_opportunity, txt("New opportunities", "Nuevas oportunidades"), txt("Only listings that meet your criteria. Used when the daily summary is off.", "Solo ofertas que cumplen tus criterios. Se usa cuando el resumen diario está apagado."), off) +
      row("stNotifFail", n.failure, txt("Daily run failed", "Ejecución diaria fallida"), txt("What stopped and where to look.", "Qué se detuvo y dónde mirar."), off) +
      row("stNotifAction", n.action_required, txt("Action required", "Acción necesaria"), txt("Only when a sign-in or check needs you.", "Solo cuando algo necesita que inicies sesión o pases una comprobación."), off) +
      '<label style="display:grid;gap:4px;margin:14px 0"><span><strong>' + esc(txt("When Hireframe is closed", "Cuando Hireframe está cerrado")) + '</strong></span>' +
      '<select id="stNotifBanner"' + (off ? " disabled" : "") + '>' +
        '<option value="important"' + (banner === "important" ? " selected" : "") + '>' + esc(txt("System banner only for failures and actions needed", "Aviso del sistema solo para fallos y acciones necesarias")) + '</option>' +
        '<option value="all"' + (banner === "all" ? " selected" : "") + '>' + esc(txt("System banner for every enabled notification", "Aviso del sistema para todas las notificaciones activas")) + '</option>' +
        '<option value="off"' + (banner === "off" ? " selected" : "") + '>' + esc(txt("No system banners; show them when I open the app", "Sin avisos del sistema; mostrarlas al abrir la app")) + '</option>' +
      '</select><span class="muted small">' + esc(txt("Scheduled runs follow these choices even when the window is closed. A run never opens a dialog.", "Las ejecuciones programadas siguen estas opciones aunque la ventana esté cerrada. Una ejecución nunca abre un diálogo.")) + '</span></label>' +
      '<div class="fu-actions"><button type="button" class="btn sm accent" data-act="st-save-notifs">' + esc(txt("Save notifications", "Guardar notificaciones")) + '</button></div>' +
      '</div></section>';
  }

  function renderTabs() {
    var tabs = [
      ["providers", txt("AI", "IA")],
      ["profile", txt("Profile", "Perfil")],
      ["automation", txt("Automation", "Automatización")],
      ["notifications", txt("Notifications", "Notificaciones")],
      ["privacy", txt("Privacy", "Privacidad")],
      ["general", txt("General", "General")],
    ];
    var advanced = [
      ["routing", txt("AI per task", "IA por tarea")],
      ["browser", txt("Browser and agents", "Navegador y agentes")],
      ["usage", txt("Usage", "Uso")],
    ];
    function chip(t) {
      return '<button type="button" role="tab" class="chip" data-act="st-tab" data-tab="' + t[0] + '" aria-selected="' + (st.tab === t[0]) + '" aria-pressed="' + (st.tab === t[0]) + '">' + esc(t[1]) + '</button>';
    }
    return '<div class="st-tabs" role="tablist">' + tabs.map(chip).join("") +
      '<span class="st-tabs-sep" aria-hidden="true">' + esc(txt("Advanced", "Avanzado")) + '</span>' + advanced.map(chip).join("") + '</div>';
  }

  /* The everyday choice, in one line. The rest of the page is for keys, models and tests. */
  function renderAiNow() {
    var H = window.HireframeHome, ai = H && H._state && H._state.ai;
    return '<section class="card st-ai-now"><div><h2>' + esc(txt("Which AI the team uses", "Qué IA usa el equipo")) + '</h2><p class="muted">' +
      esc(H && H.aiName && ai && ai.current && ai.current.choice ? txt("Now: ", "Ahora: ") + H.aiName() + ". " : "") + esc(txt("Switch at any time. Your profile, history and drafts stay the same.", "Cambia cuando quieras. Tu perfil, historial y borradores siguen igual.")) +
      '</p></div><button type="button" class="btn accent" data-act="ai-open">' + esc(txt("Change AI", "Cambiar de IA")) + '</button></section>';
  }

  function tauriInvoke() {
    return window.__TAURI__ && window.__TAURI__.core && typeof window.__TAURI__.core.invoke === "function"
      ? window.__TAURI__.core.invoke
      : null;
  }

  function formatCheckedAt(raw) {
    if (!raw) return txt("Never", "Nunca");
    if (String(raw).indexOf("unix:") === 0) {
      var sec = Number(String(raw).slice(5));
      if (!isNaN(sec) && sec > 0) return new Date(sec * 1000).toLocaleString();
    }
    return String(raw);
  }

  // One source for the installed version, used by General and by the updates box.
  function installedVersion(s) {
    var us = (st.updater || {}).status || {};
    return us.installed_version || (s && s.version) || "unknown";
  }

  function renderUpdatesSection(s) {
    var inv = tauriInvoke();
    var u = st.updater || {};
    var us = u.status || {};
    var ver = installedVersion(s);
    var pill = "";
    var msg = "";
    if (!inv) {
      pill = '<span class="tag">' + esc(txt("Browser mode", "Modo navegador")) + "</span>";
      msg = txt("Desktop auto-updates are managed inside the Hireframe desktop app.", "Las actualizaciones automáticas se gestionan desde la app de escritorio de Hireframe.");
    } else if (u.installing) {
      pill = '<span class="tag live">' + esc(txt("Installing…", "Instalando…")) + "</span>";
      msg = txt("Confirm installation in the dialog to download and restart.", "Confirma la instalación en el diálogo para descargar y reiniciar.");
    } else if (u.checking) {
      pill = '<span class="tag live">' + esc(txt("Checking…", "Buscando…")) + "</span>";
      msg = txt("Checking GitHub Releases for signed updates.", "Buscando actualizaciones firmadas en GitHub Releases.");
    } else if (us.state === "update_available") {
      pill = '<span class="tag attn-decision">' + esc(txt("Update available", "Actualización disponible")) + "</span>";
      msg = txt("Version " + (us.available_version || "") + " is ready to install.", "La versión " + (us.available_version || "") + " está lista para instalar.");
    } else if (us.state === "up_to_date") {
      pill = '<span class="tag calm">' + esc(txt("Up to date", "Actualizado")) + "</span>";
      msg = txt("Hireframe " + ver + " is the latest version.", "Hireframe " + ver + " es la última versión.");
    } else if (us.state === "error" || us.state === "unavailable") {
      pill = '<span class="tag attn-err">' + esc(txt("Check failed", "Error al comprobar")) + "</span>";
      msg = us.error || txt("Could not check for updates.", "No se pudo comprobar si hay actualizaciones.");
    } else {
      pill = '<span class="tag">' + esc(txt("Ready", "Listo")) + "</span>";
      msg = txt("Check for signed desktop updates anytime.", "Comprueba si hay actualizaciones firmadas cuando quieras.");
    }

    var btns = inv
      ? '<button type="button" class="btn ghost" data-act="st-check-updates"' + (u.checking || u.installing ? " disabled" : "") + ">" + esc(txt(u.checking ? "Checking…" : "Check for updates", u.checking ? "Buscando…" : "Buscar actualizaciones")) + "</button>" +
        (us.state === "update_available" ? '<button type="button" class="btn accent" data-act="st-install-update"' + (u.installing ? " disabled" : "") + ">" + esc(txt("Install update", "Instalar actualización")) + "</button>" : "")
      : '<a class="btn ghost" href="https://github.com/joselblas/hireframe/releases/latest" target="_blank" rel="noopener noreferrer">' + esc(txt("View releases", "Ver versiones")) + "</a>";

    return '<div class="ob-subbox" id="stUpdatesBox">' +
      '<div class="st-prov-head"><strong>' + esc(txt("Updates", "Actualizaciones")) + "</strong>" + pill + "</div>" +
      '<div class="st-kv"><span>' + esc(txt("Installed version", "Versión instalada")) + "</span><span>" + esc(ver) + "</span></div>" +
      '<div class="st-kv"><span>' + esc(txt("Last update check", "Última comprobación")) + "</span><span>" + esc(formatCheckedAt(us.last_checked)) + "</span></div>" +
      '<p class="muted small">' + esc(msg) + "</p>" +
      '<div class="fu-actions">' + btns + "</div>" +
      "</div>";
  }

  function renderGeneral() {
    var s = st.status || {};
    var ctx = window.HireframeCtx;
    return '<section class="card"><h2>' + esc(txt("General", "General")) + '</h2><p class="muted">' + esc(txt("Application preferences and local workspace location.", "Preferencias de la aplicación y ubicación de tus datos.")) + '</p>' +
      '<div class="st-form">' +
        '<div class="grid">' +
          '<label><span>' + esc(txt("Language", "Idioma")) + '</span><select id="stGenLang"><option value="en"' + (ctx.lang === "en" ? " selected" : "") + '>English</option><option value="es"' + (ctx.lang === "es" ? " selected" : "") + '>Español</option></select></label>' +
          '<label><span>' + esc(txt("Appearance", "Apariencia")) + '</span><select id="stGenTheme"><option value="light"' + (ctx.theme === "light" ? " selected" : "") + '>' + esc(txt("Light", "Claro")) + '</option><option value="dark"' + (ctx.theme === "dark" ? " selected" : "") + '>' + esc(txt("Dark", "Oscuro")) + '</option></select></label>' +
          '<label><span>' + esc(txt("Desktop notifications", "Notificaciones")) + '</span><select id="stGenNotify"><option value="on"' + (s.notify !== "off" ? " selected" : "") + '>' + esc(txt("On", "Activadas")) + '</option><option value="off"' + (s.notify === "off" ? " selected" : "") + '>' + esc(txt("Off", "Desactivadas")) + '</option></select></label>' +
          '<label><span>' + esc(txt("Top shortlist size", "Tamaño de lista diaria")) + '</span><input id="stGenTopN" type="number" min="1" max="20" value="' + esc(s.top_n || 5) + '"></label>' +
        '</div>' +
        '<div class="st-kv"><span>' + esc(txt("Data folder", "Carpeta de datos")) + '</span><code>' + esc(s.data_dir || "-") + '</code></div>' +
        '<div class="st-kv"><span>' + esc(txt("Version", "Versión")) + '</span><span>' + esc(installedVersion(s)) + '</span></div>' +
        (ctx.folderHtml ? '<section class="folder" id="settingsFolderHost" aria-label="' + esc(txt("Your folder", "Tu carpeta")) + '" style="margin-top:16px">' + ctx.folderHtml() + '</section>' : '') +
        renderUpdatesSection(s) +
        '<div class="fu-actions">' +
          '<button type="button" class="btn accent" data-act="st-save-general">' + esc(txt("Save preferences", "Guardar preferencias")) + '</button>' +
          '<button type="button" class="btn ghost" data-act="st-rerun-ob">' + esc(txt("Run onboarding again", "Repetir configuración inicial")) + '</button>' +
          '<a class="btn ghost" href="#about">' + esc(txt("About Hireframe", "Acerca de Hireframe")) + '</a>' +
        '</div>' +
      '</div></section>';
  }

  function renderProfile() {
    var p = st.profile || {};
    var langs = Array.isArray(p.languages) ? p.languages.map(function (l) { return l.lang + (l.level ? " (" + l.level + ")" : ""); }).join(", ") : "";
    return '<section class="card"><h2>' + esc(txt("Profile", "Perfil")) + '</h2><p class="muted">' + esc(txt("Saved to profile.yml and career-context.md in your private folder.", "Guardado en profile.yml y career-context.md en tu carpeta privada.")) + '</p>' +
      '<div class="st-form">' +
        '<div class="grid">' +
          '<label><span>' + esc(txt("Full name", "Nombre completo")) + '</span><input id="stPName" type="text" value="' + esc(p.name || "") + '"></label>' +
          '<label class="span2"><span>' + esc(txt("Headline", "Titular")) + '</span><input id="stPHeadline" type="text" value="' + esc(p.headline || "") + '"></label>' +
          '<label><span>' + esc(txt("Current role", "Puesto actual")) + '</span><input id="stPCurRole" type="text" value="' + esc(p.current_role || "") + '"></label>' +
          '<label><span>' + esc(txt("Years of experience", "Años de experiencia")) + '</span><input id="stPYears" type="text" value="' + esc(p.years_experience || "") + '"></label>' +
          '<label><span>' + esc(txt("Email", "Correo")) + '</span><input id="stPEmail" type="email" value="' + esc(p.email || "") + '"></label>' +
          '<label><span>' + esc(txt("Portfolio URL", "URL del portafolio")) + '</span><input id="stPPortfolio" type="url" value="' + esc(p.portfolio || "") + '"></label>' +
          '<label><span>' + esc(txt("LinkedIn URL", "URL de LinkedIn")) + '</span><input id="stPLinkedin" type="url" value="' + esc(p.linkedin || "") + '"></label>' +
          '<label><span>' + esc(txt("Availability / notice", "Disponibilidad / preaviso")) + '</span><input id="stPAvail" type="text" value="' + esc(p.availability || "") + '"></label>' +
        '</div>' +
        '<label><span>' + esc(txt("Skills (comma-separated)", "Habilidades (separadas por comas)")) + '</span><input id="stPSkills" type="text" value="' + esc((p.skills || []).join(", ")) + '"></label>' +
        '<label><span>' + esc(txt("Target roles (comma-separated)", "Puestos objetivo")) + '</span><input id="stPTargets" type="text" value="' + esc((p.target_roles || []).join(", ")) + '"></label>' +
        '<div class="grid">' +
          '<label><span>' + esc(txt("Preferred industries", "Sectores preferidos")) + '</span><input id="stPIndustries" type="text" value="' + esc((p.preferred_industries || []).join(", ")) + '"></label>' +
          '<label><span>' + esc(txt("Work mode", "Modalidad")) + '</span><select id="stPWorkMode">' +
            '<option value="remote_only"' + (p.work_mode === "remote_only" ? " selected" : "") + '>' + esc(txt("Remote only", "Solo remoto")) + '</option>' +
            '<option value="remote_or_hybrid"' + (p.work_mode === "remote_or_hybrid" ? " selected" : "") + '>' + esc(txt("Remote or hybrid", "Remoto o híbrido")) + '</option>' +
            '<option value="any"' + (p.work_mode === "any" ? " selected" : "") + '>' + esc(txt("Any", "Cualquiera")) + '</option>' +
          '</select></label>' +
          '<label><span>' + esc(txt("Based in", "Ubicación")) + '</span><input id="stPBasedIn" type="text" value="' + esc(p.based_in || "") + '"></label>' +
          '<label><span>' + esc(txt("Eligible regions", "Regiones elegibles")) + '</span><input id="stPRegions" type="text" value="' + esc((p.eligible_regions || []).join(", ")) + '"></label>' +
          '<label><span>' + esc(txt("Work authorization", "Autorización de trabajo")) + '</span><input id="stPAuth" type="text" value="' + esc(p.work_authorization || "") + '"></label>' +
          '<label><span>' + esc(txt("Salary expectation", "Expectativa salarial")) + '</span><input id="stPSalary" type="text" value="' + esc(p.salary_expectation || "") + '"></label>' +
          '<label><span>' + esc(txt("Languages", "Idiomas")) + '</span><input id="stPLangs" type="text" value="' + esc(langs) + '"></label>' +
          '<label><span>' + esc(txt("Excluded companies", "Empresas excluidas")) + '</span><input id="stPNever" type="text" value="' + esc((p.never_apply || []).join(", ")) + '"></label>' +
        '</div>' +
        '<label><span>' + esc(txt("Experience summary (optional)", "Resumen de experiencia (opcional)")) + '</span><textarea id="stPExp" rows="3">' + esc(p.experience_summary || "") + '</textarea></label>' +
        '<label><span>' + esc(txt("Education summary (optional)", "Resumen de formación (opcional)")) + '</span><textarea id="stPEdu" rows="2">' + esc(p.education_summary || "") + '</textarea></label>' +
        '<div class="fu-actions"><button type="button" class="btn accent" data-act="st-save-profile">' + esc(txt("Save profile", "Guardar perfil")) + '</button></div>' +
      '</div></section>';
  }

  function renderHonestPills(sh) {
    if (!sh) return "";
    function pill(label, val, unknownLabel) {
      var cls = val === true ? "is-done" : (val === false ? "" : "is-waiting");
      var stateTxt = val === true ? txt("Yes", "Sí") : (val === false ? txt("No", "No") : (unknownLabel || txt("Unknown", "Desconocido")));
      return '<span class="status-pill ' + cls + '">' + esc(label + ": " + stateTxt) + '</span>';
    }
    return '<div class="prov-status-grid">' +
      pill(txt("Installed", "Instalado"), !!sh.installed) +
      pill(txt("Authenticated", "Autenticado"), sh.authenticated, txt("Unverified", "Sin verificar")) +
      pill(txt("Available", "Disponible"), !!sh.available) +
      pill(txt("Tested", "Probado"), !!sh.tested) +
      pill(txt("Working", "Operativo"), !!sh.working) +
      '</div>';
  }

  function accessKindLabel(kind) {
    if (kind === "local") return txt("Local", "Local");
    if (kind === "api_key") return txt("API Key", "Clave API");
    if (kind === "subscription_cli") return txt("Subscription / CLI", "Suscripción / CLI");
    return txt("Deterministic", "Determinista");
  }

  function renderSmartRouting() {
    var cc = st.controlCentre || {};
    var auto = st.automation || cc.automation || { level: 2, paused: false };
    var rec = st.simResult || cc.recommendation || { level: auto.level || 2, routes: [], warnings: [], level_guide: [] };
    var provs = (st.providers && st.providers.providers) || (cc.providers && cc.providers.providers) || [];
    var verifiedProvs = provs.filter(function (p) { return p.enabled !== false && p.last_status === "ok"; }).length;
    var brRt = (cc.browser && cc.browser.runtime) || (st.browserAgents && st.browserAgents.agent_browser_runtime) || {};
    var sched = st.scheduler || cc.scheduler || { routines: [], in_app_scheduler: "stopped" };
    var enabledRoutines = (sched.routines || []).filter(function (r) { return r.enabled; }).length;
    var guide = (rec.level_guide || []).find(function (g) { return g.level === rec.level; }) || {};

    var lvlPills = [1, 2, 3, 4].map(function (n) {
      return '<button type="button" class="chip" data-act="st-auto-lvl" data-v="' + n + '" aria-pressed="' + (auto.level === n) + '">' + esc(txt("Level ", "Nivel ") + n) + '</button>';
    }).join("");

    var healthGrid = '<div class="st-health-grid">' +
      '<div class="card"><strong>' + esc(txt("AI Providers", "Proveedores IA")) + '</strong>' +
        '<p class="muted small">' + esc(provs.length + " " + txt("configured", "configurados") + " · " + verifiedProvs + " " + txt("verified", "verificados")) + '</p>' +
        '<button type="button" class="btn sm ghost" data-act="st-tab" data-tab="providers">' + esc(txt("Manage", "Gestionar")) + '</button></div>' +
      '<div class="card"><strong>' + esc(txt("Agent Browser", "Navegador de agente")) + '</strong>' +
        '<p class="muted small">' + esc(brRt.available ? (brRt.engine || "Playwright ready") : (brRt.reason || txt("Unavailable", "No disponible"))) + '</p>' +
        '<div class="fu-actions"><button type="button" class="btn sm ghost" data-act="st-browser-test"' + (st.browserTesting ? " disabled" : "") + '>' + esc(st.browserTesting ? txt("Testing...", "Probando...") : txt("Test browser", "Probar navegador")) + '</button>' +
        '<button type="button" class="btn sm quiet" data-act="st-tab" data-tab="browser">' + esc(txt("Details", "Detalles")) + '</button></div></div>' +
      '<div class="card"><strong>' + esc(txt("Scheduler", "Programador")) + '</strong>' +
        '<p class="muted small">' + esc(enabledRoutines + " " + txt("active routine(s)", "rutina(s) activa(s)") + " · " + (sched.in_app_scheduler || "stopped")) + '</p>' +
        '<button type="button" class="btn sm ghost" data-act="st-tab" data-tab="automation">' + esc(txt("Configure", "Configurar")) + '</button></div>' +
    '</div>';

    var brTestHtml = st.browserTestResult
      ? '<div class="callout ' + (st.browserTestResult.ok ? "" : "caution") + '" style="margin-top:12px"><div><p>' +
        esc(st.browserTestResult.ok
          ? txt("Browser test passed (" + st.browserTestResult.duration_ms + " ms).", "Prueba de navegador correcta (" + st.browserTestResult.duration_ms + " ms).")
          : (st.browserTestResult.error || txt("Browser test failed.", "Prueba de navegador fallida."))) +
        '</p></div></div>'
      : '';

    var warnHtml = (rec.warnings || []).length
      ? '<div class="callout caution" style="margin-top:12px"><div>' + rec.warnings.map(function (w) { return '<p>' + esc(w) + '</p>'; }).join("") + '</div></div>'
      : '';

    var guideHtml = '<div class="st-level-guide">' +
      '<div><span class="label">' + esc(txt("Works at Level " + rec.level, "Funciona en Nivel " + rec.level)) + '</span><ul class="ob-points">' +
        (guide.works || []).map(function (x) { return '<li>' + esc(x) + '</li>'; }).join("") + '</ul></div>' +
      '<div><span class="label">' + esc(txt("Unavailable / missing", "No disponible / falta")) + '</span><ul class="ob-points">' +
        ((guide.unavailable || []).length ? guide.unavailable.map(function (x) { return '<li>' + esc(x) + '</li>'; }).join("") : '<li>' + esc(txt("Nothing blocked for this level.", "Nada bloqueado en este nivel.")) + '</li>') + '</ul></div>' +
      '<div><span class="label">' + esc(txt("Always requires you", "Siempre requiere tu acción")) + '</span><ul class="ob-points">' +
        (guide.requires_human || []).map(function (x) { return '<li>' + esc(x) + '</li>'; }).join("") + '</ul></div>' +
    '</div>';

    var routeRows = (rec.routes || []).map(function (r) {
      var targetTxt = r.mode === "deterministic"
        ? txt("Deterministic rules", "Reglas deterministas")
        : (r.provider_name + (r.model ? " (" + r.model + ")" : ""));
      var stTag = r.verified_ok
        ? '<span class="tag calm">' + esc(txt("Ready", "Listo")) + '</span>'
        : '<span class="tag attn-soft">' + esc(txt("Unverified / fallback", "Sin verificar")) + '</span>';
      return '<tr><td><strong>' + esc(r.task.replace(/_/g, " ")) + '</strong></td>' +
        '<td>' + esc(targetTxt) + (r.is_override ? ' <span class="tag">' + esc(txt("Override", "Manual")) + '</span>' : '') + '</td>' +
        '<td><span class="tag">' + esc(accessKindLabel(r.access_kind)) + '</span></td>' +
        '<td>' + stTag + '</td>' +
        '<td class="muted small">' + esc(r.fallback_reason || r.reason || "") + '</td></tr>';
    }).join("");

    var simHtml = st.simOpen ? (
      '<div class="st-sim-box"><div class="st-prov-head"><strong>' + esc(txt("Simulate alternative setup (does not change active settings)", "Simular configuración alternativa (no cambia ajustes activos)")) + '</strong>' +
      (st.simResult ? '<button type="button" class="btn sm quiet" data-act="st-sim-reset">' + esc(txt("Reset simulation", "Restablecer")) + '</button>' : '') + '</div>' +
      '<div class="st-form"><div class="grid">' +
        '<label><span>' + esc(txt("Level", "Nivel")) + '</span><select id="stSimLevel">' + [1, 2, 3, 4].map(function (n) { return '<option value="' + n + '"' + (rec.level === n ? " selected" : "") + '>' + esc(txt("Level ", "Nivel ") + n) + '</option>'; }).join("") + '</select></label>' +
        '<label><span>' + esc(txt("Policy", "Política")) + '</span><select id="stSimPolicy">' + ["local_first", "lowest_cost", "lowest_latency", "quality_first", "user_selected"].map(function (p) { return '<option value="' + p + '"' + (rec.active_policy === p ? " selected" : "") + '>' + esc(p.replace(/_/g, " ")) + '</option>'; }).join("") + '</select></label>' +
        '<label><span>' + esc(txt("Privacy", "Privacidad")) + '</span><select id="stSimPrivacy"><option value="local-only"' + (rec.privacy === "local-only" ? " selected" : "") + '>local-only</option><option value="cloud-ok"' + (rec.privacy === "cloud-ok" ? " selected" : "") + '>cloud-ok</option></select></label>' +
      '</div><div class="fu-actions"><button type="button" class="btn sm accent" data-act="st-sim-run">' + esc(txt("Run simulation", "Simular")) + '</button></div></div></div>'
    ) : '';

    return '<section class="card"><div class="row-head"><div><h2>' + esc(txt("AI per task", "IA por tarea")) + '</h2>' +
      '<p class="muted">' + esc(txt("Hireframe picks the cheapest capable option for each task and reserves stronger models for complex work.", "Hireframe elige la opción capaz más económica para cada tarea y reserva modelos más potentes para trabajo complejo.")) + '</p></div>' +
      '<div class="fu-actions"><button type="button" class="btn sm ghost" data-act="st-sim-toggle">' + esc(st.simOpen ? txt("Hide simulator", "Ocultar simulador") : txt("Simulate alternative", "Simular alternativa")) + '</button>' +
      '<button type="button" class="btn sm accent" data-act="st-restore-rec">' + esc(txt("Restore recommended", "Restaurar recomendado")) + '</button></div></div>' +
      '<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:12px"><span class="label">' + esc(txt("Automation level", "Nivel")) + '</span>' + lvlPills +
      '<span class="tag">' + esc(txt("Privacy: ", "Privacidad: ") + (rec.privacy || "local-only")) + '</span>' +
      '<span class="tag">' + esc(txt("Policy: ", "Política: ") + (rec.active_policy || "local_first").replace(/_/g, " ")) + '</span>' +
      (rec.is_simulation ? '<span class="tag attn-decision">' + esc(txt("Simulation preview", "Vista simulada")) + '</span>' : '') + '</div>' +
      healthGrid + brTestHtml + warnHtml + simHtml +
      '<h3 class="sub-h" style="margin-top:20px">' + esc(txt("What works at this level", "Qué funciona en este nivel")) + '</h3>' + guideHtml +
      '<h3 class="sub-h" style="margin-top:20px">' + esc(txt("Active routing by task", "Enrutado activo por tarea")) + '</h3>' +
      '<div class="table-wrap"><table class="craft-table"><thead><tr><th>' + esc(txt("Task", "Tarea")) + '</th><th>' + esc(txt("Route", "Ruta")) + '</th><th>' + esc(txt("Access", "Acceso")) + '</th><th>' + esc(txt("Status", "Estado")) + '</th><th>' + esc(txt("Explanation", "Motivo")) + '</th></tr></thead><tbody>' + routeRows + '</tbody></table></div>' +
      '</section>';
  }

  function renderProviderGroup(title, sub, list, defId) {
    var rows = !list.length ? '<p class="muted">' + esc(txt("None configured yet.", "Ninguno configurado aún.")) + '</p>' :
      '<div class="st-prov-list">' + list.map(function (p) {
        var isDef = p.id === defId;
        var stCls = p.last_status === "ok" ? "calm" : p.last_status === "error" ? "caution" : "";
        var statusLbl = p.last_status === "ok" ? txt("Connected", "Conectado") : p.last_status === "error" ? txt("Error", "Error") : txt("Not tested", "Sin probar");
        var caps = (p.capabilities || []).map(function (c) { return '<span class="tag">' + esc(c.replace(/_/g, " ")) + '</span>'; }).join(" ");
        var keyInfo = p.secret_name ? (' · ' + (p.secret_status && p.secret_status.configured ? esc(txt("Key: ", "Clave: ") + p.secret_status.hint + " (" + p.secret_status.source + ")") : esc(txt("Key missing", "Falta clave")))) : "";
        var ak = p.type === "cli_agent" ? "subscription_cli" : p.type === "api" ? "api_key" : "local";
        return '<div class="st-prov-item">' +
          '<div class="st-prov-head"><div><strong>' + esc(p.name) + '</strong> ' +
            '<span class="tag">' + esc(accessKindLabel(ak)) + '</span> ' +
            (isDef ? '<span class="tag accent">' + esc(txt("Default", "Predeterminado")) + '</span> ' : '') +
            '<span class="tag ' + stCls + '">' + esc(statusLbl) + '</span>' +
            (p.enabled === false ? ' <span class="tag">' + esc(txt("Disabled", "Desactivado")) + '</span>' : '') +
            '<p class="muted small">' + esc(p.model || p.executable || p.url || "-") + keyInfo + (p.last_tested ? " · " + esc(p.last_tested) : "") + '</p>' +
            (p.last_error ? '<p class="small" style="color:var(--caution)">' + esc(p.last_error) + '</p>' : '') +
            (p.status_honest && !p.status_honest.available && p.status_honest.reason ? '<p class="small muted">' + esc(p.status_honest.reason) + '</p>' : '') +
          '</div>' +
          '<div class="fu-actions">' +
            '<button type="button" class="btn sm ghost" data-act="st-prov-test" data-id="' + esc(p.id) + '"' + (st.testingId === p.id ? " disabled" : "") + '>' + esc(st.testingId === p.id ? txt("Testing...", "Probando...") : txt("Test", "Probar")) + '</button>' +
            (!isDef ? '<button type="button" class="btn sm ghost" data-act="st-prov-def" data-id="' + esc(p.id) + '">' + esc(txt("Set default", "Predeterminar")) + '</button>' : '') +
            '<button type="button" class="btn sm ghost" data-act="st-prov-toggle" data-id="' + esc(p.id) + '">' + esc(p.enabled === false ? txt("Enable", "Activar") : txt("Disable", "Desactivar")) + '</button>' +
            '<button type="button" class="btn sm ghost" data-act="st-prov-del" data-id="' + esc(p.id) + '">' + esc(txt("Remove", "Quitar")) + '</button>' +
          '</div></div>' +
          '<div class="st-caps">' + caps + '</div>' +
          renderHonestPills(p.status_honest) +
        '</div>';
      }).join("") + '</div>';
    return '<section class="card"><div class="card-head"><h2>' + esc(title) + '</h2><p>' + esc(sub) + '</p></div>' + rows + '</section>';
  }

  var TPL_META = {
    ollama: { label: "Local: Ollama", type: "local", name: "My Ollama", modelPh: "qwen3:14b", urlPh: "http://127.0.0.1:11434/v1", defUrl: "http://127.0.0.1:11434/v1" },
    lmstudio: { label: "Local: LM Studio", type: "local", name: "My LM Studio", modelPh: "qwen2.5-14b-instruct", urlPh: "http://127.0.0.1:1234/v1", defUrl: "http://127.0.0.1:1234/v1" },
    llamacpp: { label: "Local: llama.cpp", type: "local", name: "My llama.cpp", modelPh: "local-model", urlPh: "http://127.0.0.1:8080/v1", defUrl: "http://127.0.0.1:8080/v1" },
    local_openai: { label: "Local: OpenAI-compatible", type: "local", name: "Local OpenAI-compatible", modelPh: "local-model", urlPh: "http://127.0.0.1:8000/v1", defUrl: "http://127.0.0.1:8000/v1" },
    openai: { label: "External API: OpenAI", type: "api", name: "OpenAI", modelPh: "gpt-4o-mini", urlPh: "https://api.openai.com/v1", defUrl: "https://api.openai.com/v1", defModel: "gpt-4o-mini" },
    anthropic: { label: "External API: Anthropic", type: "api", name: "Anthropic", modelPh: "claude-sonnet-4-20250514", urlPh: "https://api.anthropic.com/v1", defUrl: "https://api.anthropic.com/v1", defModel: "claude-sonnet-4-20250514" },
    gemini: { label: "External API: Google Gemini", type: "api", name: "Google Gemini", modelPh: "gemini-2.5-flash", urlPh: "", defUrl: "", defModel: "gemini-2.5-flash" },
    mistral: { label: "External API: Mistral API", type: "api", name: "Mistral API", modelPh: "mistral-small-latest", urlPh: "https://api.mistral.ai/v1", defUrl: "https://api.mistral.ai/v1", defModel: "mistral-small-latest" },
    custom_api: { label: "External API: Custom OpenAI-compatible", type: "api", name: "Custom API", modelPh: "model-id", urlPh: "https://api.example.com/v1", defUrl: "" },
    claude: { label: "CLI Agent: Claude Code", type: "cli_agent", name: "Claude Code" },
    codex: { label: "CLI Agent: Codex CLI", type: "cli_agent", name: "Codex CLI" },
    antigravity: { label: "CLI Agent: Antigravity CLI", type: "cli_agent", name: "Antigravity CLI" },
    mistral_vibe: { label: "CLI Agent: Mistral Vibe CLI", type: "cli_agent", name: "Mistral Vibe CLI" },
    gemini_cli: { label: "CLI Agent: Gemini CLI", type: "cli_agent", name: "Gemini CLI" },
    opencode: { label: "CLI Agent: OpenCode", type: "cli_agent", name: "OpenCode" },
    goose: { label: "CLI Agent: Goose", type: "cli_agent", name: "Goose" },
    aider: { label: "CLI Agent: Aider", type: "cli_agent", name: "Aider" },
    antigravity: { label: "CLI Agent: Antigravity CLI", type: "cli_agent", name: "Antigravity CLI" }
  };

  function defaultDraftFor(tpl) {
    var m = TPL_META[tpl] || TPL_META.ollama;
    return {
      name: m.name || "",
      model: m.type === "cli_agent" ? "" : (m.defModel || ""),
      url: m.type === "cli_agent" ? "" : (m.defUrl || ""),
      key: ""
    };
  }

  function renderSetupChecklist(reg, detItems) {
    var list = reg.providers || [];
    var hasProvider = list.length > 0;
    var testedOk = list.find(function (p) { return p.last_status === "ok"; });
    var testedErr = !testedOk ? list.find(function (p) { return p.last_status === "error"; }) : null;
    var tasks = (window.HireframeCtx && window.HireframeCtx.tasks) || [];
    var hasDoneTask = tasks.some(function (t) { return t.status === "completed" || t.status === "paused_for_approval"; });
    var hasRunningTask = tasks.some(function (t) { return t.status === "running"; });
    var latestFailedTask = !hasDoneTask && !hasRunningTask ? tasks.find(function (t) { return t.status === "error" || t.status === "fact_check_failed"; }) : null;
    var allDone = hasProvider && !!testedOk && hasDoneTask;

    if (allDone) {
      return '<section class="card" style="margin-bottom:16px"><div class="st-prov-head">' +
        '<div><strong>' + esc(txt("AI setup ready", "Configuración de IA lista")) + '</strong> <span class="tag calm">' + esc(txt("Complete", "Completa")) + '</span>' +
        '<p class="muted small">' + esc(txt(list.length + " integration(s) configured and verified.", list.length + " integración(es) configurada(s) y verificada(s).")) + "</p></div>" +
        "</div></section>";
    }

    if (st.setupChkSkip) {
      return '<div style="margin-bottom:12px"><button type="button" class="btn sm ghost" data-act="st-chk-show">' + esc(txt("Show setup checklist", "Mostrar lista de configuración")) + "</button></div>";
    }

    var detCount = (detItems || []).length;
    var s1Note = detCount > 0
      ? txt(detCount + " local/CLI option(s) detected on this computer.", detCount + " opción(es) local/CLI detectada(s) en este equipo.")
      : txt("No local models or CLI agents detected yet. You can install Ollama, a CLI agent, or add an API key.", "No se detectaron modelos locales ni agentes CLI aún. Puedes instalar Ollama, un agente CLI o añadir una clave API.");

    var s2Act = !hasProvider
      ? (detCount > 0
        ? '<button type="button" class="btn sm accent" data-act="st-prov-quick-add" data-tpl="' + esc(detItems[0].tpl) + '" data-model="' + esc(detItems[0].model || "") + '" data-type="' + esc(detItems[0].type || "local") + '">' + esc(txt("Enable " + detItems[0].label, "Activar " + detItems[0].label)) + "</button>"
        : '<button type="button" class="btn sm accent" data-act="st-prov-add-open">' + esc(txt("Add integration", "Añadir integración")) + "</button>")
      : "";

    var firstProv = list[0];
    var s3Act = hasProvider && !testedOk
      ? '<button type="button" class="btn sm accent" data-act="st-prov-test" data-id="' + esc(firstProv.id) + '"' + (st.testingId === firstProv.id ? " disabled" : "") + ">" + esc(txt("Test " + firstProv.name, "Probar " + firstProv.name)) + "</button>"
      : "";
    var s3Err = testedErr ? '<p class="small" style="color:var(--caution);margin-top:4px">' + esc(testedErr.last_error || txt("Test failed. Check model/URL or CLI login.", "Prueba fallida. Revisa el modelo, URL o sesión CLI.")) + "</p>" : "";

    var s4Act = hasProvider && testedOk && !hasDoneTask && !hasRunningTask
      ? '<button type="button" class="btn sm accent" data-act="run-discovery">' + esc(txt("Run daily discovery", "Ejecutar búsqueda diaria")) + '</button> <a class="btn sm ghost" href="#activity">' + esc(txt("View Activity", "Ver Actividad")) + "</a>"
      : (hasRunningTask ? '<a class="btn sm ghost" href="#activity">' + esc(txt("View Activity", "Ver Actividad")) + "</a>" : "");
    var s4Desc = hasDoneTask
      ? txt("First task recorded in Activity.", "Primera tarea registrada en Actividad.")
      : (hasRunningTask
        ? txt("Task running… this checklist will update automatically.", "Tarea en curso… esta lista se actualizará automáticamente.")
        : (latestFailedTask
          ? (latestFailedTask.error || txt("Last task failed. Review Activity or run again.", "La última tarea falló. Revisa Actividad o ejecuta de nuevo."))
          : txt("Run a safe discovery task to verify end-to-end execution.", "Ejecuta una búsqueda segura para verificar el flujo completo.")));

    var steps = [
      { done: detCount > 0 || hasProvider, title: txt("1. Choose your AI setup", "1. Elige tu tipo de IA"), desc: s1Note, act: "" },
      { done: hasProvider, title: txt("2. Connect your first integration", "2. Conecta tu primera integración"), desc: hasProvider ? txt("Connected: " + firstProv.name, "Conectado: " + firstProv.name) : txt("One working integration is enough to start.", "Basta con una integración para empezar."), act: s2Act },
      { done: !!testedOk, title: txt("3. Test your integration", "3. Prueba tu integración"), desc: testedOk ? txt("Verified: " + testedOk.name, "Verificado: " + testedOk.name) : txt("Run a real check before using it in workflows.", "Haz una prueba real antes de usarla en flujos."), act: s3Act + s3Err },
      { done: hasDoneTask, title: txt("4. Run your first task", "4. Ejecuta tu primera tarea"), desc: s4Desc, act: s4Act }
    ];

    return '<section class="card" style="margin-bottom:16px">' +
      '<div class="st-prov-head"><div><h2>' + esc(txt("First-run setup", "Configuración inicial")) + '</h2><p class="muted small">' + esc(txt("Complete one working integration at your own pace.", "Completa una integración funcional a tu ritmo.")) + "</p></div>" +
      '<button type="button" class="btn sm ghost" data-act="st-chk-skip">' + esc(txt("Dismiss", "Ocultar")) + "</button></div>" +
      '<div class="st-prov-list" style="margin-top:12px">' +
      steps.map(function (sp) {
        return '<div class="st-prov-item"><div class="st-prov-head"><div><strong>' + esc(sp.title) + '</strong> <span class="tag ' + (sp.done ? "calm" : "") + '">' + esc(sp.done ? txt("Done", "Listo") : txt("Pending", "Pendiente")) + '</span><p class="muted small">' + esc(sp.desc) + "</p></div>" + (sp.act ? '<div class="fu-actions">' + sp.act + "</div>" : "") + "</div></div>";
      }).join("") +
      "</div></section>";
  }

  function renderProviders() {
    var adv = renderProvidersAdvanced();
    return renderAiNow() + (window.HireframeProviders ? window.HireframeProviders.render(st.providers || {}, adv) : adv);
  }

  function renderProvidersAdvanced() {
    var reg = st.providers || { providers: [], workflow_routing: {} };
    var list = reg.providers || [];
    var locals = list.filter(function (p) { return p.type === "local" || p.type === "local_llm"; });
    var apis = list.filter(function (p) { return p.type === "api"; });
    var clis = list.filter(function (p) { return p.type === "cli_agent"; });
    var secInfo = (reg.discovery && reg.discovery.secret_storage) || {};
    var conflicts = reg.config_conflicts || [];
    var conflictHtml = conflicts.length ? '<div class="callout caution" style="margin-bottom:16px"><i>!</i><div><strong>' + esc(txt("Configuration conflict", "Conflicto de configuración")) + '</strong><p>' + conflicts.map(function (c) { return esc(c.message); }).join("<br>") + '</p></div></div>' : '';

    var lm = (reg.discovery && reg.discovery.local_models) || {};
    var cliDet = ((reg.discovery && reg.discovery.cli_agents) || []).filter(function (a) { return a.installed; });
    var configuredKeys = {};
    list.forEach(function (p) { configuredKeys[p.provider] = true; });
    var detItems = [];
    Object.keys(lm).forEach(function (k) {
      if (!configuredKeys[k]) detItems.push({ tpl: k, label: k + " (" + ((lm[k] || [])[0] || "running") + ")", model: (lm[k] || [])[0] || "", type: "local" });
    });
    cliDet.forEach(function (a) {
      if (!configuredKeys[a.provider]) detItems.push({ tpl: a.template, label: a.name + " (CLI)", model: "", type: "cli_agent" });
    });
    var detHtml = detItems.length ? '<section class="card"><h3>' + esc(txt("Detected on this computer (not yet enabled)", "Detectados en este ordenador (sin activar)")) + '</h3><div class="st-prov-list" style="margin-top:10px">' + detItems.map(function (d) {
      return '<div class="st-prov-item"><div class="st-prov-head"><div><strong>' + esc(d.label) + '</strong> <span class="tag">' + esc(txt("Detected", "Detectado")) + '</span></div>' +
        '<button type="button" class="btn sm accent" data-act="st-prov-quick-add" data-tpl="' + esc(d.tpl) + '" data-model="' + esc(d.model) + '" data-type="' + esc(d.type) + '">' + esc(txt("Enable", "Activar")) + '</button></div></div>';
    }).join("") + '</div></section>' : '';

    var curTpl = st.addTpl || "ollama";
    var tm = TPL_META[curTpl] || TPL_META.ollama;
    var draft = st.addDraft || defaultDraftFor(curTpl);
    var tplOpts = Object.keys(TPL_META).map(function (k) {
      return '<option value="' + k + '"' + (k === curTpl ? " selected" : "") + '>' + esc(TPL_META[k].label) + "</option>";
    }).join("");
    var modelUrlHtml = tm.type === "cli_agent" ? "" : (
      '<label><span>' + esc(txt("Model name (for inference)", "Modelo (para inferencia)")) + '</span><input id="stNewModel" type="text" value="' + esc(draft.model || "") + '" placeholder="' + esc(tm.modelPh || "") + '"></label>' +
      (tm.urlPh ? '<label><span>' + esc(txt("Endpoint URL (optional)", "URL (opcional)")) + '</span><input id="stNewUrl" type="url" value="' + esc(draft.url || "") + '" placeholder="' + esc(tm.urlPh) + '"></label>' : "")
    );
    var keyHtml = tm.type === "api"
      ? '<label><span>' + esc(txt("API Key (only for external APIs; stored securely)", "Clave API (solo para APIs externas)")) + '</span><input id="stNewKey" type="password" value="' + esc(draft.key || "") + '" placeholder="sk-..."></label>'
      : (tm.type === "cli_agent" ? '<p class="muted small">' + esc(txt("Uses your local CLI executable and its own authentication. No endpoint URL or API key needed.", "Usa tu ejecutable CLI local y su propia autenticación. No requiere URL ni clave API.")) + "</p>" : "");

    var addBox = st.addFormOpen ? (
      '<section class="card" style="border:1px solid var(--accent)"><h3>' + esc(txt("Add AI integration", "Añadir integración de IA")) + '</h3>' +
      '<div class="st-form"><div class="grid">' +
        '<label><span>' + esc(txt("Template", "Tipo")) + '</span><select id="stNewTpl">' + tplOpts + '</select></label>' +
        '<label><span>' + esc(txt("Display name (optional)", "Nombre (opcional)")) + '</span><input id="stNewName" type="text" value="' + esc(draft.name || "") + '" placeholder="' + esc(tm.name) + '"></label>' +
        modelUrlHtml +
      '</div>' +
      keyHtml +
      '<div class="fu-actions"><button type="button" class="btn accent" data-act="st-prov-add-save">' + esc(txt("Save integration", "Guardar integración")) + '</button><button type="button" class="btn ghost" data-act="st-prov-add-cancel">' + esc(txt("Cancel", "Cancelar")) + '</button></div></div></section>'
    ) : '<div style="margin-bottom:16px"><button type="button" class="btn accent" data-act="st-prov-add-open">' + esc(txt("Add integration", "Añadir integración")) + '</button> <span class="muted small" style="margin-left:8px">' + esc(secInfo.note || "") + '</span></div>';

    var wr = reg.workflow_routing || {};
    var nonCli = list.filter(function (p) { return p.type !== "cli_agent"; });
    var routingRows = (reg.workflows || ["job_scoring", "job_analysis", "cv_tailoring", "company_research", "application_prep"]).map(function (w) {
      var cur = wr[w] || "default";
      var opts = '<option value="default"' + (cur === "default" ? " selected" : "") + '>' + esc(txt("Default provider", "Proveedor predeterminado")) + '</option>' +
        nonCli.map(function (p) { return '<option value="' + esc(p.id) + '"' + (cur === p.id ? " selected" : "") + '>' + esc(p.name + (p.model ? " (" + p.model + ")" : "")) + '</option>'; }).join("");
      return '<tr><td>' + esc(w.replace(/_/g, " ")) + '</td><td><select class="st-route" data-wf="' + esc(w) + '">' + opts + '</select></td></tr>';
    }).join("");

    return renderSetupChecklist(reg, detItems) +
      addBox +
      conflictHtml +
      detHtml +
      (window.HireframePhilosophy ? window.HireframePhilosophy.render("providers_complexity", "inline") : "") +
      renderProviderGroup(txt("Local inference providers", "Proveedores locales"), txt("Run on your own hardware. Nothing leaves your computer.", "Funcionan en tu equipo. Nada sale de tu ordenador."), locals, reg.default_provider_id) +
      renderProviderGroup(txt("External API providers", "Proveedores API externos"), txt("You supply your own API key and pay the provider directly. Never used silently as fallback.", "Usas tu propia clave API y pagas al proveedor. Nunca se usan en silencio como respaldo."), apis, reg.default_provider_id) +
      renderProviderGroup(txt("Installed CLI agents", "Agentes CLI instalados"), txt("Terminal agents with their own authentication and file/tool capabilities.", "Agentes de terminal con su propia autenticación y herramientas."), clis, reg.default_agent_id) +
      '<details class="st-advanced"><summary class="btn sm ghost">' + esc(txt("Advanced manual routing & policy overrides", "Opciones avanzadas de enrutado manual")) + '</summary>' +
      '<section class="card"><div class="card-head"><h2>' + esc(txt("Workflow routing", "Asignación por flujo")) + '</h2><p>' + esc(txt("Assign specific providers to workflows. Hireframe never falls back to a paid provider silently.", "Asigna proveedores específicos a cada flujo. Hireframe nunca recurre en silencio a un proveedor de pago.")) + '</p></div>' +
      '<div class="table-wrap"><table class="craft-table"><tbody>' + routingRows + '</tbody></table></div>' +
      '<div class="fu-actions" style="margin-top:12px"><button type="button" class="btn" data-act="st-save-routing">' + esc(txt("Save routing", "Guardar asignación")) + '</button></div></section>' +
      '<section class="card"><div class="card-head"><h2>' + esc(txt("Efficiency routing policy", "Política de enrutamiento")) + '</h2><p>' + esc(txt("Controls how Hireframe chooses between deterministic code, local models, and external models.", "Controla cómo elige Hireframe entre código determinista, modelos locales y modelos externos.")) + '</p></div>' +
      '<div class="st-form"><label><span>' + esc(txt("Routing policy", "Política")) + '</span><select id="stEffPolicy">' +
        ((st.efficiency && st.efficiency.routing_policies) || ["local_first", "lowest_cost", "lowest_latency", "quality_first", "user_selected"]).map(function (pol) {
          var curPol = (st.efficiency && st.efficiency.routing_policy) || "local_first";
          return '<option value="' + esc(pol) + '"' + (curPol === pol ? " selected" : "") + '>' + esc(pol.replace(/_/g, " ")) + '</option>';
        }).join("") +
      '</select></label><div class="fu-actions"><button type="button" class="btn accent" data-act="st-save-policy">' + esc(txt("Save policy", "Guardar política")) + '</button></div></div></section></details>';
  }

  function renderBrowserAgents() {
    var ba = st.browserAgents || {};
    var browsers = ba.browsers || [];
    var agents = ba.cli_agents || [];
    var cliRows = agents.map(function (a) {
      var detTag = a.installed ? '<span class="tag calm">' + esc(txt("Detected", "Detectado")) + '</span>' : '<span class="tag">' + esc(txt("Not installed", "No instalado")) + '</span>';
      var cfgTag = a.configured ? '<span class="tag calm">' + esc(txt("Configured", "Configurado")) + '</span>' : '<span class="tag">' + esc(txt("Not configured", "Sin configurar")) + '</span>';
      var tstTag = a.last_status === "ok"
        ? '<span class="tag calm">' + esc(txt("Tested OK", "Probado OK")) + '</span>'
        : (a.last_status === "error"
          ? '<span class="tag caution">' + esc(txt("Test failed", "Prueba fallida")) + '</span>'
          : '<span class="tag">' + esc(txt("Not tested", "Sin probar")) + '</span>');
      var supTag = a.supported_by_runner
        ? '<span class="tag calm">' + esc(txt("Text-only", "Solo texto")) + '</span>'
        : '<span class="tag">' + esc(txt("Unsupported", "No soportado")) + '</span>';
      return '<tr><td><strong>' + esc(a.name) + '</strong>' + renderHonestPills(a.status_honest) + '</td><td>' + detTag + '</td><td>' + cfgTag + '</td><td>' + tstTag + '</td><td>' + supTag + '</td></tr>';
    }).join("");
    var cliExecBtn = '<button type="button" class="btn sm ghost" data-act="st-tab" data-tab="automation">' + esc(txt("Configure in Automation", "Configurar en Automatización")) + '</button>';
    var abr = ba.agent_browser_runtime || {};
    var abrHtml = abr.available
      ? '<span class="tag calm">' + esc(abr.engine || "playwright-chromium") + '</span> <span class="muted small">' + esc(abr.python || "") + '</span> <button type="button" class="btn sm ghost" data-act="st-browser-test"' + (st.browserTesting ? " disabled" : "") + '>' + esc(st.browserTesting ? txt("Testing...", "Probando...") : txt("Test browser", "Probar navegador")) + '</button> <button type="button" class="btn sm ghost" data-act="ws-surf-open" data-mode="browser">' + esc(txt("Open Agent Browser", "Abrir navegador de agente")) + '</button>'
      : '<span class="tag">' + esc(txt("Unavailable", "No disponible")) + '</span> <span class="muted small">' + esc(abr.reason || abr.install_hint || "") + '</span>';
    var fillPerm = (st.automation && st.automation.permissions && st.automation.permissions.fill_application_forms) || "disabled";
    var bMode = (st.browserPref && st.browserPref.browser_mode) || (st.settings && st.settings.browser_mode) || "hireframe_browser";
    var cdpInfo = (st.browserPref && st.browserPref.cdp) || (ba.agent_browser_runtime && ba.agent_browser_runtime.cdp) || {};
    var modeHtml = '<div class="st-kv"><span>' + esc(txt("Browser mode", "Modo de navegador")) + '</span>' +
      '<div class="seg" role="group" aria-label="' + esc(txt("Browser mode", "Modo de navegador")) + '">' +
      '<button type="button" data-act="st-browser-mode" data-mode="my_browser" aria-pressed="' + (bMode === "my_browser") + '">' + esc(txt("Use my browser", "Usar mi navegador")) + '</button>' +
      '<button type="button" data-act="st-browser-mode" data-mode="hireframe_browser" aria-pressed="' + (bMode !== "my_browser") + '">' + esc(txt("Use Hireframe browser", "Usar navegador Hireframe")) + '</button>' +
      '</div></div>' +
      (bMode === "my_browser"
        ? '<p class="callout ' + (cdpInfo.available ? "calm" : "info") + '">' + esc(cdpInfo.available ? txt("Connected to your browser: " + (cdpInfo.browser || "Chrome"), "Conectado a tu navegador: " + (cdpInfo.browser || "Chrome")) : (cdpInfo.reason || txt("Start your browser with remote debugging to reuse your existing session.", "Inicia tu navegador con depuración remota para reutilizar tu sesión."))) + '</p>'
        : '');
    return '<section class="card"><div class="card-head"><h2>' + esc(txt("Browser & Agents", "Navegador y Agentes")) + '</h2><p>' + esc(txt("Choose how Hireframe opens and fills application forms.", "Elige cómo Hireframe abre y rellena los formularios.")) + '</p></div>' +
      modeHtml +
      '<div class="st-kv"><span>' + esc(txt("Detected browsers", "Navegadores detectados")) + '</span><span>' + esc(browsers.length ? browsers.join(", ") : txt("None detected", "Ninguno detectado")) + '</span></div>' +
      '<div class="st-kv"><span>' + esc(txt("Hireframe browser runtime", "Navegador Hireframe")) + '</span><span style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">' + abrHtml + '</span></div>' +
      '<details class="st-advanced"><summary class="btn sm ghost">' + esc(txt("Advanced: CDP, CLI agents & safety rules", "Avanzado: CDP, agentes CLI y reglas de seguridad")) + '</summary>' +
      (cdpInfo.instructions ? '<p class="muted small"><code>' + esc(cdpInfo.instructions) + '</code></p>' : '') +
      '<div class="st-kv"><span>' + esc(txt("Agents using browser", "Agentes con navegador")) + '</span><span>Scout (inspect &amp; extract) · Milo (form prep, permission: ' + esc(fillPerm) + ')</span></div>' +
      '<div class="st-kv"><span>' + esc(txt("CLI execution (user-triggered)", "Ejecución CLI (iniciada por usuario)")) + '</span><span style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">' + esc(ba.cli_agent_execution_enabled ? txt("Enabled", "Activada") : txt("Disabled (default)", "Desactivada (por defecto)")) + ' ' + cliExecBtn + '</span></div>' +
      '<div class="st-kv"><span>' + esc(txt("Scheduled CLI execution (unattended)", "Ejecución CLI programada (sin supervisión)")) + '</span><span>' + esc(ba.scheduled_cli_agent_execution_active ? txt("Enabled for opted-in routines", "Activada para rutinas autorizadas") : txt("Disabled (enable in Automation if desired)", "Desactivada (actívala en Automatización si quieres)")) + '</span></div>' +
      '<h3 class="sub-h">' + esc(txt("CLI agents", "Agentes CLI")) + '</h3>' +
      '<div class="table-wrap"><table class="craft-table"><tbody>' + cliRows + '</tbody></table></div>' +
      '<h3 class="sub-h">' + esc(txt("Safety & authentication rules", "Reglas de seguridad y autenticación")) + '</h3>' +
      '<ul class="ob-points">' + (ba.safety_rules || []).map(function (r) { return '<li>' + esc(r) + '</li>'; }).join("") + '</ul>' +
      '<h3 class="sub-h">' + esc(txt("Supported workflows", "Flujos soportados")) + '</h3>' +
      '<ul class="ob-points">' + (ba.supported_workflows || []).map(function (w) { return '<li><strong>' + esc(w.name) + '</strong></li>'; }).join("") + '</ul>' +
      '</details></section>';
  }

  function renderAutomation() {
    var a = st.automation || { level: 2, permissions: {}, constraints: {} };
    var lvl = a.level || 2;
    var levels = a.levels || {};
    var perms = a.permissions || {};
    var cfgActions = a.configurable_actions || [];
    var lockedActions = a.locked_actions || [];

    var lvlCards = [1, 2, 3, 4].map(function (n) {
      var info = levels[n] || {};
      return '<button type="button" class="opt" data-act="st-auto-lvl" data-v="' + n + '" aria-pressed="' + (lvl === n) + '"><strong>' + esc(txt("Level ", "Nivel ") + n + " — " + (info.name || "")) + '</strong><small>' + esc(info.description || "") + '</small></button>';
    }).join("");

    var permRows = cfgActions.map(function (act) {
      var v = perms[act] || "ask";
      return '<tr><td>' + esc(act.replace(/_/g, " ")) + '</td><td><select class="st-perm" data-perm="' + esc(act) + '">' +
        '<option value="automatic"' + (v === "automatic" ? " selected" : "") + '>' + esc(txt("Automatic", "Automático")) + '</option>' +
        '<option value="ask"' + (v === "ask" ? " selected" : "") + '>' + esc(txt("Ask first", "Preguntar antes")) + '</option>' +
        '<option value="disabled"' + (v === "disabled" ? " selected" : "") + '>' + esc(txt("Disabled", "Desactivado")) + '</option>' +
      '</select></td></tr>';
    }).join("");

    var lockedRows = lockedActions.map(function (act) {
      return '<tr><td>' + esc(act.replace(/_/g, " ")) + '</td><td><span class="tag caution">' + esc(txt("Explicit approval required (locked)", "Aprobación explícita obligatoria (bloqueado)")) + '</span></td></tr>';
    }).join("");

    var c = a.constraints || {};
    var explicitTag = a.explicitly_configured
      ? '<span class="tag calm">' + esc(txt("Configured", "Configurado")) + '</span>'
      : '<span class="tag">' + esc(txt("Default (not yet saved)", "Por defecto (sin guardar)")) + '</span>';
    return '<section class="card">' +
      '<div class="row-head"><div><h2>' + esc(txt("Automation", "Automatización")) + ' ' + explicitTag + '</h2><p class="muted">' + esc(txt("Control how much Hireframe can do on its own.", "Controla cuánto puede hacer Hireframe por su cuenta.")) + '</p></div>' +
      '<button type="button" class="btn ' + (a.paused ? "accent" : "caution") + '" data-act="st-pause-all">' + esc(a.paused ? txt("Resume all agents", "Reanudar agentes") : txt("Pause all agents", "Pausar todos los agentes")) + '</button></div>' +
      '<div class="opts" style="margin-top:16px">' + lvlCards + '</div>' +
      (window.HireframePhilosophy ? window.HireframePhilosophy.render("automation_settings", "inline") : "") +
      '<h3 class="sub-h" style="margin-top:24px">' + esc(txt("Action permissions", "Permisos por acción")) + '</h3>' +
      '<div class="table-wrap"><table class="craft-table"><tbody>' + permRows + '</tbody></table></div>' +
      '<h3 class="sub-h" style="margin-top:24px">' + esc(txt("Non-negotiable approval rules", "Reglas de aprobación obligatorias")) + '</h3>' +
      '<div class="table-wrap"><table class="craft-table"><tbody>' + lockedRows + '</tbody></table></div>' +
      '<h3 class="sub-h" style="margin-top:24px">' + esc(txt("Schedule & constraints", "Programación y límites")) + '</h3>' +
      '<div class="st-form"><div class="grid">' +
        '<label><span>' + esc(txt("Daily run time", "Hora diaria")) + ' <span class="tag">' + esc(a.schedule_time_source === "workspace" ? txt("Saved in workspace", "Guardado en espacio") : a.schedule_time_source === "inherited_global" ? txt("Inherited from global config", "Heredado de config global") : txt("Default", "Por defecto")) + '</span></span><input id="stAutoTime" type="time" value="' + esc(c.daily_time || "08:30") + '"></label>' +
        '<label><span>' + esc(txt("Min relevance score (1–5)", "Puntuación mínima (1–5)")) + '</span><input id="stAutoMinScore" type="number" step="0.1" min="1" max="5" value="' + esc(c.min_score_threshold || 3.5) + '"></label>' +
        '<label><span>' + esc(txt("Max daily applications", "Máx. candidaturas al día")) + '</span><input id="stAutoMaxApps" type="number" min="1" max="50" value="' + esc(c.max_daily_applications || 5) + '"></label>' +
        '<label><span>' + esc(txt("OS Scheduler", "Programador del sistema")) + '</span><span>' + esc(a.scheduler_status || "off") + '</span></label>' +
      '</div>' +
      '<div class="st-form" style="margin-top:16px">' +
        '<label style="display:flex;align-items:center;gap:10px"><input id="stCliExec" type="checkbox" style="width:auto"' + (a.cli_agent_execution_enabled ? " checked" : "") + '><span>' + esc(txt("Enable user-triggered CLI agent execution", "Activar ejecución CLI iniciada por el usuario")) + '</span></label>' +
        '<label style="display:flex;align-items:center;gap:10px"><input id="stSchedCliExec" type="checkbox" style="width:auto"' + (a.scheduled_cli_agent_execution_enabled ? " checked" : "") + '><span>' + esc(txt("Allow scheduled CLI execution for explicitly enabled routines", "Permitir ejecución CLI programada en rutinas habilitadas")) + '</span></label>' +
      '</div><div class="fu-actions">' +
        '<button type="button" class="btn accent" data-act="st-save-auto">' + esc(txt("Save automation settings", "Guardar automatización")) + '</button>' +
      '</div></div></section>' + (window.HireframeEngine ? window.HireframeEngine.scheduleCard() : "") + renderSchedulerCard();
  }

  function renderSchedulerCard() {
    var sc = st.scheduler || { routines: [], history: [], in_app_scheduler: "stopped", os_scheduler: "off", in_app_note: "" };
    var routinesHtml = (sc.routines || []).map(function (r) {
      var name = (r.name && (r.name[window.HireframeCtx && window.HireframeCtx.lang === "es" ? "es" : "en"] || r.name.en)) || r.id;
      var desc = (r.description && (r.description[window.HireframeCtx && window.HireframeCtx.lang === "es" ? "es" : "en"] || r.description.en)) || "";
      return '<div class="st-routine-card" data-routine="' + esc(r.id) + '">' +
        '<div class="st-prov-head"><div><label style="display:flex;align-items:center;gap:8px;font-weight:600"><input type="checkbox" class="st-rt-en" style="width:auto"' + (r.enabled ? " checked" : "") + '><span>' + esc(name) + '</span></label>' +
        '<p class="muted small">' + esc(desc) + '</p></div>' +
        '<div class="fu-actions"><button type="button" class="btn sm ghost" data-act="st-rt-save" data-id="' + esc(r.id) + '">' + esc(txt("Save", "Guardar")) + '</button>' +
        '<button type="button" class="btn sm accent" data-act="st-rt-run" data-id="' + esc(r.id) + '">' + esc(txt("Run now", "Ejecutar ahora")) + '</button></div></div>' +
        '<div class="st-rt-meta">' +
          '<select class="st-rt-sched"><option value="daily"' + (r.schedule === "daily" ? " selected" : "") + '>daily</option><option value="weekdays"' + (r.schedule === "weekdays" ? " selected" : "") + '>weekdays</option><option value="weekly"' + (r.schedule === "weekly" ? " selected" : "") + '>weekly</option><option value="manual"' + (r.schedule === "manual" ? " selected" : "") + '>manual</option></select>' +
          '<input type="time" class="st-rt-time" value="' + esc(r.time || "08:30") + '">' +
          '<label style="display:flex;align-items:center;gap:5px"><input type="checkbox" class="st-rt-cli" style="width:auto"' + (r.allow_cli_agents ? " checked" : "") + '><span class="small">' + esc(txt("Allow CLI", "Permitir CLI")) + '</span></label>' +
          '<label style="display:flex;align-items:center;gap:5px"><input type="checkbox" class="st-rt-br" style="width:auto"' + (r.allow_browser ? " checked" : "") + '><span class="small">' + esc(txt("Allow browser", "Permitir navegador")) + '</span></label>' +
          '<span class="tag">' + esc(txt("Next: ", "Próxima: ") + (r.next_run_at || txt("manual/off", "manual/off"))) + '</span>' +
          '<span class="tag">' + esc(txt("Last: ", "Última: ") + (r.last_status || "never")) + '</span>' +
        '</div></div>';
    }).join("");

    var histRows = (sc.history || []).slice(0, 15).map(function (h) {
      var retryBtn = (h.status === "error" || h.status === "partial")
        ? '<button type="button" class="btn sm ghost" data-act="st-rt-retry" data-id="' + esc(h.id) + '">' + esc(txt("Retry", "Reintentar")) + '</button>'
        : '';
      return '<tr><td>' + esc(h.started_at || "") + '</td><td>' + esc(h.routine_id || "") + '</td><td>' + esc(h.trigger || "") + '</td><td><span class="tag">' + esc(h.status || "") + '</span></td><td class="muted small">' + esc(h.error || "-") + '</td><td>' + retryBtn + '</td></tr>';
    }).join("");

    return '<section class="card"><div class="card-head"><h2>' + esc(txt("Scheduled Routines", "Rutinas programadas")) + '</h2>' +
      '<p>' + esc(sc.in_app_note || "") + '</p></div>' +
      '<div class="st-kv"><span>' + esc(txt("In-app scheduler", "Programador en la app")) + '</span><span class="tag ' + (sc.in_app_scheduler === "running" ? "calm" : "") + '">' + esc(sc.in_app_scheduler || "stopped") + '</span></div>' +
      '<div class="st-kv"><span>' + esc(txt("OS background scheduler", "Programador del SO")) + '</span><span>' + esc(sc.os_scheduler || "off") + '</span></div>' +
      '<div class="st-prov-list" style="margin-top:12px">' + routinesHtml + '</div>' +
      (histRows ? '<h3 class="sub-h" style="margin-top:20px">' + esc(txt("Routine execution history", "Historial de rutinas")) + '</h3><div class="table-wrap"><table class="craft-table"><thead><tr><th>' + esc(txt("Time", "Hora")) + '</th><th>' + esc(txt("Routine", "Rutina")) + '</th><th>' + esc(txt("Trigger", "Origen")) + '</th><th>' + esc(txt("Status", "Estado")) + '</th><th>' + esc(txt("Detail", "Detalle")) + '</th><th></th></tr></thead><tbody>' + histRows + '</tbody></table></div>' : '') +
      '</section>';
  }

  function renderUsage() {
    var u = st.usage || { external: {}, local: {}, cli_agents: {}, by_provider: [], limits: {} };
    var ext = u.external || {};
    var loc = u.local || {};
    var cli = u.cli_agents || {};
    var lim = u.limits || {};
    var costText = ext.has_estimated_cost ? ("$" + Number(ext.estimated_cost_month_usd || 0).toFixed(4)) : txt("Not reported", "No reportado");
    var costProv = ext.has_estimated_cost ? '<span class="tag">' + esc(txt("Estimated", "Estimado")) + '</span>' : '<span class="tag">' + esc(txt("Not reported", "No reportado")) + '</span>';
    var extTok = (ext.input_tokens || 0) + (ext.output_tokens || 0);
    var tokProv = extTok > 0 ? '<span class="tag calm">' + esc(txt("Measured", "Medido")) + '</span>' : '<span class="tag">' + esc(txt("Not reported", "No reportado")) + '</span>';

    var provRows = !(u.by_provider || []).length ? '<p class="muted">' + esc(txt("No executions recorded yet.", "Aún no hay ejecuciones registradas.")) + '</p>' :
      '<div class="table-wrap"><table class="craft-table"><thead><tr><th>' + esc(txt("Provider", "Proveedor")) + '</th><th>' + esc(txt("Access", "Acceso")) + '</th><th>' + esc(txt("Model", "Modelo")) + '</th><th class="num">' + esc(txt("Runs", "Ejecuciones")) + '</th><th class="num">' + esc(txt("Tokens (in/out)", "Tokens (ent/sal)")) + '</th><th>' + esc(txt("Errors / 429", "Errores / 429")) + '</th><th>' + esc(txt("Cost & Provenance", "Coste y procedencia")) + '</th><th>' + esc(txt("Last activity", "Última")) + '</th></tr></thead><tbody>' +
      u.by_provider.map(function (r) {
        var hasTok = r.tokens_measured || ((r.input_tokens || 0) + (r.output_tokens || 0) > 0);
        var tokStr = hasTok ? ((r.input_tokens || 0) + " / " + (r.output_tokens || 0) + " (" + txt("Measured", "Medido") + ")") : txt("Not reported", "No reportado");
        var c = r.integration_type === "local"
          ? txt("Local hardware (Not reported)", "Hardware local (No reportado)")
          : r.has_cost
            ? ("$" + r.estimated_cost_usd.toFixed(4) + " (" + esc(r.cost_basis || txt("Estimated", "Estimado")) + ")")
            : txt("Not reported", "No reportado");
        var errStr = (r.errors || 0) + (r.rate_limits ? " (" + r.rate_limits + " 429)" : "");
        return '<tr><td>' + esc(r.provider_name) + '</td><td><span class="tag">' + esc(accessKindLabel(r.access_kind)) + '</span></td><td class="muted">' + esc(r.model) + '</td><td class="num">' + r.requests + '</td><td class="num">' + esc(tokStr) + '</td><td>' + esc(errStr) + '</td><td>' + esc(c) + '</td><td class="muted small">' + esc(r.last_activity || "-") + '</td></tr>';
      }).join("") + '</tbody></table></div>';

    var recentRows = (u.recent_executions || []).slice(0, 15).map(function (x) {
      return '<tr><td class="muted small">' + esc(x.started_at) + '</td><td>' + esc(x.task || x.workflow) + '</td><td>' + esc(x.provider_name) + '</td><td><span class="tag">' + esc(x.status) + '</span></td><td class="num">' + esc(x.duration_ms + "ms") + '</td></tr>';
    }).join("");

    var eff = (st.efficiency && st.efficiency.efficiency) || {};
    var cstats = (st.efficiency && st.efficiency.cache) || {};
    var hasRuns = (eff.total_runs || 0) > 0;
    var effSection = '<section class="card"><div class="row-head"><div><h2>' + esc(txt("Efficiency Engine", "Motor de Eficiencia")) + '</h2><p class="muted">' + esc(txt("Measured cache reuse, context reduction, and local execution share.", "Reutilización de caché, reducción de contexto y trabajo local medidos.")) + '</p></div>' +
      '<button type="button" class="btn sm ghost" data-act="st-clear-cache">' + esc(txt("Clear cache", "Limpiar caché")) + ' (' + (cstats.entries || 0) + ')</button></div>' +
      (!hasRuns ? '<p class="muted" style="margin-top:12px">' + esc(txt("No runs yet. Efficiency metrics will appear after your first AI or discovery run.", "Sin ejecuciones aún. Las métricas aparecerán tras tu primera búsqueda o ejecución con IA.")) + '</p>' :
      '<div class="kpis" style="grid-template-columns:repeat(auto-fit,minmax(150px,1fr));margin-top:16px">' +
        '<div class="card kpi"><div class="n">' + (eff.cache_hit_rate_pct || 0) + '%</div><div class="label">' + esc(txt("Cache hit rate", "Tasa de caché")) + '</div></div>' +
        '<div class="card kpi"><div class="n">' + (eff.calls_avoided || 0) + '</div><div class="label">' + esc(txt("Model calls avoided", "Llamadas evitadas")) + '</div></div>' +
        '<div class="card kpi"><div class="n">' + (eff.local_share_pct || 0) + '%</div><div class="label">' + esc(txt("Local / deterministic", "Local / determinista")) + '</div></div>' +
        '<div class="card kpi"><div class="n">' + (eff.avg_context_reduction_pct || 0) + '%</div><div class="label">' + esc(txt("Avg context reduction", "Reducción de contexto")) + '</div></div>' +
        '<div class="card kpi"><div class="n">' + (eff.tokens_per_successful_task != null ? eff.tokens_per_successful_task : "-") + '</div><div class="label">' + esc(txt("Tokens / task", "Tokens / tarea")) + '</div></div>' +
      '</div>') + '</section>';

    return effSection + '<section class="card"><div class="card-head"><h2>' + esc(txt("Usage & Costs", "Uso y Costes")) + '</h2><p>' + esc(txt("Transparent execution metrics. Costs are never invented; unavailable metrics are marked.", "Métricas transparentes. Nunca se inventan costes; lo no disponible se indica.")) + '</p></div>' +
      '<div class="kpis" style="grid-template-columns:repeat(auto-fit,minmax(160px,1fr));margin-bottom:20px">' +
        '<div class="card kpi"><div class="n">' + (ext.requests || 0) + '</div><div class="label">' + esc(txt("External API requests", "Peticiones API externas")) + '</div></div>' +
        '<div class="card kpi"><div class="n">' + extTok + '</div><div class="label">' + esc(txt("External API tokens", "Tokens API externos")) + ' ' + tokProv + '</div></div>' +
        '<div class="card kpi"><div class="n" style="font-size:1.5rem">' + esc(costText) + '</div><div class="label">' + esc(txt("Monthly API cost", "Coste mensual API")) + ' ' + costProv + '</div></div>' +
        '<div class="card kpi"><div class="n">' + (loc.executions || 0) + '</div><div class="label">' + esc(txt("Local model runs", "Ejecuciones locales")) + '</div></div>' +
        '<div class="card kpi"><div class="n">' + (cli.executions || 0) + '</div><div class="label">' + esc(txt("CLI agent runs", "Ejecuciones CLI")) + '</div></div>' +
      '</div>' +
      '<p class="muted small" style="margin-bottom:16px">' + esc(loc.note || "") + '</p>' +
      provRows +
      (recentRows ? '<h3 class="sub-h" style="margin-top:20px">' + esc(txt("Recent executions", "Ejecuciones recientes")) + '</h3><div class="table-wrap"><table class="craft-table"><tbody>' + recentRows + '</tbody></table></div>' : '') +
      '<h3 class="sub-h" style="margin-top:24px">' + esc(txt("Optional spending limits (external APIs)", "Límites de gasto opcionales (APIs externas)")) + '</h3>' +
      '<div class="st-form"><div class="grid">' +
        '<label><span>' + esc(txt("Monthly limit (USD, blank = none)", "Límite mensual (USD)")) + '</span><input id="stLimUsd" type="number" step="0.5" min="0" value="' + esc(lim.monthly_limit_usd != null ? lim.monthly_limit_usd : "") + '"></label>' +
        '<label><span>' + esc(txt("Warning threshold (%)", "Umbral de aviso (%)")) + '</span><input id="stLimWarn" type="number" min="1" max="100" value="' + esc(lim.warning_threshold_pct || 80) + '"></label>' +
      '</div><div class="fu-actions"><button type="button" class="btn accent" data-act="st-save-limits">' + esc(txt("Save limits", "Guardar límites")) + '</button></div></div></section>';
  }

  function renderPrivacy() {
    var pr = st.privacy || {};
    var ext = pr.external_providers || [];
    var ss = pr.secret_storage || {};
    return '<section class="card"><div class="card-head"><h2>' + esc(txt("Privacy & Security", "Privacidad y Seguridad")) + '</h2><p>' + esc(txt("Control what stays on your computer and what can reach external providers.", "Controla qué se queda en tu ordenador y qué puede llegar a proveedores externos.")) + '</p></div>' +
      '<div class="st-form">' +
        '<label><span>' + esc(txt("Privacy mode", "Modo de privacidad")) + '</span><select id="stPrivMode">' +
          '<option value="local-only"' + (pr.privacy === "local-only" ? " selected" : "") + '>' + esc(txt("local-only — refuse all external APIs and cloud CLI agents", "local-only — bloquear APIs externas y agentes en la nube")) + '</option>' +
          '<option value="cloud-ok"' + (pr.privacy === "cloud-ok" ? " selected" : "") + '>' + esc(txt("cloud-ok — allow configured external providers", "cloud-ok — permitir proveedores externos configurados")) + '</option>' +
        '</select></label>' +
        '<div class="st-kv"><span>' + esc(txt("Data location", "Ubicación de datos")) + '</span><code>' + esc(pr.data_dir || "-") + '</code></div>' +
        '<div class="st-kv"><span>' + esc(txt("Credential storage", "Almacenamiento de claves")) + '</span><span>' + esc(ss.path || "-") + '</span></div>' +
        '<div class="st-kv"><span>' + esc(txt("Enabled external providers", "Proveedores externos activos")) + '</span><span>' + esc(ext.length ? ext.map(function (p) { return p.name + (p.model ? " (" + p.model + ")" : ""); }).join(", ") : txt("None", "Ninguno")) + '</span></div>' +
        '<div class="fu-actions">' +
          '<button type="button" class="btn accent" data-act="st-save-privacy">' + esc(txt("Save privacy mode", "Guardar privacidad")) + '</button>' +
          '<button type="button" class="btn caution" data-act="st-disable-ext">' + esc(txt("Disable all external integrations", "Desactivar integraciones externas")) + '</button>' +
        '</div>' +
      '</div></section>';
  }

  function view() {
    if (!window.HireframeCtx || !window.HireframeCtx.hasToken()) {
      return '<section class="card"><p class="muted">' + esc(txt("Connect to your local Hireframe server (`hireframe serve` or desktop app) to configure Settings.", "Conéctate al servidor local de Hireframe para configurar Ajustes.")) + '</p></section>';
    }
    if (!st.loaded && !st.loading) refreshAll();
    var errKeys = Object.keys(st.errors || {});
    var errBanner = errKeys.length
      ? '<section class="card" style="margin-bottom:16px;border-color:var(--red)"><div class="st-prov-head"><div><strong>' + esc(txt("Some settings sections failed to load", "Algunas secciones de ajustes no se pudieron cargar")) + '</strong><p class="muted small">' + esc(errKeys.map(function (k) { return k + ": " + st.errors[k]; }).join(" · ")) + '</p></div><button type="button" class="btn sm ghost" data-act="st-retry-load">' + esc(txt("Retry", "Reintentar")) + '</button></div></section>'
      : '';
    var body = st.tab === "routing" ? renderSmartRouting() :
               st.tab === "general" ? renderGeneral() :
               st.tab === "profile" ? renderProfile() :
               st.tab === "providers" ? renderProviders() :
               st.tab === "browser" ? renderBrowserAgents() :
               st.tab === "automation" ? renderAutomation() :
               st.tab === "notifications" ? renderNotifications() :
               st.tab === "usage" ? renderUsage() : renderPrivacy();
    return renderTabs() + errBanner + '<div class="st-body">' + body + '</div>';
  }

  function handleAction(act, el) {
    if (act === "st-retry-load") { refreshAll(); return true; }
    if (act === "st-tab") { st.tab = el.dataset.tab; window.HireframeCtx.render(); return true; }
    if (act === "st-sim-toggle") { st.simOpen = !st.simOpen; window.HireframeCtx.render(); return true; }
    if (act === "st-sim-reset") { st.simResult = null; window.HireframeCtx.render(); return true; }
    if (act === "st-sim-run") {
      var simBody = {
        level: +(document.getElementById("stSimLevel") && document.getElementById("stSimLevel").value || 2),
        policy_override: document.getElementById("stSimPolicy") && document.getElementById("stSimPolicy").value,
        privacy: document.getElementById("stSimPrivacy") && document.getElementById("stSimPrivacy").value
      };
      api("routing/simulate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(simBody) })
        .then(function (r) { return r.json(); })
        .then(function (d) { st.simResult = d; window.HireframeCtx.render(); });
      return true;
    }
    if (act === "st-restore-rec") {
      api("routing/apply-recommended", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({}) })
        .then(function (r) { return r.json(); })
        .then(function () { st.simResult = null; window.HireframeCtx.toast(txt("Recommended routing restored.", "Enrutado recomendado restaurado.")); refreshAll(); });
      return true;
    }
    if (act === "st-browser-mode") {
      var mode = el.dataset.mode || "hireframe_browser";
      api("browser/preference", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ browser_mode: mode }) })
        .then(function (r) { return r.json(); })
        .then(function (d) {
          if (st.settings) st.settings.browser_mode = d.browser_mode || mode;
          st.browserPref = d;
          window.HireframeCtx.toast(mode === "my_browser" ? txt("Switched to Use my browser.", "Cambiado a Usar mi navegador.") : txt("Switched to Use Hireframe browser.", "Cambiado a Usar navegador Hireframe."));
          window.HireframeCtx.render();
        });
      return true;
    }
    if (act === "st-browser-test") {
      st.browserTesting = true;
      window.HireframeCtx.render();
      api("browser/test", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({}) })
        .then(function (r) { return r.json(); })
        .then(function (d) { st.browserTesting = false; st.browserTestResult = d; window.HireframeCtx.render(); })
        .catch(function () { st.browserTesting = false; window.HireframeCtx.render(); });
      return true;
    }
    if (act === "st-rt-save") {
      var rid = el.dataset.id;
      var card = document.querySelector('.st-routine-card[data-routine="' + rid + '"]');
      if (!card) return true;
      var rPay = {
        id: rid,
        enabled: !!(card.querySelector(".st-rt-en") && card.querySelector(".st-rt-en").checked),
        schedule: card.querySelector(".st-rt-sched") ? card.querySelector(".st-rt-sched").value : "daily",
        time: card.querySelector(".st-rt-time") ? card.querySelector(".st-rt-time").value : "08:30",
        allow_cli_agents: !!(card.querySelector(".st-rt-cli") && card.querySelector(".st-rt-cli").checked),
        allow_browser: !!(card.querySelector(".st-rt-br") && card.querySelector(".st-rt-br").checked)
      };
      jsonPut("scheduler/routine", rPay).then(function () { window.HireframeCtx.toast(txt("Routine saved.", "Rutina guardada.")); refreshAll(); });
      return true;
    }
    if (act === "st-rt-run") {
      api("scheduler/run", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ routine_id: el.dataset.id }) })
        .then(function (r) { return r.json(); })
        .then(function (d) { window.HireframeCtx.toast(txt("Routine status: ", "Estado: ") + ((d.run && d.run.status) || "ok")); refreshAll(); });
      return true;
    }
    if (act === "st-rt-retry") {
      api("scheduler/retry", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ run_id: el.dataset.id }) })
        .then(function (r) { return r.json(); })
        .then(function () { window.HireframeCtx.toast(txt("Retry started.", "Reintento iniciado.")); refreshAll(); });
      return true;
    }
    if (act === "st-rerun-ob") {
      if (window.HireframeOnboarding) window.HireframeOnboarding.reset();
      location.hash = "#onboarding";
      return true;
    }
    if (act === "st-check-updates") {
      var invC = tauriInvoke();
      if (!invC || st.updater.checking || st.updater.installing) return true;
      st.updater.checking = true;
      window.HireframeCtx.render();
      invC("check_for_updates").then(function (res) {
        st.updater.checking = false;
        st.updater.status = res || null;
        window.HireframeCtx.render();
      }).catch(function (err) {
        st.updater.checking = false;
        var prev = st.updater.status || {};
        st.updater.status = {
          installed_version: prev.installed_version,
          last_checked: prev.last_checked,
          available_version: prev.available_version,
          state: "error",
          error: (err && err.message) || String(err || "Error")
        };
        window.HireframeCtx.render();
      });
      return true;
    }
    if (act === "st-install-update") {
      var invI = tauriInvoke();
      if (!invI || st.updater.installing) return true;
      st.updater.installing = true;
      window.HireframeCtx.render();
      invI("install_available_update").then(function (res) {
        st.updater.installing = false;
        if (res) st.updater.status = res;
        window.HireframeCtx.render();
      }).catch(function (err) {
        st.updater.installing = false;
        var prev = st.updater.status || {};
        st.updater.status = {
          installed_version: prev.installed_version,
          last_checked: prev.last_checked,
          available_version: prev.available_version,
          state: "error",
          error: (err && err.message) || String(err || "Error")
        };
        window.HireframeCtx.render();
      });
      return true;
    }
    if (act === "st-save-general") {
      var lang = document.getElementById("stGenLang").value;
      var theme = document.getElementById("stGenTheme").value;
      var notify = document.getElementById("stGenNotify").value;
      var topN = +document.getElementById("stGenTopN").value || 5;
      jsonPut("general", { lang: lang, notify: notify, top_n: topN }).then(function () {
        window.HireframeCtx.setLangTheme(lang, theme);
        window.HireframeCtx.toast(txt("Preferences saved.", "Preferencias guardadas."));
        refreshAll();
      });
      return true;
    }
    if (act === "st-save-profile") {
      var payload = {
        name: document.getElementById("stPName").value,
        headline: document.getElementById("stPHeadline").value,
        current_role: document.getElementById("stPCurRole").value,
        years_experience: document.getElementById("stPYears").value,
        email: document.getElementById("stPEmail").value,
        portfolio: document.getElementById("stPPortfolio").value,
        linkedin: document.getElementById("stPLinkedin").value,
        availability: document.getElementById("stPAvail").value,
        skills: document.getElementById("stPSkills").value,
        target_roles: document.getElementById("stPTargets").value,
        preferred_industries: document.getElementById("stPIndustries").value,
        work_mode: document.getElementById("stPWorkMode").value,
        based_in: document.getElementById("stPBasedIn").value,
        location: document.getElementById("stPBasedIn").value,
        eligible_regions: document.getElementById("stPRegions").value,
        work_authorization: document.getElementById("stPAuth").value,
        salary_expectation: document.getElementById("stPSalary").value,
        languages: document.getElementById("stPLangs").value.split(/[,;\n]+/).map(function (s) {
          var m = /^(.*?)\s*\(([^)]+)\)\s*$/.exec(s.trim());
          return m ? { lang: m[1].trim(), level: m[2].trim() } : { lang: s.trim(), level: "professional" };
        }).filter(function (x) { return x.lang; }),
        never_apply: document.getElementById("stPNever").value,
        experience_summary: document.getElementById("stPExp").value,
        education_summary: document.getElementById("stPEdu").value,
        expected_fingerprints: (st.profile && st.profile.fingerprints) || null,
      };
      jsonPut("profile", payload).then(function () {
        window.HireframeCtx.toast(txt("Profile saved.", "Perfil guardado."));
        refreshAll();
      }).catch(function (e) {
        if (e && e.name === "ConflictError") {
          window.HireframeCtx.toast(txt(
            "Profile changed on disk by another session. Review and reload before saving again.",
            "El perfil cambió en disco desde otra sesión. Revisa y recarga antes de guardar de nuevo."
          ));
          return;
        }
        window.HireframeCtx.toast((e && e.message) || txt("Could not save profile.", "No se pudo guardar el perfil."));
      });
      return true;
    }
    if (act.indexOf("st-pv-") === 0 && window.HireframeProviders) return window.HireframeProviders.handleAction(act, el);
    if (act === "st-prov-quick-add") {
      jsonPut("providers", { template: el.dataset.tpl, model: el.dataset.model || "", type: el.dataset.type || "local", enabled: true }).then(function () {
        window.HireframeCtx.toast(txt("Integration enabled.", "Integración activada."));
        refreshAll();
      });
      return true;
    }
    if (act === "st-chk-skip") { st.setupChkSkip = true; try { localStorage.setItem("hf.setup_chk_skip", "1"); } catch (e) {} window.HireframeCtx.render(); return true; }
    if (act === "st-chk-show") { st.setupChkSkip = false; try { localStorage.setItem("hf.setup_chk_skip", "0"); } catch (e) {} window.HireframeCtx.render(); return true; }
    if (act === "st-prov-add-open") { st.addTpl = "ollama"; st.addDraft = defaultDraftFor("ollama"); st.addFormOpen = true; window.HireframeCtx.render(); return true; }
    if (act === "st-prov-add-cancel") { st.addFormOpen = false; window.HireframeCtx.render(); return true; }
    if (act === "st-prov-add-save") {
      var tpl = document.getElementById("stNewTpl").value;
      var tmSave = TPL_META[tpl] || TPL_META.ollama;
      var name = document.getElementById("stNewName").value;
      var mEl = document.getElementById("stNewModel");
      var uEl = document.getElementById("stNewUrl");
      var kEl = document.getElementById("stNewKey");
      var model = tmSave.type === "cli_agent" ? "" : (mEl ? mEl.value : "");
      var url = tmSave.type === "cli_agent" ? "" : (uEl ? uEl.value : "");
      var key = tmSave.type === "api" && kEl ? kEl.value : "";
      var sname = tpl === "openai" ? "OPENAI_API_KEY" : tpl === "anthropic" ? "ANTHROPIC_API_KEY" : tpl === "gemini" ? "GEMINI_API_KEY" : tpl === "custom_api" ? "CUSTOM_API_KEY" : "";
      var p = Promise.resolve();
      if (sname && key && key.trim()) {
        p = jsonPut("providers/secret", { secret_name: sname, value: key.trim() });
      }
      p.then(function () {
        return jsonPut("providers", { template: tpl, name: name || undefined, model: model || undefined, url: url || undefined, enabled: true });
      }).then(function () {
        st.addFormOpen = false;
        window.HireframeCtx.toast(txt("Integration saved.", "Integración guardada."));
        refreshAll();
      });
      return true;
    }
    if (act === "st-prov-test") {
      st.testingId = el.dataset.id;
      window.HireframeCtx.render();
      jsonPut("providers/test", { id: el.dataset.id }).then(function (r) {
        st.testingId = "";
        window.HireframeCtx.toast(r.ok ? txt("Connection OK.", "Conexión correcta.") : (r.error || txt("Connection failed.", "Error de conexión.")));
        refreshAll();
      }).catch(function () { st.testingId = ""; window.HireframeCtx.render(); });
      return true;
    }
    if (act === "st-prov-def") { jsonPut("providers", { action: "set_default", id: el.dataset.id }).then(refreshAll); return true; }
    if (act === "st-prov-toggle") {
      var cur = (st.providers.providers || []).filter(function (x) { return x.id === el.dataset.id; })[0];
      if (cur) jsonPut("providers", { id: cur.id, template: cur.provider, name: cur.name, type: cur.type, model: cur.model, url: cur.url, enabled: cur.enabled === false }).then(refreshAll);
      return true;
    }
    if (act === "st-prov-del") { jsonPut("providers", { action: "delete", id: el.dataset.id }).then(refreshAll); return true; }
    if (act === "st-save-routing") {
      var routing = {};
      document.querySelectorAll(".st-route").forEach(function (sel) { routing[sel.dataset.wf] = sel.value; });
      jsonPut("providers", { action: "routing", workflow_routing: routing }).then(function () {
        window.HireframeCtx.toast(txt("Workflow routing saved.", "Asignación guardada."));
        refreshAll();
      });
      return true;
    }
    if (act === "st-save-policy") {
      var pol = document.getElementById("stEffPolicy").value;
      jsonPut("efficiency/policy", { policy: pol }).then(function () {
        window.HireframeCtx.toast(txt("Routing policy saved.", "Política guardada."));
        refreshAll();
      });
      return true;
    }
    if (act === "st-clear-cache") {
      jsonPut("efficiency/policy", { clear_cache: true }).then(function () {
        window.HireframeCtx.toast(txt("Efficiency cache cleared.", "Caché limpiada."));
        refreshAll();
      });
      return true;
    }
    if (act === "st-auto-lvl") {
      jsonPut("automation", { level: +el.dataset.v, apply_level_defaults: true }).then(function (r) {
        if (r && r.level) {
          st.automation = r;
          window.HireframeCtx.render();
        }
        refreshAll();
      });
      return true;
    }
    if (act === "st-pause-all") {
      jsonPut("automation", { paused: !(st.automation && st.automation.paused) }).then(refreshAll);
      return true;
    }
    if (act === "st-save-auto") {
      var perms = {};
      document.querySelectorAll(".st-perm").forEach(function (sel) { perms[sel.dataset.perm] = sel.value; });
      var constraints = {
        daily_time: document.getElementById("stAutoTime").value,
        min_score_threshold: +document.getElementById("stAutoMinScore").value,
        max_daily_applications: +document.getElementById("stAutoMaxApps").value,
      };
      jsonPut("automation", {
        permissions: perms,
        constraints: constraints,
        cli_agent_execution_enabled: !!(document.getElementById("stCliExec") && document.getElementById("stCliExec").checked),
        scheduled_cli_agent_execution_enabled: !!(document.getElementById("stSchedCliExec") && document.getElementById("stSchedCliExec").checked),
      }).then(function () {
        window.HireframeCtx.toast(txt("Automation settings saved.", "Ajustes de automatización guardados."));
        refreshAll();
      });
      return true;
    }
    if (act === "st-save-notifs") {
      function chk(id) { var e = document.getElementById(id); return !!(e && e.checked); }
      var bn = document.getElementById("stNotifBanner");
      jsonPut("notifications/prefs", {
        enabled: chk("stNotifEnabled"), run_completed: chk("stNotifCompleted"), new_opportunity: chk("stNotifOpp"),
        failure: chk("stNotifFail"), action_required: chk("stNotifAction"), background_banners: bn ? bn.value : "important"
      }).then(function (p) {
        st.notifications = p;
        window.HireframeCtx.toast(txt("Notification settings saved.", "Ajustes de notificaciones guardados."));
        window.HireframeCtx.render();
      });
      return true;
    }
    if (act === "st-sched-install" || act === "st-sched-remove") {
      jsonPut("automation", { schedule_action: act === "st-sched-install" ? "install" : "remove" }).then(function (r) {
        window.HireframeCtx.toast(r.schedule_result || txt("Schedule updated.", "Programación actualizada."));
        refreshAll();
      });
      return true;
    }
    if (act === "st-save-limits") {
      var usd = document.getElementById("stLimUsd").value;
      var warn = document.getElementById("stLimWarn").value;
      jsonPut("usage/limits", { monthly_limit_usd: usd === "" ? null : +usd, warning_threshold_pct: +warn }).then(function () {
        window.HireframeCtx.toast(txt("Limits saved.", "Límites guardados."));
        refreshAll();
      });
      return true;
    }
    if (act === "st-save-privacy") {
      var mode = document.getElementById("stPrivMode").value;
      jsonPut("privacy", { privacy: mode }).then(function () {
        window.HireframeCtx.toast(txt("Privacy mode saved.", "Privacidad guardada."));
        refreshAll();
      });
      return true;
    }
    if (act === "st-disable-ext") {
      jsonPut("privacy", { disable_external: true }).then(function () {
        window.HireframeCtx.toast(txt("All external integrations disabled.", "Integraciones externas desactivadas."));
        refreshAll();
      });
      return true;
    }
    return false;
  }

  document.addEventListener("input", function (e) {
    var t = e.target;
    if (!t || !st.addDraft) return;
    if (t.id === "stNewName") st.addDraft.name = t.value;
    else if (t.id === "stNewModel") st.addDraft.model = t.value;
    else if (t.id === "stNewUrl") st.addDraft.url = t.value;
    else if (t.id === "stNewKey") st.addDraft.key = t.value;
  });

  document.addEventListener("change", function (e) {
    if (e.target && e.target.id === "stNewTpl") {
      st.addTpl = e.target.value || "ollama";
      st.addDraft = defaultDraftFor(st.addTpl);
      window.HireframeCtx.render();
      var sel = document.getElementById("stNewTpl");
      if (sel) sel.focus({ preventScroll: true });
    }
  });

  window.HireframeSettings = {
    view: view,
    handleAction: handleAction,
    refresh: refreshAll,
  };
})();
