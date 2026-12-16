#!/usr/bin/env node
"use strict";

const assert = require("assert");
const fs = require("fs");
const path = require("path");

const REPO = path.resolve(__dirname, "..");
const E = require(path.join(REPO, "app", "eligibility.js"));

const appJs = fs.readFileSync(path.join(REPO, "app", "app.js"), "utf8");
const indexHtml = fs.readFileSync(path.join(REPO, "app", "index.html"), "utf8");
const settingsJs = fs.readFileSync(path.join(REPO, "app", "settings.js"), "utf8");
const recipesJs = fs.readFileSync(path.join(REPO, "app", "recipes.js"), "utf8");

let passed = 0;
function test(name, fn) {
  fn();
  passed++;
  console.log("PASS:", name);
}

// 1. Legacy Dream Watch and never_apply exclusions
test("1. Legacy Dream Watch and never_apply exclusions (including NN/g fuzzy match)", () => {
  const legacyRow = { company: "NN/g", source: "dream:nng", notes: "dream watch auto", dream: true, status: "logged" };
  const nngApplied = { company: "Nielsen Norman Group (NN/G)", source: "linkedin", gate_result: "pass", status: "applied", date_applied: "2026-12-09", dream: true };
  const neverList = ["NN/g"];

  assert.strictEqual(E.isLegacyDreamWatchRow(legacyRow), true);
  assert.strictEqual(E.isNeverApply(nngApplied, neverList), true);
  assert.strictEqual(E.isEligibleForDreamFilter(legacyRow, neverList), false);
  assert.strictEqual(E.isEligibleForDreamFilter(nngApplied, neverList), false);
  assert.strictEqual(E.isEligibleForOpportunities(legacyRow, { neverApply: neverList }), false);
  assert.strictEqual(E.isEligibleForOpportunities(nngApplied, { neverApply: neverList }), false);

  const validDream = { company: "Fernwood Studio", source: "ashby", gate_result: "pass", status: "shortlisted", dream: true };
  assert.strictEqual(E.isEligibleForDreamFilter(validDream, neverList), true);
});

// 2. Closed and ineligible statuses
test("2. Closed and ineligible statuses excluded from active opportunities", () => {
  for (const st of ["closed", "expired", "withdrawn", "skipped", "not eligible", "gated", "rejected"]) {
    const r = { company: "Acme", role: "Designer", status: st, gate_result: "pass" };
    assert.strictEqual(E.isClosedOrIneligible(r), true, st);
    assert.strictEqual(E.isEligibleForOpportunities(r, { showClosed: false }), false, st);
  }
  const failGate = { company: "Acme", role: "Designer", status: "logged", gate_result: "fail:geo" };
  assert.strictEqual(E.isClosedOrIneligible(failGate), true);
});

// 3. Applied records with populated date_applied
test("3. Applied records with populated date_applied", () => {
  const r = { company: "Northwind", role: "Product Designer", status: "logged", date_applied: "2026-12-01" };
  assert.strictEqual(E.isAppliedRecord(r), true);
});

// 4. in conversation, interview, and offer states
test("4. in conversation, interview, and offer states count as applied", () => {
  for (const st of ["in conversation", "in conversation (at risk)", "interview", "screen", "offer"]) {
    const r = { company: "Beta", role: "Staff Designer", status: st };
    assert.strictEqual(E.isAppliedRecord(r), true, st);
  }
});

// 5. No Prepare application CTA for already-applied opportunities
test("5. Already-applied opportunities never receive Prepare application CTA", () => {
  const applied = { company: "Northwind", role: "Designer", status: "applied", date_applied: "2026-12-01" };
  const inConv = { company: "Beta", role: "Lead", status: "in conversation (at risk)", stateKey: "interview" };
  const fresh = { company: "Cedar", role: "Systems Designer", status: "shortlisted", gate_result: "pass" };

  assert.notStrictEqual(E.primaryActionForOpportunity(applied, "en").act, "opp-prepare");
  assert.strictEqual(E.primaryActionForOpportunity(applied, "en").act, "board-followup");
  assert.strictEqual(E.primaryActionForOpportunity(inConv, "en").act, "board-interview");
  assert.strictEqual(E.primaryActionForOpportunity(fresh, "en").act, "opp-prepare");
});

// 6. Dream Jobs remain distinct from ordinary opportunities
test("6. Dream Jobs tab and dreamsStrip are wired in Opportunities", () => {
  assert.ok(appJs.includes('data-act="opp-tab" data-tab="dreams"'));
  assert.ok(appJs.includes('if (tab === "dreams") {\n      return tabBar + \'<div class="grid12">\' + dreamsStrip() + \'</div>\';'));
});

// 7. Portfolio case-study selector excludes prohibited NNG / legacy Dream Watch / closed / applied
test("7. Portfolio case-study selector excludes NNG, legacy Dream Watch, closed, and applied rows", () => {
  const neverList = ["NN/g"];
  const legacy = { company: "NN/g", source: "dream:nng", notes: "dream watch", status: "shortlisted" };
  const nng = { company: "Nielsen Norman Group (NN/G)", status: "shortlisted" };
  const applied = { company: "Valid Co", status: "applied", date_applied: "2026-12-01" };
  const notElig = { company: "Other Co", status: "not eligible" };
  const ok = { company: "Cedar Co", status: "shortlisted", gate_result: "pass" };

  assert.strictEqual(E.isEligibleForCraftSelector(legacy, { neverApply: neverList }), false);
  assert.strictEqual(E.isEligibleForCraftSelector(nng, { neverApply: neverList }), false);
  assert.strictEqual(E.isEligibleForCraftSelector(applied, { neverApply: neverList }), false);
  assert.strictEqual(E.isEligibleForCraftSelector(notElig, { neverApply: neverList }), false);
  assert.strictEqual(E.isEligibleForCraftSelector(ok, { neverApply: neverList }), true);
});

// 8. Recipe opportunity selector applies correct eligibility policy
test("8. Recipe opportunity selector applies pre- vs post-application policy", () => {
  const neverList = ["NN/g"];
  const nng = { company: "Nielsen Norman Group (NN/G)", role: "UX", status: "applied" };
  const applied = { company: "Northwind", role: "UX", status: "applied", date_applied: "2026-12-01" };
  const fresh = { company: "Cedar", role: "UX", status: "shortlisted", gate_result: "pass" };

  assert.strictEqual(E.isEligibleForRecipeSelector(nng, "prepare_interview_brief", { neverApply: neverList }), false);
  assert.strictEqual(E.isEligibleForRecipeSelector(applied, "prepare_application", { neverApply: neverList }), false);
  assert.strictEqual(E.isEligibleForRecipeSelector(applied, "draft_followup", { neverApply: neverList }), true);
  assert.strictEqual(E.isEligibleForRecipeSelector(fresh, "prepare_application", { neverApply: neverList }), true);
  assert.ok(recipesJs.includes("isEligibleForRecipeSelector"));
});

// 9. Activity & Proposals renders pending proposals
test("9. Activity & Proposals renders viewInbox on Proposed Updates tab", () => {
  assert.ok(appJs.includes('data-act="act-tab" data-tab="proposals"'));
  assert.ok(appJs.includes('if (tab === "proposals") {\n      return tabBar + viewInbox();'));
});

// 10. Philosophy appears on Dashboard when enabled
test("10. Philosophy appears on Dashboard when enabled", () => {
  const dashIdx = appJs.indexOf("function viewDashboard()");
  const endIdx = appJs.indexOf("function viewOverview()");
  const dashBody = appJs.slice(dashIdx, endIdx);
  assert.ok(dashBody.includes("HireframePhilosophy.render"));
  assert.ok(dashBody.includes('persCard("top")'));
});

// 11. Steady is reachable through main navigation
test("11. Steady is present in main NAV", () => {
  const navMatch = appJs.match(/var NAV = \[[\s\S]*?\];/);
  assert.ok(navMatch && navMatch[0].includes('"steady"'));
});

// 12. Sidebar no longer displays Your folder
test("12. Sidebar in index.html no longer contains id=\"folder\"", () => {
  const asideMatch = indexHtml.match(/<aside class="side"[\s\S]*?<\/aside>/);
  assert.ok(asideMatch);
  assert.strictEqual(asideMatch[0].includes('id="folder"'), false);
});

// 13. Settings remains accessible in separated bottom area and hosts folder
test("13. Settings is in #sideUtil and Settings -> General hosts #settingsFolderHost", () => {
  assert.ok(indexHtml.includes('id="sideUtil"'));
  assert.ok(appJs.includes('var su = $("#sideUtil");'));
  assert.ok(appJs.includes('href="#settings"'));
  assert.ok(settingsJs.includes('id="settingsFolderHost"'));
});

// 14. Dream Jobs tab counter deduplicates companies across tracker.csv and dreams.csv
test("14. resolveDreamItems deduplicates shared companies and excludes never_apply/legacy", () => {
  const neverList = ["NN/g"];
  const rows = [
    { company: "Fernwood Studio", role: "Staff Designer", dream: true, source: "greenhouse", notes: "Aspirational" },
    { company: "NN/g", role: "Researcher", dream: true, source: "dream:nng", notes: "dream watch auto" },
    { company: "Nielsen Norman Group (NN/G)", role: "UX", dream: true, source: "linkedin", notes: "Applied" }
  ];
  const dreams = [
    { company: "Fernwood Studio", careers_url: "https://fernwood.example/careers", news_url: "", why: "Craft" },
    { company: "NN/g", careers_url: "https://nng.example/careers", news_url: "", why: "Excluded" }
  ];

  // Same company in both sources + excluded/legacy records -> uniqueCount === 1
  const r1 = E.resolveDreamItems(rows, dreams, neverList);
  assert.strictEqual(r1.uniqueCount, 1);
  assert.strictEqual(r1.dreamRows.length, 1);
  assert.strictEqual(r1.watchCos.length, 0);
  assert.strictEqual(r1.legacySkipped, 1);

  // Two genuinely different eligible companies -> uniqueCount === 2
  const r2 = E.resolveDreamItems(rows, dreams.concat([{ company: "Cedar Labs", careers_url: "https://cedar.example", news_url: "", why: "Systems" }]), neverList);
  assert.strictEqual(r2.uniqueCount, 2);
  assert.strictEqual(r2.watchCos.length, 1);

  // Both viewOpportunities() and dreamsStrip() use resolveDreamItems
  assert.ok(appJs.includes("HireframeEligibility.resolveDreamItems(state.rows, state.dreams, na).uniqueCount"));
  assert.ok(appJs.includes("HireframeEligibility.resolveDreamItems(state.rows, state.dreams, na)"));
});

// 15. Cumulative historical milestones survive rejection, withdrawal, and no-response
test("15. Historical milestones survive rejection, withdrawal, and no-response", () => {
  const rowIntRej = { company: "Northstar", role: "Lead", status: "interview", outcome: "interview", date_applied: "2026-11-01", date_outcome: "2026-11-10" };
  E.latchMilestones(rowIntRej, "2026-11-10");
  rowIntRej.status = "closed";
  rowIntRej.outcome = "rejected";
  rowIntRej.date_outcome = "2026-11-20";
  assert.strictEqual(E.reachedInterview(rowIntRej), true);
  assert.strictEqual(E.reachedResponse(rowIntRej), true);
  assert.strictEqual(E.reachedOffer(rowIntRej), false);
  assert.strictEqual(rowIntRej.date_interview, "2026-11-10");

  const rowIntWithdrawn = Object.assign({}, rowIntRej, { outcome: "withdrawn" });
  assert.strictEqual(E.reachedInterview(rowIntWithdrawn), true);
  assert.strictEqual(E.reachedResponse(rowIntWithdrawn), true);

  const rowIntSilent = Object.assign({}, rowIntRej, { status: "applied", outcome: "no-response", date_outcome: "" });
  assert.strictEqual(E.reachedInterview(rowIntSilent), true);
  assert.strictEqual(E.reachedResponse(rowIntSilent), true);

  const rowOfferWithdrawn = { company: "Harbor", role: "Staff", status: "offer", outcome: "offer", date_applied: "2026-11-01", date_outcome: "2026-11-25" };
  E.latchMilestones(rowOfferWithdrawn, "2026-11-25");
  rowOfferWithdrawn.status = "closed";
  rowOfferWithdrawn.outcome = "withdrawn";
  assert.strictEqual(E.reachedOffer(rowOfferWithdrawn), true);
  assert.strictEqual(E.reachedInterview(rowOfferWithdrawn), true);
  assert.strictEqual(E.reachedResponse(rowOfferWithdrawn), true);
});

// 16. Inbound interview counted in interviews/responses without counting as sent application
test("16. Inbound interview counts as interview & response but NOT as sent application", () => {
  const inboundKnown = {
    company: "Inbound Co A", role: "UX Designer", status: "closed", outcome: "rejected",
    date_applied: "", date_outcome: "2026-12-15",
    reached_response: "1", date_responded: "2026-11-23",
    reached_interview: "1", date_interview: "2026-12-08"
  };
  const inboundUnknownDate = {
    company: "Inbound Co B", role: "Senior Designer", status: "closed", outcome: "rejected",
    date_applied: "", date_outcome: "2026-10-21",
    reached_response: "1", date_responded: "",
    reached_interview: "1", date_interview: ""
  };
  const inboundRespOnly = {
    company: "Inbound Co C", role: "Freelance", status: "applied", outcome: "no-response",
    date_applied: "2026-11-20", date_outcome: "2026-12-15",
    reached_response: "1", date_responded: "2026-11-20",
    reached_interview: "", date_interview: ""
  };
  const falsePositive = {
    company: "FalsePos Co", role: "Director", status: "closed", outcome: "rejected",
    date_applied: "2026-08-21", date_outcome: "2026-09-01",
    reached_response: "", date_responded: "",
    reached_interview: "", date_interview: ""
  };

  assert.strictEqual(E.isAppliedRecord(inboundKnown), false);
  assert.strictEqual(E.isInboundOpportunity(inboundKnown), true);
  assert.strictEqual(E.reachedInterview(inboundKnown), true);
  assert.strictEqual(E.reachedResponse(inboundKnown), true);

  assert.strictEqual(E.isAppliedRecord(inboundUnknownDate), false);
  assert.strictEqual(E.isInboundOpportunity(inboundUnknownDate), true);
  assert.strictEqual(E.reachedInterview(inboundUnknownDate), true);

  assert.strictEqual(E.isAppliedRecord(inboundRespOnly), true);
  assert.strictEqual(E.reachedResponse(inboundRespOnly), true);
  assert.strictEqual(E.reachedInterview(inboundRespOnly), false);

  assert.strictEqual(E.isAppliedRecord(falsePositive), true);
  assert.strictEqual(E.reachedInterview(falsePositive), false);
  assert.strictEqual(E.reachedResponse(falsePositive), true); // rejected is a non-empty outcome
});

// 17. Editor milestone inputs & manual correction wiring
test("17. Editor exposes milestone fields and manual correction does not auto-relatch unchecked flags", () => {
  for (const col of E.MILESTONE_COLS) {
    assert.ok(indexHtml.includes(`name="${col}"`), `Missing ${col} in index.html`);
  }
  assert.ok(appJs.includes("reachedResponse") && appJs.includes("reachedInterview") && appJs.includes("reachedOffer"));
  assert.ok(appJs.includes("nextSt !== prevSt || nextOut !== prevOut"));
});

// 18. Dashboard metric semantics: bottleneck uses sent-only rate & funnel uses explicit sent + inbound denominator
test("18. Dashboard metric semantics use consistent denominators and proper singular/plural grammar", () => {
  assert.ok(appJs.includes("nRespApp / nApp < 0.15"));
  assert.ok(appJs.includes('nRespApp + "/" + nApp'));
  assert.ok(!appJs.includes("nResp / nApp < 0.15"));
  assert.ok(appJs.includes('"of sent + inbound"'));
  assert.ok(appJs.includes("Includes 1 inbound opportunity in Responses/Interviews"));
});

console.log(`\nALL ${passed} FRONTEND CONTINUITY TESTS PASSED.`);
