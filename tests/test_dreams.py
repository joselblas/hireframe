import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import hfcore  # noqa: E402
import perspective  # noqa: E402
import scout_feeds  # noqa: E402


class DreamsDataTests(unittest.TestCase):
    def test_company_matches_handles_abbreviations(self):
        self.assertTrue(hfcore.company_matches("NN/g", "Nielsen Norman Group (NN/G)"))
        self.assertTrue(hfcore.company_matches("Nielsen Norman Group", "Nielsen Norman Group (NN/G)"))
        self.assertFalse(hfcore.company_matches("NN/g", "Alder & Finch"))

    def test_csv_migration_reads_old_tracker_without_rewriting(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "tracker.csv"
            old_content = "date_found,company,role,status\n2026-01-05,Alder & Finch,Product Designer,applied\n"
            p.write_text(old_content, encoding="utf-8")

            rows = hfcore.read_csv(p)
            self.assertEqual(len(rows), 1)
            self.assertFalse(hfcore.is_dream(rows[0]))
            self.assertEqual(rows[0].get("dream", ""), "")
            self.assertEqual(rows[0].get("dream_why", ""), "")
            # File on disk must not be rewritten on read
            self.assertEqual(p.read_text(encoding="utf-8"), old_content)

            head = hfcore.tracker_head(p)
            self.assertIn("dream", head)
            self.assertIn("dream_why", head)


class DreamsScoutTests(unittest.TestCase):
    def test_dream_company_careers_html_and_news_rss(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "profile.yml").write_text(
                "work_mode: remote_only\ntarget_roles: [Product Designer]\ngeography:\n  eligible_regions: [Spain, EMEA]\n",
                encoding="utf-8",
            )
            (data / "career-context.md").write_text("Figma, design systems, WCAG.", encoding="utf-8")
            (data / "dreams.csv").write_text(
                "company,careers_url,news_url,why,added,watch_feed\n"
                "Fernwood Systems,https://fernwood.example/careers,https://fernwood.example/news.xml,Great craft,2026-03-01,1\n",
                encoding="utf-8",
            )

            careers_html = '<html><body><a href="/jobs/1">Senior Product Designer (Remote, EMEA)</a><a href="/about">About</a></body></html>'
            news_rss = """<?xml version="1.0"?><rss version="2.0"><channel><item>
                <title>Design Systems Lead (Remote, Spain)</title>
                <link>https://fernwood.example/news/ds-lead</link>
                <description>Remote anywhere in EMEA. Figma and design systems.</description>
            </item></channel></rss>"""

            def fake_get(url, timeout=20):
                return news_rss if url.endswith(".xml") else careers_html

            with patch.object(scout_feeds, "get", side_effect=fake_get):
                res = scout_feeds.run(data, {"MODEL_PROVIDER": "none"})

            self.assertEqual(res["new"], 2)
            rows = hfcore.read_csv(data / "tracker.csv")
            self.assertEqual(len(rows), 2)
            self.assertTrue(all(not hfcore.is_dream(r) for r in rows))
            self.assertTrue(all("dream watch suggestion" in r.get("notes", "") for r in rows))


class DreamsPerspectiveTests(unittest.TestCase):
    def test_dream_situations_and_guards(self):
        today = date(2026, 4, 10)
        # 1. dream_marked
        rows_marked = [{"company": "Fernwood", "role": "Designer", "dream": "1", "status": "new"}]
        self.assertEqual(perspective.situation(rows_marked, today), "dream_marked")

        # 2. dream_waiting with tunnel-vision guard
        rows_waiting = [
            {"company": "Fernwood", "role": "Designer", "dream": "1", "status": "applied", "date_applied": "2026-04-01"},
            {"company": "Mossgate", "role": "Lead UX", "status": "applied", "date_applied": "2026-04-02"},
            {"company": "Kestrel", "role": "UX", "status": "shortlisted"},
        ]
        self.assertEqual(perspective.situation(rows_waiting, today), "dream_waiting")
        ctx_w = perspective.dream_context(rows_waiting, today)
        self.assertEqual(ctx_w["other_active"], 2)
        pw = perspective.pick("auto", "dream_waiting", "en", today=today, ctx=ctx_w)
        self.assertIn("2 other active opportunities", pw["action"])

        # 3. dream_rejected day 1 vs day 2+
        rows_rej_d1 = [{"company": "Fernwood", "role": "Designer", "dream": "1", "status": "applied", "date_applied": "2026-04-01", "outcome": "rejected", "date_outcome": "2026-04-10"}]
        self.assertEqual(perspective.situation(rows_rej_d1, today), "dream_rejected")
        p_d1 = perspective.pick("auto", "dream_rejected", "en", today=today, ctx=perspective.dream_context(rows_rej_d1, today))
        self.assertTrue(p_d1.get("day1"))
        self.assertEqual(p_d1["mode"], "day1")

        rows_rej_d2 = [{"company": "Fernwood", "role": "Designer", "dream": "1", "status": "applied", "date_applied": "2026-04-01", "outcome": "rejected", "date_outcome": "2026-04-09"}]
        p_d2 = perspective.pick("auto", "dream_rejected", "en", today=today, ctx=perspective.dream_context(rows_rej_d2, today))
        self.assertFalse(p_d2.get("day1"))
        self.assertIn(p_d2["mode"], perspective.AUTO["dream_rejected"])

        # 4. avoid list respected
        p_avoid = perspective.pick("auto", "dream_marked", "en", avoid=["ikigai", "socratic"], today=today)
        self.assertNotIn(p_avoid["mode"], ("ikigai", "socratic"))

    def test_python_and_js_pick_same_line_on_same_day(self):
        today = date(2026, 4, 10)
        lines_path = REPO / "app" / "perspective-lines.json"
        js_code = r"""
const fs = require('fs');
const lines = JSON.parse(fs.readFileSync(process.argv[1], 'utf8'));
const PAUTO = {
  dream_marked: ["ikigai", "socratic", "existentialist", "critical"],
  dream_waiting: ["stoic", "balance", "pragmatist", "taoist"],
  dream_rejected: ["balance", "epicurean", "socratic", "stoic"]
};
const PMODES = ["stoic", "ikigai", "critical", "balance", "socratic", "pragmatist", "epicurean", "taoist", "existentialist", "ubuntu"];
function pickJs(sit, lang, day1, otherActive) {
  const day = Math.floor(Date.UTC(2026, 3, 10) / 86400000);
  if (sit === "dream_rejected" && day1) {
    const x = lines._dream_rejected_day1[lang][day % lines._dream_rejected_day1[lang].length];
    return { mode: "day1", line: x[0], question: x[1], action: x[2] };
  }
  const order = PAUTO[sit];
  const mode = order[day % Math.min(2, order.length)];
  const pool = lines[mode][sit + "_" + lang] || lines[mode][lang];
  const x = pool[day % pool.length];
  let act = x[2];
  if (sit === "dream_waiting" && otherActive > 0) {
    act = act + " " + lines._dream_waiting_guard[lang].replace("{n}", String(otherActive));
  }
  return { mode, line: x[0], question: x[1], action: act };
}
const out = {};
for (const lang of ["en", "es"]) {
  out["dream_marked_" + lang] = pickJs("dream_marked", lang, false, 0);
  out["dream_waiting_" + lang] = pickJs("dream_waiting", lang, false, 2);
  out["dream_rejected_d1_" + lang] = pickJs("dream_rejected", lang, true, 0);
  out["dream_rejected_d2_" + lang] = pickJs("dream_rejected", lang, false, 0);
}
console.log(JSON.stringify(out));
"""
        proc = subprocess.run(["node", "-e", js_code, str(lines_path)], capture_output=True, text=True, check=True)
        js_out = json.loads(proc.stdout)

        for lang in ("en", "es"):
            py_m = perspective.pick("auto", "dream_marked", lang, today=today)
            self.assertEqual((py_m["mode"], py_m["line"], py_m["question"], py_m["action"]),
                             (js_out[f"dream_marked_{lang}"]["mode"], js_out[f"dream_marked_{lang}"]["line"],
                              js_out[f"dream_marked_{lang}"]["question"], js_out[f"dream_marked_{lang}"]["action"]))

            py_w = perspective.pick("auto", "dream_waiting", lang, today=today, ctx={"day1": False, "other_active": 2})
            self.assertEqual((py_w["mode"], py_w["line"], py_w["question"], py_w["action"]),
                             (js_out[f"dream_waiting_{lang}"]["mode"], js_out[f"dream_waiting_{lang}"]["line"],
                              js_out[f"dream_waiting_{lang}"]["question"], js_out[f"dream_waiting_{lang}"]["action"]))

            py_r1 = perspective.pick("auto", "dream_rejected", lang, today=today, ctx={"day1": True, "other_active": 0})
            self.assertEqual((py_r1["mode"], py_r1["line"], py_r1["question"], py_r1["action"]),
                             (js_out[f"dream_rejected_d1_{lang}"]["mode"], js_out[f"dream_rejected_d1_{lang}"]["line"],
                              js_out[f"dream_rejected_d1_{lang}"]["question"], js_out[f"dream_rejected_d1_{lang}"]["action"]))

            py_r2 = perspective.pick("auto", "dream_rejected", lang, today=today, ctx={"day1": False, "other_active": 0})
            self.assertEqual((py_r2["mode"], py_r2["line"], py_r2["question"], py_r2["action"]),
                             (js_out[f"dream_rejected_d2_{lang}"]["mode"], js_out[f"dream_rejected_d2_{lang}"]["line"],
                              js_out[f"dream_rejected_d2_{lang}"]["question"], js_out[f"dream_rejected_d2_{lang}"]["action"]))


if __name__ == "__main__":
    unittest.main()
