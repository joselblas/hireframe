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
    piper: { pal: { h: "#2B2B3A", s: "#B9805C", m: "#8A4F3A", a: "#A8553F", d: "#244757", k: "#0B171E", w: "#FFFFFF", p: "#D6AA58" }, ov: { 1: "hhhhhhhhhh", 2: ".hhsssshh.", 7: ".aaapaapaa", 8: "saaappapas", 9: "saaaaaaaas" } },
    nora: { pal: { h: "#3730A3", s: "#EAC3A3", m: "#B8725A", a: "#4F46E5", d: "#1E1B4B", k: "#0B171E", w: "#FFFFFF", p: "#818CF8" }, ov: { 2: "hhsssssshh", 3: "phsksskssh", 4: "phssssssh.", 7: ".aaappaaa.", 8: "saaappaaas" } }
  };
  var NAMES = { scout: "Scout", milo: "Milo", iris: "Iris", echo: "Echo", piper: "Piper", nora: "Nora" };
  var ALIAS = { scout: "scout", screen: "scout", milo: "milo", craft: "milo", cv: "milo", vault: "milo", hooks: "milo", tailor: "milo", iris: "iris", inbox: "iris", mail: "iris", email: "iris", courier: "iris", echo: "echo", perspective: "echo", steady: "echo", piper: "piper", review: "piper", followups: "piper", nora: "nora", reception: "nora", receptionist: "nora", coordinator: "nora" };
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
  window.HFAgents = { names: NAMES, key: key, sprite: sprite, portrait: portrait };
})();
