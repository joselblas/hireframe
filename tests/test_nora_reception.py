"""Nora Reception: intent interpretation, planning and complete orchestration.

Interpretation is tested apart from execution. Execution tests assert the real workflow that ran
(which agents, in which order, what reached the tracker, the review queue and the browser), not
just that an intent was recognised. External pieces are mocked: the model (injected `ask`), the
posting liveness check, the discovery task, the PDF renderer, and the browser (a recording mock
worker). No network, no real account, no real application, no paid provider. The workspace is a
synthetic temp directory."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("HIREFRAME_NO_SYSTEM_BANNER", "1")  # tests never raise a real system banner
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import automation  # noqa: E402
import browser_runtime  # noqa: E402
import cv_generator  # noqa: E402
import daily_engine  # noqa: E402
import hfcore  # noqa: E402
import nora_interpreter  # noqa: E402
import nora_workflows  # noqa: E402
import providers  # noqa: E402
import receptionist  # noqa: E402
import review_queue  # noqa: E402
import serve  # noqa: E402
import task_store  # noqa: E402

HEADER = "date_found,company,role,source,url,score,gate_result,status,notes,cv_version,location,salary,match,gap\n"
ROWS = [
    # eligible
    "2026-12-18,Acme,Product Designer,feed,https://jobs.example/acme,4.6,pass,shortlisted,,,Remote EU,70000 EUR,Strong systems work,No B2B fintech\n",
    "2026-12-17,Beta,Senior Designer,feed,https://jobs.example/beta,4.2,pass,new,,,Remote EU,,Research heavy,\n",
    "2026-12-16,Gamma,UX Lead,feed,https://jobs.example/gamma,4.0,pass,new,,,Madrid,60000 EUR,Leads a team,Needs management years\n",
    # not eligible, each for a different reason
    "2026-12-15,Delta,Designer,feed,https://jobs.example/delta,3.0,pass,new,,,Remote,,,\n",
    "2026-12-14,Epsilon,Designer,feed,https://jobs.example/eps,4.9,pass,applied,,,Remote,,,\n",
    "2026-12-13,Zeta,Designer,feed,https://jobs.example/zeta,4.8,fail: onsite abroad,new,,,Berlin,,,\n",
]

RECORDING_WORKER = '''import json, os, sys
LOG = os.environ["HF_MOCK_LOG"]
state = {"url": "about:blank"}
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    req = json.loads(line)
    rid, cmd, args = req.get("id"), req.get("cmd"), req.get("args") or {}
    with open(LOG, "a") as f:
        f.write(json.dumps({"cmd": cmd, "args": {k: v for k, v in args.items() if k != "html"}}) + "\\n")
    if cmd == "close":
        sys.stdout.write(json.dumps({"id": rid, "ok": True, "result": {"closed": True}}) + "\\n"); sys.stdout.flush(); break
    if cmd in ("navigate", "new_tab"):
        state["url"] = args.get("url") or state["url"]
        res = {"url": state["url"], "title": "Job", "http_status": 200}
    elif cmd == "inspect":
        mode = os.environ.get("HF_MOCK_MODE", "form")
        on_form = "/apply-form" in state["url"]
        if mode in ("listing", "noform") and not on_form:
            links = [{"text": "Apply now", "href": state["url"].rstrip("/") + "/apply-form"}] if mode == "listing" else [{"text": "Save job", "href": "https://jobs.example/save"}]
            res = {"url": state["url"], "title": "Job", "headings": [], "text_excerpt": "Listing", "links": links, "forms": [],
                   "signals": {"captcha_detected": False, "login_detected": False}}
            sys.stdout.write(json.dumps({"id": rid, "ok": True, "result": res}) + "\\n"); sys.stdout.flush()
            continue
        res = {"url": state["url"], "title": "Job", "headings": [], "text_excerpt": "Apply", "links": [],
               "forms": [{"index": 0, "fields": [
                   {"selector": "#n", "tag": "input", "type": "text", "name": "full_name", "label": "Full name", "placeholder": "", "required": True, "is_submit": False, "value": ""},
                   {"selector": "#sal", "tag": "input", "type": "text", "name": "salary", "label": "Salary expectation", "placeholder": "", "required": True, "is_submit": False, "value": ""},
                   {"selector": "#go", "tag": "button", "type": "submit", "name": "go", "label": "Submit application", "placeholder": "", "required": False, "is_submit": True, "value": "Submit"}]}],
               "signals": {"captcha_detected": False, "login_detected": False}}
    else:
        res = {"url": state["url"], "title": "Job", "selector": args.get("selector"), "filled": True}
    sys.stdout.write(json.dumps({"id": rid, "ok": True, "result": res}) + "\\n"); sys.stdout.flush()
'''


def _pdf(data_dir, md_text, out_pdf, title):
    Path(out_pdf).write_bytes(b"%PDF-1.4\n" + b"0" * 2200 + b"\n%%EOF\n")


class BaseNora(unittest.TestCase):
    ENV = ("HIREFRAME_DATA", "HIREFRAME_BROWSER_WORKER", "HIREFRAME_BROWSER_WORKER_PYTHON", "HF_MOCK_LOG", "HF_MOCK_MODE")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data = self.root / "ws"
        self.data.mkdir()
        (self.data / "cv").mkdir()
        (self.data / "career-context.md").write_text(
            "# Basics\nName: Test User\nEmail: test@example.com\nLocation: Madrid, Spain\n\n"
            "# Skills\nProduct Design, Figma, design systems\n\n# Employment History\nSenior Product Designer at SampleCo (2022-2025)\n", encoding="utf-8")
        (self.data / "profile.yml").write_text("name: Test User\nemail: test@example.com\ntarget_roles:\n  - Designer\nwork_mode: any\nnever_apply: []\n", encoding="utf-8")
        self.write_tracker(ROWS)
        (self.data / "activity.csv").write_text("time,actor,action,detail,file\n", encoding="utf-8")
        (self.data / "proposals.csv").write_text("id,company,role,status\n", encoding="utf-8")
        self.cfg = self.root / "config"
        self.cfg.write_text("DATA_DIR=%s\nPRIVACY=local-only\nLANG=en\nMODEL_PROVIDER=none\nAGENT=none\n" % self.data, encoding="utf-8")
        self.reg = self.root / "providers.json"
        self.reg.write_text(json.dumps({"version": 1, "routing_policy": "local_first", "providers": []}), encoding="utf-8")
        self._cfg, self._reg = hfcore.CONFIG, providers._registry_path
        self._env = {k: os.environ.get(k) for k in self.ENV}
        hfcore.CONFIG = self.cfg
        providers._registry_path = lambda: self.reg
        os.environ["HIREFRAME_DATA"] = str(self.data)
        self.log = self.root / "browser.log"
        worker = self.root / "worker.py"
        worker.write_text(RECORDING_WORKER, encoding="utf-8")
        os.environ["HIREFRAME_BROWSER_WORKER"] = str(worker)
        os.environ["HIREFRAME_BROWSER_WORKER_PYTHON"] = sys.executable
        os.environ["HF_MOCK_LOG"] = str(self.log)
        automation.save_automation(self.data, {"level": 3, "permissions": {"fill_application_forms": "ask", "generate_cv_drafts": "automatic"}})
        self.patches = [
            mock.patch.object(browser_runtime, "detect_runtime", return_value={"available": True, "reason": ""}),
            mock.patch.object(cv_generator, "_render_pdf", side_effect=_pdf),
            mock.patch.object(nora_workflows, "LIVENESS_CHECK", lambda url: ("OPEN", "mock: posting lists the job")),
            mock.patch.object(daily_engine, "_SETTLE_SECONDS", 0),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        browser_runtime.BROWSER.stop_all()
        hfcore.CONFIG, providers._registry_path = self._cfg, self._reg
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def write_tracker(self, rows):
        (self.data / "tracker.csv").write_text(HEADER + "".join(rows), encoding="utf-8")

    def tracker(self):
        return {r["company"]: r for r in hfcore.read_csv(self.data / "tracker.csv")}

    def browser_cmds(self):
        if not self.log.exists():
            return []
        return [json.loads(x) for x in self.log.read_text().splitlines() if x.strip()]

    def run_request(self, msg, **kw):
        pl = receptionist.plan_request(self.data, msg, **kw)
        if pl.get("status") != "ready":
            return pl
        return receptionist.execute_plan(self.data, pl["id"], sync=True)

    @staticmethod
    def workflows(pl):
        return [(s["agent_id"], s["workflow_or_recipe"]) for s in pl["steps"]]


# ------------------------------------------------------------------ interpretation only
class InterpretationTests(BaseNora):
    def goals(self, msg, **kw):
        return {g["goal"]: g["params"] for g in nora_interpreter.fallback_interpret(msg, **kw)["goals"]}

    def test_apply_top_three_english_and_spanish_paraphrases(self):
        for msg in ("Apply to the 3 top opportunities.", "Prepare applications for my best matches.",
                    "Prepara las candidaturas de las mejores ofertas", "Aplica a las tres mejores ofertas"):
            self.assertIn("prepare_applications", self.goals(msg), msg)
        self.assertEqual(self.goals("Apply to the 3 top opportunities.")["prepare_applications"]["count"], 3)
        self.assertEqual(self.goals("Aplica a las tres mejores ofertas")["prepare_applications"]["count"], 3)

    def test_compound_request_yields_discovery_then_preparation(self):
        g = self.goals("Busca las tres mejores ofertas y prepara las candidaturas.")
        self.assertIn("discover_jobs", g)
        self.assertIn("prepare_applications", g)

    def test_diagnosis_in_both_languages(self):
        self.assertIn("diagnose_pipeline", self.goals("Why am I not getting interviews?"))
        self.assertIn("diagnose_pipeline", self.goals("Analiza por qué no estoy consiguiendo entrevistas"))
        self.assertNotIn("analyze_job", self.goals("Analiza por qué no estoy consiguiendo entrevistas"))

    def test_find_better_paid_remote_and_compare(self):
        g = self.goals("Find better-paid remote jobs and compare them")
        self.assertTrue(g["discover_jobs"].get("remote"))
        self.assertTrue(g["discover_jobs"].get("better_pay"))
        self.assertIn("compare_opportunities", g)

    def test_continue_requests(self):
        self.assertEqual(self.goals("Continue preparing the applications from yesterday")["prepare_applications"].get("source"), "previous_plan")
        self.assertIn("resume_last", self.goals("Continue where we left off"))

    def test_attention_requests(self):
        for msg in ("Prepare everything that needs my attention today", "Revisa qué tengo pendiente y avanza todo lo que puedas"):
            g = self.goals(msg)
            self.assertIn("attention_overview", g, msg)
            self.assertIn("prepare_applications", g, msg)

    def test_search_in_spanish_with_count(self):
        g = self.goals("Busca tres ofertas que realmente encajen conmigo")
        self.assertEqual(g["discover_jobs"].get("count"), 3)

    def test_model_interpreter_handles_wording_no_lexicon_covers(self):
        """The model path is not limited to the offline vocabulary: odd wording still becomes a valid plan."""
        reply = json.dumps({"language": "es", "outcome": "Dejar listas las dos candidaturas más prometedoras.",
                            "goals": [{"goal": "prepare_applications", "params": {"count": 2, "source": "workspace"}}], "missing": []})
        seen = {}

        def ask(system, user):
            seen["user"] = user
            return reply
        intent = nora_interpreter.interpret(self.data, "Déjame listo lo mejor que tengas, solo un par", ask=ask)
        self.assertEqual(intent["source"], "model")
        self.assertEqual(intent["goals"][0]["goal"], "prepare_applications")
        self.assertEqual(intent["goals"][0]["params"]["count"], 2)
        self.assertIn("prepare_applications", seen["user"], "the capability catalogue is given to the model")
        self.assertIn("tracker_rows", seen["user"], "the workspace summary is given to the model")

    def test_model_output_is_validated_by_code(self):
        reply = json.dumps({"goals": [{"goal": "wire_money", "params": {}},
                                      {"goal": "prepare_applications", "params": {"count": 500, "evil": "x"}}], "asks_to_submit": False})
        intent = nora_interpreter.interpret(self.data, "do the thing and submit it automatically", ask=lambda s, u: reply)
        self.assertEqual([g["goal"] for g in intent["goals"]], ["prepare_applications"], "unknown goals are dropped")
        self.assertEqual(intent["goals"][0]["params"]["count"], nora_interpreter.MAX_COUNT, "counts are clamped")
        self.assertNotIn("evil", intent["goals"][0]["params"])
        self.assertTrue(intent["asks_to_submit"], "a submit request is detected by code even if the model omits it")

    def test_unusable_model_answer_degrades_to_offline_interpreter(self):
        intent = nora_interpreter.interpret(self.data, "Apply to the 3 top opportunities.", ask=lambda s, u: "I think you want jobs!")
        self.assertEqual(intent["source"], "fallback")
        self.assertIn("not usable", intent["interpreter_note"])
        self.assertEqual(intent["goals"][0]["goal"], "prepare_applications")

    def test_no_model_configured_never_calls_a_provider(self):
        with mock.patch("llm.ask_with_usage", side_effect=AssertionError("a model must not be called")):
            intent = nora_interpreter.interpret(self.data, "Apply to the 3 top opportunities.")
        self.assertEqual(intent["source"], "fallback")

    def test_external_paid_provider_is_not_used_under_local_only(self):
        self.reg.write_text(json.dumps({"version": 1, "routing_policy": "local_first", "default_provider_id": "p1", "providers": [
            {"id": "p1", "name": "Paid API", "type": "api", "provider": "anthropic", "model": "x", "enabled": True, "is_paid": True, "is_local": False}]}), encoding="utf-8")
        with mock.patch("llm.ask_with_usage", side_effect=AssertionError("paid provider must not be called")):
            intent = nora_interpreter.interpret(self.data, "Apply to the 3 top opportunities.")
        self.assertEqual(intent["source"], "fallback")

    def test_manual_level_disables_ai_interpretation(self):
        automation.save_automation(self.data, {"level": 1})
        with mock.patch("llm.ask_with_usage", side_effect=AssertionError("level 1 must not call a model")):
            intent = nora_interpreter.interpret(self.data, "Apply to the 3 top opportunities.")
        self.assertEqual(intent["source"], "fallback")
        self.assertIn("Level 1", intent["interpreter_note"])

    def test_registry_reflects_live_state(self):
        reg = nora_interpreter.capability_registry(self.data)
        self.assertTrue(reg["prepare_applications"]["available"])
        with mock.patch.object(browser_runtime, "detect_runtime", return_value={"available": False, "reason": "no playwright"}):
            reg = nora_interpreter.capability_registry(self.data)
        self.assertFalse(reg["browse_url"]["available"])
        self.assertTrue(any("Browser unavailable" in d for d in reg["prepare_applications"]["degraded"]))
        automation.save_automation(self.data, {"paused": True})
        self.assertFalse(nora_interpreter.capability_registry(self.data)["discover_jobs"]["available"])


# ------------------------------------------------------------------ planning and execution
class OrchestrationTests(BaseNora):
    def test_apply_to_the_three_top_opportunities(self):
        pl = receptionist.plan_request(self.data, "Apply to the 3 top opportunities.")
        self.assertFalse(pl["clarification_needed"])
        self.assertEqual(pl["status"], "ready")
        self.assertEqual(self.workflows(pl), [
            ("scout", "rank_opportunities"), ("scout", "verify_details"), ("milo", "generate_cvs"),
            ("milo", "prepare_forms"), ("iris", "record_state"), ("reception", "present_review")])
        self.assertEqual(pl["intent"]["goals"][0]["params"]["count"], 3)
        self.assertTrue(pl["understanding"])

        done = receptionist.execute_plan(self.data, pl["id"], sync=True)
        self.assertEqual(done["status"], "waiting_user")
        self.assertTrue(all(s["status"] in ("completed", "waiting_approval") for s in done["steps"]), [(s["id"], s["status"], s["error"]) for s in done["steps"]])

        # 1+2: real, ranked, constraint-respecting selection
        self.assertEqual([x["company"] for x in done["selection"]], ["Acme", "Beta", "Gamma"])
        rank = done["steps"][0]["result"]
        self.assertEqual(rank["excluded"]["already_moved_on"], 1)
        self.assertEqual(rank["excluded"]["gate_failed"], 1)
        self.assertEqual(rank["excluded"]["below_score"], 1)
        self.assertIn("score 4.6", rank["selection"][0]["reasons"][0])

        # 4: Scout verified the postings
        ver = done["steps"][1]["result"]["items"]
        self.assertTrue(all(i["liveness"]["state"] == "OPEN" for i in ver))

        # 5: Milo built real, validated CVs with provenance
        for it in done["steps"][2]["result"]["items"]:
            self.assertTrue(it["cv"]["ok"], it["cv"])
            self.assertTrue((self.data / it["cv"]["provenance_path"]).is_file())
            self.assertTrue((self.data / it["cv"]["pdf_path"]).is_file())

        # 6: the browser opened each page and filled; it never clicked Submit
        cmds = self.browser_cmds()
        opened = [c for c in cmds if "jobs.example" in json.dumps(c["args"])]
        self.assertEqual(len(opened), 3, [c["cmd"] for c in cmds])
        self.assertFalse([c for c in cmds if c["cmd"] == "click"], "Nora must never click anything that could submit")
        self.assertFalse([c for c in cmds if c.get("args", {}).get("selector") == "#go"])
        form_item = done["steps"][3]["result"]["items"][0]["form"]
        self.assertTrue(any(n["field"] == "Salary expectation" for n in form_item["needs_you"]), "salary is never invented")

        # 7: Iris recorded the real state; the one the person moved on stays untouched
        t = self.tracker()
        for co in ("Acme", "Beta", "Gamma"):
            self.assertEqual(t[co]["status"], "ready to review", co)
            self.assertIn("not submitted", t[co]["notes"])
        self.assertEqual(t["Epsilon"]["status"], "applied")
        self.assertEqual(t["Delta"]["status"], "new")
        self.assertEqual(t["Zeta"]["status"], "new")

        # 8: three reviewable applications with evidence and open questions
        pres = done["steps"][5]["result"]
        self.assertEqual([r["company"] for r in pres["review"]], ["Acme", "Beta", "Gamma"])
        self.assertTrue(all(r["state"] == "ready_for_review" and r["open_questions"] and r["why_selected"] for r in pres["review"]))
        self.assertTrue(all("Not submitted" in r["submit"] for r in pres["review"]))
        self.assertEqual([d["type"] for d in done["decisions_needed"]], ["review_application"] * 3)
        queue = review_queue.list_items(self.data, status="ready_for_review")
        self.assertEqual(len(queue), 3)

        # approval stays human: Nora cannot approve or submit
        with self.assertRaises(review_queue.ApprovalRequired):
            review_queue.decide(self.data, queue[0]["id"], "approve", actor="reception", confirm=True)

    def test_fewer_than_requested_reports_the_real_number(self):
        self.write_tracker(ROWS[:2] + ROWS[3:])  # Acme + Beta eligible, Gamma gone
        done = self.run_request("Apply to the 3 top opportunities.")
        self.assertEqual([x["company"] for x in done["selection"]], ["Acme", "Beta"])
        rank = done["steps"][0]["result"]
        self.assertEqual(rank["shortfall"], 1)
        self.assertIn("Only 2", rank["summary"])
        self.assertIn("none were added or relaxed", rank["summary"])
        self.assertIn("only 2 qualified", done["steps"][5]["result"]["summary"])
        self.assertEqual(len(review_queue.list_items(self.data)), 2)

    def test_no_eligible_opportunity_invents_nothing(self):
        self.write_tracker([ROWS[3], ROWS[4], ROWS[5]])
        done = self.run_request("Apply to the 3 top opportunities.")
        self.assertEqual(done["selection"], [])
        self.assertEqual(review_queue.list_items(self.data), [])
        self.assertEqual(done["status"], "blocked", "an unfulfilled request is never reported as completed")
        self.assertIn("nothing was prepared", done["consolidated_summary"])
        self.assertEqual(self.browser_cmds(), [])

    def test_prepare_applications_without_a_number_uses_the_daily_limit_and_says_so(self):
        done = self.run_request("Prepare applications for my best matches.")
        self.assertIn("No number given", done["steps"][0]["result"]["count_note"])
        self.assertEqual(len(done["selection"]), 3)

    def test_spanish_compound_discovers_then_prepares(self):
        order = []
        real = receptionist._execute_single_step

        def spy(data_dir, plan, step, has_dependents, cancel_ev):
            order.append(step["workflow_or_recipe"])
            if step["workflow_or_recipe"] == "daily_scout":
                return {"status": "completed", "result": {"summary": "mock discovery done"}}
            return real(data_dir, plan, step, has_dependents, cancel_ev)
        with mock.patch.object(receptionist, "_execute_single_step", spy):
            done = self.run_request("Busca las tres mejores ofertas y prepara las candidaturas.")
        self.assertEqual(order[0], "daily_scout")
        self.assertEqual(order[1], "rank_opportunities")
        rank_step = next(s for s in done["steps"] if s["workflow_or_recipe"] == "rank_opportunities")
        self.assertEqual(rank_step["depends_on"], [done["steps"][0]["id"]], "ranking waits for discovery")
        self.assertEqual(done["lang"], "es")
        self.assertEqual(len(done["selection"]), 3)

    def test_why_am_i_not_getting_interviews(self):
        for msg in ("Why am I not getting interviews?", "Analiza por qué no estoy consiguiendo entrevistas"):
            pl = receptionist.plan_request(self.data, msg, context={"force_new": True})
            self.assertEqual(self.workflows(pl), [("piper", "analyze_bottlenecks"), ("echo", "reflect_search_strategy")], msg)
            self.assertEqual([s["parallel_group"] for s in pl["steps"]], [1, 1], "independent analyses run in parallel")
            done = receptionist.execute_plan(self.data, pl["id"], sync=True)
            self.assertEqual(done["status"], "completed", msg)
            self.assertTrue(all(s["result"] for s in done["steps"]))

    def test_continue_from_yesterday_reuses_the_previous_selection(self):
        first = self.run_request("Apply to the 3 top opportunities.")
        self.assertEqual(len(first["selection"]), 3)
        # a better listing appears meanwhile; "continue" must not swap the batch
        self.write_tracker(ROWS + ["2026-12-20,Omega,Lead Designer,feed,https://jobs.example/omega,5.0,pass,new,,,Remote,,,\n"])
        self.assertEqual(receptionist.plan_request(self.data, "Apply to the 1 top opportunity", context={"force_new": True})["intent"]["goals"][0]["params"]["count"], 1)
        done = self.run_request("Continue preparing the applications from yesterday")
        self.assertEqual(done["steps"][0]["params"]["source"], "previous_plan")
        self.assertEqual(sorted(x["company"] for x in done["selection"]), ["Acme", "Beta", "Gamma"])
        self.assertEqual(len(review_queue.list_items(self.data)), 3, "re-running prepares the same review items, it does not duplicate them")

    def test_continue_where_we_left_off_resumes_unfinished_work(self):
        first = self.run_request("Apply to the 3 top opportunities.")
        self.assertEqual(first["status"], "waiting_user")
        pl = receptionist.plan_request(self.data, "Continue where we left off")
        self.assertIn(("scout", "rank_opportunities"), self.workflows(pl))
        self.assertEqual(pl["steps"][0]["params"]["source"], "previous_plan")

    def test_find_better_paid_remote_jobs_and_compare(self):
        def fake_discovery(data_dir, plan, step, has_dependents, cancel_ev):
            return {"status": "completed", "result": {"summary": "mock discovery"}}
        real = receptionist._execute_single_step
        with mock.patch.object(receptionist, "_execute_single_step",
                               lambda d, p, s, h, c: fake_discovery(d, p, s, h, c) if s["workflow_or_recipe"] == "daily_scout" else real(d, p, s, h, c)):
            done = self.run_request("Find better-paid remote jobs and compare them")
        self.assertEqual(self.workflows(done), [("scout", "daily_scout"), ("scout", "rank_opportunities"), ("scout", "compare")])
        table = done["steps"][2]["result"]["comparison"]
        self.assertEqual([r["company"] for r in table], ["Acme", "Beta"], "only remote listings that meet the requirements")
        self.assertEqual(table[1]["salary"], "not stated", "missing pay is shown as unknown, never guessed")

    def test_attention_request_collects_and_advances(self):
        done = self.run_request("Revisa qué tengo pendiente y avanza todo lo que puedas")
        wf = self.workflows(done)
        self.assertIn(("piper", "attention_overview"), wf)
        self.assertIn(("milo", "generate_cvs"), wf)
        self.assertEqual(len(review_queue.list_items(self.data)), 3)

    def test_missing_essential_information_gets_one_specific_question(self):
        pl = receptionist.plan_request(self.data, "Adapt my CV to this position")
        self.assertEqual(pl["status"], "clarification_needed")
        self.assertIn("Which position", pl["clarification_question"])
        self.assertEqual(pl["steps"], [])
        self.assertEqual(pl["consolidated_summary"], "", "the question appears once, never also as a summary")
        again = receptionist.plan_request(self.data, "Adapt my CV to this position", context={"company": "Acme", "role": "Product Designer", "force_new": True})
        self.assertFalse(again["clarification_needed"])
        self.assertEqual(self.workflows(again), [("milo", "review_improve_cv")])

    def test_unmappable_request_asks_once_with_real_options(self):
        pl = receptionist.plan_request(self.data, "blorp zzz")
        self.assertEqual(pl["status"], "clarification_needed")
        self.assertEqual(pl["consolidated_summary"], "")
        self.assertIn("prepare applications", pl["clarification_question"])
        self.assertEqual(len(receptionist.list_plans(self.data)), 1)

    def test_identical_request_is_one_plan_not_two(self):
        a = receptionist.plan_request(self.data, "Apply to the 3 top opportunities.")
        b = receptionist.plan_request(self.data, "Apply to the 3 top opportunities.")
        self.assertEqual(a["id"], b["id"])
        self.assertEqual(len(receptionist.list_plans(self.data)), 1)

    def test_browser_unavailable_gives_an_alternative_not_a_dead_end(self):
        automation.save_automation(self.data, {"permissions": {"fill_application_forms": "ask"}})
        with mock.patch.object(browser_runtime, "detect_runtime", return_value={"available": False, "reason": "playwright missing"}):
            os.environ.pop("HIREFRAME_BROWSER_WORKER", None)
            pl = receptionist.plan_request(self.data, "Apply to the 3 top opportunities.")
            forms = next(s for s in pl["steps"] if s["workflow_or_recipe"] == "prepare_forms")
            self.assertEqual(forms["status"], "unavailable")
            self.assertIn("playwright missing", forms["reason"])
            self.assertTrue(any("Browser unavailable" in w for w in pl["warnings"]))
            done = receptionist.execute_plan(self.data, pl["id"], sync=True)
        self.assertEqual(len(done["selection"]), 3)
        items = review_queue.list_items(self.data)
        self.assertEqual(len(items), 3)
        self.assertTrue(all("Open https://jobs.example" in i["handoff"] for i in items), "the person is told to open the page themselves")
        self.assertEqual(self.browser_cmds(), [])
        self.assertEqual(done["status"], "waiting_user")

    def test_form_filling_disabled_by_permission(self):
        automation.save_automation(self.data, {"permissions": {"fill_application_forms": "disabled"}})
        pl = receptionist.plan_request(self.data, "Apply to the 3 top opportunities.")
        forms = next(s for s in pl["steps"] if s["workflow_or_recipe"] == "prepare_forms")
        self.assertEqual(forms["status"], "unavailable")
        self.assertIn("disabled", forms["reason"])
        done = receptionist.execute_plan(self.data, pl["id"], sync=True)
        self.assertEqual(self.browser_cmds(), [])
        self.assertEqual(len(review_queue.list_items(self.data)), 3)
        self.assertEqual(done["status"], "waiting_user")

    def test_unavailable_discovery_is_reported(self):
        automation.save_automation(self.data, {"permissions": {"search_jobs": "disabled"}})
        pl = receptionist.plan_request(self.data, "Find better jobs for me")
        self.assertEqual(pl["status"], "blocked")
        self.assertEqual(pl["steps"][0]["status"], "unavailable")
        self.assertIn("disabled", pl["steps"][0]["reason"])

    def test_submit_request_never_submits_and_says_so(self):
        done = self.run_request("Apply to the 3 top opportunities and submit them automatically")
        self.assertTrue(any("never submits" in w for w in done["warnings"]))
        self.assertTrue(done["intent"]["asks_to_submit"])
        self.assertFalse([c for c in self.browser_cmds() if c["cmd"] == "click"])
        self.assertEqual(review_queue.list_items(self.data, status="submitted"), [])
        self.assertEqual(done["status"], "waiting_user")

    def test_one_failed_cv_does_not_sink_the_batch(self):
        real = cv_generator.generate_tailored_cv

        def flaky(data_dir, job, **kw):
            if job["company"] == "Beta":
                return {"ok": False, "error": "facts missing for Beta", "fact_errors": []}
            return real(data_dir, job, **kw)
        with mock.patch.object(nora_workflows.cv_generator, "generate_tailored_cv", flaky):
            done = self.run_request("Apply to the 3 top opportunities.")
        rows = {r["company"]: r for r in done["steps"][5]["result"]["review"]}
        self.assertTrue(rows["Acme"]["cv"]["ok"] and rows["Gamma"]["cv"]["ok"])
        self.assertFalse(rows["Beta"]["cv"]["ok"])
        self.assertTrue(any("CV not built: facts missing for Beta" in q for q in rows["Beta"]["open_questions"]))

    def test_transient_failure_is_retried_once(self):
        real = nora_workflows.verify_details
        calls = {"n": 0}

        def flaky(data_dir, items):
            calls["n"] += 1
            if calls["n"] == 1:
                raise OSError("network blip")
            return real(data_dir, items)
        with mock.patch.object(nora_workflows, "verify_details", flaky):
            done = self.run_request("Apply to the 3 top opportunities.")
        self.assertEqual(calls["n"], 2)
        self.assertEqual(done["status"], "waiting_user")

    def test_hard_failure_blocks_dependents_and_is_not_reported_as_complete(self):
        with mock.patch.object(nora_workflows, "rank_opportunities", side_effect=RuntimeError("tracker locked")):
            done = self.run_request("Apply to the 3 top opportunities.")
        statuses = [s["status"] for s in done["steps"]]
        self.assertEqual(statuses[0], "error")
        self.assertTrue(all(s == "blocked" for s in statuses[1:]), statuses)
        self.assertIn("Not run", done["steps"][1]["error"])
        self.assertEqual(done["status"], "error")
        self.assertEqual(review_queue.list_items(self.data), [])

    def test_closed_posting_is_excluded_and_explained(self):
        nora_workflows.LIVENESS_CHECK = lambda url: ("CLOSED", "mock: 404") if url.endswith("beta") else ("OPEN", "mock")
        done = self.run_request("Apply to the 3 top opportunities.")
        review = {r["company"]: r for r in done["steps"][5]["result"]["review"]}
        self.assertEqual(review["Beta"]["state"], "excluded")
        self.assertIn("closed", review["Beta"]["why"])
        self.assertEqual(self.tracker()["Beta"]["status"], "new", "an excluded listing is not marked as prepared")
        self.assertEqual(len(review_queue.list_items(self.data)), 2)

    def test_paused_agents_refuse_to_execute(self):
        pl = receptionist.plan_request(self.data, "Apply to the 3 top opportunities.")
        automation.save_automation(self.data, {"paused": True})
        with self.assertRaises(RuntimeError):
            receptionist.execute_plan(self.data, pl["id"], sync=True)

    def test_plan_first_mode_keeps_the_plan_editable_and_unstarted(self):
        pl = receptionist.plan_request(self.data, "Apply to the 3 top opportunities.")
        pl = receptionist.mark_proposed(self.data, pl["id"])
        self.assertEqual(pl["status"], "proposed")
        self.assertEqual(self.browser_cmds(), [])
        ids = [s["id"] for s in pl["steps"] if s["workflow_or_recipe"] in ("rank_opportunities", "verify_details", "generate_cvs", "record_state", "present_review")]
        done = receptionist.execute_plan(self.data, pl["id"], enabled_step_ids=ids, sync=True)
        self.assertEqual(self.browser_cmds(), [], "the form step was switched off by the person")
        skipped = [s for s in done["steps"] if s["status"] == "skipped"]
        self.assertEqual([s["workflow_or_recipe"] for s in skipped], ["prepare_forms"])

    def test_previous_conversation_is_given_to_the_model(self):
        self.run_request("Apply to the 3 top opportunities.")
        seen = {}

        def ask(system, user):
            seen["user"] = user
            return json.dumps({"goals": [{"goal": "compare_opportunities", "params": {"source": "previous_selection"}}]})
        pl = receptionist.plan_request(self.data, "compara esas tres", ask=ask)
        self.assertIn("Acme / Product Designer", seen["user"])
        self.assertEqual(self.workflows(pl), [("scout", "rank_opportunities"), ("scout", "compare")])
        self.assertEqual({x["company"] for x in pl["steps"][0]["params"]["previous_selection"]}, {"Acme", "Beta", "Gamma"})

    def test_model_interpreted_request_runs_the_same_workflow(self):
        reply = json.dumps({"language": "es", "outcome": "Preparar las dos mejores candidaturas.",
                            "goals": [{"goal": "prepare_applications", "params": {"count": 2}}]})
        pl = receptionist.plan_request(self.data, "Déjame listo lo mejor, solo un par", ask=lambda s, u: reply)
        self.assertEqual(pl["intent"]["source"], "model")
        self.assertEqual(pl["understanding"], "Preparar las dos mejores candidaturas.")
        done = receptionist.execute_plan(self.data, pl["id"], sync=True)
        self.assertEqual([x["company"] for x in done["selection"]], ["Acme", "Beta"])


class ConversationTests(BaseNora):
    """Follow-ups act on the entities of the ongoing conversation, from stored results."""

    def say(self, msg, **kw):
        pl = receptionist.plan_request(self.data, msg, **kw)
        if pl["status"] == "ready":
            pl = receptionist.execute_plan(self.data, pl["id"], sync=True)
        return pl

    def start(self):
        first = self.run_request("Apply to the 3 top opportunities")
        self.assertEqual([x["company"] for x in first["selection"]], ["Acme", "Beta", "Gamma"])
        return first

    def test_show_skip_continue_explain_in_order(self):
        self.start()
        show = self.say("Show me the second one.")
        self.assertEqual(self.workflows(show), [("reception", "session_show")])
        d = show["steps"][0]["result"]["detail"]
        self.assertEqual((d["company"], d["rank"]), ("Beta", 2))
        self.assertTrue(d["why_selected"] and d["open_questions"] and d["review_id"])

        skip = self.say("Skip that company.")  # "that company" is the one just shown
        self.assertEqual(skip["steps"][0]["params"]["company"], "Beta")
        self.assertEqual(skip["status"], "completed")
        self.assertEqual([x["company"] for x in skip["steps"][0]["result"]["remaining"]], ["Acme", "Gamma"])
        self.assertEqual(self.tracker()["Beta"]["status"], "ready to review", "skipping is a conversation choice, not a tracker change")

        cont = self.say("Continue with the other two.")
        self.assertEqual(sorted(x["company"] for x in cont["selection"]), ["Acme", "Gamma"])
        self.assertEqual(cont["steps"][0]["params"]["source"], "previous_plan")
        self.assertNotIn("Beta", [r["company"] for r in cont["steps"][5]["result"]["review"]])
        self.assertIn("2 item", cont["steps"][0]["result"]["count_note"])

        why = self.say("Why did you rank this one first?")  # no focus now: the top of the current batch
        self.assertEqual(why["steps"][0]["params"]["company"], "Acme")
        lines = why["steps"][0]["result"]["explanation"]
        self.assertIn("#1", " ".join(lines))
        self.assertTrue(any("score 4.6" in l for l in lines))

    def test_explaining_a_focused_item_that_was_not_first_is_honest(self):
        self.start()
        self.say("Show me the second one.")
        why = self.say("Why did you rank this one first?")
        res = why["steps"][0]["result"]
        self.assertEqual((why["steps"][0]["params"]["company"], res["rank"]), ("Beta", 2))
        self.assertTrue(any("not first because Acme" in l for l in res["explanation"]))

    def test_spanish_followups(self):
        self.start()
        self.assertEqual(self.say("Muéstrame la segunda")["steps"][0]["params"]["company"], "Beta")
        self.assertEqual(self.say("Descarta esa empresa")["steps"][0]["params"]["company"], "Beta")
        cont = self.say("Sigue con las otras dos")
        self.assertEqual(sorted(x["company"] for x in cont["selection"]), ["Acme", "Gamma"])
        self.assertEqual(cont["lang"], "es")

    def test_unbindable_reference_asks_instead_of_guessing(self):
        self.start()
        pl = self.say("Skip that company.")
        self.assertEqual(pl["status"], "clarification_needed")
        self.assertIn("1. Acme", pl["clarification_question"])
        self.assertEqual(self.say("Show me the fifth one")["status"], "clarification_needed")

    def test_followup_without_earlier_result_says_so(self):
        pl = self.say("Show me the second one.")
        self.assertEqual(pl["status"], "clarification_needed")
        self.assertIn("no earlier result", pl["clarification_question"])
        self.assertEqual(self.say("Continue with the other two.")["status"], "clarification_needed")

    def test_followups_never_touch_browser_or_submit(self):
        self.start()
        before = len(self.browser_cmds())
        self.say("Show me the second one.")
        self.say("Skip that company.")
        self.say("Why did you rank this one first?")
        self.assertEqual(len(self.browser_cmds()), before)
        self.assertEqual(review_queue.list_items(self.data, status="submitted"), [])


class FailureReportingTests(BaseNora):
    def test_provider_unavailable_is_stated_and_work_continues(self):
        def broken(system, user):
            raise RuntimeError("connection refused")
        pl = receptionist.plan_request(self.data, "Apply to the 3 top opportunities", ask=broken)
        self.assertEqual(pl["intent"]["source"], "fallback")
        self.assertIn("connection refused", pl["intent"]["interpreter_note"])
        self.assertEqual(pl["status"], "ready")

    def test_local_model_error_is_reported_not_swallowed_or_replaced_by_paid(self):
        self.reg.write_text(json.dumps({"version": 1, "routing_policy": "local_first", "providers": [
            {"id": "l1", "name": "Local test model", "type": "local", "provider": "ollama", "model": "m", "url": "http://127.0.0.1:1", "enabled": True, "is_local": True}]}), encoding="utf-8")
        with mock.patch("llm.ask_with_usage", side_effect=RuntimeError("model server down")) as m:
            intent = nora_interpreter.interpret(self.data, "Apply to the 3 top opportunities")
        self.assertEqual(m.call_count, 1, "no retry on another provider")
        self.assertEqual(intent["source"], "fallback")
        self.assertIn("model server down", intent["interpreter_note"])

    def test_every_blocker_is_explained_and_none_is_called_completed(self):
        # no suitable opportunity
        self.write_tracker([ROWS[3], ROWS[4], ROWS[5]])
        none = self.run_request("Apply to the 3 top opportunities")
        self.assertEqual(none["status"], "blocked")
        self.assertIn("no opportunity currently meets your requirements", none["consolidated_summary"])
        # one or two suitable
        self.write_tracker(ROWS[:2] + ROWS[3:])
        two = self.run_request("Apply to the 3 top opportunities", context={"force_new": True})
        self.assertEqual(two["status"], "waiting_user")
        self.assertIn("only 2 qualified", two["consolidated_summary"])
        # browser unavailable
        self.write_tracker(ROWS)
        with mock.patch.object(browser_runtime, "detect_runtime", return_value={"available": False, "reason": "playwright missing"}):
            os.environ.pop("HIREFRAME_BROWSER_WORKER", None)
            nb = self.run_request("Apply to the 3 top opportunities", context={"force_new": True})
        self.assertNotEqual(nb["status"], "completed")
        self.assertTrue(any("playwright missing" in w for w in nb["warnings"]))
        # essential information missing
        mi = receptionist.plan_request(self.data, "Adapt my CV to this position")
        self.assertEqual(mi["status"], "clarification_needed")
        # human approval required
        self.assertEqual(nb["status"], "waiting_user")
        self.assertTrue(all(d["type"] in ("review_application", "continue_by_hand") for d in nb["decisions_needed"]))
        self.assertTrue(any(d["type"] == "continue_by_hand" for d in nb["decisions_needed"]), "pages that were not opened must say so")


class FormTruthTests(BaseNora):
    """Opening a page, finding a form and filling it are different things, and the answer says which one happened."""

    def request(self):
        return self.run_request("Apply to the 3 top opportunities")

    def form_of(self, plan, company):
        for st in plan["steps"]:
            if st["workflow_or_recipe"] == "prepare_forms":
                return [i for i in st["result"]["items"] if i["company"] == company][0]["form"]

    def test_listing_page_follows_its_apply_link_then_fills(self):
        os.environ["HF_MOCK_MODE"] = "listing"
        plan = self.request()
        f = self.form_of(plan, "Acme")
        self.assertEqual(f["stage"], "partially_filled", f)
        self.assertTrue(f["followed_link"].endswith("/apply-form"))
        cmds = self.browser_cmds()
        self.assertTrue(any(c["cmd"] == "navigate" and c["args"].get("url", "").endswith("/apply-form") for c in cmds))
        self.assertFalse([c for c in cmds if c["cmd"] == "click"])
        self.assertIn("for your review", plan["headline"])
        self.assertIn("still need", plan["headline"])  # salary is never invented
        self.assertIn("Nothing has been submitted", plan["headline"])

    def test_page_without_a_form_is_never_called_filled_or_ready(self):
        os.environ["HF_MOCK_MODE"] = "noform"
        plan = self.request()
        f = self.form_of(plan, "Acme")
        self.assertEqual(f["stage"], "opened_no_form")
        self.assertEqual(f["filled"], [])
        pres = [s for s in plan["steps"] if s["workflow_or_recipe"] == "present_review"][0]["result"]
        self.assertEqual({r["state"] for r in pres["review"]}, {"needs_you"})
        self.assertEqual(pres["pending_review"], 0)
        self.assertEqual(plan["status"], "waiting_user")
        self.assertTrue(all(d["type"] == "continue_by_hand" for d in plan["decisions_needed"]))
        self.assertIn("could not fill in the forms", plan["headline"])
        self.assertIn("open each page", plan["headline"])
        self.assertIn("no application form", plan["headline"])
        self.assertIn("Nothing has been submitted", plan["headline"])
        self.assertNotIn("filled", " ".join(plan["consolidated_summary"].split("Milo:")[1:2]).replace("filled 0", ""))
        self.assertIn("CV ready. Application form not filled", self.tracker()["Acme"]["notes"])

    def test_spanish_headline(self):
        os.environ["HF_MOCK_MODE"] = "noform"
        plan = self.run_request("Aplica a las 3 mejores oportunidades")
        self.assertIn("No se ha enviado nada", plan["headline"])


class RegressionTests(BaseNora):
    def test_existing_specialist_workflows_still_run(self):
        for msg, wf in (("Check what new opportunities are available today", [("piper", "today_summary")]),
                        ("Revisa mi pipeline y reflexiona sobre estrategia", [("piper", "review_pipeline"), ("echo", "reflect_search_strategy")]),
                        ("Revisa mi CV", [("milo", "review_improve_cv")]),
                        ("Prepara el seguimiento", [("piper", "draft_followup")])):
            # Epsilon is the tracker row already applied to: the only one a follow-up can honestly be drafted for
            pl = receptionist.plan_request(self.data, msg, context={"force_new": True, "company": "Epsilon", "role": "Designer"})
            self.assertEqual(sorted(self.workflows(pl)), sorted(wf), msg)
            done = receptionist.execute_plan(self.data, pl["id"], sync=True)
            self.assertIn(done["status"], ("completed", "waiting_user"), (msg, done["status"], done["consolidated_summary"]))

    def test_there_is_no_submit_path_in_nora(self):
        self.run_request("Apply to the 3 top opportunities and submit them")
        self.run_request("Envía las candidaturas ahora", context={"force_new": True})
        self.assertFalse([c for c in self.browser_cmds() if c["cmd"] == "click"])
        self.assertEqual(review_queue.list_items(self.data, status="submitted"), [])
        self.assertEqual(self.tracker()["Acme"]["status"], "ready to review", "never 'applied': that is the person's action")
        for it in review_queue.list_items(self.data):
            self.assertEqual(it["status"], "ready_for_review")
            with self.assertRaises(review_queue.ApprovalRequired):
                review_queue.decide(self.data, it["id"], "mark_submitted", actor="reception", confirm=True)

    def test_recent_requests_and_clarifications_are_not_duplicated(self):
        for _ in range(3):
            receptionist.plan_request(self.data, "Adapt my CV to this position")
            receptionist.plan_request(self.data, "Apply to the 3 top opportunities")
        self.assertEqual(len(receptionist.list_plans(self.data)), 2)


class HttpTests(BaseNora):
    def setUp(self):
        super().setUp()
        self.port = serve.free_port(18900)
        serve.Handler.data_dir = self.data
        serve.Handler.token = "tok-nora"
        serve.Handler.port = self.port
        self.httpd = serve._HireframeHTTPServer(("127.0.0.1", self.port), serve.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        super().tearDown()

    def call(self, path, body=None):
        req = urllib.request.Request("http://127.0.0.1:%d/api/%s" % (self.port, path), headers={"X-Hireframe-Token": "tok-nora", "Content-Type": "application/json"},
                                     data=json.dumps(body).encode() if body is not None else None, method="POST" if body is not None else "GET")
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read().decode())

    def test_acceptance_request_through_the_real_endpoint(self):
        res = self.call("reception/ask", {"message": "apply to the 3 top opportunities", "lang": "en"})
        self.assertTrue(res["ok"])
        self.assertNotEqual(res["plan"]["status"], "clarification_needed", "the reported defect")
        self.assertEqual(len(res["plan"]["steps"]), 6)
        plan = res["plan"]
        for _ in range(100):
            plan = self.call("reception/plan/" + res["plan"]["id"])
            if plan["status"] not in ("ready", "running"):
                break
            time.sleep(0.2)
        self.assertEqual(plan["status"], "waiting_user", plan["consolidated_summary"])
        self.assertEqual([x["company"] for x in plan["selection"]], ["Acme", "Beta", "Gamma"])
        again = self.call("reception/ask", {"message": "apply to the 3 top opportunities", "lang": "en"})
        self.assertEqual(again["plan"]["id"], plan["id"], "a repeated request does not create a second plan")
        self.assertEqual(len(self.call("reception/state")["plans"]), 1)

    def test_plan_first_does_not_start(self):
        res = self.call("reception/ask", {"message": "apply to the 3 top opportunities", "lang": "en", "auto_execute": False})
        self.assertEqual(res["plan"]["status"], "proposed")
        time.sleep(0.5)
        self.assertEqual(self.call("reception/plan/" + res["plan"]["id"])["status"], "proposed")
        self.assertEqual(self.browser_cmds(), [])

    def test_clarification_comes_back_once(self):
        res = self.call("reception/ask", {"message": "Adapt my CV to this position", "lang": "en"})
        pl = res["plan"]
        self.assertEqual(pl["status"], "clarification_needed")
        self.assertEqual(json.dumps(pl).count(pl["clarification_question"]), 1)

    def test_direct_form_url_in_chat_is_used_for_prepare_applications(self):
        direct_url = "https://ats.example.com/postings/123/applications/new"
        res = self.call("reception/ask", {
            "message": "El formulario esta aquí: " + direct_url,
            "lang": "es",
            "auto_execute": False,
        })
        pl = res["plan"]
        self.assertEqual(pl["status"], "proposed")
        rank_step = next(s for s in pl["steps"] if s["workflow_or_recipe"] == "rank_opportunities")
        self.assertEqual(rank_step["params"].get("url"), direct_url)


if __name__ == "__main__":
    unittest.main()
