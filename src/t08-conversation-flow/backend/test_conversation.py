"""Contract checks with fake transcription and generation."""

import io
import json
import unittest
import wave
from types import SimpleNamespace
from unittest.mock import Mock

from flask import Flask

from conversation import MAX_AUDIO_BYTES, create_blueprint


class ConversationTest(unittest.TestCase):
    def setUp(self):
        self.model = Mock()
        self.generate = Mock(return_value="That's lovely. What do you enjoy about it?")
        app = Flask(__name__)
        app.register_blueprint(create_blueprint(self.model, self.generate))
        self.client = app.test_client()
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as audio:
            audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            audio.writeframes(b"\x00\x00" * 16000)
        self.wav = buffer.getvalue()

    def transcribe(self, text, logprob=-0.3):
        segment = SimpleNamespace(
            text=text, start=0, end=1, avg_logprob=logprob, no_speech_prob=0.1
        )
        self.model.transcribe.side_effect = lambda *args, **kwargs: (iter([segment]), None)

    def send(self, history=None, audio=None, media_type="audio/wav"):
        return self.client.post(
            "/conversation/turn",
            data=self.wav if audio is None else audio,
            content_type=media_type,
            headers={"X-Pepper-History": json.dumps(history or [])},
        )

    def test_follow_up_passes_history_and_caps_reply(self):
        self.transcribe("What do I like?")
        self.generate.return_value = " ".join(["garden"] * 45)
        response = self.send(["I like gardening.", "That's lovely."])
        self.assertEqual(response.json["status"], "reply")
        self.assertEqual(len(response.json["reply"].split()), 30)
        messages = self.generate.call_args.args[0]
        self.assertEqual([item["role"] for item in messages], [
            "system", "user", "assistant", "user",
        ])
        self.assertEqual(messages[1]["content"], "I like gardening.")

    def test_unclear_and_empty_transcript_skip_ollama(self):
        for text, probability in [("mumbled words", -1.5), ("", -0.3)]:
            with self.subTest(text=text):
                self.transcribe(text, probability)
                self.assertEqual(self.send().json, {"status": "repeat"})
        self.generate.assert_not_called()

    def test_exact_goodbye_ends_session_but_sentence_continues(self):
        self.transcribe("Goodbye, Pepper!")
        self.assertEqual(self.send().json, {"status": "end"})
        self.generate.assert_not_called()
        self.transcribe("I said goodbye to my friend.")
        self.assertEqual(self.send().json["status"], "reply")

    def test_invalid_input_and_ollama_failure(self):
        self.assertEqual(self.send(audio=b"invalid").status_code, 400)
        self.assertEqual(self.send(audio=b"0" * (MAX_AUDIO_BYTES + 1)).status_code, 413)
        self.assertEqual(self.send(media_type="text/plain").status_code, 415)
        self.transcribe("Hello.")
        self.assertEqual(self.send(["unpaired"]).status_code, 400)
        self.generate.return_value = ""
        self.assertEqual(self.send().status_code, 502)


if __name__ == "__main__":
    unittest.main()
