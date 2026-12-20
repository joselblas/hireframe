#!/usr/bin/env node
"use strict";
// AI Providers renders the four sections from server facts, asks for consent before installing, and never claims readiness it was not told.
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const html = fs.readFileSync(path.join(__dirname, "..", "app", "index.html"), "utf8");
assert(html.indexOf("providers-ui.js") > -1 && html.indexOf("providers-ui.js") < html.indexOf("settings.js"), "providers-ui loads before settings");
const settingsSrc = fs.readFileSync(path.join(__dirname, "..", "app", "settings.js"), "utf8");
assert(settingsSrc.includes("HireframeProviders.render") && settingsSrc.includes('act.indexOf("st-pv-") === 0'), "settings delegates to the providers view");

const step = (o) => Object.assign({ discover: true, install: false, authenticate: false, test: false, configure: false, ready: false }, o);
const prov = (o) => Object.assign({ id: "x", name: "X", does: "does things", cost_model: "subscription", cost_text: "Subscription", cost_note: "note", installed: false, supported: true, authenticated: null, tested: false, ready: false,
  steps: step({}), next_step: "install", can_use: [], cannot_use: ["not installed"], history: [], install_plan: { available: true, preview: "npm install -g --prefix /t pkg", writes_to: "/t" }, install_state: "", install_log: [], record_id: "", enabled: true, last_error: "" }, o);

function boot(catalog, plan, usageData) {
  const calls = [];
  const win = {};
  win.window = win;
  win.HireframeCtx = {
    lang: "en", hasToken: () => true, render: () => {},
    srvApi: (p, o) => {
      calls.push([p, o && o.body ? JSON.parse(o.body) : null]);
      const d = p === "provider-setup/catalog" ? catalog : p === "free-starter/plan" ? plan : p === "usage/plan" ? usageData : { ok: true };
      return Promise.resolve({ json: () => Promise.resolve(d) });
    }
  };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, "..", "app", "providers-ui.js"), "utf8"), { window: win, globalThis: win, setTimeout: () => 0, clearTimeout: () => 0, console, Promise }, {});
  return { P: win.HireframeProviders, calls };
}

const catalog = { environment: { os: "macOS", arch: "arm64" }, providers: [
  prov({ id: "codex", name: "Codex CLI", installed: true, authenticated: true, tested: true, ready: true, record_id: "codex-1", steps: step({ install: true, authenticate: true, test: true, configure: true, ready: true }), next_step: "ready", can_use: ["text generation"], cannot_use: [] }),
  prov({ id: "mistral_vibe", name: "Mistral Vibe", installed: true, supported: false, record_id: "vibe-1", cannot_use: ["No verified text-only mode"] }),
  prov({ id: "gemini_cli", name: "Gemini CLI", cost_model: "free_tier", cost_text: "Free tier", cost_note: "Free with a Google account" }),
  prov({ id: "antigravity", name: "Antigravity CLI", install_plan: { available: false, reason: "No official installer", manual: "Install it from the official page." } })
] };
const plan = { label: "Free Starter", summary: "Free first.", active: false, privacy: "local-only", needs_cloud: true, deterministic: "Own tools.",
  routing: { cv_tailoring: { bucket: "strong", provider: "Codex CLI", kind: "subscription", why: "Strongest included" } },
  excluded: [{ id: "claude-1", name: "Claude Code", reason: "Confirm you use your subscription", needs_confirmation: "billing" }] };
const usageData = { scenario: { name: "Normal use", description: "22 days." }, verdict: { state: "unknown", text: "Cannot say." }, basis_note: "Measured = recorded.",
  providers: [{ provider_id: "codex-1", provider: "Codex CLI", requests_month: 100, tokens_month: 5000, basis: "estimated", share_pct: 100, top_workloads: ["cv_tailoring"], quota: { status: "not reported" } }] };

(async () => {
  const { P, calls } = boot(catalog, plan, usageData);
  let out = P.render({ providers: [] }, "<i>adv</i>");
  assert(out.includes("Looking at what is installed"), "loading state first");
  await new Promise((r) => setImmediate(r)); await new Promise((r) => setImmediate(r));
  out = P.render({ providers: [{ id: "openai-1", name: "OpenAI", type: "api", model: "gpt", last_status: "unknown" }] }, "<i>adv</i>");
  for (const t of ["Your AI setup", "Installed providers", "Available to install", "Routing and costs"]) assert(out.includes(t), "section " + t);
  assert(out.includes("<i>adv</i>") && out.includes("Advanced"), "manual overrides stay behind Advanced");
  assert(out.includes("Mistral Vibe") && out.includes("Not usable by Hireframe yet"), "unsupported provider is labelled, not claimed");
  assert(out.includes("Paid API: never used automatically"), "paid API labelled");
  assert(out.includes("Not reported"), "quota not reported is shown");
  assert(out.includes("Confirm you use your subscription"), "billing confirmation asked");
  assert(!/data-act="st-pv-install"/.test(out), "no install button before consent");
  assert(out.includes('data-act="st-pv-consent" data-id="gemini_cli"'), "install starts with a consent step");
  assert(out.includes("official") || out.includes("Install it from the official page"), "manual-only provider explains itself");
  // consent shows the exact command
  P.handleAction("st-pv-consent", { dataset: { id: "gemini_cli" } });
  out = P.render({ providers: [] }, "");
  assert(out.includes("npm install -g --prefix /t pkg") && out.includes("No administrator rights"), "consent shows command and limits");
  assert(/data-act="st-pv-install" data-id="gemini_cli"/.test(out));
  // install sends consent true; apply sends confirm true
  P.handleAction("st-pv-install", { dataset: { id: "gemini_cli" } });
  assert(calls.some((c) => c[0] === "provider-setup/install" && c[1].consent === true && c[1].provider === "gemini_cli"));
  P.handleAction("st-pv-apply", { dataset: {} });
  assert(calls.some((c) => c[0] === "free-starter/apply" && c[1].confirm === true));
  console.log("providers panel ok");
})().catch((e) => { console.error(e); process.exit(1); });
