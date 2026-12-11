"""
Simple recorder: shows a sentence, you press Enter, you read it out loud.
It saves the clip in the recordings folder with the right name,
for example dylan_normal_01.wav, so test_speech.py can use it straight away.
"""

from pathlib import Path

import sounddevice as sd   # talks to your microphone
import soundfile as sf     # saves the sound as a .wav file

SECONDS = 6          # how long each recording lasts
SAMPLE_RATE = 16000  # 16000 sound samples per second, what Whisper expects
MIC_NAME = "C920"    # part of the mic's name: "C920" = Logitech webcam, "Arctis" = headset

# Find the first microphone whose name contains MIC_NAME.
# Not found (for example on a MacBook without the webcam)? Then None = the computer's normal mic.
MIC = next((i for i, d in enumerate(sd.query_devices())
            if MIC_NAME.lower() in d["name"].lower() and d["max_input_channels"] > 0), None)
print("Using mic:", sd.query_devices(MIC, "input")["name"])

HERE = Path(__file__).parent
(HERE / "recordings").mkdir(exist_ok=True)

# Read the sentences, same file as the test script uses
sentences = []
for line in (HERE / "sentences.txt").read_text(encoding="utf-8").splitlines():
    if "|" in line:
        number, text = line.split("|", 1)
        sentences.append((number.strip(), text.strip()))

name = input("Your name (for example dylan): ").strip().lower() or "dylan"
style = input("Style: normal, slow or quiet? ").strip().lower() or "normal"

for number, text in sentences:
    print(f"\nSentence {number}:  {text}")
    answer = input("Press Enter, then read it out loud (type s to skip, q to stop): ").strip().lower()
    if answer == "q":
        break
    if answer == "s":
        continue

    print(f"  Recording for {SECONDS} seconds... speak now")
    audio = sd.rec(SECONDS * SAMPLE_RATE, samplerate=SAMPLE_RATE, channels=1, device=MIC)
    sd.wait()  # wait until the recording is finished

    file = HERE / "recordings" / f"{name}_{style}_{number}.wav"
    sf.write(file, audio, SAMPLE_RATE)
    print(f"  Saved {file.name}")

print("\nDone. Now run:  python test_speech.py")
