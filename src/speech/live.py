"""
Live speech-to-text: talk into the mic and see what Whisper hears.

How it works, in plain words:
  1. The microphone is always listening and hands us tiny pieces of sound.
  2. For each piece we check how loud it is.
  3. Loud = you are talking, so we keep the sound.
  4. Quiet for a moment after talking = you finished a sentence.
  5. Then Whisper turns that sentence into text and prints it.
This is also how Pepper would work: listen, wait for a pause, then answer.

Stop with Ctrl+C.
"""

import queue
import sys
import time

import numpy as np          # does maths on the sound numbers
import sounddevice as sd    # talks to your microphone
from faster_whisper import WhisperModel

# ---------- Settings you can change ----------
# Which Whisper model. Timed on a 10 s clip of a YouTube interview on this laptop:
#   tiny.en 0.4 s (fastest, more mistakes) | base.en 0.9 s | small 1.8 s (most accurate)
# ".en" models only do English, which makes them faster. Try: python live.py small
MODEL = sys.argv[1] if len(sys.argv) > 1 else "base.en"
LANGUAGE = "en"            # "nl" for Dutch
SAMPLE_RATE = 16000        # 16000 sound samples per second, what Whisper expects
PIECE_SECONDS = 0.1        # the mic hands us a new piece every 0.1 seconds
LOUD_ENOUGH = 0.003        # volume above this counts as talking (raise it if noise triggers it)
PAUSE_SECONDS = 0.8        # this long quiet = end of your sentence
MAX_SECONDS = 5            # never wait longer than this, in case nobody pauses (like a TV interview)
# Names Whisper should expect, so it does not write "Peppa" instead of "Pepper"
EXPECTED_NAMES = ["Pepper", "Riet", "Ingrid", "Chat Buddy"]
# Part of the mic's name: "C920" = Logitech webcam, "Arctis" = headset
# You can also pick it when starting:  python live.py small Arctis
MIC_NAME = sys.argv[2] if len(sys.argv) > 2 else "C920"

# Find the first microphone whose name contains MIC_NAME.
# Not found (for example on a MacBook without the webcam)? Then None = the computer's normal mic.
MIC = next((i for i, d in enumerate(sd.query_devices())
            if MIC_NAME.lower() in d["name"].lower() and d["max_input_channels"] > 0), None)
print("Using mic:", sd.query_devices(MIC, "input")["name"])

print(f"Loading Whisper '{MODEL}'...")
model = WhisperModel(MODEL, device="cpu", compute_type="int8")

pieces = queue.Queue()     # a waiting line: the mic puts sound in, we take it out


def mic_callback(sound, frames, time, status):
    """The mic calls this by itself every 0.1 s with a new piece of sound."""
    pieces.put(sound[:, 0].copy())


sentence = []        # the sound pieces of the sentence you are saying now
quiet_pieces = 0     # how many quiet pieces in a row since you last talked
pause_limit = int(PAUSE_SECONDS / PIECE_SECONDS)
max_pieces = int(MAX_SECONDS / PIECE_SECONDS)

with sd.InputStream(device=MIC, samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                    blocksize=int(SAMPLE_RATE * PIECE_SECONDS), callback=mic_callback):
    print(f"Listening ({LANGUAGE})... speak now. Ctrl+C to stop.\n")
    try:
        while True:
            piece = pieces.get()                   # wait for the next piece of sound
            volume = np.sqrt(np.mean(piece ** 2))  # how loud this piece is

            if volume > LOUD_ENOUGH:               # you are talking
                sentence.append(piece)
                quiet_pieces = 0
            elif sentence:                         # quiet, but you were just talking
                sentence.append(piece)
                quiet_pieces += 1

            # Sentence done: a long enough pause, or it is getting too long
            if sentence and (quiet_pieces >= pause_limit or len(sentence) >= max_pieces):
                audio = np.concatenate(sentence)
                sentence, quiet_pieces = [], 0
                if len(audio) < SAMPLE_RATE * 0.5:  # shorter than half a second = a cough or click
                    continue
                print("  ...", end="\r")
                started = time.time()
                # vad_filter = skip parts with no real voice, so noise does not become fake words like "You"
                # beam_size=1 = take the first good guess instead of comparing 5, which is faster
                # no_repeat_ngram_size=3 = never repeat the same 3 words, so it cannot get stuck saying "S- S- S- S-"
                parts, _ = model.transcribe(audio, language=LANGUAGE, vad_filter=True, beam_size=1,
                                            no_repeat_ngram_size=3,
                                            # a hint sentence with the names, so Whisper spells them right
                                            initial_prompt="A conversation with " + ", ".join(EXPECTED_NAMES) + ".")
                text = " ".join(p.text for p in parts).strip()
                if text:
                    # the number shows how long Whisper needed, so you can see the speed
                    print(f"> {text}   ({time.time() - started:.1f}s)")
    except KeyboardInterrupt:
        print("\nStopped.")
