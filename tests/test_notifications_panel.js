#!/usr/bin/env node
"use strict";
// The Notifications tab renders the saved preferences and the poller shows pending events natively, once.
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const settingsSrc = fs.readFileSync(path.join(__dirname, "..", "app", "settings.js"), "utf8");
assert(settingsSrc.includes('"notifications/prefs"') && settingsSrc.includes('st-save-notifs'), "settings talks to the preferences API");
assert(/\["notifications", txt\("Notifications"/.test(settingsSrc), "a dedicated Notifications tab exists");
for (const id of ["stNotifEnabled", "stNotifCompleted", "stNotifOpp", "stNotifFail", "stNotifAction", "stNotifBanner"]) assert(settingsSrc.includes(id), "control " + id);

function boot(events, invokeImpl) {
  const calls = { shown: [], acks: [] };
  const win = {};
  win.window = win;
  win.HireframeCtx = {
    hasToken: () => true,
    srvApi: (p, o) => {
      if (p === "notifications/pending") return Promise.resolve({ json: () => Promise.resolve({ events }) });
      if (p === "notifications/ack") { calls.acks.push(JSON.parse(o.body)); return Promise.resolve({ json: () => Promise.resolve({ ok: true }) }); }
      return Promise.resolve({ json: () => Promise.resolve({}) });
    }
  };
  win.__TAURI__ = { core: { invoke: (cmd, args) => { calls.shown.push([cmd, args]); return invokeImpl ? invokeImpl() : Promise.resolve(); } } };
  const src = fs.readFileSync(path.join(__dirname, "..", "app", "notifications.js"), "utf8");
  vm.runInNewContext(src, { window: win, globalThis: win, setTimeout: () => 0, setInterval: () => 0, console, Promise }, {});
  return { N: win.HireframeNotifications, calls };
}

(async () => {
  let t = boot([{ id: "r1:failure", title: "Hireframe: daily run failed", body: "The run stopped." }]);
  await t.N.poll();
  assert.strictEqual(t.calls.shown.length, 1);
  assert.strictEqual(t.calls.shown[0][0], "show_notification");
  assert.deepStrictEqual(t.calls.acks, [{ id: "r1:failure", delivered: true }]);

  t = boot([{ id: "a", title: "x", body: "y" }, { id: "b", title: "x", body: "y" }, { id: "c", title: "x", body: "y" }]);
  await t.N.poll();
  assert.strictEqual(t.calls.shown.length, 1, "a pile-up becomes one notification");
  assert(t.calls.shown[0][1].body.includes("3 updates"), "digest text");
  assert.strictEqual(t.calls.acks.length, 3);

  t = boot([{ id: "z", title: "x", body: "y" }], () => Promise.reject("permission denied"));
  await t.N.poll();
  assert.deepStrictEqual(t.calls.acks.map((a) => a.delivered), [false], "a refused permission is recorded, not retried forever");

  t = boot([]);
  await t.N.poll();
  assert.strictEqual(t.calls.shown.length, 0);
  console.log("notifications panel: all checks passed");
})().catch((e) => { console.error(e); process.exit(1); });
