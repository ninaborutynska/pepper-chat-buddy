"""Standalone T08 integration server for use without an existing server.py."""

import os

from faster_whisper import WhisperModel
from flask import Flask

from conversation import create_blueprint


def main():
    app = Flask(__name__)
    model = WhisperModel(
        os.environ.get("PEPPER_WHISPER_MODEL", "base"),
        device="cpu",
        compute_type="int8",
    )
    app.register_blueprint(create_blueprint(model))
    app.add_url_rule("/health", view_func=lambda: {"status": "ok"})
    app.run(host="0.0.0.0", port=int(os.environ.get("PEPPER_PORT", "5000")))


if __name__ == "__main__":
    main()
