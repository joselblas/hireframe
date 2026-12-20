/* AI Providers, beginner view: your setup, installed providers, available to install, routing and costs.
   All facts come from the local server (/api/provider-setup, /api/free-starter, /api/usage/plan); nothing is
   decided here. Advanced registry editing stays in Settings, under "Advanced". */
(function (root) {
  "use strict";

  var st = {
    loaded: false, loading: false, catalog: null, plan: null, usage: null, error: "",
    busy: {}, msg: {}, consentFor: "", allowCloud: false, billing: {}, profile: "free_starter", quotaOpen: ""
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

  function anyInstalling() {
    return !!(st.catalog && st.catalog.providers.some(function (p) { return p.install_state === "running"; }));
  }
  function schedulePoll() {
    if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
    if (!anyInstalling()) return;
    pollTimer = setTimeout(function () { pollTimer = null; loadCatalog().then(function () { redraw(); schedulePoll(); }); }, 2500);
  }
  function loadCatalog() {
    return api("provider-setup/catalog").then(function (d) { st.catalog = d; }).catch(function () { st.error = "catalog"; });
  }
  function loadPlan(revalidate) {
    return api("free-starter/plan", { profile: st.profile, allow_cloud: st.allowCloud || undefined, revalidate: !!revalidate }).then(function (d) { st.plan = d; }).catch(function () {});
  }
  function loadUsage() {
    return api("usage/plan").then(function (d) { st.usage = d; }).catch(function () {});
  }
  function load() {
    if (st.loading || !ctx() || !ctx().hasToken()) return;
    st.loading = true;
    Promise.all([loadCatalog(), loadPlan(false), loadUsage()]).then(function () {
      st.loading = false; st.loaded = true; redraw(); schedulePoll();
    });
  }
  function reloadAll() {
    return Promise.all([loadCatalog(), loadPlan(false), loadUsage()]).then(function () { redraw(); schedulePoll(); });
  }

  // ---- small pieces
  var STEP_NAMES = {
    discover: ["Found", "Encontrado"], install: ["Installed", "Instalado"], authenticate: ["Signed in", "Sesión iniciada"],
    test: ["Tested", "Probado"], configure: ["Configured", "Configurado"], ready: ["Ready", "Listo"]
  };
  function stepStrip(p) {
    return '<ol class="pv-steps" aria-label="' + esc(txt("Setup progress", "Progreso")) + '">' + ["discover", "install", "authenticate", "test", "configure", "ready"].map(function (k) {
      var done = !!p.steps[k];
      var cur = !done && p.next_step === k;
      return '<li class="pv-step' + (done ? " done" : cur ? " cur" : "") + '"><span class="pv-mark" aria-hidden="true">' + (done ? "✓" : cur ? "›" : "·") + "</span> " +
        esc(txt(STEP_NAMES[k][0], STEP_NAMES[k][1])) + "</li>";
    }).join("") + "</ol>";
  }
  function tag(text, cls) { return '<span class="tag ' + (cls || "") + '">' + esc(text) + "</span>"; }
  function basisTag(b) {
    var map = { measured: ["Measured", "Medido", "calm"], estimated: ["Estimated", "Estimado", ""], mixed: ["Measured + estimated", "Medido + estimado", ""], "not reported": ["Not reported", "No informado", "attn-decision"], "you entered": ["Entered by you", "Indicado por ti", ""] };
    var m = map[b] || [b, b, ""];
    return tag(txt(m[0], m[1]), m[2]);
  }
  function fmt(n) { return Number(n || 0).toLocaleString(lang() === "es" ? "es-ES" : "en-US"); }

  function statusChips(p) {
    return [
      tag(p.installed ? txt("Installed", "Instalado") : txt("Not installed", "No instalado"), p.installed ? "calm" : ""),
      tag(p.supported ? txt("Usable by Hireframe", "Usable por Hireframe") : txt("Not usable by Hireframe yet", "Aún no usable por Hireframe"), p.supported ? "calm" : "attn-err"),
      tag(p.authenticated === true ? txt("Signed in", "Sesión iniciada") : p.authenticated === false ? txt("Sign-in failed", "Error de sesión") : txt("Sign-in not checked", "Sesión sin comprobar"), p.authenticated === true ? "calm" : p.authenticated === false ? "attn-err" : ""),
      tag(p.tested ? txt("Tested", "Probado") : txt("Not tested", "Sin probar"), p.tested ? "calm" : "")
    ].join(" ");
  }

  function usageRow(pid) {
    var u = st.usage && st.usage.providers ? st.usage.providers.filter(function (x) { return x.provider_id === pid; })[0] : null;
    if (!u) return '<p class="muted small">' + esc(txt("Not used by any routed task yet.", "Aún no lo usa ninguna tarea.")) + "</p>";
    var q = u.quota || {};
    var quota = q.status === "you entered"
      ? esc(txt("Your limit: ", "Tu límite: ") + q.amount + " " + q.unit + "/" + q.period + ". " + txt("About ", "Unos ") + q.estimated_days_of_capacity + txt(" days of capacity at this pace.", " días de capacidad a este ritmo."))
      : esc(txt("Remaining quota: not reported by this provider.", "Cuota restante: este proveedor no la informa."));
    return '<p class="small">' + esc(txt("Expected per month: ", "Previsto al mes: ")) + esc(fmt(u.requests_month) + " " + txt("requests", "peticiones") + ", ~" + fmt(u.tokens_month) + " tokens") + " " + basisTag(u.basis) + " " + basisTag(q.status) +
      '</p><p class="muted small">' + quota + (u.last_30_days && u.last_30_days.requests ? " " + esc(txt("Last 30 days: ", "Últimos 30 días: ") + u.last_30_days.requests + " " + txt("requests recorded", "peticiones registradas")) : "") + "</p>";
  }

  function historyHtml(h) {
    if (!h || !h.length) return "";
    return '<details class="pv-hist"><summary class="small">' + esc(txt("Diagnostics", "Diagnóstico")) + " (" + h.length + ")</summary><ul class=\"rec-sub\">" + h.map(function (x) {
      return "<li>" + esc(x.at + " · " + x.kind + " · " + x.status + (x.count > 1 ? " ×" + x.count : "") + (x.error ? " · " + x.error : "")) + "</li>";
    }).join("") + "</ul></details>";
  }

  // ---- sections
  function readiness() {
    var cat = st.catalog;
    if (!cat) return "";
    var ps = cat.providers;
    var ready = ps.filter(function (p) { return p.ready; });
    var profileOn = st.plan && st.plan.active;
    var label = st.plan ? st.plan.label : "Free Starter";
    var next = "", act = "";
    var installedSupported = ps.filter(function (p) { return p.installed && p.supported; });
    if (!installedSupported.length) {
      var first = ps.filter(function (p) { return p.cost_model === "free_tier" && p.install_plan && p.install_plan.available && p.supported; })[0];
      next = first ? txt("Install " + first.name + ": it has a free tier.", "Instala " + first.name + ": tiene nivel gratuito.") : txt("Install an AI tool below, or start a local model.", "Instala una herramienta de IA abajo, o arranca un modelo local.");
      if (first) act = '<button type="button" class="btn sm accent" data-act="st-pv-consent" data-id="' + esc(first.id) + '">' + esc(txt("Install " + first.name, "Instalar " + first.name)) + "</button>";
    } else if (!ready.length) {
      var p0 = installedSupported[0];
      next = p0.authenticated ? txt("Test " + p0.name + " to finish its setup.", "Prueba " + p0.name + " para terminar su configuración.") : txt("Sign in to " + p0.name + ", then test it.", "Inicia sesión en " + p0.name + " y pruébalo.");
      act = '<button type="button" class="btn sm accent" data-act="' + (p0.authenticated ? "st-pv-verify" : "st-pv-auth") + '" data-id="' + esc(p0.id) + '">' + esc(p0.authenticated ? txt("Test", "Probar") : txt("Sign in", "Iniciar sesión")) + "</button>";
    } else if (!profileOn) {
      next = txt("Choose Free Starter so routine work uses free quota first.", "Elige Free Starter para que el trabajo rutinario use primero cuota gratuita.");
      act = '<a class="btn sm accent" href="#pv-routing" data-act="st-pv-goto">' + esc(txt("See Free Starter", "Ver Free Starter")) + "</a>";
    } else {
      next = txt("You are set. Check usage below from time to time.", "Todo listo. Revisa el uso de vez en cuando.");
    }
    return '<section class="card"><div class="card-head"><h2>' + esc(txt("Your AI setup", "Tu configuración de IA")) + "</h2></div>" +
      '<div class="st-kv"><span>' + esc(txt("Readiness", "Estado")) + "</span><span>" + esc(ready.length ? ready.length + " " + txt("provider(s) ready", "proveedor(es) listo(s)") : txt("No provider is ready yet", "Ningún proveedor listo aún")) + "</span></div>" +
      '<div class="st-kv"><span>' + esc(txt("Active profile", "Perfil activo")) + "</span><span>" + esc(profileOn ? label : txt("None (Hireframe's own rules and what you set by hand)", "Ninguno (reglas propias y lo que configures a mano)")) + "</span></div>" +
      '<div class="st-kv"><span>' + esc(txt("Next", "Siguiente")) + "</span><span>" + esc(next) + "</span></div>" +
      (act ? '<div class="fu-actions">' + act + "</div>" : "") + "</section>";
  }

  function installedCard(p) {
    var busy = !!st.busy[p.id];
    var msg = st.msg[p.id] ? '<p class="small">' + esc(st.msg[p.id]) + "</p>" : "";
    var actions = "";
    if (p.supported) {
      actions += '<button type="button" class="btn sm ' + (p.authenticated ? "ghost" : "accent") + '" data-act="st-pv-auth" data-id="' + esc(p.id) + '">' + esc(txt("Sign in", "Iniciar sesión")) + "</button>";
      actions += '<button type="button" class="btn sm ' + (p.authenticated ? "accent" : "ghost") + '" data-act="st-pv-verify" data-id="' + esc(p.id) + '"' + (busy ? " disabled" : "") + ">" + esc(busy ? txt("Testing...", "Probando...") : txt("Test", "Probar")) + "</button>";
    } else {
      actions += '<button type="button" class="btn sm ghost" data-act="st-pv-verify" data-id="' + esc(p.id) + '"' + (busy ? " disabled" : "") + ">" + esc(txt("Check", "Comprobar")) + "</button>";
    }
    if (p.record_id) {
      actions += '<button type="button" class="btn sm ghost" data-act="st-pv-toggle" data-id="' + esc(p.record_id) + '" data-on="' + (p.enabled ? "1" : "0") + '">' + esc(p.enabled ? txt("Disable", "Desactivar") : txt("Enable", "Activar")) + "</button>";
      actions += '<button type="button" class="btn sm ghost" data-act="st-pv-remove" data-id="' + esc(p.record_id) + '">' + esc(txt("Remove", "Quitar")) + "</button>";
    }
    return '<div class="st-prov-item"><div class="st-prov-head"><div><strong>' + esc(p.name) + "</strong> " + tag(p.cost_text) + "<p class=\"muted small\">" + esc(p.does) + "</p></div>" +
      '<div class="fu-actions">' + actions + "</div></div>" +
      '<div class="st-caps">' + statusChips(p) + "</div>" + stepStrip(p) +
      (p.can_use.length ? '<p class="small">' + esc(txt("Hireframe can use: ", "Hireframe puede usar: ") + p.can_use.join(", ")) + "</p>" : '<p class="small muted">' + esc(txt("Hireframe cannot use it yet: ", "Hireframe aún no puede usarlo: ") + (p.cannot_use[0] || "")) + "</p>") +
      (p.last_error ? '<p class="small muted">' + esc(p.last_error) + "</p>" : "") + msg + usageRow(p.record_id) + historyHtml(p.history) + "</div>";
  }

  function otherRecordCard(r) {
    var tagTxt = r.type === "api" ? txt("Paid API: never used automatically", "API de pago: nunca se usa automáticamente") : txt("Local model", "Modelo local");
    var stText = r.last_status === "ok" ? txt("Connected", "Conectado") : r.last_status === "error" ? txt("Error", "Error") : txt("Not tested", "Sin probar");
    return '<div class="st-prov-item"><div class="st-prov-head"><div><strong>' + esc(r.name) + "</strong> " + tag(tagTxt) + " " + tag(stText, r.last_status === "ok" ? "calm" : "") +
      '<p class="muted small">' + esc(r.model || r.url || "") + "</p></div>" +
      '<div class="fu-actions"><button type="button" class="btn sm ghost" data-act="st-prov-test" data-id="' + esc(r.id) + '">' + esc(txt("Test", "Probar")) + "</button>" +
      '<button type="button" class="btn sm ghost" data-act="st-pv-toggle" data-id="' + esc(r.id) + '" data-on="' + (r.enabled === false ? "0" : "1") + '">' + esc(r.enabled === false ? txt("Enable", "Activar") : txt("Disable", "Desactivar")) + "</button>" +
      '<button type="button" class="btn sm ghost" data-act="st-pv-remove" data-id="' + esc(r.id) + '">' + esc(txt("Remove", "Quitar")) + "</button></div></div>" + historyHtml(r.history) + "</div>";
  }

  function installed(registry) {
    var cat = st.catalog;
    if (!cat) return "";
    var cards = cat.providers.filter(function (p) { return p.installed || p.record_id; }).map(installedCard);
    ((registry && registry.providers) || []).filter(function (r) { return r.type !== "cli_agent"; }).forEach(function (r) { cards.push(otherRecordCard(r)); });
    return '<section class="card"><div class="card-head"><h2>' + esc(txt("Installed providers", "Proveedores instalados")) + "</h2><p>" +
      esc(txt("One card per provider. Installed, signed in, usable and tested are four separate facts.", "Una tarjeta por proveedor. Instalado, con sesión, usable y probado son cuatro cosas distintas.")) + "</p></div>" +
      (cards.length ? '<div class="st-prov-list">' + cards.join("") + "</div>" : '<p class="muted">' + esc(txt("Nothing installed yet.", "Nada instalado aún.")) + "</p>") + "</section>";
  }

  function available() {
    var cat = st.catalog;
    if (!cat) return "";
    var env = cat.environment || {};
    var items = cat.providers.filter(function (p) { return !p.installed; });
    if (!items.length) return "";
    var cards = items.map(function (p) {
      var plan = p.install_plan || {};
      var running = p.install_state === "running";
      var consent = st.consentFor === p.id && plan.available
        ? '<div class="rec-decision"><span>' + esc(txt("This will run: ", "Esto ejecutará: ")) + "<code>" + esc(plan.preview) + "</code><br>" +
          esc(txt("It writes only to ", "Escribe solo en ") + plan.writes_to + txt(". No administrator rights, no changes to your shell.", ". Sin permisos de administrador ni cambios en tu terminal.")) + "</span>" +
          '<button type="button" class="btn sm accent" data-act="st-pv-install" data-id="' + esc(p.id) + '">' + esc(txt("Install now", "Instalar ahora")) + '</button> <button type="button" class="btn sm ghost" data-act="st-pv-consent" data-id="">' + esc(txt("Cancel", "Cancelar")) + "</button></div>"
        : "";
      var action = plan.available
        ? '<button type="button" class="btn sm accent" data-act="st-pv-consent" data-id="' + esc(p.id) + '"' + (running ? " disabled" : "") + ">" + esc(running ? txt("Installing...", "Instalando...") : txt("Install", "Instalar")) + "</button>"
        : '<button type="button" class="btn sm ghost" data-act="st-pv-verify" data-id="' + esc(p.id) + '">' + esc(txt("Check again", "Comprobar de nuevo")) + "</button>";
      return '<div class="st-prov-item"><div class="st-prov-head"><div><strong>' + esc(p.name) + "</strong> " + tag(p.cost_text) + " " + (p.supported ? tag(txt("Usable by Hireframe", "Usable por Hireframe"), "calm") : tag(txt("Detected only: no verified text-only mode", "Solo detectable: sin modo de texto verificado"), "attn-err")) +
        '<p class="muted small">' + esc(p.does) + '</p><p class="muted small">' + esc(p.cost_note) + "</p>" +
        (plan.available ? "" : '<p class="small">' + esc(plan.reason || plan.manual || "") + (plan.docs ? ' <a href="' + esc(plan.docs) + '" target="_blank" rel="noopener noreferrer">' + esc(txt("Official page", "Página oficial")) + "</a>" : "") + "</p>") +
        (p.install_state === "failed" ? '<p class="small" style="color:var(--red-ink)">' + esc(p.install_error) + "</p>" : "") +
        (running || p.install_state === "failed" ? '<pre class="small pv-log">' + esc((p.install_log || []).join("\n")) + "</pre>" : "") +
        "</div><div class=\"fu-actions\">" + action + "</div></div>" + consent + "</div>";
    }).join("");
    return '<section class="card"><div class="card-head"><h2>' + esc(txt("Available to install", "Disponibles para instalar")) + "</h2><p>" +
      esc(txt("This computer: ", "Este equipo: ") + (env.os || "") + " " + (env.arch || "") + ". " + txt("Installs use the official package and need your OK. You sign in afterwards in the provider's own window.", "Las instalaciones usan el paquete oficial y necesitan tu OK. Después inicias sesión en la ventana del propio proveedor.")) + "</p></div>" +
      '<div class="st-prov-list">' + cards + "</div></section>";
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
      return "<tr><td>" + esc(x.tasks.join(", ")) + "</td><td>" + esc(x.r.provider) + (x.r.kind !== "deterministic" ? " " + tag(x.r.kind.replace("_", " ")) : "") + '</td><td class="muted small">' + esc(x.r.why) + "</td></tr>";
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

  function render(registry, advancedHtml) {
    if (!st.loaded) { load(); return '<section class="card"><p class="muted">' + esc(txt("Looking at what is installed...", "Mirando qué hay instalado...")) + "</p></section>" + (advancedHtml || ""); }
    return readiness() + installed(registry) + available() + routing() +
      '<details class="st-advanced"><summary class="btn sm ghost">' + esc(txt("Advanced: all registered providers, manual routing and policy", "Avanzado: todos los proveedores, enrutado manual y política")) + "</summary>" + (advancedHtml || "") + "</details>";
  }

  // ---- actions
  function setMsg(k, m) { st.msg[k] = m; }
  function handleAction(act, el) {
    var id = el && el.dataset ? el.dataset.id : "";
    if (act === "st-pv-goto") { var t = typeof document !== "undefined" && document.getElementById("pv-routing"); if (t && t.scrollIntoView) t.scrollIntoView(); return true; }
    if (act === "st-pv-consent") { st.consentFor = id || ""; redraw(); return true; }
    if (act === "st-pv-install") {
      st.consentFor = "";
      api("provider-setup/install", { provider: id, consent: true }).then(function (r) {
        if (!r.ok) setMsg(id, r.error || "Could not start.");
        return loadCatalog();
      }).then(function () { redraw(); schedulePoll(); });
      return true;
    }
    if (act === "st-pv-auth") {
      api("provider-setup/auth", { provider: id }).then(function (r) { setMsg(id, r.message || r.error || ""); redraw(); });
      return true;
    }
    if (act === "st-pv-verify") {
      st.busy[id] = true; setMsg(id, ""); redraw();
      api("provider-setup/verify", { provider: id }).then(function (r) {
        st.busy[id] = false;
        setMsg(id, r.ok ? txt("Working: a real test request succeeded.", "Funciona: una petición de prueba real tuvo éxito.") : ((r.error || "") + (r.hint ? " " + r.hint : "")));
        return reloadAll();
      }).catch(function () { st.busy[id] = false; redraw(); });
      return true;
    }
    if (act === "st-pv-toggle") {
      var on = el.dataset.on === "1";
      ctx().srvApi("providers", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: id, enabled: !on, template: undefined }) })
        .then(function () { return reloadAll(); }).then(function () { if (root.HireframeSettings && root.HireframeSettings.refresh) root.HireframeSettings.refresh(); });
      return true;
    }
    if (act === "st-pv-remove") {
      api("provider-setup/remove", { id: id }).then(function (r) { setMsg(id, r.note || ""); return reloadAll(); });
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
