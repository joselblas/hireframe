/* Desktop notifications. The local notifier (scripts/notifier.py) decides what is worth saying,
   once per run, from the saved preferences. This file only shows what is pending, with the
   app's native notification, and marks it shown. It never decides or composes anything. */
(function (root) {
  "use strict";
  var POLL_MS = 30000;
  var timer = null;
  var busy = false;

  function invoker() {
    var t = root.__TAURI__;
    return t && t.core && typeof t.core.invoke === "function" ? t.core.invoke : null;
  }
  function ctx() { return root.HireframeCtx || null; }
  function post(path, body) {
    return ctx().srvApi(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  }

  function poll() {
    var c = ctx();
    var invoke = invoker();
    if (busy || !c || !c.hasToken || !c.hasToken() || !invoke) return Promise.resolve();
    busy = true;
    return c.srvApi("notifications/pending").then(function (r) { return r.json(); }).then(function (d) {
      var events = (d && d.events) || [];
      if (!events.length) return null;
      // Several events that piled up while the app was closed become one notification.
      var shown = events.length === 1 ? events[0] : {
        title: "Hireframe",
        body: events.length + " updates while Hireframe was closed. Open the app to see them."
      };
      return invoke("show_notification", { title: shown.title, body: shown.body }).then(function () {
        return Promise.all(events.map(function (e) { return post("notifications/ack", { id: e.id, delivered: true }); }));
      }, function (err) {
        // Permission refused or no notification service: mark them so they are not retried forever.
        return Promise.all(events.map(function (e) { return post("notifications/ack", { id: e.id, delivered: false, error: String(err || "") }); }));
      });
    }).catch(function () {}).then(function () { busy = false; });
  }

  function start() {
    if (timer) return;
    setTimeout(poll, 2500);
    timer = setInterval(poll, POLL_MS);
  }

  var api = { start: start, poll: poll };
  root.HireframeNotifications = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (typeof document !== "undefined") {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
    else start();
  }
})(typeof window !== "undefined" ? window : globalThis);
