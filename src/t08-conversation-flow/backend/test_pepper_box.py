"""Simulate the Choregraphe box without a robot or real-time waits."""

import pathlib
import sys
import types
import unittest
from unittest.mock import Mock, patch


def load_box():
    filename = pathlib.Path(__file__).with_name("pepper_box.py")
    urllib2 = types.ModuleType("urllib2")
    naoqi = types.ModuleType("naoqi")
    naoqi.ALProxy = Mock()
    scope = {"GeneratedClass": object}
    with patch.dict(sys.modules, {"urllib2": urllib2, "naoqi": naoqi}):
        exec(compile(filename.read_bytes(), str(filename), "exec"), scope)
    return scope


class SimulatedClock:
    def __init__(self):
        self.now = 0.0
        self.stopped = False

    def time(self):
        return self.now

    def is_set(self):
        return self.stopped

    def wait(self, duration):
        self.now += duration
        return self.stopped


class PepperBoxTest(unittest.TestCase):
    def setUp(self):
        self.scope = load_box()
        self.box = self.scope["MyClass"]()
        self.box.onLoad()
        self.box.logger = Mock()
        self.box.audio = Mock()
        self.box.recorder = Mock()
        self.box.tts = Mock()
        self.clock = SimulatedClock()
        self.scope["time"] = self.clock
        self.box.stopped = self.clock

    def test_mid_sentence_pause_does_not_close_recording(self):
        self.box.audio.getFrontMicEnergy.side_effect = lambda: (
            600 if self.clock.now < 1 or 3 <= self.clock.now < 4 else 0
        )
        self.assertEqual(self.box._capture("unused.wav"), "speech")
        self.assertAlmostEqual(self.clock.now, 6.5, delta=0.2)
        self.box.recorder.stopMicrophonesRecording.assert_called_once()

    def test_quiet_guard_waits_while_person_is_speaking(self):
        self.box.audio.getFrontMicEnergy.side_effect = lambda: (
            600 if self.clock.now < 4 else 0
        )
        self.assertTrue(self.box._wait_until_quiet())
        self.assertAlmostEqual(self.clock.now, 6.5, delta=0.2)

    def test_repeat_follow_up_and_goodbye(self):
        self.box._capture = Mock(return_value="speech")
        self.box.audio.getFrontMicEnergy.return_value = 0
        self.box._say = Mock()
        submitted_history = []
        replies = iter([
            {"status": "repeat"},
            {"status": "reply", "transcript": "I like games.", "reply": "Nice!"},
            {"status": "reply", "transcript": "What do I like?", "reply": "Games."},
            {"status": "end"},
        ])

        def submit(path, history):
            submitted_history.append(list(history))
            return next(replies)

        self.box._submit = submit
        self.box._conversation("unused.wav")
        spoken = [call.args[0] for call in self.box._say.call_args_list]
        self.assertEqual(spoken[1:], [
            "I didn't catch that. Could you say it again?",
            "Nice!", "Games.", self.scope["GOODBYE"],
        ])
        self.assertEqual(submitted_history[:3], [[], [], ["I like games.", "Nice!"]])
        self.assertEqual(self.box._capture.call_count, 4)

    def test_idle_check_in_then_goodbye(self):
        self.box.audio.getFrontMicEnergy.return_value = 0
        self.box._submit = Mock()
        self.box._say = Mock()
        self.box._conversation("unused.wav")
        spoken = [call.args[0] for call in self.box._say.call_args_list]
        self.assertEqual(spoken[1:], [
            "Take your time. I'm still here.", self.scope["GOODBYE"],
        ])
        self.box._submit.assert_not_called()
        self.assertEqual(self.box.recorder.stopMicrophonesRecording.call_count, 2)

    def test_stop_during_recording_cleans_up_without_speaking(self):
        def stop():
            self.clock.stopped = True
            return 0

        self.box.audio.getFrontMicEnergy.side_effect = stop
        self.box._say = Mock()
        self.box._submit = Mock()
        self.box._conversation("unused.wav")
        self.box._say.assert_called_once()  # Greeting only.
        self.box.recorder.stopMicrophonesRecording.assert_called_once()
        self.box._submit.assert_not_called()

    def test_tts_waits_for_playback_before_returning(self):
        self.box.tts.post.say.return_value = 7
        self.box._say("One reply.")
        self.box.tts.post.say.assert_called_once_with(b"One reply.")
        self.box.tts.wait.assert_called_once_with(7, 0)
        self.assertAlmostEqual(self.clock.now, 0.35)


if __name__ == "__main__":
    unittest.main()
