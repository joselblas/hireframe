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

  /* Pixel busts for the voices. Stylised archetypes (hair, glasses, beard, cap), never likenesses.
     Fixed palettes on a tradition-tinted tile, so they read the same in light and dark. */
  var PB = ["...hhhhhh...", "..hhhhhhhh..", "..hssssssh..", "..ssksskss..", "..ssssssss..", "..sssmmsss..", "...ssssss...", "....ssss....", ".aaaaaaaaaa.", "aaaaaaaaaaaa", "aaaaaaaaaaaa", "aaaaaaaaaaaa"];
  var PS = {
    minimal: {},
    glasses: { 3: "..sgkggkgs.." },
    round: { 3: ".sgkgssgkgs." },
    cap: { 0: "...cccccc...", 1: "..cccccccc..", 2: ".cccccccccc." },
    beard: { 5: "..hhhmmhhh..", 6: "...hhhhhh...", 7: "....hhhh...." },
    classical: { 0: "....hhhh....", 1: "..hhsssshh..", 5: "..hhhmmhhh..", 6: "...hhhhhh...", 7: "....hhhh...." },
    bob: { 2: ".hhsssssshh.", 3: ".hssksskssh.", 4: ".hssssssssh.", 5: ".hhssmmsshh.", 6: "..hssssssh.." },
    collar: { 1: "..hhhhhhhh..", 2: "..hhsssshh..", 8: ".wwwaaaawww." },
    longbeard: { 5: "..hhhmmhhh..", 6: "..hhhhhhhh..", 7: "..hhhhhhhh..", 8: ".ahhhhhhhha." }
  };
  var TRAD = { critical: "#B9D6DE", pragmatist: "#EBD9A6", taoist: "#C3DCCB", ikigai: "#F0CDBF", existentialist: "#CBD0DD", socratic: "#E4D7B5", stoic: "#D2CFC6", balance: "#CBE0E8" };
  var PEOPLE = {
    norman: ["glasses", "#6B7780", "#E8B995", "#2E5C72"], nielsen: ["minimal", "#CFD8DC", "#EAC3A3", "#2E5C72"],
    krug: ["cap", "#7A3B22", "#D9A27F", "#3E7A64"], cooper: ["beard", "#2B2B3A", "#B9805C", "#A8553F"],
    jobs: ["round", "#2B2B3A", "#EAC3A3", "#17313E"], socrates: ["classical", "#E5E1D8", "#D9A27F", "#F3EEDF"],
    epictetus: ["classical", "#8A8F94", "#B9805C", "#6E5B3A"], arendt: ["bob", "#2B2B3A", "#EAC3A3", "#5A3E6B"],
    james: ["beard", "#7A5A3C", "#E8B995", "#2E5C72"], montaigne: ["collar", "#5B3A24", "#E8B995", "#17313E"],
    laozi: ["longbeard", "#E5E1D8", "#D9A27F", "#3E7A64"]
  };
  function tintFor(thinker) { return TRAD[(thinker && thinker.tradition) || "balance"] || TRAD.balance; }

  function portraitSVG(thinker, size) {
    var sz = size || 44, bg = tintFor(thinker);
    var open = '<svg class="ph-portrait" width="' + sz + '" height="' + sz + '" viewBox="0 0 12 12" shape-rendering="crispEdges" aria-hidden="true" focusable="false"><rect width="12" height="12" fill="' + bg + '"/>';
    var pe = thinker && PEOPLE[thinker.id];
    if (!pe) {
      /* Hireframe itself: the logo mark */
      return open + '<path d="M2 4V2h2M8 2h2v2M10 8v2H8M4 10H2V8" fill="none" stroke="#2E5C72" stroke-width="1"/><rect x="4.5" y="4.5" width="3" height="3" fill="#2E5C72"/><rect x="5.25" y="5.25" width="1.5" height="1.5" fill="#D6AA58"/></svg>';
    }
    var g = PB.slice(), ov = PS[pe[0]] || {}, r, s = "";
    for (r in ov) g[r] = ov[r];
    var pal = { h: pe[1], c: pe[1], s: pe[2], m: "#8A4F3A", a: pe[3], k: "#0B171E", g: "#17313E", w: "#FFFFFF" };
    if (pe[0] === "cap") pal.c = pe[3];
    for (var y = 0; y < 12; y++) for (var x = 0; x < 12; x++) { var c = g[y].charAt(x); if (c !== ".") s += '<rect x="' + x + '" y="' + y + '" width="1" height="1" fill="' + (pal[c] || "#000") + '"/>'; }
    return open + s + "</svg>";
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

    var prCls = it.attribution_type === "hireframe_principle" ? " is-principle" : "";
    return '<aside class="ph-presence ph-' + esc(v) + prCls + '" style="--ph-tint:' + tintFor(th) + '" aria-label="' + esc(th.name) + '">' +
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
