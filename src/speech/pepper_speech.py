"""
Pepper Chat Buddy - speech-to-text for Pepper (package 1, Dylan)

The big picture:
    resident talks -> microphone -> Whisper on the laptop -> text
    -> (Evaldas' conversation flow + Domile's AI) -> answer
    -> Pepper says the answer out loud

This file does the first part (sound to text) and can make Pepper talk.
Whisper runs on the laptop, because Pepper's own computer is too slow for it.

Two ways to listen:
    MIC = "laptop"  : the webcam or headset mic on the laptop (works without Pepper)
    MIC = "pepper"  : Pepper's own front microphone

How we talk to Pepper: over SSH (like a remote terminal), using "qicli",
a command-line tool that is already installed on Pepper. That way we do not
need Pepper's old Python 2 library on the laptop.

Run the demo (Pepper repeats what it heard):
    python pepper_speech.py                 (laptop mic, Pepper only talks)
    python pepper_speech.py pepper          (Pepper's own mic)
Before that, set Pepper's IP and password in this terminal
(Pepper says its IP when you press its chest button, ask Bas for the password):
    Windows:  $env:PEPPER_IP = "192.168.x.x";  $env:PEPPER_PASSWORD = "..."
    Mac:      export PEPPER_IP="192.168.x.x";  export PEPPER_PASSWORD="..."

For the others, use it in your own code like this:
    from pepper_speech import listen, say
    text = listen()          # waits until someone said a sentence, returns the text
    say("Hello Riet!")       # Pepper says it
"""

import os
import queue
import shlex
import sys
import time

import numpy as np
import sounddevice as sd
import soundfile as sf
from faster_whisper import WhisperModel

# ---------- Settings ----------
MIC = sys.argv[1] if len(sys.argv) > 1 else "laptop"   # "laptop" or "pepper"
LAPTOP_MIC_NAME = "C920"     # "C920" = Logitech webcam, "Arctis" = headset
MODEL = "base.en"            # fast English model (see live.py for the speed test)
LANGUAGE = "en"
SAMPLE_RATE = 16000          # what Whisper expects

LOUD_ENOUGH = 0.003          # volume above this counts as talking
PAUSE_SECONDS = 1.0          # this long quiet = end of a sentence (older people pause more)
MAX_SECONDS = 10             # longest sentence we wait for
PEPPER_RECORD_SECONDS = 5    # Pepper's mic: how long it listens each turn

# Names Whisper should expect. Without this it wrote "Peppa" instead of "Pepper".
# Add residents' and family names here (first names only, no surnames).
EXPECTED_NAMES = ["Pepper", "Riet", "Ingrid", "Chat Buddy"]

PEPPER_IP = os.environ.get("PEPPER_IP", "")
PEPPER_USER = "nao"          # the normal user name on Pepper
PEPPER_PASSWORD = os.environ.get("PEPPER_PASSWORD", "")

print(f"Loading Whisper '{MODEL}'...")
model = WhisperModel(MODEL, device="cpu", compute_type="int8")


# ---------- Turning sound into text ----------

def to_text(audio):
    """Give Whisper a piece of sound, get text back ("" if nobody really spoke)."""
    parts, _ = model.transcribe(
        audio, language=LANGUAGE,
        vad_filter=True,            # skip noise, so it does not invent words like "You"
        beam_size=1,                # first good guess, faster
        no_repeat_ngram_size=3,     # cannot get stuck repeating "S- S- S-"
        # a hint sentence with the names, so Whisper spells them right
        initial_prompt="A conversation with " + ", ".join(EXPECTED_NAMES) + ".",
    )
    return " ".join(p.text for p in parts).strip()


# ---------- Listening with the laptop mic ----------

def listen_laptop():
    """Listen on the laptop mic until someone says a sentence and pauses."""
    # not found (for example on a MacBook)? None = the computer's normal mic
    mic = next((i for i, d in enumerate(sd.query_devices())
                if LAPTOP_MIC_NAME.lower() in d["name"].lower() and d["max_input_channels"] > 0), None)
    pieces = queue.Queue()
    piece_seconds = 0.1
    sentence, quiet = [], 0

    with sd.InputStream(device=mic, samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                        blocksize=int(SAMPLE_RATE * piece_seconds),
                        callback=lambda s, f, t, st: pieces.put(s[:, 0].copy())):
        while True:
            piece = pieces.get()
            if np.sqrt(np.mean(piece ** 2)) > LOUD_ENOUGH:   # talking
                sentence.append(piece)
                quiet = 0
            elif sentence:                                  # quiet after talking
                sentence.append(piece)
                quiet += 1
            done = quiet >= PAUSE_SECONDS / piece_seconds or len(sentence) >= MAX_SECONDS / piece_seconds
            if sentence and done:
                audio = np.concatenate(sentence)
                sentence, quiet = [], 0
                if len(audio) >= SAMPLE_RATE * 0.5:         # ignore clicks and coughs
                    text = to_text(audio)
                    if text:
                        return text


# ---------- Talking to Pepper over SSH ----------

_ssh = None

def pepper():
    """Open the SSH connection to Pepper once, then reuse it."""
    global _ssh
    if _ssh is None:
        if not PEPPER_IP:
            raise RuntimeError('Set Pepper\'s IP first:  $env:PEPPER_IP = "192.168.x.x"')
        import paramiko
        _ssh = paramiko.SSHClient()
        _ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        _ssh.connect(PEPPER_IP, username=PEPPER_USER, password=PEPPER_PASSWORD, timeout=10)
        print(f"Connected to Pepper at {PEPPER_IP}")
    return _ssh


def run_on_pepper(command):
    """Run one command on Pepper and return what it printed."""
    _, out, err = pepper().exec_command(command)
    result = out.read().decode().strip()
    problem = err.read().decode().strip()
    if problem:
        print("  Pepper says:", problem)
    return result


def say(text):
    """Make Pepper say something out loud."""
    if not PEPPER_IP:
        print(f"  (no Pepper connected, it would say: {text})")
        return
    run_on_pepper(f"qicli call ALTextToSpeech.say {shlex.quote(text)}")


def listen_pepper():
    """
    Record a few seconds with Pepper's front microphone, copy the file to
    the laptop and turn it into text. The recording is deleted straight
    after, so nothing personal stays on Pepper or the laptop.
    """
    on_pepper = "/home/nao/chatbuddy_listen.wav"
    on_laptop = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pepper_listen.wav")

    # channels [left, right, front, rear]: only the front mic, which points at the person
    run_on_pepper(f"qicli call ALAudioRecorder.stopMicrophonesRecording")  # in case one is still running
    run_on_pepper(f"qicli call ALAudioRecorder.startMicrophonesRecording "
                  f"{on_pepper} wav {SAMPLE_RATE} [0,0,1,0]")
    print(f"  Pepper is listening for {PEPPER_RECORD_SECONDS} seconds...")
    time.sleep(PEPPER_RECORD_SECONDS)
    run_on_pepper("qicli call ALAudioRecorder.stopMicrophonesRecording")

    sftp = pepper().open_sftp()
    sftp.get(on_pepper, on_laptop)       # copy the recording to the laptop
    sftp.remove(on_pepper)               # delete it on Pepper
    sftp.close()

    audio, _ = sf.read(on_laptop, dtype="float32")
    os.remove(on_laptop)                 # delete it on the laptop too
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    return to_text(audio)


def listen():
    """Wait for one sentence and return it as text. Uses the mic chosen in MIC."""
    return listen_pepper() if MIC == "pepper" else listen_laptop()


# ---------- Demo: Pepper repeats what it heard ----------

if __name__ == "__main__":
    print(f"Mic: {MIC}.  Pepper: {PEPPER_IP or 'not connected (text only)'}.  Ctrl+C to stop.\n")
    say("Hello, I am listening.")
    try:
        while True:
            text = listen()
            if not text:
                print("  (heard nothing)")
                continue
            print(f"> {text}")
            say(f"I heard: {text}")
    except KeyboardInterrupt:
        print("\nStopped.")
