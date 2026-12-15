import json
import os
import tempfile
import threading
import time
import urllib2

from naoqi import ALProxy


TURN_URL = "http://10.249.130.57:5000/conversation/turn"

MIC_THRESHOLD = 350
WAIT_FOR_SPEECH = 15.0
END_OF_TURN_SILENCE = 2.5
MAX_TURN_SECONDS = 40.0
POLL_SECONDS = 0.1
REQUEST_TIMEOUT = 180

GOODBYE = "Goodbye. It was nice talking with you."


class MyClass(GeneratedClass):

    def __init__(self):
        GeneratedClass.__init__(self)

    def onLoad(self):

        self.stopped = threading.Event()
        self.running = threading.Lock()
        self.speech_lock = threading.Lock()
        self.speech_task = None

        self.recorder = ALProxy("ALAudioRecorder")
        self.audio = ALProxy("ALAudioDevice")
        self.tts = ALProxy("ALTextToSpeech")

        self.logger.info("T08 initialized successfully!")

    def onUnload(self):

        self.stopped.set()

        with self.speech_lock:

            if self.speech_task is not None:
                self.tts.stopAll()

    def onInput_onStop(self):

        self.onUnload()

    def onInput_onStart(self):

        if not self.running.acquire(False):
            return

        self.stopped.clear()

        threading.Thread(target=self._run).start()

    def _say(self, text):

        with self.speech_lock:

            if self.stopped.is_set():
                return

            if isinstance(text, unicode):
                text = text.encode("utf-8")

            self.logger.info("Pepper speaking: " + text)

            task = self.tts.post.say(text)

            self.speech_task = task

        try:

            self.tts.wait(task, 0)

        finally:

            with self.speech_lock:
                self.speech_task = None

        self.stopped.wait(0.35)

    def _capture(self, path):

        self.logger.info("T08 listening")

        self.recorder.startMicrophonesRecording(
            path,
            "wav",
            16000,
            [0, 0, 1, 0]
        )

        try:

            started = time.time()
            last_loud = None
            last_log = 0
            loud_samples = 0

            while not self.stopped.is_set():

                now = time.time()

                energy = self.audio.getFrontMicEnergy()

                if now - last_log >= 1.0:

                    self.logger.info(
                        "Microphone energy: " + str(energy)
                    )

                    last_log = now

                if energy >= MIC_THRESHOLD:

                    loud_samples += 1

                    if loud_samples >= 3:

                        if last_loud is None:
                            self.logger.info("Speech detected!")

                        last_loud = now

                else:

                    loud_samples = 0

                if (
                    last_loud is None
                    and now - started >= WAIT_FOR_SPEECH
                ):

                    self.logger.info("No speech detected.")

                    return "silence"

                if (
                    last_loud is not None
                    and now - last_loud >= END_OF_TURN_SILENCE
                ):

                    self.logger.info("Speech finished!")

                    return "speech"

                if now - started >= MAX_TURN_SECONDS:

                    self.logger.info(
                        "Maximum recording time reached."
                    )

                    if last_loud is not None:
                        return "speech"

                    return "silence"

                self.stopped.wait(POLL_SECONDS)

            return "stopped"

        finally:

            self.recorder.stopMicrophonesRecording()

            self.logger.info("Recording stopped!")

    def _submit(self, path, history):

        self.logger.info("Sending audio to laptop...")

        started = time.time()

        with open(path, "rb") as audio_file:

            audio_data = audio_file.read()

        self.logger.info(
            "Audio size: " + str(len(audio_data)) + " bytes"
        )

        request = urllib2.Request(
            TURN_URL,
            audio_data,
            {
                "Content-Type": "audio/wav",
                "X-Pepper-History": json.dumps(
                    history,
                    ensure_ascii=True
                )
            }
        )

        response = urllib2.urlopen(
            request,
            timeout=REQUEST_TIMEOUT
        )

        try:

            result = json.load(response)

            self.logger.info(
                "Response received after %.2f seconds"
                % (time.time() - started)
            )

            return result

        finally:

            response.close()

    def _wait_until_quiet(self):

        deadline = time.time() + WAIT_FOR_SPEECH

        quiet_since = time.time()

        while (
            not self.stopped.is_set()
            and time.time() < deadline
        ):

            now = time.time()

            energy = self.audio.getFrontMicEnergy()

            if energy >= MIC_THRESHOLD:

                quiet_since = now

            elif now - quiet_since >= END_OF_TURN_SILENCE:

                return True

            self.stopped.wait(POLL_SECONDS)

        return False

    def _conversation(self, path):

        self._say(
            "Hi, I'm Pepper. I'm ready to listen. "
            "Say goodbye when you want to stop."
        )

        history = []

        silent_turns = 0

        while not self.stopped.is_set():

            captured = self._capture(path)

            if self.stopped.is_set():
                break

            if captured == "stopped":
                break

            if captured == "silence":

                silent_turns += 1

                if not self._wait_until_quiet():
                    continue

                if silent_turns >= 2:

                    self._say(GOODBYE)

                    return

                self._say(
                    "Take your time. I'm still here."
                )

                continue

            silent_turns = 0

            result = self._submit(path, history)

            if self.stopped.is_set():
                break

            self.logger.info(
                "Waiting for room to become quiet..."
            )

            if not self._wait_until_quiet():

                self.logger.info(
                    "Room is not quiet. Listening again."
                )

                continue

            status = result.get("status", "")

            self.logger.info("T08 result: " + status)

            if status == "end":

                self._say(GOODBYE)

                return

            if status == "repeat":

                self._say(
                    "I didn't catch that. "
                    "Could you say it again?"
                )

                continue

            if status != "reply":

                raise ValueError(
                    "Unexpected conversation status"
                )

            transcript = result.get("transcript", "")
            reply = result.get("reply", "")

            self.logger.info(
                u"You said: " + transcript
            )

            self.logger.info(
                u"Pepper replied: " + reply
            )

            self._say(reply)

            history.extend([
                transcript[:600],
                reply[:600]
            ])

            history = history[-6:]

    def _run(self):

        path = None

        energy_enabled = False

        try:

            self.tts.setLanguage("English")

            self.audio.enableEnergyComputation()

            energy_enabled = True

            self.logger.info(
                "Microphone energy computation enabled!"
            )

            descriptor, path = tempfile.mkstemp(
                suffix=".wav",
                dir="/home/nao"
            )

            os.close(descriptor)

            self._conversation(path)

        except Exception as error:

            self.logger.error(
                "T08 conversation failed: " + str(error)
            )

            if (
                energy_enabled
                and not self.stopped.is_set()
                and self._wait_until_quiet()
            ):

                self._say(
                    "I couldn't continue our conversation. "
                    "Please try again."
                )

        finally:

            try:

                if path is not None and os.path.exists(path):

                    os.unlink(path)

                if energy_enabled:

                    self.audio.disableEnergyComputation()

            finally:

                self.running.release()

                self.logger.info(
                    "T08 conversation finished."
                )

                if not self.stopped.is_set():

                    self.onStopped()