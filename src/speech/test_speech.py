"""
Pepper Chat Buddy - speech recognition test (package 1, Dylan)

What this script does, in plain words:
  1. It reads the sentences we said out loud (sentences.txt).
  2. It finds every recording in the "recordings" folder.
  3. It lets two speech-to-text models "listen" to each recording.
  4. It compares what each model heard with what was really said.
  5. It counts how many words were wrong (the word error rate, WER).
  6. It saves everything in results.csv and prints a short summary.

How to name your recordings (this is important, the script reads the name):
    name_style_number.extension
    examples:  dylan_normal_01.wav   nina_quiet_03.m4a   majed_slow_08.ogg
  - name   = who is speaking (dylan, nina, majed, evaldas, domile)
  - style  = normal, slow or quiet
  - number = the sentence number from sentences.txt (01 to 08)
  WhatsApp voice notes (.ogg / .opus) and phone recordings (.m4a) work too.
"""

import csv
import re
from pathlib import Path

import jiwer                           # counts wrong words for us
from faster_whisper import WhisperModel  # free speech-to-text that runs on your own laptop


# ---------- Settings you can change ----------

# The two options we compare. Both are Whisper, a free model that runs
# offline, so no audio leaves the laptop (good for privacy in a care home).
# "small" is fast, "medium" is slower but usually more accurate.
MODELS_TO_COMPARE = ["small", "medium"]

LANGUAGE = "en"   # English. Change to "nl" for Dutch.

HERE = Path(__file__).parent
RECORDINGS_FOLDER = HERE / "recordings"
SENTENCES_FILE = HERE / "sentences.txt"
RESULTS_FILE = HERE / "results.csv"


# ---------- Step 1: read the sentences ----------

def load_sentences():
    """Turn sentences.txt into a lookup: {"01": "Good morning, ...", ...}"""
    sentences = {}
    for line in SENTENCES_FILE.read_text(encoding="utf-8").splitlines():
        if "|" in line:
            number, text = line.split("|", 1)
            sentences[number.strip()] = text.strip()
    return sentences


# ---------- Helper: make text easy to compare ----------

def clean(text):
    """
    Make text lowercase and remove punctuation, so "Hello!" and "hello"
    count as the same word. We only want to count real word mistakes.
    """
    text = text.lower()
    text = re.sub(r"[^\w\s]", "", text)   # remove . , ? ! etc.
    return " ".join(text.split())          # remove double spaces


# ---------- Step 2: find the recordings ----------

def find_recordings():
    """Return every audio file in the recordings folder, sorted by name."""
    audio_types = {".wav", ".mp3", ".m4a", ".ogg", ".opus", ".flac"}
    return sorted(f for f in RECORDINGS_FOLDER.iterdir() if f.suffix.lower() in audio_types)


def read_file_name(file):
    """'dylan_quiet_03.wav' -> ('dylan', 'quiet', '03')"""
    parts = file.stem.split("_")
    if len(parts) != 3:
        return None
    person, style, number = parts
    return person.lower(), style.lower(), number.zfill(2)


# ---------- Steps 3 to 5: listen, compare, count ----------

def main():
    sentences = load_sentences()
    recordings = find_recordings()
    if not recordings:
        print("No recordings found. Put audio files in:", RECORDINGS_FOLDER)
        return

    rows = []  # every result ends up in here, one row per recording per model

    for model_name in MODELS_TO_COMPARE:
        print(f"\nLoading model '{model_name}' (the first time it downloads, this takes a while)...")
        # cpu + int8 = runs on any normal laptop, no special graphics card needed
        model = WhisperModel(model_name, device="cpu", compute_type="int8")

        for file in recordings:
            info = read_file_name(file)
            if info is None or info[2] not in sentences:
                print(f"  Skipping {file.name}: name should look like dylan_normal_01.wav")
                continue
            person, style, number = info
            what_was_said = sentences[number]

            # Step 3: the model listens and writes down what it heard
            pieces, _ = model.transcribe(str(file), language=LANGUAGE)
            what_model_heard = " ".join(piece.text for piece in pieces).strip()

            # Step 4 + 5: compare and count wrong words
            # WER 0.0 = perfect, 0.25 = 1 in 4 words wrong, 1.0 = everything wrong
            wer = jiwer.wer(clean(what_was_said), clean(what_model_heard))

            print(f"  {file.name:<28} WER {wer:.0%}   heard: {what_model_heard}")
            rows.append({
                "model": model_name,
                "person": person,
                "style": style,
                "sentence": number,
                "said": what_was_said,
                "heard": what_model_heard,
                "wer": round(wer, 3),
            })

    # ---------- Step 6: save and summarise ----------

    with open(RESULTS_FILE, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nAll results saved to {RESULTS_FILE.name} (open it in Excel or Google Sheets)")

    print_summary(rows, "style")    # does slow or quiet speech go worse?
    print_summary(rows, "person")   # does it struggle with one voice?


def print_summary(rows, group_by):
    """Average WER per model, split by style or by person. Lower is better."""
    print(f"\nAverage word error rate per {group_by} (lower is better):")
    groups = sorted({r[group_by] for r in rows})
    print(f"  {'':<10}" + "".join(f"{m:>10}" for m in MODELS_TO_COMPARE))
    for g in groups:
        line = f"  {g:<10}"
        for m in MODELS_TO_COMPARE:
            scores = [r["wer"] for r in rows if r["model"] == m and r[group_by] == g]
            line += f"{sum(scores) / len(scores):>10.0%}" if scores else f"{'-':>10}"
        print(line)
    line = f"  {'TOTAL':<10}"
    for m in MODELS_TO_COMPARE:
        scores = [r["wer"] for r in rows if r["model"] == m]
        line += f"{sum(scores) / len(scores):>10.0%}"
    print(line)


if __name__ == "__main__":
    main()
