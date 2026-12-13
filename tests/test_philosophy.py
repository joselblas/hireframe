import json
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VOICES_PATH = REPO / "app" / "philosophy-voices.json"


class PhilosophyVoicesTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(VOICES_PATH.read_text(encoding="utf-8"))

    def test_thinkers_include_design_and_philosophical_voices(self):
        thinkers = self.data.get("thinkers", {})
        for req in ("norman", "nielsen", "krug", "cooper", "jobs", "socrates", "epictetus", "arendt", "james", "montaigne", "laozi", "hireframe"):
            self.assertIn(req, thinkers)
            t = thinkers[req]
            self.assertTrue(t.get("name"))
            self.assertTrue(t.get("discipline", {}).get("en"))
            self.assertTrue(t.get("discipline", {}).get("es"))

    def test_interventions_bilingual_and_honest_attribution(self):
        thinkers = self.data.get("thinkers", {})
        interventions = self.data.get("interventions", [])
        self.assertGreaterEqual(len(interventions), 16)
        allowed_attr = {"inspired_by", "paraphrased_idea", "hireframe_principle", "verified_quote"}
        ids = {x["id"] for x in interventions}
        for item in interventions:
            self.assertIn(item["thinker_id"], thinkers)
            self.assertIn(item["attribution_type"], allowed_attr)
            for field in ("topic", "principle", "message", "explanation", "why_showing"):
                self.assertTrue(item[field].get("en"), f"Missing EN {field} in {item['id']}")
                self.assertTrue(item[field].get("es"), f"Missing ES {field} in {item['id']}")
            for alt in item.get("alternatives", []):
                self.assertIn(alt, ids)


if __name__ == "__main__":
    unittest.main()
