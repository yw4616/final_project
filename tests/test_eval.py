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

    def test_plain_count_restatement_suggests_a_correction(self):
        original = "Kiwi had the diarrhea 2 time yesterday."
        first = self.propose(original)
        self.assertEqual(first["action"], "add")
        self.assertEqual(first["observation"]["count"], 2)
        prior = record("old", "diarrhea", YESTERDAY, original, 2)
        draft = self.propose("Kiwi had the diarrhea 1 time yesterday.", [prior])
        self.assertEqual(draft["action"], "correct")
        self.assertEqual(draft["target_ids"], ["old"])
        self.assertTrue(draft["can_add_separately"])
        self.assertEqual(draft["observation"]["count"], 1)

    def test_count_restatement_leaves_the_choice_between_matching_records(self):
        records = [
            record("early", "diarrhea", YESTERDAY, "Diarrhea twice yesterday morning.", 2),
            record("late", "diarrhea", YESTERDAY, "Diarrhea three times yesterday evening.", 3),
        ]
        draft = self.propose("Kiwi had diarrhea once yesterday.", records)
        self.assertEqual(draft["action"], "correct")
        self.assertCountEqual(draft["target_ids"], ["early", "late"])
        self.assertTrue(draft["can_add_separately"])

    def test_separate_episodes_and_different_times_are_added(self):
        prior = record("morning", "diarrhea", YESTERDAY, "Diarrhea twice yesterday morning.", 2)
        prior["time"] = "morning"
        for note in ("Kiwi had diarrhea once again yesterday.", "Kiwi had diarrhea once yesterday evening."):
            with self.subTest(note=note):
                draft = self.propose(note, [prior])
                self.assertEqual(draft["action"], "add")
                self.assertFalse(draft["can_add_separately"])

    def test_correction_without_date_lists_ambiguous_targets(self):
        records = [
            record("yesterday", "diarrhea", YESTERDAY, "Kiwi had diarrhea once.", 1),
            record("today", "diarrhea", TODAY, "Kiwi had diarrhea this morning."),
        ]
        draft = self.propose("Actually, Kiwi had diarrhea twice.", records)
        self.assertEqual(draft["action"], "correct")
        self.assertCountEqual(draft["target_ids"], ["today", "yesterday"])
        self.assertIsNone(draft["observation"]["day"])

    def test_date_correction_finds_the_old_symptom_with_the_users_spelling(self):
        saved = record("old", "diarrhea", YESTERDAY, "He has one time diarreah yesterday", 1)
        vomiting = record("today-vomit", "vomiting", TODAY, "Kiwi vomited twice today.", 2)
        draft = self.propose("Actually the diarreah happens today", [saved, vomiting])
        self.assertEqual(draft["action"], "correct")
        self.assertEqual(draft["target_ids"], ["old"])
        self.assertEqual(draft["observation"]["day"], TODAY)
        self.assertIsNone(draft["observation"]["count"])
        self.assertIsNone(draft["observation"]["absent"])

    def test_date_correction_can_name_the_old_date_or_leave_the_choice_to_the_owner(self):
        saved = [
            record("old", "diarrhea", YESTERDAY, "Kiwi had diarrhea once.", 1),
            record("other", "diarrhea", TODAY, "Kiwi had diarrhea three times.", 3),
        ]
        ambiguous = self.propose("Actually the diarrhea happened today.", saved)
        self.assertCountEqual(ambiguous["target_ids"], ["old", "other"])
        explicit = self.propose("Diarrhea happened today, not yesterday.", saved)
        self.assertEqual(explicit["target_ids"], ["old"])
        self.assertEqual(explicit["observation"]["day"], TODAY)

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

    def test_handoff_uses_the_corrected_date_instead_of_the_correction_sentence(self):
        instruction = "Actually the diarrhea happens today not yesterday"
        corrected = record("diarrhea", "diarrhea", TODAY, instruction, 1)
        corrected.update(revision=2, detail=instruction)
        older_source = "my pet vomit yesterday one time"
        older = record("vomit", "vomiting", YESTERDAY, older_source, 1)
        older["detail"] = older_source
        response = CLIENT.post("/api/summary", json={"pet": "Kiwi", "records": [corrected, older]})
        self.assertEqual(response.status_code, 200)
        summary = response.json()["text"]
        self.assertIn("Dec 6, 2026: vomiting reported (1 episode).", summary)
        self.assertIn("Dec 7, 2026: diarrhea reported (1 episode).", summary)
        self.assertNotIn("yesterday", summary)
        self.assertNotIn("Actually", summary)

    def test_handoff_keeps_additional_confirmed_facts(self):
        note = "Kiwi vomited this morning and a wipe was found."
        observed = record("vomit", "vomiting", TODAY, note)
        observed.update(time="morning", detail="a wipe was found")
        response = CLIENT.post("/api/summary", json={"pet": "Kiwi", "records": [observed]})
        self.assertEqual(response.status_code, 200)
        self.assertIn("A wipe was found", response.json()["text"])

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
