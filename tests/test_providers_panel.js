#!/usr/bin/env node
"use strict";
// AI Providers renders the guided flow from server facts only: one status line per provider, the seven-state
// ladder, consent before installing, reuse of existing sessions, and the OpenCode + Tailscale remote card.
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const html = fs.readFileSync(path.join(__dirname, "..", "app", "index.html"), "utf8");
assert(html.indexOf("providers-ui.js") > -1 && html.indexOf("providers-ui.js") < html.indexOf("settings.js"), "providers-ui loads before settings");
const settingsSrc = fs.readFileSync(path.join(__dirname, "..", "app", "settings.js"), "utf8");
assert(settingsSrc.includes("HireframeProviders.render") && settingsSrc.includes('act.indexOf("st-pv-") === 0'), "settings delegates to the providers view");

const S = (o) => Object.assign({ available: true, found: false, installed: false, authenticated: false, usable: true, tested: false, ready: false }, o || {});
const prov = (o) => Object.assign({ id: "x", name: "X", does: "does things", cost_model: "subscription", cost_text: "Subscription", cost_note: "note", states: S(), ready: false,
  status_line: "Not installed.", next_action: "install", actions: [{ id: "install", label: "Install", primary: true, enabled: true }], version: "", supported: true, unsupported_reason: "",
  session: { state: "none", label: "No session found. Sign-in needed.", method: "", detail: "", missing_check: "", quota: [] }, billing: "", can_use: ["text generation (no tools)"], cannot_use: [],
  record_id: "", enabled: false, probes: [], diagnostics: [], install_state: "", install_error: "", install_log: [], install_plan: { available: true, preview: "npm install -g --prefix /t pkg", writes_to: "/t" } }, o);

const catalog = { environment: { os: "macOS", arch: "arm64" }, providers: [
  prov({ id: "claude", name: "Claude Code", states: S({ found: true, installed: true, authenticated: true }), status_line: "Valid session found (Signed in with claude.ai). Run a test to finish.", next_action: "test",
    actions: [{ id: "test", label: "Test", primary: true, enabled: true }, { id: "disable", label: "Disable", primary: false, enabled: true }, { id: "uninstall", label: "Uninstall", primary: false, enabled: false }],
    session: { state: "valid", label: "Valid session found. No sign-in needed.", method: "claude auth status", detail: "Signed in with claude.ai", missing_check: "", quota: [] }, record_id: "claude-1", enabled: true,
    diagnostics: [{ summary: "8 older result(s) kept from duplicate records merged in v0.15.", explanation: "Nothing to do." }] }),
  prov({ id: "opencode", name: "OpenCode", states: S({ found: true, installed: true }), status_line: "A saved session exists. Press Test.", next_action: "test", actions: [{ id: "test", label: "Test", primary: true, enabled: true }],
    session: { state: "present_unverified", label: "A saved session exists but could not be verified without a request.", method: "opencode auth list", detail: "Providers set up in OpenCode: Lemonade Qwen", missing_check: "Press Test.", quota: [] } }),
  prov({ id: "aider", name: "Aider", supported: false, states: S({ found: true, installed: true, usable: false }), status_line: "Installed, but Hireframe has no verified text-only mode for it: file editing agent.", next_action: "none", actions: [],
    can_use: [], cannot_use: ["file editing agent"] }),
  prov({ id: "gemini_cli", name: "Gemini CLI", cost_model: "free_tier", cost_text: "Free tier available (with limits)", cost_note: "Free with a Google account" }),
  prov({ id: "antigravity", name: "Antigravity CLI", install_plan: { available: false, reason: "No official installer", manual: "Install it from the official page." } })
] };
const remote = { tailscale: { state: "connected", detail: "Tailscale is connected." }, opencode_installed: true, jobs: {}, cards: [
  { name: "OpenCode + Tailscale", provider_id: "lemonade", local_agent: { name: "OpenCode" }, remote_inference: { name: "Lemonade Qwen", host: "lemonade-share.gaur-aeolian.ts.net" }, model: "Qwen4-35B-A3B-Loom", model_available: true,
    connection: "connected", cause: "ok", tailscale: "Tailscale is connected.", status: "Connected", latency_ms_probe: 137, profile: null, tier: "untested", tier_text: "Not measured yet. Run the test.", in_use: false }] };
const plan = { label: "Free Starter", summary: "Free first.", active: false, privacy: "local-only", needs_cloud: true, deterministic: "Own tools.",
  routing: { cv_tailoring: { bucket: "strong", provider: "Claude Code", kind: "subscription", why: "Strongest included", evidence: "Signed in with a subscription." } },
  excluded: [{ id: "codex-1", name: "Codex CLI", reason: "Confirm you use your subscription", needs_confirmation: "billing" }] };
const usageData = { scenario: { name: "Normal use", description: "22 days." }, verdict: { state: "unknown", text: "Cannot say." }, basis_note: "Measured = recorded.",
  providers: [{ provider_id: "claude-1", provider: "Claude Code", requests_month: 100, tokens_month: 5000, basis: "estimated", share_pct: 100, top_workloads: ["cv_tailoring"], quota: { status: "not reported" } }] };

function boot() {
  const calls = [];
  const win = {};
  win.window = win;
  win.HireframeCtx = {
    lang: "en", hasToken: () => true, render: () => {},
    srvApi: (p, o) => {
      calls.push([p, o && o.body ? JSON.parse(o.body) : null]);
      const d = { "provider-setup/catalog": catalog, "remote-ai/status": remote, "free-starter/plan": plan, "usage/plan": usageData }[p] || { ok: true };
      return Promise.resolve({ json: () => Promise.resolve(d) });
    }
  };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, "..", "app", "providers-ui.js"), "utf8"), { window: win, globalThis: win, setTimeout: () => 0, clearTimeout: () => 0, console, Promise }, {});
  return { P: win.HireframeProviders, calls };
}

(async () => {
  const { P, calls } = boot();
  assert(P.render({ providers: [] }, "").includes("Looking at what is installed"), "loading state first");
  for (let i = 0; i < 6; i++) await new Promise((r) => setImmediate(r));
  let out = P.render({ providers: [{ id: "openai-1", name: "OpenAI", type: "api", model: "gpt", last_status: "unknown" }] }, "<i>adv</i>");
  const order = ["Your AI setup", "Available to install", "Installed providers", "Existing sessions", "Remote AI", "Routing and costs"].map((t) => { assert(out.includes(t), "section " + t); return out.indexOf(t); });
  assert.deepStrictEqual(order.slice().sort((a, b) => a - b), order, "sections follow the setup order");
  assert(out.includes("<i>adv</i>") && out.includes("Advanced"), "manual overrides stay behind Advanced");
  for (const w of ["Available", "Found", "Installed", "Authenticated", "Usable", "Tested", "Ready"]) assert(out.includes(">" + w) || out.includes("</span> " + w), "ladder shows " + w);
  assert(out.includes("Valid session found"), "existing session is announced");
  assert(!/data-act="st-pv-sign_in" data-id="claude"/.test(out), "no sign-in is offered for a valid session");
  assert(out.includes("Claude Code") && (out.match(/Valid session found \(Signed in with claude\.ai\)/g) || []).length === 1, "one status message, not repeated");
  assert(out.includes("no verified text-only mode") && out.includes("Hireframe cannot run it yet"), "unsupported agent is explained, not offered");
  assert(out.includes("Paid API: never used automatically"), "paid API labelled");
  assert(out.includes("8 older result(s)"), "diagnostics are explained");
  assert(out.includes("OpenCode + Tailscale") && out.includes("Lemonade Qwen") && out.includes("Qwen4-35B-A3B-Loom") && out.includes("lemonade-share.gaur-aeolian.ts.net"), "remote card");
  assert(out.includes("Tools denied".toLowerCase()) || out.includes("tools denied"), "local agent keeps tools denied");
  assert(out.includes("Not measured yet"), "remote model starts unmeasured, not Ready");
  assert(out.includes("Confirm you use your subscription"), "billing confirmation asked");
  assert(!/data-act="st-pv-install-go"/.test(out), "no install without consent");
  // install needs a consent step that shows the command
  P.handleAction("st-pv-install", { dataset: { id: "gemini_cli" } });
  out = P.render({ providers: [] }, "");
  assert(out.includes("npm install -g --prefix /t pkg") && out.includes("No administrator rights"), "consent shows command and limits");
  P.handleAction("st-pv-install-go", { dataset: { id: "gemini_cli" } });
  assert(calls.some((c) => c[0] === "provider-setup/install" && c[1].consent === true && c[1].provider === "gemini_cli"));
  // uninstall needs its own consent
  P.handleAction("st-pv-uninstall", { dataset: { id: "claude" } });
  P.handleAction("st-pv-uninstall-go", { dataset: { id: "claude" } });
  assert(calls.some((c) => c[0] === "provider-setup/uninstall" && c[1].consent === true));
  // measuring the remote model asks first and sends confirm
  P.handleAction("st-pv-remote-ask", { dataset: { id: "lemonade" } });
  assert(P.render({ providers: [] }, "").includes("Measure now"));
  P.handleAction("st-pv-remote-go", { dataset: { id: "lemonade", model: "Qwen4-35B-A3B-Loom" } });
  assert(calls.some((c) => c[0] === "remote-ai/test" && c[1].confirm === true && c[1].provider_id === "lemonade"));
  P.handleAction("st-pv-apply", { dataset: {} });
  assert(calls.some((c) => c[0] === "free-starter/apply" && c[1].confirm === true));
  console.log("providers panel ok");
})().catch((e) => { console.error(e); process.exit(1); });
