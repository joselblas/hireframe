/* Hireframe Progressive Onboarding (5 steps). Loaded before app.js. */
(function () {
  "use strict";

  var ob = {
    step: 0,
    loaded: false,
    saving: false,
    testing: false,
    testMsg: "",
    data: {
      name: "",
      current_role: "",
      years_experience: "",
      target_roles: "",
      preferred_industries: "",
      work_mode: "remote_only",
      based_in: "",
      eligible_regions: "",
      work_authorization: "",
      salary_expectation: "",
      languages: "English (professional)",
      never_apply: "",
      ai_choice: "none", // none | local | api | cli
      local_provider: "ollama",
      local_model: "",
      local_url: "http://127.0.0.1:11434/v1",
      api_provider: "openai",
      api_model: "gpt-4o-mini",
      api_key: "",
      cli_agent: "gemini",
      automation_level: 2,
    },
    discovery: null,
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

  function parseLangs(str) {
    return String(str || "")
      .split(/[,;\n]+/)
      .map(function (s) { return s.trim(); })
      .filter(Boolean)
      .map(function (s) {
        var m = /^(.*?)\s*\(([^)]+)\)\s*$/.exec(s);
        if (m) return { lang: m[1].trim(), level: m[2].trim() };
        return { lang: s, level: "professional" };
      });
  }

  function formatLangs(arr) {
    if (!Array.isArray(arr) || !arr.length) return "";
    return arr.map(function (l) {
      return l.lang + (l.level ? " (" + l.level + ")" : "");
    }).join(", ");
  }

  function loadInitial() {
    if (ob.loaded || !window.HireframeCtx || !window.HireframeCtx.hasToken()) return Promise.resolve();
    ob.loaded = true;
    return Promise.all([
      api("profile").then(function (r) { return r.json(); }).catch(function () { return null; }),
      api("providers").then(function (r) { return r.json(); }).catch(function () { return null; }),
      api("automation").then(function (r) { return r.json(); }).catch(function () { return null; }),
    ]).then(function (res) {
      var p = res[0], prov = res[1], auto = res[2];
      if (p) {
        ob.profileFingerprints = p.fingerprints || null;
        ob.data.name = p.name || "";
        ob.data.current_role = p.current_role || "";
        ob.data.years_experience = p.years_experience || "";
        ob.data.target_roles = (p.target_roles || []).join(", ");
        ob.data.preferred_industries = (p.preferred_industries || []).join(", ");
        ob.data.work_mode = p.work_mode || "remote_only";
        ob.data.based_in = p.based_in || p.location || "";
        ob.data.eligible_regions = (p.eligible_regions || []).join(", ");
        ob.data.work_authorization = p.work_authorization || "";
        ob.data.salary_expectation = p.salary_expectation || "";
        ob.data.languages = formatLangs(p.languages) || ob.data.languages;
        ob.data.never_apply = (p.never_apply || []).join(", ");
      }
      if (prov) {
        ob.discovery = prov.discovery || null;
        var lm = (ob.discovery && ob.discovery.local_models) || {};
        var firstLocal = Object.keys(lm)[0];
        if (firstLocal && lm[firstLocal] && lm[firstLocal].length) {
          ob.data.local_provider = firstLocal;
          ob.data.local_model = lm[firstLocal][0];
        }
      }
      if (auto && auto.level) {
        ob.data.automation_level = auto.level;
      }
      window.HireframeCtx.render();
    });
  }

  function captureStep() {
    var ids = [
      "obName", "obCurRole", "obYears", "obTargetRoles", "obIndustries",
      "obWorkMode", "obBasedIn", "obRegions", "obWorkAuth", "obSalary",
      "obLangs", "obNever", "obLocalProv", "obLocalModel", "obLocalUrl",
      "obApiProv", "obApiModel", "obApiKey", "obCliAgent"
    ];
    var map = {
      obName: "name", obCurRole: "current_role", obYears: "years_experience",
      obTargetRoles: "target_roles", obIndustries: "preferred_industries",
      obWorkMode: "work_mode", obBasedIn: "based_in", obRegions: "eligible_regions",
      obWorkAuth: "work_authorization", obSalary: "salary_expectation",
      obLangs: "languages", obNever: "never_apply", obLocalProv: "local_provider",
      obLocalModel: "local_model", obLocalUrl: "local_url", obApiProv: "api_provider",
      obApiModel: "api_model", obApiKey: "api_key", obCliAgent: "cli_agent"
    };
    ids.forEach(function (id) {
      var el = document.getElementById(id);
      if (el) ob.data[map[id]] = el.value;
    });
  }

  function renderStep0() {
    return (
      '<span class="label">' + esc(txt("Step 1 of 5 · Welcome", "Paso 1 de 5 · Bienvenida")) + '</span>' +
      '<h2>' + esc(txt("Your personal job-search workspace.", "Tu espacio personal de búsqueda de empleo.")) + '</h2>' +
      '<p class="hint">' + esc(txt(
        "Hireframe helps you discover opportunities, check requirements, tailor CVs, prepare answers, and track every application from one place.",
        "Hireframe te ayuda a descubrir ofertas, revisar requisitos, adaptar tu CV, preparar respuestas y hacer seguimiento desde un solo lugar."
      )) + '</p>' +
      '<ul class="ob-points">' +
        '<li><strong>' + esc(txt("Local-first by default:", "Local por defecto:")) + '</strong> ' + esc(txt("Your CV, tracker, and notes stay in your private folder on this computer.", "Tu CV, seguimiento y notas se quedan en tu carpeta privada en este ordenador.")) + '</li>' +
        '<li><strong>' + esc(txt("No paid API required:", "Sin API de pago obligatoria:")) + '</strong> ' + esc(txt("Job discovery, filtering, and tracking work out of the box for free.", "La búsqueda, los filtros y el seguimiento funcionan gratis desde el primer momento.")) + '</li>' +
        '<li><strong>' + esc(txt("Your choice of AI:", "Tu elección de IA:")) + '</strong> ' + esc(txt("Connect local models (Ollama, LM Studio), your own API key, or installed CLI agents — or configure AI later.", "Conecta modelos locales (Ollama, LM Studio), tu propia clave API o agentes CLI instalados, o configúralo más tarde.")) + '</li>' +
      '</ul>' +
      '<div class="wiz-nav">' +
        '<button class="btn ghost" type="button" data-act="ob-skip-all">' + esc(txt("Skip for now", "Omitir por ahora")) + '</button>' +
        '<button class="btn accent" type="button" data-act="ob-next">' + esc(txt("Get started", "Empezar")) + '</button>' +
      '</div>'
    );
  }

  function renderStep1() {
    var d = ob.data;
    return (
      '<span class="label">' + esc(txt("Step 2 of 5 · Job-search profile", "Paso 2 de 5 · Perfil de búsqueda")) + '</span>' +
      '<h2>' + esc(txt("Tell Hireframe what you are looking for.", "Cuéntale a Hireframe qué estás buscando.")) + '</h2>' +
      '<p class="hint">' + esc(txt("Used to filter listings and tailor drafts. Everything here is optional and can be edited later in Settings.", "Se usa para filtrar ofertas y preparar borradores. Todo es opcional y editable más tarde en Ajustes.")) + '</p>' +
      '<div class="ob-form">' +
        '<div class="grid">' +
          '<label><span>' + esc(txt("Your name", "Tu nombre")) + '</span><input id="obName" type="text" value="' + esc(d.name) + '" placeholder="Alex Rivera"></label>' +
          '<label><span>' + esc(txt("Current role", "Puesto actual")) + '</span><input id="obCurRole" type="text" value="' + esc(d.current_role) + '" placeholder="Senior Product Designer"></label>' +
          '<label><span>' + esc(txt("Years of experience", "Años de experiencia")) + '</span><input id="obYears" type="text" value="' + esc(d.years_experience) + '" placeholder="7"></label>' +
          '<label><span>' + esc(txt("Work mode", "Modalidad")) + '</span><select id="obWorkMode">' +
            '<option value="remote_only"' + (d.work_mode === "remote_only" ? " selected" : "") + '>' + esc(txt("Remote only", "Solo remoto")) + '</option>' +
            '<option value="remote_or_hybrid"' + (d.work_mode === "remote_or_hybrid" ? " selected" : "") + '>' + esc(txt("Remote or hybrid", "Remoto o híbrido")) + '</option>' +
            '<option value="any"' + (d.work_mode === "any" ? " selected" : "") + '>' + esc(txt("Any (remote, hybrid, on-site)", "Cualquiera")) + '</option>' +
          '</select></label>' +
        '</div>' +
        '<label><span>' + esc(txt("Target roles (comma-separated)", "Puestos objetivo (separados por comas)")) + '</span><input id="obTargetRoles" type="text" value="' + esc(d.target_roles) + '" placeholder="Senior Product Designer, Staff UX Designer"></label>' +
        '<div class="grid">' +
          '<label><span>' + esc(txt("Preferred industries (optional)", "Sectores preferidos (opcional)")) + '</span><input id="obIndustries" type="text" value="' + esc(d.preferred_industries) + '" placeholder="Fintech, Developer Tools, Climate"></label>' +
          '<label><span>' + esc(txt("Salary expectation (optional)", "Expectativa salarial (opcional)")) + '</span><input id="obSalary" type="text" value="' + esc(d.salary_expectation) + '" placeholder="€70k–€90k"></label>' +
          '<label><span>' + esc(txt("Based in (city, country)", "Ubicación (ciudad, país)")) + '</span><input id="obBasedIn" type="text" value="' + esc(d.based_in) + '" placeholder="Madrid, Spain"></label>' +
          '<label><span>' + esc(txt("Eligible regions / countries", "Regiones / países elegibles")) + '</span><input id="obRegions" type="text" value="' + esc(d.eligible_regions) + '" placeholder="Spain, EU, EMEA"></label>' +
        '</div>' +
        '<label><span>' + esc(txt("Work authorization (optional)", "Autorización de trabajo (opcional)")) + '</span><input id="obWorkAuth" type="text" value="' + esc(d.work_authorization) + '" placeholder="EU citizen — no sponsorship needed in EU"></label>' +
        '<div class="grid">' +
          '<label><span>' + esc(txt("Languages", "Idiomas")) + '</span><input id="obLangs" type="text" value="' + esc(d.languages) + '" placeholder="English (professional), Spanish (native)"></label>' +
          '<label><span>' + esc(txt("Excluded companies (optional)", "Empresas excluidas (opcional)")) + '</span><input id="obNever" type="text" value="' + esc(d.never_apply) + '" placeholder="ExampleCorp"></label>' +
        '</div>' +
      '</div>' +
      '<div class="wiz-nav">' +
        '<button class="btn ghost" type="button" data-act="ob-back">' + esc(txt("Back", "Atrás")) + '</button>' +
        '<button class="btn accent" type="button" data-act="ob-next">' + esc(txt("Continue", "Continuar")) + '</button>' +
      '</div>'
    );
  }

  function renderStep2() {
    var d = ob.data;
    var disc = ob.discovery || {};
    var lm = disc.local_models || {};
    var localCount = Object.keys(lm).length;
    var cliInstalled = (disc.cli_agents || []).filter(function (a) { return a.installed; });

    var opts = [
      ["none", txt("Configure AI later (start without AI)", "Configurar IA más tarde (empezar sin IA)"), txt("Free. Uses fixed rules and keyword matching. You can add AI anytime.", "Gratis. Usa reglas fijas y palabras clave. Puedes añadir IA cuando quieras.")],
      ["local", txt("Local AI (Ollama, LM Studio, llama.cpp)", "IA local (Ollama, LM Studio, llama.cpp)"), localCount ? txt("Detected running on this computer.", "Detectado funcionando en este ordenador.") : txt("Private. Runs on your hardware; nothing leaves your computer.", "Privado. Funciona en tu equipo; nada sale de tu ordenador.")],
      ["api", txt("External API (OpenAI, Anthropic, Google Gemini)", "API externa (OpenAI, Anthropic, Google Gemini)"), txt("Bring your own API key (stored in OS Keychain). You pay the provider directly.", "Usa tu propia clave API (guardada en el llavero del sistema). Pagas directo al proveedor.")],
      ["cli", txt("Installed CLI agent (Claude Code, Codex, Gemini CLI)", "Agente CLI instalado (Claude Code, Codex, Gemini CLI)"), cliInstalled.length ? txt("Detected: ", "Detectados: ") + cliInstalled.map(function (a) { return a.name; }).join(", ") : txt("Terminal agents with their own login and file/tool capabilities.", "Agentes de terminal con su propio inicio de sesión y herramientas.")],
    ];

    var detail = "";
    if (d.ai_choice === "local") {
      detail = '<div class="ob-subbox"><div class="grid">' +
        '<label><span>' + esc(txt("Local server", "Servidor local")) + '</span><select id="obLocalProv">' +
          '<option value="ollama"' + (d.local_provider === "ollama" ? " selected" : "") + '>Ollama</option>' +
          '<option value="lmstudio"' + (d.local_provider === "lmstudio" ? " selected" : "") + '>LM Studio</option>' +
          '<option value="llamacpp"' + (d.local_provider === "llamacpp" ? " selected" : "") + '>llama.cpp</option>' +
        '</select></label>' +
        '<label><span>' + esc(txt("Model name", "Nombre del modelo")) + '</span><input id="obLocalModel" type="text" value="' + esc(d.local_model) + '" placeholder="qwen3:14b"></label>' +
      '</div><label><span>' + esc(txt("Endpoint URL", "URL del servidor")) + '</span><input id="obLocalUrl" type="url" value="' + esc(d.local_url) + '"></label></div>';
    } else if (d.ai_choice === "api") {
      detail = '<div class="ob-subbox"><div class="grid">' +
        '<label><span>' + esc(txt("Provider", "Proveedor")) + '</span><select id="obApiProv">' +
          '<option value="openai"' + (d.api_provider === "openai" ? " selected" : "") + '>OpenAI</option>' +
          '<option value="anthropic"' + (d.api_provider === "anthropic" ? " selected" : "") + '>Anthropic</option>' +
          '<option value="gemini"' + (d.api_provider === "gemini" ? " selected" : "") + '>Google Gemini</option>' +
        '</select></label>' +
        '<label><span>' + esc(txt("Model", "Modelo")) + '</span><input id="obApiModel" type="text" value="' + esc(d.api_model) + '" placeholder="gpt-4o-mini / gemini-2.5-flash"></label>' +
      '</div><label><span>' + esc(txt("API Key (stored securely, never shown again)", "Clave API (guardada de forma segura)")) + '</span><input id="obApiKey" type="password" value="' + esc(d.api_key) + '" placeholder="sk-..."></label></div>';
    } else if (d.ai_choice === "cli") {
      detail = '<div class="ob-subbox"><label><span>' + esc(txt("CLI Agent", "Agente CLI")) + '</span><select id="obCliAgent">' +
        ["gemini", "claude", "codex", "opencode", "goose", "aider"].map(function (a) {
          return '<option value="' + a + '"' + (d.cli_agent === a ? " selected" : "") + '>' + a + '</option>';
        }).join("") +
      '</select></label><p class="muted small" style="margin-top:8px">' + esc(txt("CLI agents run as separate tools with their own authentication and file access, distinct from inference APIs.", "Los agentes CLI funcionan como herramientas separadas con su propia autenticación, distintas de las APIs de inferencia.")) + '</p></div>';
    }

    return (
      '<span class="label">' + esc(txt("Step 3 of 5 · AI configuration (optional)", "Paso 3 de 5 · Configuración de IA (opcional)")) + '</span>' +
      '<h2>' + esc(txt("How should AI assist you?", "¿Cómo quieres que te ayude la IA?")) + '</h2>' +
      '<p class="hint">' + esc(txt("Choose local models, an external API with your own key, an installed CLI agent, or skip for now.", "Elige modelos locales, una API externa con tu clave, un agente CLI instalado, o omítelo por ahora.")) + '</p>' +
      '<div class="opts">' + opts.map(function (o) {
        return '<button class="opt" type="button" data-act="ob-ai" data-v="' + o[0] + '" aria-pressed="' + (d.ai_choice === o[0]) + '"><strong>' + esc(o[1]) + '</strong><small>' + esc(o[2]) + '</small></button>';
      }).join("") + '</div>' +
      detail +
      '<div class="wiz-nav">' +
        '<button class="btn ghost" type="button" data-act="ob-back">' + esc(txt("Back", "Atrás")) + '</button>' +
        '<button class="btn accent" type="button" data-act="ob-next">' + esc(txt("Continue", "Continuar")) + '</button>' +
      '</div>'
    );
  }

  function renderStep3() {
    var lvl = ob.data.automation_level;
    var levels = [
      [1, txt("Level 1 — Manual", "Nivel 1 — Manual"), txt("You control every step. Local tools and manual execution only.", "Tú controlas cada paso. Solo herramientas locales y ejecución manual.")],
      [2, txt("Level 2 — AI Assisted", "Nivel 2 — Asistido por IA"), txt("AI helps on demand: analyze postings, score fit, draft CVs and answers. You review everything.", "La IA ayuda bajo demanda: analizar ofertas, puntuar encaje, redactar CV y respuestas.")],
      [3, txt("Level 3 — Agentic", "Nivel 3 — Agéntico"), txt("Multi-step workflows and draft preparation, pausing at missing info, logins, or approval.", "Flujos multipaso y preparación de borradores, pausando si falta info o requiere aprobación.")],
      [4, txt("Level 4 — Maximum automation", "Nivel 4 — Máxima automatización"), txt("Scheduled discovery, screening, research, and draft prep within your limits.", "Búsqueda programada, cribado, investigación y borradores dentro de tus límites.")],
    ];
    return (
      '<span class="label">' + esc(txt("Step 4 of 5 · Automation preferences", "Paso 4 de 5 · Preferencias de automatización")) + '</span>' +
      '<h2>' + esc(txt("How much should Hireframe automate?", "¿Cuánto quieres que automatice Hireframe?")) + '</h2>' +
      '<p class="hint">' + esc(txt("You can change this anytime. Higher levels only use providers/agents you have configured, and Hireframe never submits applications or sends messages without your explicit approval.", "Puedes cambiarlo cuando quieras. Los niveles altos solo usan proveedores/agentes configurados, y Hireframe nunca envía candidaturas ni mensajes sin tu aprobación explícita.")) + '</p>' +
      '<div class="opts">' + levels.map(function (l) {
        return '<button class="opt" type="button" data-act="ob-lvl" data-v="' + l[0] + '" aria-pressed="' + (lvl === l[0]) + '"><strong>' + esc(l[1]) + '</strong><small>' + esc(l[2]) + '</small></button>';
      }).join("") + '</div>' +
      (window.HireframePhilosophy ? window.HireframePhilosophy.render("onboarding_automation", "quiet") : "") +
      '<div class="wiz-nav">' +
        '<button class="btn ghost" type="button" data-act="ob-back">' + esc(txt("Back", "Atrás")) + '</button>' +
        '<button class="btn accent" type="button" data-act="ob-next">' + esc(txt("Continue", "Continuar")) + '</button>' +
      '</div>'
    );
  }

  function renderStep4() {
    var d = ob.data;
    var aiDesc = d.ai_choice === "none" ? txt("No AI configured (local rules & manual)", "Sin IA configurada (reglas locales)") :
      d.ai_choice === "local" ? ("Local: " + d.local_provider + (d.local_model ? " (" + d.local_model + ")" : "")) :
      d.ai_choice === "api" ? ("API: " + d.api_provider + (d.api_model ? " (" + d.api_model + ")" : "")) :
      ("CLI Agent: " + d.cli_agent);
    var items = [
      [txt("Target roles", "Puestos objetivo"), d.target_roles || txt("Not set yet (can add in Settings)", "Sin definir (editable en Ajustes)")],
      [txt("Location & mode", "Ubicación y modalidad"), (d.based_in || "-") + " · " + d.work_mode],
      [txt("AI configuration", "Configuración de IA"), aiDesc],
      [txt("Automation level", "Nivel de automatización"), txt("Level ", "Nivel ") + d.automation_level],
      [txt("Approval rules", "Reglas de aprobación"), txt("Submitting applications & sending messages always require your approval.", "Enviar candidaturas y mensajes siempre requiere tu aprobación.")],
    ];
    return (
      '<span class="label">' + esc(txt("Step 5 of 5 · Review and finish", "Paso 5 de 5 · Revisar y finalizar")) + '</span>' +
      '<h2>' + esc(txt("Ready to start.", "Listo para empezar.")) + '</h2>' +
      '<p class="hint">' + esc(txt("Review your setup below. You can finish now even if some integrations are not configured yet.", "Revisa tu configuración. Puedes finalizar ahora aunque falten integraciones.")) + '</p>' +
      '<ul class="review">' + items.map(function (x) {
        return '<li><span class="label">' + esc(x[0]) + '</span><span>' + esc(x[1]) + '</span></li>';
      }).join("") + '</ul>' +
      '<div class="wiz-nav">' +
        '<button class="btn ghost" type="button" data-act="ob-back">' + esc(txt("Back", "Atrás")) + '</button>' +
        '<div style="display:flex;gap:8px;flex-wrap:wrap">' +
          '<button class="btn ghost" type="button" data-act="ob-finish" data-next="today"' + (ob.saving ? " disabled" : "") + '>' + esc(txt("Finish & open Today", "Finalizar e ir a Hoy")) + '</button>' +
          '<button class="btn accent" type="button" data-act="ob-finish" data-next="discover"' + (ob.saving ? " disabled" : "") + '>' + esc(txt("Finish & run first discovery", "Finalizar y buscar ofertas")) + '</button>' +
        '</div>' +
      '</div>'
    );
  }

  function finish(nextAction) {
    ob.saving = true;
    window.HireframeCtx.render();
    var d = ob.data;
    var profPayload = {
      name: d.name,
      current_role: d.current_role,
      years_experience: d.years_experience,
      target_roles: d.target_roles,
      preferred_industries: d.preferred_industries,
      work_mode: d.work_mode,
      based_in: d.based_in,
      location: d.based_in,
      eligible_regions: d.eligible_regions,
      work_authorization: d.work_authorization,
      salary_expectation: d.salary_expectation,
      languages: parseLangs(d.languages),
      never_apply: d.never_apply,
      mark_onboarding_completed: true,
      expected_fingerprints: ob.profileFingerprints || null,
    };

    var tasks = [
      api("profile", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(profPayload) }),
      api("automation", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ level: d.automation_level, apply_level_defaults: true }) }),
    ];

    if (d.ai_choice === "local") {
      tasks.push(api("providers", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          template: d.local_provider,
          provider: d.local_provider,
          type: "local",
          model: d.local_model,
          url: d.local_url,
          make_default: true,
          enabled: true,
        }),
      }));
    } else if (d.ai_choice === "api") {
      var sname = d.api_provider === "anthropic" ? "ANTHROPIC_API_KEY" : d.api_provider === "gemini" ? "GEMINI_API_KEY" : "OPENAI_API_KEY";
      if (d.api_key && d.api_key.trim()) {
        tasks.push(api("providers/secret", {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ secret_name: sname, value: d.api_key.trim() }),
        }));
      }
      tasks.push(api("providers", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          template: d.api_provider,
          provider: d.api_provider,
          type: "api",
          model: d.api_model,
          make_default: true,
          enabled: true,
        }),
      }));
      tasks.push(api("privacy", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ privacy: "cloud-ok" }),
      }));
    } else if (d.ai_choice === "cli") {
      var tkey = d.cli_agent === "gemini" ? "gemini_cli" : d.cli_agent;
      tasks.push(api("providers", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          template: tkey,
          provider: d.cli_agent,
          type: "cli_agent",
          make_default: true,
          enabled: true,
        }),
      }));
    }

    Promise.all(tasks).then(function () {
      ob.saving = false;
      window.HireframeCtx.setOnboardingCompleted(true);
      if (nextAction === "discover") {
        api("tasks/run", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ workflow: "daily_scout" }) })
          .catch(function () {});
        window.HireframeCtx.toast(txt("Setup saved. Running first discovery...", "Configuración guardada. Ejecutando primera búsqueda..."));
      } else {
        window.HireframeCtx.toast(txt("Setup saved.", "Configuración guardada."));
      }
      location.hash = "#today";
    }).catch(function (e) {
      ob.saving = false;
      if (e && e.name === "ConflictError") {
        window.HireframeCtx.toast(txt(
          "Your profile changed on disk in another session. Review or reload before saving again.",
          "Tu perfil cambió en disco en otra sesión. Revisa o recarga antes de guardar de nuevo."
        ));
      } else {
        window.HireframeCtx.toast((e && e.message) || "Error saving setup");
      }
      window.HireframeCtx.render();
    });
  }

  function view() {
    loadInitial();
    var prog = [0, 1, 2, 3, 4].map(function (i) {
      return '<i' + (i <= ob.step ? ' class="on"' : '') + '></i>';
    }).join("");
    var body = ob.step === 0 ? renderStep0() :
               ob.step === 1 ? renderStep1() :
               ob.step === 2 ? renderStep2() :
               ob.step === 3 ? renderStep3() : renderStep4();
    return '<div class="wiz-wrap"><div class="wiz" role="group" aria-live="polite"><div class="prog">' + prog + '</div>' + body + '</div></div>';
  }

  function handleAction(act, el) {
    if (act === "ob-next") {
      captureStep();
      ob.step = Math.min(4, ob.step + 1);
      window.HireframeCtx.render();
      return true;
    }
    if (act === "ob-back") {
      captureStep();
      ob.step = Math.max(0, ob.step - 1);
      window.HireframeCtx.render();
      return true;
    }
    if (act === "ob-ai") {
      captureStep();
      ob.data.ai_choice = el.dataset.v;
      window.HireframeCtx.render();
      return true;
    }
    if (act === "ob-lvl") {
      ob.data.automation_level = +el.dataset.v;
      window.HireframeCtx.render();
      return true;
    }
    if (act === "ob-skip-all") {
      api("general", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ onboarding_completed: true }) })
        .then(function () {
          window.HireframeCtx.setOnboardingCompleted(true);
          location.hash = "#today";
        }).catch(function () { location.hash = "#today"; });
      return true;
    }
    if (act === "ob-finish") {
      captureStep();
      finish(el.dataset.next || "today");
      return true;
    }
    return false;
  }

  window.HireframeOnboarding = {
    view: view,
    handleAction: handleAction,
    reset: function () { ob.step = 0; ob.loaded = false; },
  };
})();
