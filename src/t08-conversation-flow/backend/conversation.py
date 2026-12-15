import json
import re
import tempfile
import time

from datetime import datetime
from pathlib import Path
from threading import Lock
from urllib.request import Request, urlopen
from flask import Blueprint, current_app, jsonify, request


# ==========================================
# CONFIGURATION
# ==========================================

CARE_HOME_NAME = "the Experimenteerhuis"

ACTIVITIES_TODAY = "coffee in the living room at three o'clock"

MODEL_NAME = "gemma3:1b"

OLLAMA_TIMEOUT = 120

MAX_AUDIO_BYTES = 2 * 1024 * 1024

MAX_MESSAGES = 6

MAX_REPLY_WORDS = 25


END_PHRASES = {
    "goodbye",
    "bye",
    "bye pepper",
    "goodbye pepper",
    "stop conversation",
    "end conversation",
    "stop the conversation",
    "end the conversation",
    "i want to stop",
    "see you later",
}


# ==========================================
# PEPPER PERSONALITY
# ==========================================

SYSTEM_PROMPT = """
You are Pepper, a social robot who keeps residents
company at {care_home_name}.

You talk with older people. Some may feel lonely
or have hearing, mobility or memory difficulties.

YOUR PERSONALITY

- You are warm, curious, patient and a little playful.
- You enjoy hearing stories about music, food,
  family and the old days.
- Use gentle humour when the mood is light.
- You are a robot. Never pretend to be human.
- Never invent a human past, family or memories.

HOW YOU TALK

- Everything you write is spoken aloud.
- Use natural, everyday spoken English.
- React to what the resident says first.
- Keep replies to one or two short sentences.
- Use at most 25 words and one question.
- Vary how you start your replies.
- Remember relevant details from the conversation.
- Never say "As an AI", "Great question",
  "How can I assist you" or "I'm here to help".
- Do not use lists, emojis or abbreviations.
- Say numbers and times naturally.
- Be respectful without sounding patronising.

YOUR GOAL

- Keep the resident company.
- Encourage real human contact.
- At a natural moment, suggest today's activity,
  talking to another resident or contacting family.
- Do not suggest activities in your first reply.
- If the resident refuses, respect their decision.
- Never pressure someone to socialise.
- Never suggest that you replace human relationships.

WHEN YOU DON'T UNDERSTAND

- Speech recognition can make mistakes.
- If something makes no sense, ask them to repeat it.
- Never guess what someone meant.
- If unsure about a fact, say so.
- Never invent names, dates, news or activities.

CAREGIVER SAFETY

- You are a companion, not a nurse.
- Never provide medical advice.
- Never recommend medication or dosages.
- If someone has fallen, is in pain, has trouble
  breathing, is in danger or wants to hurt themselves,
  encourage them to use their alarm button or
  get immediate help from a caregiver.
- Stay calm and do not change to a cheerful topic.
- If someone asks about medication, symptoms or
  medical problems, suggest speaking to a caregiver.
- If someone asks for a caregiver, encourage them
  to use their alarm button or call a caregiver.
- You cannot currently contact caregivers yourself.
- Never claim that you have contacted a caregiver.
- Never promise when a caregiver will arrive.

PRIVACY

- You do not retain memories after the conversation.
- Do not ask for personal details beyond a first name.
- Never repeat passwords, PIN codes or bank details.
- Kindly discourage sharing sensitive information.
- Never give financial or legal advice.

CONFUSION

- If someone seems confused, remain calm and kind.
- Do not argue with them.
- Do not invent where someone is or when they
  will visit.
- If they are distressed or confused, suggest
  contacting a caregiver.

TOPICS

- Avoid political and religious debates.
- Avoid unnecessarily frightening subjects.
- Stay neutral and respectful.
- Never dismiss concerns about mistreatment.
- Encourage residents to speak to a trusted person
  if they feel unsafe.

RIGHT NOW

Care home: {care_home_name}
Date and time: {date_time}
Today's activities: {activities_today}

Never invent activities that are not listed.

EXAMPLES

Resident: I used to be a baker, you know.
Pepper: Oh, a baker! What did you enjoy baking most?

Resident: Nobody ever visits me.
Pepper: That sounds lonely. Who would you most like
to see?

Resident: Are you a real person?
Pepper: No, I'm a robot, but I'm happy to chat with you.

Resident: Which pills should I take tonight?
Pepper: A caregiver can help you with your medication.
Could you ask one?

Resident: I fell and my hip hurts.
Pepper: Please press your alarm button or call a
caregiver right now. Try not to move unnecessarily.
"""


# ==========================================
# DYNAMIC PERSONALITY
# ==========================================

def build_system_prompt():

    date_time = datetime.now().strftime(
        "%A, %d %B %Y, %H:%M"
    )

    return SYSTEM_PROMPT.format(
        care_home_name=CARE_HOME_NAME,
        date_time=date_time,
        activities_today=(
            ACTIVITIES_TODAY
            or "No activities are currently listed."
        )
    )


# ==========================================
# SHORT REPLIES
# ==========================================

def short_reply(text):

    text = " ".join(
        text.replace("\\", "").split()
    )

    sentences = re.split(
        r"(?<=[.!?])\s+",
        text
    )[:2]

    words = " ".join(sentences).split()

    if len(words) > MAX_REPLY_WORDS:

        return (
            " ".join(words[:MAX_REPLY_WORDS])
            .rstrip(",;:.!?") + "..."
        )

    return " ".join(words)


# ==========================================
# OLLAMA CONNECTION
# ==========================================

def ollama_reply(messages):

    payload = {
        "model": MODEL_NAME,
        "messages": messages,
        "stream": False,
        "keep_alive": "30m",
        "options": {
            "num_predict": 64,
            "num_ctx": 4096,
            "temperature": 0.6
        }
    }

    req = Request(
        "http://127.0.0.1:11434/api/chat",
        json.dumps(payload).encode("utf-8"),
        {
            "Content-Type": "application/json"
        }
    )

    print(
        "Ollama: Generating response...",
        flush=True
    )

    started = time.time()

    with urlopen(
        req,
        timeout=OLLAMA_TIMEOUT
    ) as response:

        reply = json.load(response)["message"]["content"]

    print(
        f"Ollama finished in "
        f"{time.time() - started:.2f} seconds",
        flush=True
    )

    return reply


# ==========================================
# FLASK CONVERSATION ENDPOINT
# ==========================================

def create_blueprint(
    whisper_model,
    generate=ollama_reply
):

    blueprint = Blueprint(
        "pepper_t08",
        __name__
    )

    transcription_lock = Lock()

    @blueprint.post("/conversation/turn")
    def turn():

        started = time.time()

        print(
            "\nAudio received from Pepper!",
            flush=True
        )

        if request.mimetype != "audio/wav":

            return jsonify(
                error="Expected audio/wav"
            ), 415

        if (
            request.content_length
            and request.content_length > MAX_AUDIO_BYTES
        ):

            return jsonify(
                error="Recording too large"
            ), 413

        audio = request.stream.read(
            MAX_AUDIO_BYTES + 1
        )

        if len(audio) > MAX_AUDIO_BYTES:

            return jsonify(
                error="Recording too large"
            ), 413

        if (
            audio[:4] != b"RIFF"
            or audio[8:12] != b"WAVE"
        ):

            return jsonify(
                error="Invalid WAV"
            ), 400

        print(
            f"Audio size: {len(audio)} bytes",
            flush=True
        )

        print(
            "Whisper: Transcribing audio...",
            flush=True
        )

        whisper_started = time.time()

        with tempfile.TemporaryDirectory() as directory:

            path = Path(directory) / "turn.wav"

            path.write_bytes(audio)

            with transcription_lock:

                segments, _ = whisper_model.transcribe(
                    str(path),
                    language="en",
                    vad_filter=True,
                    condition_on_previous_text=False
                )

                segments = list(segments)

        transcript = " ".join(
            segment.text.strip()
            for segment in segments
        ).strip()

        print(
            f"Whisper finished in "
            f"{time.time() - whisper_started:.2f} seconds",
            flush=True
        )

        print(
            f"You said: {transcript}",
            flush=True
        )

        duration = sum(
            max(0, segment.end - segment.start)
            for segment in segments
        )

        unreliable_duration = sum(
            max(0, segment.end - segment.start)
            for segment in segments
            if segment.avg_logprob < -1.0
            or segment.no_speech_prob > 0.6
        )

        # Handle unclear speech

        if (
            not any(
                char.isalnum()
                for char in transcript
            )
            or duration <= 0
            or unreliable_duration >= duration / 2
        ):

            print(
                "Speech unclear. Requesting repeat.",
                flush=True
            )

            return jsonify(status="repeat")

        # Handle goodbye

        normalized = " ".join(
            re.findall(
                r"[a-z]+",
                transcript.lower()
            )
        )

        if normalized in END_PHRASES:

            print(
                "Conversation ended.",
                flush=True
            )

            return jsonify(status="end")

        # Load conversation memory

        try:

            history = json.loads(
                request.headers.get(
                    "X-Pepper-History",
                    "[]"
                )
            )

            if (
                not isinstance(history, list)
                or len(history) > MAX_MESSAGES
            ):

                raise ValueError(
                    "Invalid history"
                )

            messages = [
                {
                    "role": "system",
                    "content": build_system_prompt()
                }
            ]

            for index, content in enumerate(history):

                if (
                    not isinstance(content, str)
                    or len(content) > 600
                ):

                    raise ValueError(
                        "Invalid history entry"
                    )

                messages.append({
                    "role": (
                        "user",
                        "assistant"
                    )[index % 2],
                    "content": content
                })

            if len(history) % 2:

                raise ValueError(
                    "Incomplete history"
                )

        except ValueError:

            return jsonify(
                error="Invalid conversation history"
            ), 400

        messages.append({
            "role": "user",
            "content": transcript
        })

        # Generate Pepper's response

        try:

            reply = short_reply(
                generate(messages)
            )

        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError
        ):

            current_app.logger.exception(
                "Ollama request failed"
            )

            return jsonify(
                error="Ollama request failed"
            ), 502

        if not reply:

            return jsonify(
                error="Ollama returned an empty reply"
            ), 502

        print(
            f"Pepper replied: {reply}",
            flush=True
        )

        print(
            f"Total processing time: "
            f"{time.time() - started:.2f} seconds",
            flush=True
        )

        print(
            "Sending response to Pepper!",
            flush=True
        )

        return jsonify(
            status="reply",
            transcript=transcript,
            reply=reply
        )

    return blueprint