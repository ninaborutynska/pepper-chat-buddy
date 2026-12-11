# Speech-to-text (package 1, Dylan)

Turns what a resident says into text, so the conversation flow and the AI can answer.
Whisper runs on the laptop, because Pepper's own computer is too slow for it.
Pepper is reached over SSH with `qicli`, which is already installed on Pepper.

```
resident talks -> mic -> Whisper (on the laptop) -> text -> conversation flow + AI -> Pepper talks
```

## Files

| File | What it does |
|---|---|
| `pepper_speech.py` | The part for Pepper. `listen()` returns what was said, `say(text)` makes Pepper talk. Can use the laptop mic or Pepper's own front mic. |
| `live.py` | Live demo: talk into the laptop mic and see the text appear. |
| `record.py` | Records the 8 test sentences for one person (normal, slow or quiet). |
| `test_speech.py` | Runs all recordings through two Whisper models and counts wrong words (word error rate). |
| `sentences.txt` | The 8 test sentences. |

## Setup

```
pip install -r requirements.txt        (Mac: pip3)
```

The first run downloads the Whisper model (about 150 MB). On a Mac, allow Terminal to use the microphone.

## Use it with Pepper

Pepper says its IP when you press the button on its chest. The laptop must be on the same Wi-Fi.

```
Windows:  $env:PEPPER_IP = "192.168.x.x";  $env:PEPPER_PASSWORD = "..."
Mac:      export PEPPER_IP="192.168.x.x";  export PEPPER_PASSWORD="..."

python pepper_speech.py            laptop mic, Pepper repeats what it heard
python pepper_speech.py pepper     Pepper's own front mic
```

In your own code:

```python
from pepper_speech import listen, say
text = listen()
say("Hello Riet!")
```

## Choices so far

- **Whisper, local:** free, and no audio leaves the laptop. Recordings made with Pepper's mic are deleted straight after they are turned into text.
- **base.en model:** about 0.4 s per sentence on a laptop. `small` is more accurate with names but about twice as slow.
- **English:** agreed in the group chat.
- **Speech-to-text only:** no recognising who is speaking.

## Known problems

- Names go wrong ("Flossie Dickey" became "lossy diggy", "Pepper" became "Peppa").
  Partly fixed: `EXPECTED_NAMES` in `pepper_speech.py` and `live.py` tells Whisper which names to expect.
  With it, Domile's voice note gave "Pepper" instead of "Peppa". Add residents' first names there.
- Quiet speech or speech from far away is often missed.
- Tested on WhatsApp voice notes from Nina and Domile: almost word for word, under 1 s each.
- Not tested on the real Pepper yet (planned for 11 Dec at the Experimenteerhuis).
