import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from carelog.app import app

TODAY = "2026-12-07"
YESTERDAY = "2026-12-06"
CLIENT = TestClient(app)


def record(record_id, symptom, day, source, count=None):
    return dict(id=record_id, symptom=symptom, day=day, time=None, count=count, absent=False,
                detail=None, swallowed_at_unknown=False, source=source, revision=1,
                saved_at=f"{day}T15:00:00.000Z")


class CareLogEval(unittest.TestCase):
    def propose(self, note, records=(), mode="demo"):
        result = CLIENT.post("/api/propose", json=dict(note=note, today=TODAY, records=list(records), mode=mode))
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()

    def test_negative_update_is_a_new_observation(self):
        prior = record("vomit", "vomiting", YESTERDAY, "Kiwi vomited once yesterday.", 1)
        draft = self.propose("Kiwi did not vomit today.", [prior])
        self.assertEqual(draft["action"], "add")
        self.assertFalse(draft["target_ids"])
        self.assertEqual(draft["observation"]["day"], TODAY)
        self.assertTrue(draft["observation"]["absent"])
        self.assertEqual(prior["count"], 1)

    def test_explicit_correction_targets_the_matching_record(self):
        diarrhea = record("diarrhea", "diarrhea", YESTERDAY, "Kiwi had diarrhea once yesterday.", 1)
        appetite = record("appetite", "appetite", TODAY, "Kiwi ate normally today.")
        draft = self.propose("Actually, Kiwi had diarrhea twice yesterday, not once.", [diarrhea, appetite])
        self.assertEqual(draft["action"], "correct")
        self.assertEqual(draft["target_ids"], ["diarrhea"])
        self.assertEqual(draft["observation"]["count"], 2)

    def test_correction_without_date_lists_ambiguous_targets(self):
        records = [
            record("yesterday", "diarrhea", YESTERDAY, "Kiwi had diarrhea once.", 1),
            record("today", "diarrhea", TODAY, "Kiwi had diarrhea this morning."),
        ]
        draft = self.propose("Actually, Kiwi had diarrhea twice.", records)
        self.assertEqual(draft["action"], "correct")
        self.assertCountEqual(draft["target_ids"], ["today", "yesterday"])
        self.assertIsNone(draft["observation"]["day"])

    def test_ingestion_time_stays_unknown(self):
        note = "Kiwi vomited a wipe this morning, but I don't know when he swallowed it."
        draft = self.propose(note)
        observation = draft["observation"]
        self.assertEqual(observation["source"], note)
        self.assertEqual(observation["day"], TODAY)
        self.assertEqual(observation["time"], "morning")
        self.assertIsNone(observation["count"])
        self.assertTrue(observation["swallowed_at_unknown"])
        confirmed = dict(observation, id="wipe", revision=1, saved_at=f"{TODAY}T15:00:00.000Z")
        result = CLIENT.post("/api/summary", json={"pet": "Kiwi", "records": [confirmed]}).json()
        self.assertIn("Dec 7, 2026 (morning)", result["text"])
        self.assertIn("time of swallowing unknown", result["text"])
        self.assertEqual(result["input_tokens"], 0)

    def test_unspecified_observation_date_is_not_filled_in(self):
        draft = self.propose("Kiwi had diarrhea.")
        self.assertIsNone(draft["observation"]["day"])
        self.assertIsNone(draft["observation"]["time"])

    def test_demo_does_not_call_model(self):
        with patch.dict("os.environ", {"GOOGLE_CLOUD_PROJECT": "test-project"}), patch("carelog.agent.from_model") as model:
            self.assertEqual(self.propose("Kiwi vomited today.")["engine"], "built-in")
            model.assert_not_called()

    def test_model_errors_return_an_explicit_fallback(self):
        with patch.dict("os.environ", {"GOOGLE_CLOUD_PROJECT": "test-project"}), patch("carelog.agent.from_model", side_effect=ValueError):
            draft = self.propose("Kiwi did not vomit today.", mode="auto")
            self.assertEqual(draft["engine"], "built-in fallback")
            self.assertTrue(draft["observation"]["absent"])


if __name__ == "__main__":
    unittest.main()
