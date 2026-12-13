/* Hireframe Contextual Philosophy Presence Engine. Loaded before app.js. */
(function () {
  "use strict";

  var COOLDOWN_MS = 7 * 24 * 60 * 60 * 1000;
  var ph = {
    data: null,
    loading: false,
    expanded: {},
    whyOpen: {},
    altIndex: {},
  };

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function langOf() {
    return (window.HireframeCtx && window.HireframeCtx.lang === "es") ? "es" : "en";
  }

  function tObj(obj) {
    if (!obj) return "";
    if (typeof obj === "string") return obj;
    var lg = langOf();
    return obj[lg] || obj.en || "";
  }

  function txt(en, es) {
    return langOf() === "es" ? es : en;
  }

  function getStore(k, def) {
    try {
      var v = localStorage.getItem(k);
      return v ? JSON.parse(v) : def;
    } catch (e) {
      return def;
    }
  }

  function setStore(k, v) {
    try {
      localStorage.setItem(k, JSON.stringify(v));
    } catch (e) { /* ignore */ }
  }

  function ensureLoaded() {
    if (ph.data || ph.loading) return;
    ph.loading = true;
    fetch("philosophy-voices.json")
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) {
        ph.data = j;
        ph.loading = false;
        if (window.HireframeCtx && window.HireframeCtx.render) {
          window.HireframeCtx.render();
        }
      })
      .catch(function () { ph.loading = false; });
  }

  function portraitSVG(thinker, size) {
    var sz = size || 44;
    var style = (thinker && thinker.portrait_style) || "minimal";
    var extra = "";
    if (style === "glasses") {
      extra = '<circle cx="20" cy="22" r="3.5" fill="none" stroke="currentColor" stroke-width="1.5"/><circle cx="28" cy="22" r="3.5" fill="none" stroke="currentColor" stroke-width="1.5"/><line x1="23.5" y1="22" x2="24.5" y2="22" stroke="currentColor" stroke-width="1.5"/>';
    } else if (style === "cap") {
      extra = '<path d="M15 17 Q24 12 33 17" fill="none" stroke="currentColor" stroke-width="1.6"/>';
    } else if (style === "beard") {
      extra = '<path d="M18 26 Q24 33 30 26" fill="none" stroke="currentColor" stroke-width="1.5"/>';
    } else if (style === "round") {
      extra = '<circle cx="24" cy="21" r="6.5" fill="none" stroke="currentColor" stroke-width="1.4"/>';
    } else if (style === "mark") {
      return '<svg class="ph-portrait" width="' + sz + '" height="' + sz + '" viewBox="0 0 48 48" aria-hidden="true">' +
        '<circle cx="24" cy="24" r="22" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.5"/>' +
        '<circle cx="24" cy="24" r="8" fill="none" stroke="var(--accent)" stroke-width="1.8"/>' +
        '<circle cx="24" cy="24" r="3.5" fill="var(--gold-fill)"/>' +
      '</svg>';
    }
    return '<svg class="ph-portrait" width="' + sz + '" height="' + sz + '" viewBox="0 0 48 48" aria-hidden="true">' +
      '<circle cx="24" cy="24" r="22" fill="var(--surface-sunken)" stroke="var(--line-strong)" stroke-width="1.4"/>' +
      '<circle cx="24" cy="20" r="7" fill="none" stroke="currentColor" stroke-width="1.5"/>' +
      '<path d="M12 40 C13 31 35 31 36 40" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>' +
      extra +
    '</svg>';
  }

  function attrLabel(type) {
    if (type === "verified_quote") return txt("Verified quote", "Cita verificada");
    if (type === "paraphrased_idea") return txt("Paraphrased idea", "Idea parafraseada");
    if (type === "hireframe_principle") return txt("Hireframe principle", "Principio de Hireframe");
    return txt("Inspired by", "Inspirado en");
  }

  function isDismissed(id) {
    var map = getStore("hf.phil.dismissed", {});
    var ts = map[id];
    if (!ts) return false;
    return (Date.now() - ts) < COOLDOWN_MS;
  }

  function pickForContext(context) {
    if (!ph.data || !ph.data.interventions) return null;
    var ctx = window.HireframeCtx || {};
    var mode = ctx.persMode ? ctx.persMode() : "auto";
    if (mode === "off") return null;
    var avoid = ctx.persAvoid ? ctx.persAvoid() : [];
    var thinkers = ph.data.thinkers || {};

    var pool = ph.data.interventions.filter(function (item) {
      if (item.context !== context) return false;
      if (isDismissed(item.id)) return false;
      var th = thinkers[item.thinker_id];
      if (th && avoid.indexOf(th.tradition) >= 0) return false;
      return true;
    });
    if (!pool.length) return null;
    pool.sort(function (a, b) { return (b.priority || 0) - (a.priority || 0); });

    var idx = (ph.altIndex[context] || 0) % pool.length;
    return { item: pool[idx], thinker: thinkers[pool[idx].thinker_id] || {}, count: pool.length };
  }

  function render(context, variant) {
    ensureLoaded();
    var picked = pickForContext(context);
    if (!picked) return "";

    var it = picked.item;
    var th = picked.thinker;
    var v = variant || "conversational";
    var savedList = getStore("hf.phil.saved", []);
    var isSaved = savedList.indexOf(it.id) >= 0;
    var isExp = !!ph.expanded[it.id];
    var isWhy = !!ph.whyOpen[it.id];
    var pSize = v === "editorial" ? 56 : v === "inline" ? 36 : 44;

    var meta = '<div class="ph-meta">' +
      '<strong class="ph-name">' + esc(th.name || "") + '</strong>' +
      '<span class="ph-disc">' + esc(tObj(th.discipline)) + '</span>' +
      '<span class="ph-attr">' + esc(attrLabel(it.attribution_type)) + '</span>' +
    '</div>';

    var quote = '<p class="ph-quote">“' + esc(tObj(it.message)) + '”</p>';

    var actions = '<div class="ph-actions">' +
      '<button type="button" class="btn-link" data-act="ph-expand" data-id="' + esc(it.id) + '">' + esc(isExp ? txt("Less", "Menos") : txt("Read more", "Leer más")) + '</button>' +
      (picked.count > 1 ? '<button type="button" class="btn-link" data-act="ph-alt" data-ctx="' + esc(context) + '">' + esc(txt("Another perspective", "Otra perspectiva")) + '</button>' : '') +
      '<button type="button" class="btn-link" data-act="ph-why" data-id="' + esc(it.id) + '">' + esc(txt("Why this?", "¿Por qué esto?")) + '</button>' +
      '<button type="button" class="btn-link" data-act="ph-save" data-id="' + esc(it.id) + '">' + esc(isSaved ? txt("Saved", "Guardado") : txt("Save", "Guardar")) + '</button>' +
      '<button type="button" class="btn-link" data-act="ph-dismiss" data-id="' + esc(it.id) + '">' + esc(txt("Dismiss", "Ocultar")) + '</button>' +
    '</div>';

    var detail = "";
    if (isExp) {
      detail += '<div class="ph-detail"><p>' + esc(tObj(it.explanation)) + '</p>' +
        (it.reference ? '<p class="muted small">' + esc(it.reference) + '</p>' : '') + '</div>';
    }
    if (isWhy) {
      detail += '<div class="ph-detail"><p class="muted small">' + esc(tObj(it.why_showing)) + '</p></div>';
    }

    if (v === "quiet") {
      return '<aside class="ph-presence ph-quiet" aria-label="' + esc(th.name) + '">' +
        portraitSVG(th, 32) +
        '<div class="ph-body">' + meta + quote + '</div>' +
      '</aside>';
    }

    return '<aside class="ph-presence ph-' + esc(v) + '" aria-label="' + esc(th.name) + '">' +
      '<div class="ph-row">' +
        portraitSVG(th, pSize) +
        '<div class="ph-body">' + meta + quote + actions + detail + '</div>' +
      '</div>' +
    '</aside>';
  }

  function renderSaved() {
    ensureLoaded();
    if (!ph.data || !ph.data.interventions) return "";
    var savedIds = getStore("hf.phil.saved", []);
    if (!savedIds.length) return "";
    var byId = {};
    ph.data.interventions.forEach(function (x) { byId[x.id] = x; });
    var thinkers = ph.data.thinkers || {};
    var items = savedIds.map(function (id) { return byId[id]; }).filter(Boolean);
    if (!items.length) return "";
    return '<section class="card c12 ph-saved"><h2>' + esc(txt("Saved reflections", "Reflexiones guardadas")) + '</h2><ul class="ph-saved-list">' +
      items.map(function (it) {
        var th = thinkers[it.thinker_id] || {};
        return '<li><div><strong>' + esc(th.name || "") + '</strong> · <span class="muted small">' + esc(tObj(it.topic)) + '</span><p>“' + esc(tObj(it.message)) + '”</p></div>' +
          '<button type="button" class="btn sm ghost" data-act="ph-save" data-id="' + esc(it.id) + '">' + esc(txt("Remove", "Quitar")) + '</button></li>';
      }).join("") +
    '</ul></section>';
  }

  function handleAction(act, el) {
    var id = el.dataset.id;
    if (act === "ph-expand" && id) {
      ph.expanded[id] = !ph.expanded[id];
      window.HireframeCtx.render();
      return true;
    }
    if (act === "ph-why" && id) {
      ph.whyOpen[id] = !ph.whyOpen[id];
      window.HireframeCtx.render();
      return true;
    }
    if (act === "ph-alt") {
      var ctx = el.dataset.ctx;
      ph.altIndex[ctx] = (ph.altIndex[ctx] || 0) + 1;
      window.HireframeCtx.render();
      return true;
    }
    if (act === "ph-save" && id) {
      var list = getStore("hf.phil.saved", []);
      var idx = list.indexOf(id);
      if (idx >= 0) list.splice(idx, 1);
      else list.push(id);
      setStore("hf.phil.saved", list);
      window.HireframeCtx.render();
      return true;
    }
    if (act === "ph-dismiss" && id) {
      var map = getStore("hf.phil.dismissed", {});
      map[id] = Date.now();
      setStore("hf.phil.dismissed", map);
      window.HireframeCtx.render();
      return true;
    }
    return false;
  }

  window.HireframePhilosophy = {
    render: render,
    renderSaved: renderSaved,
    handleAction: handleAction,
  };
})();
