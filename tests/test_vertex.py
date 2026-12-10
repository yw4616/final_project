import json
import os
import unittest
from contextlib import nullcontext
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from carelog.app import app
from carelog.vertex import VertexSettings

CLIENT = TestClient(app)
NOTE = "Actually, Kiwi had diarrhea twice yesterday, not once."
TODAY = "2026-12-07"
RECORD = {
    "id": "diarrhea-yesterday", "revision": 1, "saved_at": "2026-12-06T17:00:00.000Z",
    "symptom": "diarrhea", "day": "2026-12-06", "time": None, "count": 1, "absent": False,
    "detail": None, "swallowed_at_unknown": False, "source": "Kiwi had diarrhea once yesterday.",
}
PAYLOAD = {"note": NOTE, "today": TODAY, "records": [RECORD], "mode": "auto"}


DATE_NOTE = "Actually the diarreah happens today"


def proposal(note=NOTE):
    response = CLIENT.post("/api/propose", json={**PAYLOAD, "note": note})
    response.raise_for_status()
    return response.json()


class VertexTests(unittest.TestCase):
    def test_configured_correction_uses_vertex_response(self):
        model_fields = {
            "action": "correct", "symptom": "diarrhea", "target_date_quote": "yesterday", "date_quote": None,
            "time_quote": None, "count": 2, "absent": False, "detail": None,
            "swallowed_at_unknown": False,
        }
        session = Mock()
        session.post.return_value.json.return_value = {
            "candidates": [{
                "finishReason": "STOP",
                "content": {"parts": [{"thought": True, "text": "ignored"}, {"text": json.dumps(model_fields)}]},
            }],
            "usageMetadata": {"promptTokenCount": 125, "candidatesTokenCount": 37, "thoughtsTokenCount": 4},
        }
        environment = {"GOOGLE_CLOUD_PROJECT": "care-log-course", "GOOGLE_CLOUD_LOCATION": "global",
                       "VERTEX_GEMINI_MODEL": "gemini-3.5-flash-lite"}
        with patch.dict(os.environ, environment), patch("carelog.vertex.open_vertex_session", return_value=nullcontext(session)):
            draft = proposal()
        args, options = session.post.call_args
        self.assertEqual(args[0], "https://aiplatform.googleapis.com/v1/projects/care-log-course/locations/global"
                                  "/publishers/google/models/gemini-3.5-flash-lite:generateContent")
        body = options["json"]
        self.assertEqual(body["contents"], [{"role": "user", "parts": [{"text": NOTE}]}])
        self.assertEqual(body["generationConfig"]["responseMimeType"], "application/json")
        self.assertEqual(set(body["generationConfig"]["responseSchema"]["required"]), set(model_fields))
        self.assertEqual((draft["engine"], draft["action"]), ("model", "correct"))
        self.assertEqual(draft["target_ids"], [RECORD["id"]])
        self.assertEqual(draft["observation"]["count"], 2)
        self.assertEqual((draft["input_tokens"], draft["output_tokens"]), (125, 41))

    def test_vertex_date_patch_can_omit_count_and_original_date(self):
        fields = {
            "action": "correct", "symptom": "diarrhea", "target_date_quote": None, "date_quote": "today",
            "time_quote": None, "count": None, "absent": None, "detail": DATE_NOTE,
            "swallowed_at_unknown": False,
        }
        session = Mock()
        session.post.return_value.json.return_value = {
            "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(fields)}]}}],
        }
        with patch.dict(os.environ, {"GOOGLE_CLOUD_PROJECT": "care-log-course"}), patch(
            "carelog.vertex.open_vertex_session", return_value=nullcontext(session)
        ):
            draft = proposal(DATE_NOTE)
        self.assertEqual((draft["engine"], draft["action"]), ("model", "correct"))
        self.assertEqual(draft["target_ids"], [RECORD["id"]])
        self.assertEqual(draft["observation"]["day"], TODAY)
        self.assertIsNone(draft["observation"]["count"])
        self.assertIsNone(draft["observation"]["detail"])

    def test_plain_count_update_uses_the_timeline_when_vertex_extracts_a_new_note(self):
        fields = {
            "action": "add", "symptom": "diarrhea", "target_date_quote": None, "date_quote": "yesterday",
            "time_quote": None, "count": 1, "absent": False, "detail": None,
            "swallowed_at_unknown": False,
        }
        session = Mock()
        session.post.return_value.json.return_value = {
            "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(fields)}]}}],
        }
        prior = {**RECORD, "count": 2, "source": "Kiwi had the diarrhea 2 time yesterday."}
        with patch.dict(os.environ, {"GOOGLE_CLOUD_PROJECT": "care-log-course"}), patch(
            "carelog.vertex.open_vertex_session", return_value=nullcontext(session)
        ):
            response = CLIENT.post("/api/propose", json={
                **PAYLOAD, "records": [prior], "note": "Kiwi had the diarrhea 1 time yesterday.",
            })
        response.raise_for_status()
        draft = response.json()
        self.assertEqual((draft["engine"], draft["action"]), ("model", "correct"))
        self.assertEqual(draft["target_ids"], [prior["id"]])
        self.assertTrue(draft["can_add_separately"])
        self.assertEqual(draft["observation"]["count"], 1)

    def test_incomplete_vertex_candidate_uses_explicit_fallback(self):
        session = Mock()
        session.post.return_value.json.return_value = {"candidates": [{"finishReason": "MAX_TOKENS"}]}
        with patch.dict(os.environ, {"GOOGLE_CLOUD_PROJECT": "care-log-course"}), patch(
            "carelog.vertex.open_vertex_session", return_value=nullcontext(session)
        ):
            self.assertEqual(proposal()["engine"], "built-in fallback")

    def test_regional_endpoint(self):
        settings = VertexSettings("course", "us", "gemini-3.5-flash-lite")
        self.assertIn("https://us-aiplatform.googleapis.com/v1/projects/course/locations/us/", settings.url())

    @unittest.skipUnless(os.environ.get("KIWI_LIVE_VERTEX") == "1", "set KIWI_LIVE_VERTEX=1 to call Vertex AI")
    def test_real_vertex_correction(self):
        self.assertIsNotNone(VertexSettings.configured(), "set GOOGLE_CLOUD_PROJECT first")
        draft = proposal()
        self.assertEqual(draft["engine"], "model", "Vertex AI Gemini did not return a valid draft")
        self.assertEqual(draft["action"], "correct")
        self.assertEqual(draft["target_ids"], [RECORD["id"]])
        self.assertEqual(draft["observation"]["count"], 2)
        self.assertGreater(draft["input_tokens"], 0)
        self.assertGreater(draft["output_tokens"], 0)
        print(f"Live Vertex AI correction: {draft['input_tokens']} input tokens, {draft['output_tokens']} output tokens.")


    @unittest.skipUnless(os.environ.get("KIWI_LIVE_VERTEX") == "1", "set KIWI_LIVE_VERTEX=1 to call Vertex AI")
    def test_real_vertex_date_correction(self):
        self.assertIsNotNone(VertexSettings.configured(), "set GOOGLE_CLOUD_PROJECT first")
        draft = proposal(DATE_NOTE)
        self.assertEqual(draft["engine"], "model", "Vertex AI Gemini did not return a valid draft")
        self.assertEqual(draft["action"], "correct")
        self.assertEqual(draft["target_ids"], [RECORD["id"]])
        self.assertEqual(draft["observation"]["day"], TODAY)
        self.assertIsNone(draft["observation"]["count"])


if __name__ == "__main__":
    unittest.main()
