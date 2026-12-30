#!/usr/bin/env node
"use strict";
// Home: what a turn renders, and that the office only shows work that happened.
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const read = (f) => fs.readFileSync(path.join(__dirname, "..", "app", f), "utf8");

const timers = [];
const win = { addEventListener() {}, matchMedia: () => ({ matches: false }) };
win.window = win;
const doc = { getElementById: () => null, querySelector: () => null, querySelectorAll: () => [], addEventListener() {}, createElement: () => ({ setAttribute() {}, querySelectorAll: () => [] }), body: {} };
const box = { window: win, globalThis: win, document: doc, location: { hash: "#home" }, localStorage: { getItem: () => null, setItem() {} }, navigator: { platform: "Mac" }, setTimeout: (f) => timers.push(f), clearTimeout() {}, setInterval() {}, console, Promise, Date };
["reception.js", "office.js", "home.js"].forEach((f) => vm.runInNewContext(read(f), box, { filename: f }));
const H = win.HireframeHome, O = win.HireframeOffice;
H.setContext({ lang: "en", hasServer: true, srvApi: () => Promise.resolve({ json: () => ({}) }) });

// 1. a dropped CV is a CV, a tracker is not
["cv.pdf", "CV.DOCX", "notes.txt"].forEach((n) => assert(H.isCv(n), n));
["tracker.csv", "photo.png", ""].forEach((n) => assert(!H.isCv(n), n));

// 2. text from a person, a CV or a job ad is always escaped
const evil = '<img src=x onerror="1">';
let h = H._turnHtml({ id: "t1", who: "nora", text: evil });
assert(!h.includes("<img src=x"), "turn text is escaped");
h = H._planHtml({ id: "p1", status: "waiting_user", headline: evil, request: "x", steps: [
  { id: "s1", agent_id: "reception", workflow_or_recipe: "present_review", status: "completed", result: { review: [{ company: evil, role: "Nurse", cv: { ok: true, path: "cv/a.md" } }] } }],
  decisions_needed: [{ type: "continue_by_hand", company: evil, role: "Nurse", url: "https://jobs.example/a" }] });
assert(!h.includes("<img src=x"), "plan text is escaped");

// 3. when the form could not be filled, the CV is still one press away, and nothing offers to submit
assert(h.includes('data-act="home-cv"') && h.includes('data-path="cv/a.md"') && h.includes("Open page"));
assert(!/data-act="[^"]*submit/.test(h), "Home never offers to submit");

// 4. the office replays steps that ran between two polls, but not the ones with nothing to do
const step = (id, agent, wf, status, result) => ({ id, agent_id: agent, workflow_or_recipe: wf, status, result, title: { en: wf } });
O.notePlan({ id: "p9", status: "running", steps: [step("a", "scout", "verify_details", "pending"), step("b", "milo", "generate_cvs", "pending")] });
O.notePlan({ id: "p9", status: "completed", steps: [step("a", "scout", "verify_details", "completed", { items: [{ company: "Acme" }] }), step("b", "milo", "generate_cvs", "completed", { items: [] })] });
const shown = [];
for (let i = 0; i < 5; i++) {
  const st = O.states({ state: { lang: "en", tasks: [], rows: [] }, tl: (k) => k, esc: String }) || {};
  Object.keys(st).forEach((k) => { if (st[k] && st[k].status === "working") shown.push(k); });
  if (timers.length) timers.shift()();
}
assert(shown.includes("scout"), "Scout's finished check is shown");
assert(!shown.includes("milo"), "Milo built nothing, so Milo is not shown working");
console.log("home ok");
