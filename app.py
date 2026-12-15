"""Localhost static server matching Netlify deployment for Bobby Customized Sticker Portal."""

from __future__ import annotations

from pathlib import Path

from flask import Flask, send_from_directory

ROOT_DIR = Path(__file__).resolve().parent
app = Flask(__name__, static_folder=str(ROOT_DIR / "assets"), static_url_path="/assets")


@app.get("/")
def index():
    return send_from_directory(ROOT_DIR, "index.html")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5050, debug=False)
