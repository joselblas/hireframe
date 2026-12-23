#!/usr/bin/env node
"use strict";
// Renders the engine panel from fixture API payloads and checks what the person would see.
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const src = fs.readFileSync(path.join(__dirname, "..", "app", "engine.js"), "utf8");
function boot(status, review, lang) {
  const calls = [];
  const win = {
    HireframeCtx: {
      lang: lang || "en", hasToken: () => true, render: () => {}, toast: () => {},
      srvApi: (p, o) => { calls.push([p, o && o.body]); const body = p === "engine/status" ? status : p === "review" ? { items: review } : { ok: true };
        return Promise.resolve({ json: () => Promise.resolve(body) }); },
    },
  };
  win.window = win;
  vm.runInNewContext(src, { window: win, document: { getElementById: () => null }, setTimeout: () => 0, clearTimeout: () => {}, console, Promise });
  return { E: win.HireframeEngine, calls };
}
const funnel = { discovered: 12, evaluated: 9, shortlisted: 3, prepared: 3, ready_for_review: 2, manual_handoff: 1, rejected: 9, reviewed: 0, submitted: 0 };
const run = { id: "r1", status: "completed", outcome: "completed_with_warnings", trigger: "scheduled", created_at: "2026-12-20 08:30:01", funnel,
  progress: { done: 7, total: 7, current: "", stages: {} }, warnings: ["source Walled: login wall"], sources: [{ name: "Walled", status: "blocked" }],
  shortlist: [{ company: "Acme", role: "Designer", score: 4.5, source: "feed", gate_result: "pass" }], cvs: [{ company: "Acme", role: "Designer", ok: false, error: "fact check failed" }],
  rejected: [{ company: "Bad", role: "Eng", reason: "fail: title outside your targets" }] };
const status = { state: "needs_attention", current: null, last_run: run, resumable_run_id: "r0", next_run: "2026-12-21 08:30",
  schedule: { active: true, backend: "launchd", confirmed_by: "launchctl print", next_run: "2026-12-21 08:30", next_run_source: "computed", workspace: "/dev/ws", log_path: "/dev/ws/logs/daily.log", diagnostics: [], installed: true, enabled: true, time: "08:30", frequency: "daily" } };
const item = { id: "rv-1", status: "ready_for_review", company: "Acme", role: "Designer", url: "https://x.example/a", cv: "cv/a.docx",
  filled: [{ field: "Email", source: "profile.email" }], needs_you: [{ field: "Phone", reason: "no verified phone" }], left_blank: [], handoff: "" };

(async () => {
  const { E, calls } = boot(status, [item]);
  E.card(); await new Promise((r) => setImmediate(r)); await new Promise((r) => setImmediate(r));
  let h = E.card();
  assert(h.includes("Needs attention"), "state tag");
  assert(h.includes("never submits an application"), "approval boundary is stated");
  assert(h.includes(">12<") && h.includes("Discovered") && h.includes("Submitted by you"), "funnel counts");
  assert(h.includes("completed with warnings") && h.includes("login wall"), "partial success shown, not hidden");
  assert(h.includes("Resume interrupted run"), "resume action when a run is resumable");
  assert(h.includes("fail: title outside your targets"), "rejection reason shown");
  assert(h.includes("fact check failed"), "CV failure shown");
  assert(h.includes("2026-12-21 08:30") && h.includes("computed"), "next run and its source");
  assert(h.includes("Phone") && h.includes("no verified phone"), "fields that need the person, with reason");
  assert(!h.includes('data-do="mark_submitted"'), "no 'I submitted it' before approval");
  // approval is two clicks: first only asks for confirmation, nothing is sent
  const el = { dataset: { do: "approve", id: "rv-1" } };
  const before = calls.length;
  assert(E.handleAction("eng-review", el));
  assert.strictEqual(calls.filter((c) => /^review\/.+\/approve/.test(c[0])).length, 0, "first click must not approve");
  assert(E.card().includes("Confirm: Approve"));
  E.handleAction("eng-review", el);
  const ap = calls.filter((c) => /^review\/rv-1\/approve/.test(c[0]));
  assert.strictEqual(ap.length, 1, "second click approves");
  assert.deepStrictEqual(JSON.parse(ap[0][1]), { actor: "user", confirm: true });
  // schedule card shows what the OS confirmed
  const sc = E.scheduleCard();
  assert(sc.includes("Active, confirmed") && sc.includes("launchctl print") && sc.includes("/dev/ws/logs/daily.log"));
  // inactive schedule is never shown as active
  const off = boot(Object.assign({}, status, { schedule: Object.assign({}, status.schedule, { active: false, enabled: true, diagnostics: ["Saved as enabled, but the operating system does not confirm it."] }) }), []);
  off.E.card(); await new Promise((r) => setImmediate(r)); await new Promise((r) => setImmediate(r));
  const offHtml = off.E.scheduleCard();
  assert(offHtml.includes("Not active") && !offHtml.includes("Active, confirmed") && offHtml.includes("does not confirm"));
  assert(off.E.card().includes("not scheduled"));
  // Spanish
  const es = boot(status, [item], "es");
  es.E.card(); await new Promise((r) => setImmediate(r)); await new Promise((r) => setImmediate(r));
  assert(es.E.card().includes("Motor diario") && es.E.card().includes("Nunca envía"));
  // actionCentreCard renders discovered shortlist + Prepare & fill, and eng-prepare-opp posts async:true
  const statusWithUrl = Object.assign({}, status, {
    last_run: Object.assign({}, run, {
      shortlist: [{ company: "Acme", role: "Designer", score: 4.5, source: "feed", gate_result: "pass", url: "https://x.example/apply" }],
    }),
  });
  const ac = boot(statusWithUrl, [item]);
  ac.E.actionCentreCard(); await new Promise((r) => setImmediate(r)); await new Promise((r) => setImmediate(r));
  ac.E.setProvider("codex");
  const acHtml = ac.E.actionCentreCard();
  assert(acHtml.includes("Discovered &amp; worth applying") && acHtml.includes("engPrepProvider") && acHtml.includes('value="codex" selected') && acHtml.includes("eng-prepare-opp") && acHtml.includes("Prepare &amp; fill"), "Dashboard actionCentreCard renders Prepare & fill and persists provider");
  assert(acHtml.includes("Ready for your review") && acHtml.includes("eng-open-browser"), "Dashboard actionCentreCard renders Review and send");
  assert(ac.E.handleAction("eng-prepare-opp", { dataset: { idx: "0", company: "Acme", role: "Designer", url: "https://x.example/apply" } }));
  const prepCalls = ac.calls.filter((c) => c[0] === "opportunities/prepare-full-application");
  assert.strictEqual(prepCalls.length, 1, "eng-prepare-opp calls prepare-full-application");
  assert.strictEqual(JSON.parse(prepCalls[0][1]).async, true, "eng-prepare-opp sends async:true");
  console.log("PASS: engine panel (12 checks)");
})().catch((e) => { console.error(e); process.exit(1); });
