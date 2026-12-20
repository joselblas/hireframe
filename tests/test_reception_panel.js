#!/usr/bin/env node
"use strict";
// Renders Nora's plan from fixture payloads and checks what the person would see.
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const src = fs.readFileSync(path.join(__dirname, "..", "app", "reception.js"), "utf8");
function boot(lang, srvApi) {
  const win = { HireframeCtx: {} };
  win.window = win;
  vm.runInNewContext(src, { window: win, globalThis: win, document: { getElementById: () => null, querySelectorAll: () => [] }, setTimeout: () => 0, clearTimeout: () => {}, console, Promise }, {});
  const R = win.HireframeReception;
  R.ensureLoaded({ lang: lang || "en", hasServer: true, srvApi: srvApi || (() => Promise.resolve({ json: () => Promise.resolve({}) })), toast: () => {}, onRefresh: () => {}, onViewUpdate: () => {} });
  return R;
}
const count = (h, s) => h.split(s).length - 1;
const Q = "Which position should I adapt your CV to? Paste the link or text, or name a company from your tracker.";

// 1. clarification: the question appears exactly once
let R = boot("en");
let h = R.renderPlan({ id: "p1", request: "Adapt my CV to this position", status: "clarification_needed", clarification_needed: true, clarification_question: Q,
  consolidated_summary: Q, steps: [], warnings: [], decisions_needed: [], intent: { source: "fallback" }, understanding: "I understand you want me to: review and adapt your CV." });
assert.strictEqual(count(h, Q), 1, "clarification must not be duplicated");
assert(h.includes("I understand you want me to"), "what Nora understood is shown");
assert(h.includes("offline interpreter"), "the interpreter used is stated");
assert(h.includes("Needs one answer"), "state label");

// 2. a run with every state distinguishable, results and the approval boundary
const plan = { id: "p2", request: "Apply to the 3 top opportunities.", status: "waiting_user", warnings: ["Hireframe never submits applications or sends messages."],
  understanding: "I understand you want me to: prepare applications for the 3 strongest opportunities in your tracker, stopping before Submit.",
  intent: { source: "model", provider: "Local Llama" }, decisions_needed: [{ type: "review_application", company: "Acme", role: "Designer", message: "Acme, Designer: review the prepared application. Nothing was submitted.", open_questions: ["Salary expectation: needs your answer"] }],
  consolidated_summary: "Scout: Selected 3 of 3",
  steps: [
    { id: "step-1", agent_id: "scout", agent_name: "Scout", title: { en: "Rank the real opportunities" }, status: "completed", depends_on: [], execution_mode: "deterministic", provider_name: "none", workflow_or_recipe: "rank_opportunities", enabled: true,
      result: { summary: "Selected 3 of 3 requested opportunities from your tracker (3 eligible).", selection: [{ company: "Acme", role: "Designer", score: 4.6, reasons: ["score 4.6 is at or above your threshold 3.5"], uncertainties: ["salary not stated"] }] } },
    { id: "step-2", agent_id: "milo", agent_name: "Milo", title: { en: "Fill forms" }, status: "unavailable", reason: "Browser unavailable (playwright missing)", depends_on: ["step-1"], execution_mode: "deterministic", provider_name: "none", workflow_or_recipe: "prepare_forms", enabled: false },
    { id: "step-3", agent_id: "iris", agent_name: "Iris", title: { en: "Record" }, status: "blocked", error: "Not run: step-2 ended as unavailable.", depends_on: ["step-1"], execution_mode: "deterministic", provider_name: "none", workflow_or_recipe: "record_state", enabled: true },
    { id: "step-4", agent_id: "reception", agent_name: "Nora", title: { en: "Present" }, status: "waiting_approval", depends_on: ["step-3"], execution_mode: "deterministic", provider_name: "none", workflow_or_recipe: "present_review", enabled: true,
      result: { summary: "3 application(s) ready for your review of 3 selected; nothing was submitted.", review: [{ company: "Acme", role: "Designer", state: "ready_for_review", cv: { path: "cv/acme.pdf" }, form: { filled: 1, needs_you: 1, left_blank: 0 }, open_questions: ["Salary expectation: needs your answer"] }] } },
  ] };
h = R.renderPlan(plan);
for (const needle of ["Local Llama", "Done", "Unavailable", "Blocked", "Waiting for you", "cv/acme.pdf", "Salary expectation", "Not submitted. Submitting is your action.", "never submits", "salary not stated"]) {
  assert(h.includes(needle), "missing: " + needle);
}
assert(!/Submit application|click submit/i.test(h.replace("never submits", "")), "UI never offers a submit action");
assert.strictEqual(count(h, "Nothing was submitted."), 1, "decision text appears once");

// 3. Spanish
R = boot("es");
h = R.renderPlan(Object.assign({}, plan, { understanding: "Entiendo que quieres: preparar las candidaturas." }));
assert(h.includes("Esperando por ti") && h.includes("No disponible") && h.includes("Bloqueado") && h.includes("No enviada"), "Spanish labels");

// 4. one request at a time: Enter plus click must not send twice
let sent = 0;
R = boot("en", (p) => { if (p === "reception/ask") sent++; return new Promise(() => {}); });
R.ask("Apply to the 3 top opportunities"); R.ask("Apply to the 3 top opportunities");
assert.strictEqual(sent, 1, "double submit is ignored while a request is in flight");

// 5. continuity: a follow-up carries the active plan id
let body = null;
R = boot("en", (p, o) => { if (p === "reception/ask") body = JSON.parse(o.body); return Promise.resolve({ json: () => Promise.resolve({ ok: true, plan: Object.assign({}, plan, { id: "p3" }) }) }); });
R._state.plans = [plan]; R._state.activePlanId = "p2";
R.ask("compare those three");
assert.strictEqual(body.context.parent_plan_id, "p2");
assert.strictEqual(body.auto_execute, true, "complex requests start without asking");
R = boot("en", (p, o) => { if (p === "reception/ask") body = JSON.parse(o.body); return new Promise(() => {}); });
R.handleAction("rec-plan-first", { checked: true });
R.ask("Apply to the 3 top opportunities");
assert.strictEqual(body.auto_execute, false, "plan-first mode does not start the work");

// 6. suggestions are examples, not limits
h = boot("en").render();
assert(h.includes("Examples, not limits"), "chips are framed as examples");
console.log("reception panel: all checks passed");
