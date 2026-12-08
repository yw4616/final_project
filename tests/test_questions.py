import os
import unittest
from datetime import date
from unittest.mock import patch

from fastapi.testclient import TestClient

from carelog.app import app
from carelog.questions import QueryPlan
from test_eval import record

CLIENT = TestClient(app)
TODAY = "2026-12-07"
YESTERDAY = "2026-12-06"


class TimelineQuestionTests(unittest.TestCase):
    def setUp(self):
        no_project = patch.dict(os.environ, {"GOOGLE_CLOUD_PROJECT": ""})
        no_project.start()
        self.addCleanup(no_project.stop)

    def ask(self, question, records):
        response = CLIENT.post("/api/timeline-question", json={
            "question": question, "today": TODAY, "records": records,
        })
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_latest_episode_skips_the_newer_absence(self):
        yes = record("vomit", "vomiting", YESTERDAY, "Kiwi vomited once yesterday.", 1)
        no = record("no-vomit", "vomiting", TODAY, "No vomiting today.", 0)
        no["absent"] = True
        answer = self.ask("Kiwi上次什么时候吐的？", [yes, no])
        self.assertEqual(answer["record_ids"], ["vomit"])
        self.assertIn("Dec 6, 2026", answer["text"])
        self.assertIn("1 episode", answer["text"])

    def test_count_uses_the_requested_date_and_flags_missing_counts(self):
        records = [
            record("known", "diarrhea", YESTERDAY, "Twice.", 2),
            record("unknown", "diarrhea", YESTERDAY, "Loose stools."),
            record("today", "diarrhea", TODAY, "Once.", 1),
        ]
        answer = self.ask("How many diarrhea episodes were recorded yesterday?", records)
        self.assertEqual(set(answer["record_ids"]), {"known", "unknown"})
        self.assertIn("2 known episodes", answer["text"])
        self.assertIn("1 confirmed observation has no episode count", answer["text"])

    def test_empty_and_unsupported_questions_do_not_invent_answers(self):
        self.assertIn("no confirmed observations", self.ask("What did I log today?", [])["text"])
        records = [record("prior", "vomiting", YESTERDAY, "Vomited once.", 1)]
        answer = self.ask("What medicine should I give?", records)
        self.assertEqual(answer["record_ids"], [])
        self.assertIn("questions about dates", answer["text"])

    def test_gemini_plans_the_query_without_receiving_timeline_notes(self):
        old = record("prior", "vomiting", YESTERDAY, "An existing owner note.", 1)
        new = record("latest", "vomiting", TODAY, "Another existing owner note.", 2)
        plan = QueryPlan(operation="list", symptom="vomiting", start_day=date.fromisoformat(TODAY), end_day=date.fromisoformat(TODAY))
        with patch.dict(os.environ, {"GOOGLE_CLOUD_PROJECT": "test-project"}), patch(
            "carelog.questions.generate_json", return_value=(plan, 200, 30),
        ) as gemini:
            answer = self.ask("What vomiting was recorded today?", [old, new])
        self.assertEqual(answer["engine"], "model")
        self.assertEqual(answer["record_ids"], ["latest"])
        self.assertIn("vomiting (2 episodes)", answer["text"])
        self.assertNotIn("existing owner note", gemini.call_args.args[0])

    def test_week_list_includes_the_requested_period(self):
        records = [
            record("within", "vomiting", YESTERDAY, "Vomiting.", 1),
            record("older", "vomiting", "2026-11-20", "Vomiting.", 1),
        ]
        answer = self.ask("What did I log in the last seven days?", records)
        self.assertEqual(answer["record_ids"], ["within"])


class LiveTimelineQuestionTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("KIWI_LIVE_VERTEX") == "1", "set KIWI_LIVE_VERTEX=1 to call Vertex AI")
    def test_gemini_answers_from_the_correct_saved_day(self):
        old = record("prior", "vomiting", YESTERDAY, "Vomited once yesterday.", 1)
        new = record("latest", "vomiting", TODAY, "Vomited twice today.", 2)
        response = CLIENT.post("/api/timeline-question", json={
            "question": "How many times did Kiwi vomit yesterday?", "today": TODAY, "records": [old, new],
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["engine"], "model", "Vertex AI did not return a valid query plan")
        self.assertEqual(response.json()["record_ids"], ["prior"])
        self.assertIn("1 episode", response.json()["text"])
