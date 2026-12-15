"""Preview-first localhost Flask portal for Bobby Customized Sticker Portal."""

from __future__ import annotations

import io
import threading
import uuid
import zipfile
from collections import OrderedDict
from urllib.parse import quote

from flask import Flask, abort, jsonify, render_template, request, send_file

from generator import SPECS, generate_sticker_set_bytes

app = Flask(__name__)

MAX_CACHED_SETS = 20
_CACHE_LOCK = threading.Lock()
_PREVIEW_CACHE: OrderedDict[str, dict] = OrderedDict()


def _store_preview(generated: dict) -> dict:
    token = uuid.uuid4().hex[:12]
    files = {item["filename"]: item["bytes"] for item in generated["images"]}
    entry = {
        "token": token,
        "name": generated["name"],
        "folder_name": generated["folder_name"],
        "files": files,
        "images": [
            {
                "key": item["key"],
                "label": item["label"],
                "filename": item["filename"],
                "width_px": item["width_px"],
                "height_px": item["height_px"],
                "width_cm": item["width_cm"],
                "height_cm": item["height_cm"],
                "size_bytes": item["size_bytes"],
                "preview_url": f"/api/preview/{token}/files/{quote(item['filename'])}",
                "download_url": f"/api/preview/{token}/files/{quote(item['filename'])}?download=1",
            }
            for item in generated["images"]
        ],
    }
    with _CACHE_LOCK:
        _PREVIEW_CACHE[token] = entry
        _PREVIEW_CACHE.move_to_end(token)
        while len(_PREVIEW_CACHE) > MAX_CACHED_SETS:
            _PREVIEW_CACHE.popitem(last=False)
    return entry


def _get_preview(token: str) -> dict:
    with _CACHE_LOCK:
        entry = _PREVIEW_CACHE.get(token)
        if entry is None:
            abort(404, description="Preview expired. Please click Generate again.")
        _PREVIEW_CACHE.move_to_end(token)
        return entry


@app.get("/")
def index():
    return render_template("index.html")


@app.post("/api/generate")
def api_generate():
    payload = request.get_json(silent=True) or {}
    raw_name = str(payload.get("name", "")).strip()
    if not raw_name:
        return jsonify({"error": "Please enter a name to generate stickers."}), 400
    if len(raw_name) > 60:
        return jsonify({"error": "Name must be 60 characters or fewer."}), 400

    try:
        generated = generate_sticker_set_bytes(raw_name)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    entry = _store_preview(generated)
    return (
        jsonify(
            {
                "set": {
                    "token": entry["token"],
                    "name": entry["name"],
                    "folder_name": entry["folder_name"],
                    "zip_url": f"/api/preview/{entry['token']}/zip",
                    "images": entry["images"],
                }
            }
        ),
        200,
    )


@app.get("/api/preview/<token>/files/<filename>")
def serve_preview_file(token: str, filename: str):
    entry = _get_preview(token)
    png_bytes = entry["files"].get(filename)
    if png_bytes is None:
        abort(404, description="Sticker PNG not found.")

    as_attachment = request.args.get("download") == "1"
    download_name = f"{entry['folder_name']} - {filename}" if as_attachment else filename
    return send_file(
        io.BytesIO(png_bytes),
        mimetype="image/png",
        as_attachment=as_attachment,
        download_name=download_name,
    )


@app.get("/api/preview/<token>/zip")
def download_preview_zip(token: str):
    entry = _get_preview(token)
    folder = entry["folder_name"]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for spec in SPECS:
            png_bytes = entry["files"].get(spec.output_filename)
            if png_bytes is not None:
                zf.writestr(f"{folder}/{spec.output_filename}", png_bytes)
    buf.seek(0)
    return send_file(
        buf,
        mimetype="application/zip",
        as_attachment=True,
        download_name=f"{folder}.zip",
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5050, debug=False)
