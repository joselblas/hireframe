/* AI Providers: one guided setup from nothing to running Hireframe tasks.
   Order: your setup, available to install, installed providers, existing sessions, remote AI, free starter, usage.
   Every fact comes from the local server (/api/provider-setup, /api/remote-ai, /api/free-starter, /api/usage/plan).
   Nothing is decided here, so this screen cannot disagree with what the routing really does. */
(function (root) {
  "use strict";

  var st = {
    loaded: false, loading: false, catalog: null, plan: null, usage: null, remote: null, error: "",
    busy: {}, msg: {}, consentFor: "", uninstallFor: "", remoteConfirm: "", allowCloud: false, billing: {}, profile: "free_starter", quotaOpen: ""
  };
  var pollTimer = null;

  function ctx() { return root.HireframeCtx || null; }
  function lang() { return (ctx() && ctx().lang) || "en"; }
  function txt(en, es) { return lang() === "es" ? es : en; }
  function esc(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function redraw() { if (ctx() && ctx().render) ctx().render(); }
  function api(path, body) {
    var opts = body === undefined ? undefined : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
    return ctx().srvApi(path, opts).then(function (r) { return r.json(); }, function (e) {
      var m = e && e.message ? e.message : "";
      try { var j = JSON.parse(m); if (j && typeof j === "object") return j; } catch (x) { /* plain text */ }
      return { ok: false, error: m || "Request failed" };
    });
  }

  function anyBusy() {
    var c = st.catalog;
    var inst = !!(c && c.providers.some(function (p) { return p.install_state === "running"; }));
    var rem = !!(st.remote && Object.keys(st.remote.jobs || {}).some(function (k) { return (st.remote.jobs[k] || {}).status === "running"; }));
    return inst || rem;
  }
  function schedulePoll() {
    if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
    if (!anyBusy()) return;
    pollTimer = setTimeout(function () { pollTimer = null; Promise.all([loadCatalog(), loadRemote()]).then(function () { redraw(); schedulePoll(); }); }, 2500);
  }
  function loadCatalog() { return api("provider-setup/catalog").then(function (d) { st.catalog = d; }).catch(function () { st.error = "catalog"; }); }
  function loadRemote() { return api("remote-ai/status").then(function (d) { st.remote = d; }).catch(function () {}); }
  function loadPlan(revalidate) {
    return api("free-starter/plan", { profile: st.profile, allow_cloud: st.allowCloud || undefined, revalidate: !!revalidate }).then(function (d) { st.plan = d; }).catch(function () {});
  }
  function loadUsage() { return api("usage/plan").then(function (d) { st.usage = d; }).catch(function () {}); }
  function load() {
    if (st.loading || !ctx() || !ctx().hasToken()) return;
    st.loading = true;
    Promise.all([loadCatalog(), loadRemote(), loadPlan(false), loadUsage()]).then(function () {
      st.loading = false; st.loaded = true; redraw(); schedulePoll();
    });
  }
  function reloadAll() {
    return Promise.all([loadCatalog(), loadRemote(), loadPlan(false), loadUsage()]).then(function () { redraw(); schedulePoll(); });
  }

  // ---- small pieces
  function tag(text, cls) { return '<span class="tag ' + (cls || "") + '">' + esc(text) + "</span>"; }
  function basisTag(b) {
    var map = { measured: ["Measured", "Medido", "calm"], estimated: ["Estimated", "Estimado", ""], mixed: ["Measured + estimated", "Medido + estimado", ""], "not reported": ["Not reported", "No informado", "attn-decision"], "you entered": ["Entered by you", "Indicado por ti", ""] };
    var m = map[b] || [b, b, ""];
    return tag(txt(m[0], m[1]), m[2]);
  }
  function fmt(n) { return Number(n || 0).toLocaleString(lang() === "es" ? "es-ES" : "en-US"); }

  var LADDER = [
    ["available", "Available", "Disponible"], ["found", "Found", "Encontrado"], ["installed", "Installed", "Instalado"], ["authenticated", "Authenticated", "Con sesión"],
    ["usable", "Usable", "Utilizable"], ["tested", "Tested", "Probado"], ["ready", "Ready", "Listo"]
  ];
  function ladder(p) {
    return '<ol class="pv-steps" aria-label="' + esc(txt("Provider state", "Estado del proveedor")) + '">' + LADDER.map(function (l) {
      var on = !!p.states[l[0]];
      return '<li class="pv-step' + (on ? " done" : "") + '"><span class="pv-mark" aria-hidden="true">' + (on ? "✓" : "·") + "</span> " + esc(txt(l[1], l[2])) + "</li>";
    }).join("") + "</ol>";
  }

  var ACTION_LABELS = {
    install: ["Install", "Instalar"], sign_in: ["Sign in", "Iniciar sesión"], test: ["Test", "Probar"], configure: ["Configure", "Configurar"],
    disable: ["Disable", "Desactivar"], enable: ["Enable", "Activar"], uninstall: ["Uninstall", "Desinstalar"]
  };
  function actionButtons(p) {
    return (p.actions || []).map(function (a) {
      var lab = ACTION_LABELS[a.id] ? txt(ACTION_LABELS[a.id][0], ACTION_LABELS[a.id][1]) : a.label;
      var busy = a.id === "test" && st.busy[p.id];
      return '<button type="button" class="btn sm ' + (a.primary ? "accent" : "ghost") + '" data-act="st-pv-' + esc(a.id) + '" data-id="' + esc(p.id) + '"' + (a.enabled && !busy ? "" : " disabled") + ">" + esc(busy ? txt("Testing...", "Probando...") : lab) + "</button>";
    }).join("");
  }
  function diagHtml(p) {
    var d = p.diagnostics || [];
    if (!d.length) return "";
    return '<details class="pv-hist"><summary class="small">' + esc(txt("Diagnostics", "Diagnóstico")) + " (" + d.length + ")</summary><ul class=\"rec-sub\">" + d.map(function (g) {
      return "<li>" + esc(g.summary) + (g.explanation ? "<br><span class=\"muted\">" + esc(g.explanation) + "</span>" : "") + "</li>";
    }).join("") + "</ul></details>";
  }
  function probeLine(p) {
    var pr = (p.probes || []).slice(-1)[0];
    if (!pr) return "";
    return '<p class="muted small">' + esc(txt("Last test: ", "Última prueba: ") + pr.at + " · " + (pr.duration_ms != null ? (pr.duration_ms / 1000).toFixed(1) + " s" : "") + (pr.retries ? " · " + pr.retries + " " + txt("retries", "reintentos") : "") + (pr.truncated ? " · " + txt("answer cut off", "respuesta cortada") : "")) + " " + basisTag("measured") + "</p>";
  }

  // ---- 1. Your AI setup
  function yourSetup() {
    var cat = st.catalog;
    if (!cat) return "";
    var ps = cat.providers;
    var ready = ps.filter(function (p) { return p.ready; });
    var anyFound = ps.filter(function (p) { return p.states.installed && p.states.usable; });
    var profileOn = st.plan && st.plan.active;
    var rc = st.remote && st.remote.cards ? st.remote.cards : [];
    var remoteUsable = rc.filter(function (c) { return c.in_use && c.tier !== "unavailable"; });
    var steps = [
      [txt("Install what is missing", "Instalar lo que falta"), anyFound.length > 0],
      [txt("Reuse your existing sessions", "Reutilizar tus sesiones"), ps.some(function (p) { return p.session && p.session.state === "valid"; })],
      [txt("Sign in only where needed", "Iniciar sesión solo donde haga falta"), anyFound.length > 0 && anyFound.every(function (p) { return p.states.authenticated; })],
      [txt("Test with a real request", "Probar con una petición real"), ready.length > 0],
      [txt("Choose Free Starter", "Elegir Free Starter"), !!profileOn]
    ];
    var next = "", act = "";
    var todo = anyFound.filter(function (p) { return !p.ready; })[0];
    if (!anyFound.length) {
      var first = ps.filter(function (p) { return p.supported && p.install_plan && p.install_plan.available && !p.states.found; })[0];
      next = first ? txt("Install " + first.name + ".", "Instala " + first.name + ".") : txt("Install an AI tool below, or start a local model.", "Instala una herramienta de IA abajo, o arranca un modelo local.");
      if (first) act = '<button type="button" class="btn sm accent" data-act="st-pv-install" data-id="' + esc(first.id) + '">' + esc(txt("Install ", "Instalar ") + first.name) + "</button>";
    } else if (todo && todo.next_action && todo.next_action !== "none") {
      next = { sign_in: txt("Sign in to " + todo.name + ".", "Inicia sesión en " + todo.name + "."), test: txt("Test " + todo.name + " to finish its setup.", "Prueba " + todo.name + " para terminar su configuración."),
               install: txt("Install " + todo.name + ".", "Instala " + todo.name + "."), enable: txt("Turn " + todo.name + " on.", "Activa " + todo.name + ".") }[todo.next_action] || todo.name;
      var lab = { sign_in: txt("Sign in", "Iniciar sesión"), test: txt("Test", "Probar"), install: txt("Install", "Instalar"), enable: txt("Enable", "Activar") }[todo.next_action];
      if (lab) act = '<button type="button" class="btn sm accent" data-act="st-pv-' + esc(todo.next_action) + '" data-id="' + esc(todo.id) + '">' + esc(lab) + "</button>";
    } else if (!profileOn) {
      next = txt("Choose Free Starter so routine work uses free quota first.", "Elige Free Starter para que el trabajo rutinario use primero cuota gratuita.");
      act = '<a class="btn sm accent" href="#pv-routing" data-act="st-pv-goto">' + esc(txt("See Free Starter", "Ver Free Starter")) + "</a>";
    } else {
      next = txt("You are set. Check usage below from time to time.", "Todo listo. Revisa el uso de vez en cuando.");
    }
    return '<section class="card"><div class="card-head"><h2>' + esc(txt("Your AI setup", "Tu configuración de IA")) + "</h2></div>" +
      '<div class="st-kv"><span>' + esc(txt("Ready to run tasks", "Listos para tareas")) + "</span><span>" + esc(ready.length ? ready.map(function (p) { return p.name; }).concat(remoteUsable.map(function (c) { return c.remote_inference.name + " (remote)"; })).join(", ") : txt("Nothing yet", "Nada todavía")) + "</span></div>" +
      '<div class="st-kv"><span>' + esc(txt("Active profile", "Perfil activo")) + "</span><span>" + esc(profileOn ? st.plan.label : txt("None", "Ninguno")) + "</span></div>" +
      '<ol class="pv-steps">' + steps.map(function (x) { return '<li class="pv-step' + (x[1] ? " done" : "") + '"><span class="pv-mark" aria-hidden="true">' + (x[1] ? "✓" : "·") + "</span> " + esc(x[0]) + "</li>"; }).join("") + "</ol>" +
      '<div class="st-kv"><span>' + esc(txt("Next", "Siguiente")) + "</span><span>" + esc(next) + "</span></div>" +
      (act ? '<div class="fu-actions">' + act + "</div>" : "") + "</section>";
  }

  // ---- 2. Available to install
  function available() {
    var cat = st.catalog;
    if (!cat) return "";
    var env = cat.environment || {};
    var items = cat.providers.filter(function (p) { return !p.states.found; });
    if (!items.length) return "";
    var cards = items.map(function (p) {
      var plan = p.install_plan || {};
      var running = p.install_state === "running";
      var consent = st.consentFor === p.id && plan.available
        ? '<div class="rec-decision"><span>' + esc(txt("This will run: ", "Esto ejecutará: ")) + "<code>" + esc(plan.preview) + "</code><br>" +
          esc(txt("It writes only to ", "Escribe solo en ") + plan.writes_to + txt(". No administrator rights, no changes to your shell.", ". Sin permisos de administrador ni cambios en tu terminal.")) + "</span>" +
          '<button type="button" class="btn sm accent" data-act="st-pv-install-go" data-id="' + esc(p.id) + '">' + esc(txt("Install now", "Instalar ahora")) + '</button> <button type="button" class="btn sm ghost" data-act="st-pv-install" data-id="">' + esc(txt("Cancel", "Cancelar")) + "</button></div>"
        : "";
      var action = plan.available
        ? '<button type="button" class="btn sm accent" data-act="st-pv-install" data-id="' + esc(p.id) + '"' + (running ? " disabled" : "") + ">" + esc(running ? txt("Installing...", "Instalando...") : (p.install_state === "interrupted" || p.install_state === "failed" ? txt("Try again", "Reintentar") : txt("Install", "Instalar"))) + "</button>"
        : '<button type="button" class="btn sm ghost" data-act="st-pv-recheck-one" data-id="' + esc(p.id) + '">' + esc(txt("Check again", "Comprobar de nuevo")) + "</button>";
      return '<div class="st-prov-item"><div class="st-prov-head"><div><strong>' + esc(p.name) + "</strong> " + tag(p.cost_text) + " " +
        (p.supported ? tag(txt("Hireframe can run it", "Hireframe puede ejecutarlo"), "calm") : tag(txt("Detected only", "Solo detectable"), "attn-err")) +
        '<p class="muted small">' + esc(p.does) + '</p><p class="muted small">' + esc(p.cost_note) + "</p>" +
        (plan.available ? "" : '<p class="small">' + esc(plan.reason || plan.manual || "") + (plan.docs ? ' <a href="' + esc(plan.docs) + '" target="_blank" rel="noopener noreferrer">' + esc(txt("Official page", "Página oficial")) + "</a>" : "") + "</p>") +
        (p.install_state === "failed" || p.install_state === "interrupted" ? '<p class="small">' + esc(p.install_state === "interrupted" ? p.status_line : p.install_error) + "</p>" : "") +
        (running || p.install_state === "failed" ? '<pre class="small pv-log">' + esc((p.install_log || []).join("\n")) + "</pre>" : "") +
        "</div><div class=\"fu-actions\">" + action + "</div></div>" + consent + "</div>";
    }).join("");
    return '<section class="card"><div class="card-head"><h2>' + esc(txt("Available to install", "Disponibles para instalar")) + "</h2><p>" +
      esc(txt("This computer: ", "Este equipo: ") + (env.os || "") + " " + (env.arch || "") + ". " + txt("Installs use the official package and need your OK. Anything you already have installed is detected below, not installed again.", "Las instalaciones usan el paquete oficial y necesitan tu OK. Lo que ya tengas instalado se detecta abajo, no se vuelve a instalar.")) + "</p></div>" +
      '<div class="st-prov-list">' + cards + "</div></section>";
  }

  // ---- 3. Installed providers
  function installedCard(p) {
    var msg = st.msg[p.id] ? '<p class="small">' + esc(st.msg[p.id]) + "</p>" : "";
    var uninst = st.uninstallFor === p.id
      ? '<div class="rec-decision"><span>' + esc(txt("Remove the copy Hireframe installed. Your sign-in and settings are not touched.", "Quitar la copia que instaló Hireframe. Tu sesión y ajustes no se tocan.")) + '</span><button type="button" class="btn sm caution" data-act="st-pv-uninstall-go" data-id="' + esc(p.id) + '">' + esc(txt("Uninstall", "Desinstalar")) + '</button> <button type="button" class="btn sm ghost" data-act="st-pv-uninstall-cancel">' + esc(txt("Cancel", "Cancelar")) + "</button></div>" : "";
    return '<div class="st-prov-item"><div class="st-prov-head"><div><strong>' + esc(p.name) + "</strong> " + tag(p.cost_text) + (p.version ? " " + tag(p.version) : "") +
      '<p class="muted small">' + esc(p.does) + "</p></div><div class=\"fu-actions\">" + actionButtons(p) + "</div></div>" +
      ladder(p) + '<p class="pv-line"><strong>' + esc(p.status_line) + "</strong></p>" + msg +
      (p.cannot_use.length ? '<p class="small muted">' + esc(txt("Hireframe cannot run it yet: ", "Hireframe aún no puede ejecutarlo: ") + p.cannot_use[0]) + "</p>" : "") +
      probeLine(p) + uninst + diagHtml(p) + "</div>";
  }
  function otherRecordCard(r) {
    var tagTxt = r.type === "api" ? txt("Paid API: never used automatically", "API de pago: nunca se usa automáticamente") : txt("Local model", "Modelo local");
    var stText = r.last_status === "ok" ? txt("Connected", "Conectado") : r.last_status === "error" ? txt("Error", "Error") : txt("Not tested", "Sin probar");
    return '<div class="st-prov-item"><div class="st-prov-head"><div><strong>' + esc(r.name) + "</strong> " + tag(tagTxt) + " " + tag(stText, r.last_status === "ok" ? "calm" : "") +
      '<p class="muted small">' + esc(r.model || r.url || "") + "</p></div>" +
      '<div class="fu-actions"><button type="button" class="btn sm ghost" data-act="st-prov-test" data-id="' + esc(r.id) + '">' + esc(txt("Test", "Probar")) + "</button>" +
      '<button type="button" class="btn sm ghost" data-act="st-pv-toggle" data-id="' + esc(r.id) + '" data-on="' + (r.enabled === false ? "0" : "1") + '">' + esc(r.enabled === false ? txt("Enable", "Activar") : txt("Disable", "Desactivar")) + "</button>" +
      '<button type="button" class="btn sm ghost" data-act="st-pv-remove" data-id="' + esc(r.id) + '">' + esc(txt("Remove", "Quitar")) + "</button></div></div></div>";
  }
  function installed(registry) {
    var cat = st.catalog;
    if (!cat) return "";
    var cards = cat.providers.filter(function (p) { return p.states.found; }).map(installedCard);
    ((registry && registry.providers) || []).filter(function (r) { return r.type !== "cli_agent"; }).forEach(function (r) { cards.push(otherRecordCard(r)); });
    return '<section class="card"><div class="card-head"><h2>' + esc(txt("Installed providers", "Proveedores instalados")) + "</h2><p>" +
      esc(txt("One card each. Available, found, installed, authenticated, usable, tested and ready are seven separate facts, checked just now.", "Una tarjeta cada uno. Disponible, encontrado, instalado, con sesión, utilizable, probado y listo son siete hechos distintos, comprobados ahora.")) + "</p></div>" +
      (cards.length ? '<div class="st-prov-list">' + cards.join("") + "</div>" : '<p class="muted">' + esc(txt("Nothing installed yet.", "Nada instalado aún.")) + "</p>") + "</section>";
  }

  // ---- 4. Existing sessions
  function sessions() {
    var cat = st.catalog;
    if (!cat) return "";
    var rows = cat.providers.filter(function (p) { return p.states.installed && p.supported; }).map(function (p) {
      var s = p.session || {};
      var cls = s.state === "valid" ? "calm" : (s.state === "expired" || s.state === "none") ? "attn-err" : "attn-decision";
      var q = (s.quota || []).map(function (r) { return esc(r.group + " · " + r.limit + ": " + r.remaining); }).join("<br>");
      return "<tr><td>" + esc(p.name) + "</td><td>" + tag(s.label || "", cls) + '</td><td class="small">' + esc(s.detail || "") + (s.missing_check ? "<br><span class=\"muted\">" + esc(s.missing_check) + "</span>" : "") + (q ? "<br>" + q + " " + basisTag("measured") : "") +
        '</td><td class="muted small">' + esc(txt("Checked with: ", "Comprobado con: ") + (s.method || "")) + "</td></tr>";
    }).join("");
    if (!rows) return "";
    return '<section class="card"><div class="card-head"><h2>' + esc(txt("Existing sessions", "Sesiones existentes")) + "</h2><p>" +
      esc(txt("Hireframe asks each tool whether it is already signed in and reuses it. It never reads or copies a token, and it asks you to sign in only when there is no valid session.", "Hireframe pregunta a cada herramienta si ya tiene sesión y la reutiliza. Nunca lee ni copia un token, y solo te pide iniciar sesión si no hay una sesión válida.")) + "</p></div>" +
      '<div class="table-wrap"><table class="craft-table"><thead><tr><th>' + esc(txt("Tool", "Herramienta")) + "</th><th>" + esc(txt("Session", "Sesión")) + "</th><th>" + esc(txt("Detail", "Detalle")) + "</th><th></th></tr></thead><tbody>" + rows + "</tbody></table></div></section>";
  }

  // ---- 5. Remote AI
  var CAUSES = { dns: ["The name could not be found", "No se encontró el nombre"], network: ["The machine did not answer", "La máquina no responde"], tailscale_off: ["Tailscale is off", "Tailscale está apagado"],
    tailscale_missing: ["Tailscale is not installed", "Tailscale no está instalado"], auth: ["The server rejected the key", "El servidor rechazó la clave"], auth_needed: ["The server wants an API key", "El servidor pide una clave"],
    server: ["The server returned an error", "El servidor devolvió un error"], ok: ["Reachable", "Alcanzable"] };
  function remote() {
    var r = st.remote;
    if (!r) return "";
    var cards = (r.cards || []).map(function (c) {
      var job = (r.jobs || {})[c.provider_id] || {};
      var running = job.status === "running";
      var cause = CAUSES[c.cause] ? txt(CAUSES[c.cause][0], CAUSES[c.cause][1]) : c.cause;
      var prof = c.profile;
      var conf = st.remoteConfirm === c.provider_id
        ? '<div class="rec-decision"><span>' + esc(txt("This sends one short request to " + c.remote_inference.host + " and measures speed, retries and whether the answer is complete. Hireframe runs OpenCode here with every tool denied.", "Esto envía una petición corta a " + c.remote_inference.host + " y mide velocidad, reintentos y si la respuesta llega completa. Hireframe ejecuta OpenCode aquí con todas las herramientas denegadas.")) + '</span><button type="button" class="btn sm accent" data-act="st-pv-remote-go" data-id="' + esc(c.provider_id) + '" data-model="' + esc(c.model) + '">' + esc(txt("Measure now", "Medir ahora")) + '</button> <button type="button" class="btn sm ghost" data-act="st-pv-remote-ask" data-id="">' + esc(txt("Cancel", "Cancelar")) + "</button></div>" : "";
      return '<div class="st-prov-item"><div class="st-prov-head"><div><strong>' + esc(c.name) + "</strong> " + tag(txt(c.status, c.status === "Connected" ? "Conectado" : c.status === "Disconnected" ? "Desconectado" : "Requiere atención"), c.status === "Connected" ? "calm" : "attn-err") + "</div>" +
        '<div class="fu-actions"><button type="button" class="btn sm accent" data-act="st-pv-remote-ask" data-id="' + esc(c.provider_id) + '"' + (running ? " disabled" : "") + ">" + esc(running ? txt("Measuring...", "Midiendo...") : (prof ? txt("Measure again", "Medir de nuevo") : txt("Use and measure", "Usar y medir"))) + "</button></div></div>" +
        '<div class="st-kv"><span>' + esc(txt("Local agent", "Agente local")) + "</span><span>" + esc(c.local_agent.name + " · " + txt("on this computer, tools denied", "en este equipo, herramientas denegadas")) + "</span></div>" +
        '<div class="st-kv"><span>' + esc(txt("Remote inference", "Inferencia remota")) + "</span><span>" + esc(c.remote_inference.name + " · " + c.remote_inference.host) + "</span></div>" +
        '<div class="st-kv"><span>' + esc(txt("Model", "Modelo")) + "</span><span>" + esc(c.model) + (c.model_available ? " " + tag(txt("served", "disponible"), "calm") : " " + tag(txt("not listed by the server", "no lo lista el servidor"), "attn-err")) + "</span></div>" +
        '<div class="st-kv"><span>' + esc(txt("Connection", "Conexión")) + "</span><span>" + esc(c.tailscale + " · " + cause + (c.latency_ms_probe != null ? " · " + c.latency_ms_probe + " ms" : "")) + "</span></div>" +
        (prof ? '<div class="st-kv"><span>' + esc(txt("Measured", "Medido")) + "</span><span>" + esc((prof.ok ? (prof.latency_ms / 1000).toFixed(1) + " s" : txt("failed", "falló")) + (prof.retries ? " · " + prof.retries + " " + txt("retries (server busy)", "reintentos (servidor ocupado)") : "") + " · " + (prof.complete ? txt("complete answer", "respuesta completa") : txt("incomplete answer", "respuesta incompleta")) + (prof.error ? " · " + prof.error : "")) + " " + basisTag("measured") + "</span></div>" : "") +
        '<p class="small">' + esc(c.tier_text) + "</p>" + (job.status === "failed" ? '<p class="small">' + esc(job.error) + "</p>" : "") + conf + "</div>";
    }).join("");
    var ts = r.tailscale || {};
    var body = cards || '<p class="muted">' + esc(r.opencode_installed ? txt("OpenCode has no remote model configured. If you set one up in OpenCode (an OpenAI-compatible address, for example Lemonade over Tailscale), it appears here.", "OpenCode no tiene un modelo remoto configurado. Si lo configuras en OpenCode (una dirección compatible con OpenAI, por ejemplo Lemonade por Tailscale), aparecerá aquí.") : txt("Install OpenCode to use a remote model.", "Instala OpenCode para usar un modelo remoto.")) + "</p>";
    return '<section class="card"><div class="card-head"><h2>' + esc(txt("Remote AI", "IA remota")) + "</h2><p>" +
      esc(txt("OpenCode runs on this computer; the model runs on another machine and only generates text. Hireframe reuses your OpenCode setup without changing it, and never installs or changes Tailscale.", "OpenCode se ejecuta en este equipo; el modelo corre en otra máquina y solo genera texto. Hireframe reutiliza tu configuración de OpenCode sin cambiarla, y nunca instala ni cambia Tailscale.")) + "</p></div>" +
      '<div class="st-kv"><span>Tailscale</span><span>' + esc(ts.detail || "") + "</span></div>" + body + "</section>";
  }

  function routing() {
    var pl = st.plan;
    if (!pl) return "";
    var rows = {};
    Object.keys(pl.routing).forEach(function (t) {
      var r = pl.routing[t];
      (rows[r.bucket] = rows[r.bucket] || { r: r, tasks: [] }).tasks.push(t.replace(/_/g, " "));
    });
    var table = ["cheapest", "efficient", "strong"].map(function (b) {
      var x = rows[b]; if (!x) return "";
      return "<tr><td>" + esc(x.tasks.join(", ")) + "</td><td>" + esc(x.r.provider) + (x.r.kind !== "deterministic" ? " " + tag(x.r.kind.replace("_", " ")) : "") + '</td><td class="muted small">' + esc(x.r.why) + (x.r.evidence ? " " + x.r.evidence : "") + "</td></tr>";
    }).join("");
    var needConfirm = (pl.excluded || []).filter(function (e) { return e.needs_confirmation === "billing"; });
    var confirms = needConfirm.map(function (e) {
      var cur = st.billing[e.id] || "";
      return '<label class="small" style="display:grid;gap:4px;margin:8px 0"><span>' + esc(e.name + ": " + e.reason) + '</span><select class="pv-billing" data-id="' + esc(e.id) + '">' +
        '<option value="">' + esc(txt("Not sure: leave it out", "No lo sé: dejarlo fuera")) + "</option>" +
        '<option value="subscription"' + (cur === "subscription" ? " selected" : "") + ">" + esc(txt("I sign in with my subscription (included quota)", "Entro con mi suscripción (cuota incluida)")) + "</option>" +
        '<option value="free"' + (cur === "free" ? " selected" : "") + ">" + esc(txt("My account has a free tier", "Mi cuenta tiene nivel gratuito")) + "</option>" +
        '<option value="api"' + (cur === "api" ? " selected" : "") + ">" + esc(txt("I use an API key (billed per use)", "Uso una clave API (se cobra por uso)")) + "</option></select></label>";
    }).join("");
    var excluded = (pl.excluded || []).filter(function (e) { return !e.needs_confirmation; }).map(function (e) { return "<li>" + esc(e.name + ": " + e.reason) + "</li>"; }).join("");
    var cloudBox = pl.needs_cloud || (pl.privacy !== "cloud-ok")
      ? '<label class="small" style="display:flex;gap:8px;align-items:flex-start;margin:10px 0"><input type="checkbox" id="pvCloud" style="width:auto;margin-top:3px"' + (st.allowCloud || pl.privacy === "cloud-ok" ? " checked" : "") + (pl.privacy === "cloud-ok" ? " disabled" : "") + "><span>" +
        esc(txt("Let Hireframe send task text (job descriptions, CV excerpts) to the providers above. Needed for CLI tools; without it only local models are used.", "Permitir que Hireframe envíe texto de las tareas (ofertas, extractos del CV) a los proveedores de arriba. Necesario para las herramientas CLI; sin esto solo se usan modelos locales.")) + "</span></label>"
      : "";
    var msg = st.msg.profile ? '<p class="small">' + esc(st.msg.profile) + "</p>" : "";
    return '<section class="card" id="pv-routing"><div class="card-head"><h2>' + esc(txt("Routing and costs", "Enrutado y costes")) + "</h2><p>" +
      esc(txt("Free Starter spends free tiers, local models and subscription quota you confirm. Paid API models are never used unless you pick them yourself.", "Free Starter usa niveles gratuitos, modelos locales y la cuota de suscripción que confirmes. Los modelos de API de pago nunca se usan salvo que los elijas tú.")) + "</p></div>" +
      '<div class="st-kv"><span>' + esc(pl.label) + "</span><span>" + esc(pl.summary) + (pl.active ? " " + tag(txt("Active", "Activo"), "calm") : "") + "</span></div>" +
      '<div class="table-wrap"><table class="craft-table"><thead><tr><th>' + esc(txt("Work", "Trabajo")) + "</th><th>" + esc(txt("Goes to", "Va a")) + "</th><th>" + esc(txt("Why", "Por qué")) + "</th></tr></thead><tbody>" + table + "</tbody></table></div>" +
      '<p class="muted small">' + esc(pl.deterministic) + "</p>" +
      confirms + (excluded ? '<details class="pv-hist"><summary class="small">' + esc(txt("Left out (", "Excluidos (") + (pl.excluded || []).filter(function (e) { return !e.needs_confirmation; }).length + ")") + "</summary><ul class=\"rec-sub\">" + excluded + "</ul></details>" : "") +
      cloudBox + msg +
      '<div class="fu-actions"><button type="button" class="btn accent" data-act="st-pv-apply"' + (st.busy.profile ? " disabled" : "") + ">" + esc(st.busy.profile ? txt("Applying and testing...", "Aplicando y probando...") : txt("Apply " + pl.label, "Aplicar " + pl.label)) + "</button>" +
      '<button type="button" class="btn ghost" data-act="st-pv-recheck">' + esc(txt("Re-check providers now", "Volver a comprobar proveedores")) + "</button>" +
      '<button type="button" class="btn quiet" data-act="st-pv-profile" data-p="' + (st.profile === "free_starter" ? "free_starter_lean" : "free_starter") + '">' + esc(st.profile === "free_starter" ? txt("Show the lean version", "Ver la versión ligera") : txt("Show the standard version", "Ver la versión estándar")) + "</button></div>" +
      '<p class="muted small">' + esc(txt("Applying checks each provider again with one tiny request, switches on text-only CLI use for tasks you start, and leaves scheduled runs on local models or Hireframe's own rules unless you allow scheduled CLI use in Automation.", "Al aplicar se vuelve a comprobar cada proveedor con una petición mínima, se activa el uso CLI solo-texto para las tareas que inicies, y las ejecuciones programadas siguen con modelos locales o reglas propias salvo que lo permitas en Automatización.")) + "</p>" +
      usageBlock() + "</section>";
  }

  function usageBlock() {
    var u = st.usage;
    if (!u) return "";
    var v = u.verdict || {};
    var rows = (u.providers || []).map(function (p) {
      var q = p.quota || {};
      var qform = st.quotaOpen === p.provider_id
        ? '<span class="pv-quota"><input type="number" min="1" id="pvQAmount" aria-label="' + esc(txt("Limit", "Límite")) + '" value="' + esc(q.amount || "") + '"> <select id="pvQUnit"><option value="requests">' + esc(txt("requests", "peticiones")) + '</option><option value="tokens">tokens</option></select> / <select id="pvQPeriod"><option value="day">' + esc(txt("day", "día")) + '</option><option value="week">' + esc(txt("week", "semana")) + '</option><option value="month" selected>' + esc(txt("month", "mes")) + '</option></select> <button type="button" class="btn sm accent" data-act="st-pv-quota-save" data-id="' + esc(p.provider_id) + '">' + esc(txt("Save", "Guardar")) + "</button></span>"
        : '<button type="button" class="btn sm quiet" data-act="st-pv-quota" data-id="' + esc(p.provider_id) + '">' + esc(txt("Enter my limit", "Indicar mi límite")) + "</button>";
      return "<tr><td>" + esc(p.provider) + "</td><td>" + esc(fmt(p.requests_month)) + "</td><td>" + esc(fmt(p.tokens_month)) + " " + basisTag(p.basis) + "</td><td>" + esc(p.share_pct + "%") + '</td><td class="muted small">' + esc((p.top_workloads || []).map(function (w) { return w.replace(/_/g, " "); }).join(", ")) + "</td><td>" +
        (q.status === "you entered" ? esc(q.estimated_days_of_capacity + " " + txt("days", "días")) + " " : basisTag("not reported") + " ") + qform + "</td></tr>";
    }).join("");
    var suggest = v.suggestion && st.profile !== v.suggestion
      ? ' <button type="button" class="btn sm accent" data-act="st-pv-profile" data-p="' + esc(v.suggestion) + '">' + esc(txt("Show the lean profile", "Ver el perfil ligero")) + "</button>" : "";
    return '<h3 class="sub-h" style="margin-top:20px">' + esc(txt("Usage and cost", "Uso y coste")) + "</h3>" +
      '<p class="small"><strong>' + esc(u.scenario.name) + ":</strong> " + esc(u.scenario.description) + "</p>" +
      '<p class="small">' + esc(v.text || "") + suggest + "</p>" +
      (rows ? '<div class="table-wrap"><table class="craft-table"><thead><tr><th>' + esc(txt("Provider", "Proveedor")) + "</th><th>" + esc(txt("Requests/month", "Peticiones/mes")) + "</th><th>Tokens/" + esc(txt("month", "mes")) + "</th><th>" + esc(txt("Share", "Parte")) + "</th><th>" + esc(txt("Biggest workloads", "Mayores cargas")) + "</th><th>" + esc(txt("Quota", "Cuota")) + "</th></tr></thead><tbody>" + rows + "</tbody></table></div>" : "") +
      '<p class="muted small">' + esc(u.basis_note) + "</p>";
  }

  function autoSummaryCard() {
    var c = st.catalog || {};
    var ps = c.providers || [];
    var ready = ps.filter(function (p) { return p.states && p.states.ready; });
    var localReady = ready.filter(function (p) { return p.kind === "local" || p.id === "ollama" || p.id === "lmstudio" || p.id === "lemonade"; });
    var remoteInfo = (st.remote && st.remote.hosts) ? Object.keys(st.remote.hosts) : [];
    var needsAttn = ps.filter(function (p) { return p.states && p.states.installed && !p.states.ready; });
    var ok = ready.length > 0 || remoteInfo.length > 0;
    var h = '<section class="card pv-auto-summary" aria-label="' + esc(txt("AI setup summary", "Resumen de IA")) + '">';
    h += '<div class="card-head"><h3>' + esc(ok ? txt("AI is ready", "La IA está lista") : txt("Some setup is needed", "Se necesita algo de configuración")) + '</h3>' +
      '<button type="button" class="btn sm ghost" data-act="st-pv-auto-check">' + esc(txt("Test & refresh setup", "Probar y actualizar")) + '</button></div>';
    h += '<ul style="margin:8px 0 0;padding-left:18px">' +
      '<li>' + esc(localReady.length ? txt("Local models available (" + localReady.map(function (p) { return p.name || p.id; }).join(", ") + ")", "Modelos locales disponibles (" + localReady.map(function (p) { return p.name || p.id; }).join(", ") + ")") : txt("No local model active", "Sin modelo local activo")) + '</li>' +
      '<li>' + esc(remoteInfo.length ? txt("Remote models available (" + remoteInfo.join(", ") + ")", "Modelos remotos disponibles (" + remoteInfo.join(", ") + ")") : txt("No remote host configured", "Sin servidor remoto configurado")) + '</li>' +
      (needsAttn.length ? '<li>' + esc(txt(needsAttn.length + " provider(s) need attention", needsAttn.length + " proveedor(es) requieren atención")) + '</li>' : '') +
      '</ul></section>';
    return h;
  }

  function render(registry, advancedHtml) {
    if (!st.loaded) { load(); return '<section class="card"><p class="muted">' + esc(txt("Looking at what is installed...", "Mirando qué hay instalado...")) + "</p></section>" + (advancedHtml || ""); }
    return autoSummaryCard() + yourSetup() +
      '<details class="st-advanced"><summary class="btn sm ghost">' + esc(txt("Advanced: providers, sessions, remote hosts & routing", "Avanzado: proveedores, sesiones, hosts remotos y enrutado")) + "</summary>" +
      available() + installed(registry) + sessions() + remote() + routing() + (advancedHtml || "") + "</details>";
  }

  // ---- actions
  function setMsg(k, m) { st.msg[k] = m; }
  function handleAction(act, el) {
    var id = el && el.dataset ? el.dataset.id : "";
    if (act === "st-pv-auto-check") { reloadAll(); return true; }
    if (act === "st-pv-goto") { var t = typeof document !== "undefined" && document.getElementById("pv-routing"); if (t && t.scrollIntoView) t.scrollIntoView(); return true; }
    if (act === "st-pv-install") { st.consentFor = id || ""; redraw(); return true; }
    if (act === "st-pv-install-go") {
      st.consentFor = "";
      api("provider-setup/install", { provider: id, consent: true }).then(function (r) {
        if (!r.ok) setMsg(id, r.error || "Could not start.");
        return loadCatalog();
      }).then(function () { redraw(); schedulePoll(); });
      return true;
    }
    if (act === "st-pv-sign_in") {
      api("provider-setup/auth", { provider: id }).then(function (r) { setMsg(id, r.message || r.error || ""); return loadCatalog(); }).then(redraw);
      return true;
    }
    if (act === "st-pv-test") {
      st.busy[id] = true; setMsg(id, ""); redraw();
      api("provider-setup/verify", { provider: id }).then(function (r) {
        st.busy[id] = false;
        setMsg(id, r.ok ? txt("Working: a real test request succeeded.", "Funciona: una petición de prueba real tuvo éxito.") : ((r.error || "") + (r.hint ? " " + r.hint : "")));
        return reloadAll();
      }).catch(function () { st.busy[id] = false; redraw(); });
      return true;
    }
    if (act === "st-pv-configure") { api("provider-setup/configure", { provider: id }).then(reloadAll); return true; }
    if (act === "st-pv-disable" || act === "st-pv-enable") {
      var p = st.catalog && st.catalog.providers.filter(function (x) { return x.id === id; })[0];
      if (p && p.record_id) ctx().srvApi("providers", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: p.record_id, enabled: act === "st-pv-enable" }) }).then(function () { return reloadAll(); }).then(function () { if (root.HireframeSettings && root.HireframeSettings.refresh) root.HireframeSettings.refresh(); });
      return true;
    }
    if (act === "st-pv-uninstall") { st.uninstallFor = id; redraw(); return true; }
    if (act === "st-pv-uninstall-cancel") { st.uninstallFor = ""; redraw(); return true; }
    if (act === "st-pv-uninstall-go") {
      st.uninstallFor = "";
      api("provider-setup/uninstall", { provider: id, consent: true }).then(function (r) { setMsg(id, r.message || r.error || ""); return reloadAll(); });
      return true;
    }
    if (act === "st-pv-toggle") {
      var on = el.dataset.on === "1";
      ctx().srvApi("providers", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: id, enabled: !on }) })
        .then(function () { return reloadAll(); }).then(function () { if (root.HireframeSettings && root.HireframeSettings.refresh) root.HireframeSettings.refresh(); });
      return true;
    }
    if (act === "st-pv-remove") { api("provider-setup/remove", { id: id }).then(function (r) { setMsg(id, r.note || ""); return reloadAll(); }); return true; }
    if (act === "st-pv-recheck-one") { reloadAll(); return true; }
    if (act === "st-pv-remote-ask") { st.remoteConfirm = id || ""; redraw(); return true; }
    if (act === "st-pv-remote-go") {
      st.remoteConfirm = "";
      api("remote-ai/test", { provider_id: id, model: el.dataset.model, confirm: true }).then(function () { return loadRemote(); }).then(function () { redraw(); schedulePoll(); });
      return true;
    }
    if (act === "st-pv-profile") { st.profile = el.dataset.p || "free_starter"; loadPlan(false).then(redraw); return true; }
    if (act === "st-pv-recheck") { st.busy.profile = true; redraw(); loadPlan(true).then(function () { st.busy.profile = false; redraw(); }); return true; }
    if (act === "st-pv-apply") {
      var cloud = typeof document !== "undefined" ? document.getElementById("pvCloud") : null;
      var confirmBilling = {};
      if (typeof document !== "undefined") document.querySelectorAll(".pv-billing").forEach(function (s) { if (s.value) confirmBilling[s.dataset.id] = s.value; });
      st.billing = confirmBilling;
      st.allowCloud = !!(cloud && cloud.checked) || (st.plan && st.plan.privacy === "cloud-ok");
      st.busy.profile = true; setMsg("profile", ""); redraw();
      api("free-starter/apply", { profile: st.profile, confirm: true, allow_cloud: st.allowCloud, confirm_billing: confirmBilling }).then(function (r) {
        st.busy.profile = false;
        setMsg("profile", r.error ? r.error : txt("Applied. ", "Aplicado. ") + (r.scheduled_note || ""));
        return reloadAll();
      }).catch(function () { st.busy.profile = false; redraw(); });
      return true;
    }
    if (act === "st-pv-quota") { st.quotaOpen = id; redraw(); return true; }
    if (act === "st-pv-quota-save") {
      var g = function (i) { return typeof document !== "undefined" && document.getElementById(i) ? document.getElementById(i).value : ""; };
      api("usage/quota", { provider_id: id, amount: Number(g("pvQAmount")), unit: g("pvQUnit"), period: g("pvQPeriod") }).then(function (r) {
        if (r.ok) st.quotaOpen = "";
        return loadUsage();
      }).then(redraw);
      return true;
    }
    return false;
  }

  var apiOut = { render: render, handleAction: handleAction, reload: reloadAll, _state: st };
  root.HireframeProviders = apiOut;
  if (typeof module !== "undefined" && module.exports) module.exports = apiOut;
})(typeof window !== "undefined" ? window : globalThis);
