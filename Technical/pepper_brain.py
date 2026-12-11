# -*- coding: utf-8 -*-
"""
pepper_brain.py - gives Pepper its Chat Buddy personality.

What it does:
  1. Loads the system prompt from pepper_system_prompt.md and fills in
     the {care_home_name}, {date_time} and {activities_today} variables.
  2. Keeps the conversation history, so Pepper remembers what was said
     earlier in this conversation (and forgets it when it ends).
  3. Sends what the resident said to the AI model, together with the prompt.
  4. Takes out the [PAGE ...] tag, sends the page, and returns only the
     words Pepper should say out loud.

Works with Python 2.7 (old NAOqi SDK) and Python 3.

Try it without the robot:  python pepper_brain.py
"""
from __future__ import print_function

import datetime
import io
import re

PROMPT_FILE = "pepper_system_prompt.md"
MAX_MESSAGES = 20  # how much of the conversation the AI sees (even number)

PAGE_TAG = re.compile(r"^\s*\[PAGE (urgent|normal):\s*(.*?)\]\s*$",
                      re.IGNORECASE | re.MULTILINE)

try:
    read_line = raw_input  # Python 2.7
except NameError:
    read_line = input      # Python 3


def load_system_prompt(care_home_name, activities_today):
    """Read the prompt (the part between the two --- lines) and fill it in."""
    with io.open(PROMPT_FILE, encoding="utf-8") as f:
        parts = f.read().split("\n---\n")
    prompt = parts[1].strip()

    now = datetime.datetime.now().strftime("%A %d %B %Y, %H:%M")
    prompt = prompt.replace("{care_home_name}", care_home_name)
    prompt = prompt.replace("{date_time}", now)
    prompt = prompt.replace("{activities_today}",
                            activities_today or "none listed")
    return prompt


def split_page(reply):
    """Return (words to say, page or None). A page is (level, reason)."""
    match = PAGE_TAG.search(reply)
    if not match:
        return reply.strip(), None
    level = match.group(1).lower()
    reason = match.group(2).strip()
    spoken = PAGE_TAG.sub("", reply).strip()
    return spoken, (level, reason)


def send_page(level, reason):
    """Alert a caregiver. For now it prints; swap in your real alert.

    Ideas for the prototype: show it on Pepper's tablet, send a message to a
    phone, or show it on a laptop screen. Never add names or store pages.
    """
    print("*** PAGE TO CAREGIVER ({0}): {1} ***".format(level.upper(), reason))


def call_model(system_prompt, messages):
    """Send the prompt + conversation to your AI model and return its reply.

    Replace this with the AI call your group already uses on Pepper:
      - system_prompt goes in as the system prompt / instructions
      - messages is the conversation: a list of
        {"role": "user" or "assistant", "content": "..."}
      - return the reply as plain text
    """
    raise NotImplementedError("Put your AI model call in call_model()")


class PepperBrain(object):

    def __init__(self, care_home_name="the Experimenteerhuis",
                 activities_today=""):
        self.system_prompt = load_system_prompt(care_home_name,
                                                activities_today)
        self.messages = []

    def reply_to(self, heard_text):
        """Give it what speech-to-text heard; get back what Pepper says."""
        self.messages.append({"role": "user", "content": heard_text})
        reply = call_model(self.system_prompt,
                           self.messages[-MAX_MESSAGES:])
        self.messages.append({"role": "assistant", "content": reply})

        spoken, page = split_page(reply)
        if page:
            send_page(*page)
        return spoken

    def end_conversation(self):
        """Forget everything: nothing is kept after a conversation."""
        self.messages = []


# How it fits on Pepper (in the conversation-flow code), roughly:
#
#   tts = session.service("ALTextToSpeech")
#   tts.setLanguage("English")
#   brain = PepperBrain(activities_today="coffee in the living room at three o'clock")
#
#   heard = ...  # text from Dylan's speech-to-text
#   tts.say(brain.reply_to(heard))
#   ...
#   brain.end_conversation()  # when the resident walks away or says goodbye


if __name__ == "__main__":
    brain = PepperBrain(
        activities_today="coffee in the living room at three o'clock")
    print("Type what Riet says. Type 'quit' to stop.\n")
    while True:
        heard = read_line("Riet: ").strip()
        if heard.lower() == "quit":
            brain.end_conversation()
            break
        if heard:
            print("Pepper: " + brain.reply_to(heard) + "\n")
