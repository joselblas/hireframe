/* hireframe agents: small pixel-art portraits and the office scene.
   Pixel art is used only for characters. Every message still carries its text, so removing these changes nothing functional. */
(function () {
  "use strict";
  var BASE = ["..hhhhhh..", ".hhhhhhhh.", ".hssssssh.", ".hsksskssh", ".hssssssh.", "..sssmss..", "..aaaaaa..", ".aaaaaaaa.", "saaaaaaaas", "saaaaaaaas", ".aaaaaaaa.", "..dd..dd..", "..dd..dd..", ".kkk..kkk."];
  var AG = {
    scout: { pal: { h: "#17313E", s: "#E8B995", m: "#B8725A", a: "#477A91", d: "#17313E", k: "#0B171E", w: "#FFFFFF", p: "#D6AA58" }, ov: { 0: "..aaaaaa..", 1: ".aaaaaaaaa" } },
    milo: { pal: { h: "#7A3B22", s: "#D9A27F", m: "#9A5A44", a: "#2E5C72", d: "#244757", k: "#0B171E", w: "#FFFFFF", p: "#D6AA58" }, ov: { 2: "hhssssssh.", 3: "hhsksskssh", 4: "hhssssssh.", 7: ".apppppaa.", 8: "saapaaaaas" } },
    iris: { pal: { h: "#D6AA58", s: "#EAC3A3", m: "#B8725A", a: "#A9CDD4", d: "#477A91", k: "#0B171E", w: "#FFFFFF", p: "#8A5D0A" }, ov: { 7: ".aaaaaapa.", 8: "saaaaapaas", 9: "wwaaaaaaas", 10: "wwaaaaaaa." } },
    echo: { pal: { h: "#CFD8DC", s: "#E8B995", m: "#B8725A", a: "#1D5F6B", d: "#17313E", k: "#0B171E", w: "#FFFFFF", p: "#D6AA58" }, ov: { 3: ".hwkwwkwsh" } },
    piper: { pal: { h: "#2B2B3A", s: "#B9805C", m: "#8A4F3A", a: "#A8553F", d: "#244757", k: "#0B171E", w: "#FFFFFF", p: "#D6AA58" }, ov: { 1: "hhhhhhhhhh", 2: ".hhsssshh.", 7: ".aaapaapaa", 8: "saaappapas", 9: "saaaaaaaas" } }
  };
  var NAMES = { scout: "Scout", milo: "Milo", iris: "Iris", echo: "Echo", piper: "Piper" };
  var ALIAS = { scout: "scout", screen: "scout", milo: "milo", craft: "milo", cv: "milo", vault: "milo", hooks: "milo", tailor: "milo", iris: "iris", inbox: "iris", mail: "iris", email: "iris", courier: "iris", echo: "echo", perspective: "echo", steady: "echo", piper: "piper", review: "piper", followups: "piper" };
  function key(actor) { return ALIAS[String(actor || "").toLowerCase()] || null; }
  function grid(id, state) {
    var g = BASE.slice(), o = AG[id].ov;
    for (var r in o) g[r] = o[r];
    if (state === "working") { g[3] = ".hssssssh."; g[4] = ".hsksskssh"; }
    if (state === "pleased") g[5] = "..ssmmss..";
    return g;
  }
  function sprite(id, sc, from, to, state) {
    var p = AG[id].pal, g = grid(id, state), s = "";
    from = from || 0; to = to == null ? 13 : to;
    for (var y = from; y <= to; y++) for (var x = 0; x < 10; x++) { var c = g[y][x]; if (c !== ".") s += '<rect x="' + x + '" y="' + (y - from) + '" width="1" height="1" fill="' + (p[c] || "#000") + '"/>'; }
    return '<svg class="px" width="' + 10 * sc + '" height="' + (to - from + 1) * sc + '" viewBox="0 0 10 ' + (to - from + 1) + '" aria-hidden="true" focusable="false">' + s + "</svg>";
  }
  /* A portrait for a known agent, or "" for anyone else. Never carries the only copy of a name. */
  function portrait(actor, sc, state) { var k = key(actor); return k ? '<span class="agent-px" title="' + NAMES[k] + '">' + sprite(k, sc || 3, 0, 6, state) + "</span>" : ""; }
  function office() {
    var W = 120, H = 40, s = "";
    function R(x, y, w, h, f, c) { s += "<rect " + (c ? 'class="' + c + '" ' : "") + 'x="' + x + '" y="' + y + '" width="' + w + '" height="' + h + '"' + (f ? ' fill="' + f + '"' : "") + "/>"; }
    R(0, 0, W, 26, null, "pxw"); R(0, 26, W, 14, null, "pxf"); R(0, 26, W, 1, "#000", "pxl");
    R(8, 5, 18, 13, "#0B171E"); R(9, 6, 16, 11, "#6FB5CE"); R(9, 6, 16, 5, "#A9CDD4"); R(16, 6, 1, 11, "#0B171E"); R(9, 11, 16, 1, "#0B171E"); R(22, 8, 2, 1, "#fff");
    R(46, 4, 30, 17, "#7F5A2E"); R(47, 5, 28, 15, "#C9A56B");
    [[49, 7], [57, 7], [65, 7], [49, 13], [57, 13], [65, 13]].forEach(function (p, i) { R(p[0], p[1], 6, 5, ["#F7FAFB", "#F6EBCF", "#CBE0E8"][i % 3]); R(p[0] + 1, p[1] + 1, 4, 1, "#476574"); R(p[0] + 1, p[1] + 3, 3, 1, "#B9CDD7"); R(p[0] + 2, p[1] - 1, 2, 1, "#8A3F33"); });
    R(94, 6, 14, 10, "#17313E"); R(95, 7, 12, 8, "#2E5C72"); R(95, 7, 2, 2, "#D6AA58"); R(105, 7, 2, 2, "#D6AA58"); R(95, 13, 2, 2, "#D6AA58"); R(105, 13, 2, 2, "#D6AA58"); R(100, 10, 2, 2, "#D6AA58");
    var xs = [10, 32, 54, 76, 98], ids = ["scout", "milo", "iris", "echo", "piper"];
    ids.forEach(function (id, i) {
      var x = xs[i];
      R(x - 2, 28, 20, 2, null, "pxd"); R(x - 2, 30, 2, 8, "#17313E"); R(x + 16, 30, 2, 8, "#17313E");
      R(x + 1, 19, 9, 7, "#17313E"); R(x + 2, 20, 7, 5, i % 2 ? "#6FB5CE" : "#5DE6D2"); R(x + 4, 26, 3, 2, "#17313E");
      var p = AG[id].pal, g = grid(id, id === "iris" ? "working" : "idle");
      for (var y = 0; y <= 10; y++) for (var xx = 0; xx < 10; xx++) { var c = g[y][xx]; if (c !== ".") R(x + 9 + xx, 17 + y, 1, 1, p[c]); }
    });
    R(0, 21, 6, 6, "#8A3F33"); R(1, 13, 4, 8, "#2E8B57"); R(0, 15, 2, 4, "#2E8B57"); R(4, 16, 3, 4, "#2E8B57");
    return '<svg class="px" viewBox="0 0 ' + W + " " + H + '" preserveAspectRatio="xMidYMid meet" aria-hidden="true" focusable="false">' + s + "</svg>";
  }
  window.HFAgents = { names: NAMES, key: key, sprite: sprite, portrait: portrait, office: office };
})();
