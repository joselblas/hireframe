#!/usr/bin/env node
"use strict";

const assert = require("assert");
const fs = require("fs");
const path = require("path");

const REPO = path.resolve(__dirname, "..");
const E = require(path.join(REPO, "app", "eligibility.js"));
const appJs = fs.readFileSync(path.join(REPO, "app", "app.js"), "utf8");

let passed = 0;
function test(name, fn) {
  fn();
  passed++;
  console.log("PASS:", name);
}

test("1. New job, no application -> appears in Opportunities, not Pipeline", () => {
  const rows = [
    { company: "Cedar Labs", role: "Staff Product Designer", status: "found", gate_result: "pass", url: "https://cedar.example/jobs/1" }
  ];
  const p = E.partitionOpportunities(rows, {});
  assert.strictEqual(p.opportunities.length, 1);
  assert.strictEqual(p.pipeline.length, 0);
  assert.strictEqual(E.isEligibleForOpportunities(rows[0], { allRows: rows }), true);
  assert.strictEqual(E.primaryActionForOpportunity(rows[0], "en").act, "opp-prepare");
});

test("2. Job already submitted -> does not appear in New / To review", () => {
  const rows = [
    { company: "Northwind", role: "Product Designer", status: "submitted", gate_result: "pass", date_applied: "2026-12-10" }
  ];
  const p = E.partitionOpportunities(rows, {});
  assert.strictEqual(p.opportunities.length, 0);
  assert.strictEqual(p.pipeline.length, 1);
  assert.strictEqual(E.isEligibleForOpportunities(rows[0], { allRows: rows }), false);
});

test("3. Nielsen Norman Group (applied 8 days ago, waiting) -> Pipeline, not Opportunities", () => {
  const nng = {
    company: "Nielsen Norman Group",
    role: "Senior Experience Designer (EU)",
    status: "applied",
    date_applied: "2026-12-09",
    gate_result: "pass",
    url: "https://www.nngroup.com/careers/senior-experience-designer-eu/?utm_source=linkedin"
  };
  const rows = [nng];
  const p = E.partitionOpportunities(rows, {});
  assert.strictEqual(p.opportunities.length, 0);
  assert.strictEqual(p.pipeline.length, 1);
  assert.strictEqual(p.pipeline[0], nng);
  assert.strictEqual(E.isEligibleForOpportunities(nng, { allRows: rows }), false);
});

test("4. Submitted job with follow-up due -> follow-up action remains available", () => {
  const staleApplied = {
    company: "Harbor Systems",
    role: "Design Lead",
    status: "waiting",
    date_applied: "2026-11-15",
    gate_result: "pass"
  };
  const p = E.partitionOpportunities([staleApplied], {});
  assert.strictEqual(p.pipeline.length, 1);
  assert.strictEqual(p.opportunities.length, 0);
  assert.strictEqual(E.primaryActionForOpportunity(staleApplied, "en").act, "board-followup");
});

test("5. Job with interview in progress -> remains in Pipeline with interview action", () => {
  const interviewRow = {
    company: "Lumen Ledger",
    role: "Senior Product Designer",
    status: "interview",
    outcome: "interview",
    date_applied: "2026-12-01",
    gate_result: "pass"
  };
  const p = E.partitionOpportunities([interviewRow], {});
  assert.strictEqual(p.pipeline.length, 1);
  assert.strictEqual(p.opportunities.length, 0);
  assert.strictEqual(E.primaryActionForOpportunity(interviewRow, "en").act, "board-interview");
});

test("6. Rejected or withdrawn job -> remains in Closed, milestones preserved", () => {
  const rej = {
    company: "Alder & Finch",
    role: "Design Systems Lead",
    status: "applied",
    outcome: "rejected",
    date_applied: "2026-11-01",
    date_outcome: "2026-11-20",
    reached_interview: "1",
    date_interview: "2026-11-10"
  };
  const wd = {
    company: "Vantage Row",
    role: "Head of Design",
    status: "withdrawn",
    outcome: "withdrawn",
    date_applied: "2026-11-05"
  };
  const p = E.partitionOpportunities([rej, wd], {});
  assert.strictEqual(p.opportunities.length, 0);
  assert.strictEqual(p.pipeline.length, 0);
  assert.strictEqual(p.closed.length, 2);
  assert.strictEqual(E.reachedInterview(rej), true);
  assert.strictEqual(E.primaryActionForOpportunity(rej, "en").act, "opp-view-tracker");
});

test("7. Dream not yet applied to -> remains in Dreams, excluded from New / To review", () => {
  const dreamRow = {
    company: "Fernwood Studio",
    role: "Staff Designer",
    status: "shortlisted",
    gate_result: "pass",
    dream: true,
    dream_why: "Craft culture"
  };
  const dreams = [{ company: "Fernwood Studio", careers_url: "https://fernwood.example/careers", news_url: "", why: "Craft culture" }];
  const p = E.partitionOpportunities([dreamRow], { dreams });
  assert.strictEqual(p.opportunities.length, 0);
  assert.strictEqual(p.dreamUnapplied.length, 1);
  assert.strictEqual(p.dreams.uniqueCount, 1);
  assert.strictEqual(p.dreams.dreamRows.length, 1);
  assert.strictEqual(p.dreams.watchCos.length, 0);
});

test("8. Same job discovered from multiple sources after application -> does not reappear as new", () => {
  const applied = {
    company: "Nielsen Norman Group",
    role: "Senior Experience Designer (EU)",
    status: "applied",
    date_applied: "2026-12-09",
    gate_result: "pass",
    url: "https://www.nngroup.com/careers/senior-experience-designer-eu/?utm_source=linkedin"
  };
  const dupByUrl = {
    company: "NN/g",
    role: "Sr Experience Designer",
    status: "new",
    gate_result: "pass",
    source: "indeed",
    url: "http://nngroup.com/careers/senior-experience-designer-eu?ref=indeed#apply"
  };
  const dupByKey = {
    company: "Nielsen Norman Group",
    role: "Senior Experience Designer (EU)",
    status: "found",
    gate_result: "pass",
    source: "job-board",
    url: "https://aggregator.example/jobs/999"
  };
  const rows = [applied, dupByUrl, dupByKey];
  const p = E.partitionOpportunities(rows, {});
  assert.strictEqual(p.opportunities.length, 0);
  assert.strictEqual(p.pipeline.length, 1);
  assert.strictEqual(p.duplicatesOfApplied.length, 2);
  assert.strictEqual(E.isEligibleForOpportunities(dupByUrl, { allRows: rows }), false);
  assert.strictEqual(E.isEligibleForOpportunities(dupByKey, { allRows: rows }), false);
});

test("9. Ambiguous status -> not silently misclassified as unapplied", () => {
  const blank = { company: "Mystery Co", role: "Designer", status: "", gate_result: "pass" };
  const unknown = { company: "Odd Co", role: "Designer", status: "pending check", gate_result: "pass" };
  const p = E.partitionOpportunities([blank, unknown], {});
  assert.strictEqual(p.opportunities.length, 0);
  assert.strictEqual(p.pipeline.length, 0);
  assert.strictEqual(p.review.length, 2);
  assert.strictEqual(E.primaryActionForOpportunity(blank, "en").act, "edit");
  assert.strictEqual(E.primaryActionForOpportunity(unknown, "en").act, "edit");
});

test("10. Status transition updates buckets without losing history", () => {
  const row = {
    company: "Cedar Labs",
    role: "Staff Designer",
    status: "found",
    date_found: "2026-12-01",
    date_applied: "",
    outcome: "",
    notes: "Strong fit",
    gate_result: "pass"
  };
  let p = E.partitionOpportunities([row], {});
  assert.strictEqual(p.opportunities.length, 1);
  assert.strictEqual(p.pipeline.length, 0);

  row.status = "applied";
  row.date_applied = "2026-12-09";
  p = E.partitionOpportunities([row], {});
  assert.strictEqual(p.opportunities.length, 0);
  assert.strictEqual(p.pipeline.length, 1);

  row.status = "interview";
  row.outcome = "interview";
  E.latchMilestones(row, "2026-12-14");
  p = E.partitionOpportunities([row], {});
  assert.strictEqual(p.pipeline.length, 1);
  assert.strictEqual(E.primaryActionForOpportunity(row, "en").act, "board-interview");

  row.status = "closed";
  row.outcome = "rejected";
  row.date_outcome = "2026-12-17";
  p = E.partitionOpportunities([row], {});
  assert.strictEqual(p.pipeline.length, 0);
  assert.strictEqual(p.closed.length, 1);
  assert.strictEqual(row.date_found, "2026-12-01");
  assert.strictEqual(row.date_applied, "2026-12-09");
  assert.strictEqual(row.notes, "Strong fit");
  assert.strictEqual(E.reachedInterview(row), true);
  assert.strictEqual(E.reachedResponse(row), true);
});

test("UI wiring: Opportunities tabs, counts, and contextual actions", () => {
  assert.ok(appJs.includes('data-tab="new"'));
  assert.ok(appJs.includes('data-tab="dreams"'));
  assert.ok(appJs.includes('data-tab="pipeline"'));
  assert.ok(appJs.includes('data-tab="closed"'));
  assert.ok(appJs.includes('data-tab="review"'));
  assert.ok(appJs.includes("partitionOpportunities(state.rows"));
});

console.log(`\nALL ${passed} OPPORTUNITIES PIPELINE TESTS PASSED.`);
