# T08 Conversation Flow

Evaldas Pocius · due Sunday, December 13 · estimated workload 8 hours

The uploaded Choregraphe descriptors reference `behavior_1/behavior.xar` and
`translations/translation_en_US.ts`. Bring the complete local project folder to
the robot test. The standalone server lets you try T08 with your existing
installation before editing your working Flask app.

## 1. Start the server on Windows

From the repository root in PowerShell:

```powershell
cd src/t08
py -3.11 -m pip install -r requirements.txt
ollama list
$env:PEPPER_PORT = "5001"
py -3.11 server.py
```

If `gemma3:1b` is missing, run `ollama pull gemma3:1b`. Keep Ollama running
while testing. The default Whisper model is `base` on CPU. Set
`$env:PEPPER_WHISPER_MODEL` to your working model name if it differs.
The first startup may download the model. In a second terminal run
`curl.exe http://127.0.0.1:5001/health`. Expect HTTP 200 and
`{"status":"ok"}`. Use the same Wi-Fi and laptop IPv4 address that worked
for your original Pepper setup. Make sure that port is reachable from Pepper.

Optional audio check with an English WAV recorded in advance:

```powershell
curl.exe -i -H "Content-Type: audio/wav" --data-binary "@test.wav" http://127.0.0.1:5001/conversation/turn
```

An intelligible question should return HTTP 200 with `status: reply`, a
`transcript`, and a `reply`. A WAV containing “Goodbye, Pepper” should
return `status: end`. A silent WAV should return `status: repeat` when
posted directly. The robot handles idle silence locally before sending audio.

## 2. Try it in Choregraphe

1. Copy your complete working project folder and open the copy of `pep.pml`.
2. Add a Python box. Leave the existing box in the project for comparison and
   connect the diagram's start and stop to the new box only. Connect the box's
   `onStopped` to the diagram output. Ensure any team behaviors that use the
   recorder or speak are inactive while testing T08.
3. Paste `pepper_box.py` into the box. Set `TURN_URL` to
   `http://YOUR_LAPTOP_IPV4:5001/conversation/turn`.
4. Connect Choregraphe to physical Pepper, press Play and open the Log Viewer.
   Speak after the greeting. Look for `T08 listening` in Choregraphe and
   `POST /conversation/turn` in Flask after a completed turn.
5. Start with `MIC_THRESHOLD = 350`. This is a starting point for the room.
   Lower it if soft speech consistently hits the idle timeout. Raise it if
   background sounds repeatedly keep the recording open. Adjust in small steps
   and rerun the silence and soft-speech tests after each change.

## 3. Record the robot test results

All cases are pending a physical Pepper run. Record the room, model, threshold,
observed result and pass or fail. Measure from the end of the user’s sentence
to the start of Pepper’s reply for each normal turn.

| Case | What to do | Pass condition |
| --- | --- | --- |
| Start | Press Play and wait for the greeting | One greeting, then Pepper listens |
| Back-and-forth | “I enjoy programming.” Then “What hobby did I mention?” Then ask a third question | Three replies without pressing Play again. Pepper recalls programming |
| Long answer and pause | Speak for over five seconds and pause for around two seconds mid-sentence | Pepper stays quiet and answers after you finish |
| Speech during processing | Keep talking when Flask shows an upload | Pepper waits for a quiet interval before speaking. Record any overlap |
| Unclear speech | Speak audibly but deliberately muffle the words | A low-quality transcript triggers a short request to repeat. A clear retry gets a reply |
| Idle | Wait without speaking | A check-in after roughly 12–15 seconds, then a goodbye after another idle window |
| Short reply | Ask for a long explanation | Pepper says at most two short sentences and 30 words. Note awkward clipping |
| Voice end and restart | Say “Goodbye, Pepper,” restart, then ask what hobby you mentioned | One goodbye and no further listening. The restarted session has fresh history |
| Manual stop | Stop while listening, while waiting for the laptop, and while Pepper speaks | No new reply or recording after stop. Verify speech stops and the next Play works |
| Backend failure | Stop Ollama and ask a question | A short connection failure message and the behavior ends. Restart Ollama and confirm recovery |

The robot uses front-mic energy as a turn-taking signal. It waits for 2.5
seconds of quiet after speech, then rechecks for quiet before speaking. Timing
depends on the room and speaker. A pause longer than 2.5 seconds can end the
turn. Speech during the HTTP request is not transcribed. The current build
does not interrupt its own TTS if a person starts speaking after it begins.
A recording window that reaches 40 seconds without a usable boundary is
discarded and listening restarts. These are limitations to capture in testing.

## 4. Integrate with the team backend after testing

Copy `conversation.py` next to the working laptop `server.py`. After the
existing Flask app and Faster-Whisper model are created, register the route
once, before `app.run()`:

```python
from conversation import create_blueprint

app.register_blueprint(create_blueprint(whisper_model))
```

Replace `whisper_model` with the actual variable that holds the existing
`WhisperModel`. This adds `POST /conversation/turn`. Test the team's existing
`/health`, `/chat`, `/talk`, and `/transcribe` routes with their current
clients as part of the merge. Leave the standalone server off when running
the integrated app and point `TURN_URL` at the integrated port. For the first
team test, route one audio behavior at a time through the shared model.

Run the automated checks from `src/t08` with `py -3.11 -m unittest -v`.
Four Flask checks use fake Whisper and Ollama responses. Six box checks use
simulated time and NAOqi proxies to exercise a mid-sentence pause, quiet before
speaking, a repeat and follow-up sequence, voice and idle goodbye, capture
cleanup on stop, and waiting for TTS. Use the robot test table to verify the
real components and the Choregraphe lifecycle.

For the first hardware run, keep the Choregraphe Log Viewer and Flask terminal
open. If a case fails, save the lines from the preceding `T08 listening` through
the error or result and the matching Flask request status. If no request
appears, record that and whether Pepper greeted you.
