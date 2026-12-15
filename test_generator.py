"""Self-checks for in-memory sticker generation, multiple names, ZIP structure, and portal routes."""

from __future__ import annotations

import zipfile
from io import BytesIO
from pathlib import Path

from PIL import Image

from app import app
from generator import DPI, SPECS, WORKSPACE_DIR, generate_sticker_set_bytes

TEST_NAMES = ["SHIVA", "SEASONS MART", "Kitehub_India", "S.H. KITES", "BOBBY"]


def test_in_memory_generation_multiple_names():
    saved_dir = WORKSPACE_DIR / "Generated Stickers"
    assert not saved_dir.exists(), "Generated Stickers directory should not exist on disk."

    for name in TEST_NAMES:
        result = generate_sticker_set_bytes(name)
        assert result["folder_name"] == name
        assert len(result["images"]) == 4

        for spec, item in zip(SPECS, result["images"], strict=True):
            assert item["filename"] == spec.output_filename
            assert "cm" not in item["filename"].lower()
            with Image.open(BytesIO(item["bytes"])) as im:
                assert im.format == "PNG"
                assert im.size == spec.target_size
                dpi_x, dpi_y = im.info.get("dpi", (0, 0))
                assert round(dpi_x) == DPI and round(dpi_y) == DPI

    assert not saved_dir.exists(), "Generating previews must not save files to disk."


def test_portal_preview_and_zip_folder_structure():
    client = app.test_client()
    home = client.get("/")
    assert home.status_code == 200
    html = home.get_data(as_text=True)
    assert "Bobby Customized Sticker Portal" in html
    assert "300 DPI" not in html
    assert "Quick test" not in html

    bad = client.post("/api/generate", json={"name": "   "})
    assert bad.status_code == 400

    for name in ("SHIVA", "Kitehub_India", "SEASONS MART"):
        res = client.post("/api/generate", json={"name": name})
        assert res.status_code == 200
        s = res.get_json()["set"]
        assert s["folder_name"] == name
        assert len(s["images"]) == 4

        # Check preview image endpoint
        p = client.get(s["images"][0]["preview_url"])
        assert p.status_code == 200
        assert p.mimetype == "image/png"

        # Check individual PNG download endpoint
        d = client.get(s["images"][2]["download_url"])
        assert d.status_code == 200
        assert "attachment" in d.headers.get("Content-Disposition", "")

        # Check ZIP download contains folder named `<Entered Name>` with 4 PNGs
        z = client.get(s["zip_url"])
        assert z.status_code == 200
        with zipfile.ZipFile(BytesIO(z.data)) as zf:
            expected = {f"{name}/{spec.output_filename}" for spec in SPECS}
            assert set(zf.namelist()) == expected


if __name__ == "__main__":
    test_in_memory_generation_multiple_names()
    test_portal_preview_and_zip_folder_structure()
    print("All multi-name, preview-only, and ZIP folder checks passed.")
