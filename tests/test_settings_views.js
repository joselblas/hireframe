#!/usr/bin/env node
"use strict";
// Regression (v0.15.0): opening Settings threw "Can't find variable: ver" because renderGeneral used a variable
// that only exists inside renderUpdatesSection. Every Settings tab must render without throwing, and the
// General tab must show the installed version.
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const root = path.join(__dirname, "..", "app");
const win = {};
win.window = win;
const store = {};
const statusPayload = { version: "9.9.9", data_dir: "/tmp/ws", notify: "on", top_n: 5, onboarding_completed: true };
const payloads = {
  "system/status": statusPayload,
  "providers": { providers: [], workflows: [], workflow_routing: {}, discovery: {} },
  "provider-setup/catalog": { environment: { os: "macOS", arch: "arm64" }, providers: [] },
  "free-starter/plan": { label: "Free Starter", summary: "", routing: {}, excluded: [], eligible: [], privacy: "local-only", deterministic: "" },
  "usage/plan": { scenario: { name: "n", description: "d" }, verdict: {}, providers: [], tasks: [], basis_note: "" }
};
win.HireframeCtx = {
  lang: "en", theme: "light", hasToken: () => true, render: () => {}, toast: () => {},
  srvApi: (p) => {
    const key = Object.keys(payloads).find((k) => p === k || p.split("?")[0] === k);
    return Promise.resolve({ ok: true, json: () => Promise.resolve(key ? payloads[key] : {}), text: () => Promise.resolve("") });
  }
};
const sandbox = {
  window: win, globalThis: win, console, Promise, setTimeout, clearTimeout,
  localStorage: { getItem: (k) => store[k] || null, setItem: (k, v) => { store[k] = v; } },
  document: { getElementById: () => null, querySelectorAll: () => [], addEventListener: () => {}, documentElement: { dataset: {} } },
  fetch: () => Promise.reject(new Error("no network in tests")), navigator: {}
};
vm.createContext(sandbox);
for (const f of ["providers-ui.js", "settings.js"]) vm.runInContext(fs.readFileSync(path.join(root, f), "utf8"), sandbox, { filename: f });
const S = win.HireframeSettings;
assert(S && typeof S.view === "function", "settings view is exposed");

const tabs = ["routing", "general", "profile", "providers", "browser", "automation", "notifications", "usage", "privacy"];
(async () => {
  S.view();                                   // first call starts loading every section
  for (let i = 0; i < 8; i++) await new Promise((r) => setImmediate(r));
  for (const tab of tabs) {
    S.handleAction("st-tab", { dataset: { tab } });
    let html;
    assert.doesNotThrow(() => { html = S.view(); }, "Settings tab '" + tab + "' must render without throwing");
    assert(typeof html === "string" && html.length > 200, "tab '" + tab + "' renders content");
    assert(!/Could not render/.test(html), "tab '" + tab + "' shows no render error");
    if (tab === "general") assert(html.includes("9.9.9"), "General shows the installed version");
  }
  console.log("settings views ok (" + tabs.length + " tabs)");
})().catch((e) => { console.error(e); process.exit(1); });
