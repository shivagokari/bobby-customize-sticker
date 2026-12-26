"""Self-checks for Netlify static deployment assets, local server, and sticker specs."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from PIL import Image

from app import app
from generator import DPI, SPECS, WORKSPACE_DIR, generate_sticker_set_bytes


def test_netlify_static_assets():
    assert (WORKSPACE_DIR / "index.html").is_file()
    assert (WORKSPACE_DIR / "netlify.toml").is_file()
    assert (WORKSPACE_DIR / "assets" / "jszip.min.js").is_file()

    html = (WORKSPACE_DIR / "index.html").read_text(encoding="utf-8")
    assert "Bobby Customized Sticker Portal" in html
    assert "assets/jszip.min.js" in html
    assert "Noto Serif" not in html
    for elem_id in ("orderInput", "statToday", "statWeekly", "statMonthly", "resetToday", "resetWeekly", "resetMonthly", "bobby_sticker_stats_v2"):
        assert elem_id in html

    for spec in SPECS:
        tpl = WORKSPACE_DIR / "assets" / "templates" / f"{spec.key}.png"
        assert tpl.is_file(), f"Missing static template: {tpl}"
        assert "cm" not in spec.output_filename.lower()


def test_local_server_serves_root_and_assets():
    client = app.test_client()
    r = client.get("/")
    assert r.status_code == 200
    assert b"Bobby Customized Sticker Portal" in r.data

    js = client.get("/assets/jszip.min.js")
    assert js.status_code == 200

    for spec in SPECS:
        img = client.get(f"/assets/templates/{spec.key}.png")
        assert img.status_code == 200


def test_python_generator_reference():
    res = generate_sticker_set_bytes("BOBBY")
    res_order = generate_sticker_set_bytes("BOBBY", order_number="ORD-101")
    assert len(res["images"]) == 4
    for spec, item, item_order in zip(SPECS, res["images"], res_order["images"], strict=True):
        with Image.open(BytesIO(item["bytes"])) as im:
            assert im.format == "PNG"
            assert im.size == spec.target_size
            dpi_x, dpi_y = im.info.get("dpi", (0, 0))
            assert round(dpi_x) == DPI and round(dpi_y) == DPI
        if spec.key == "square":
            assert item["bytes"] != item_order["bytes"]
        else:
            assert item["bytes"] == item_order["bytes"]


if __name__ == "__main__":
    test_netlify_static_assets()
    test_local_server_serves_root_and_assets()
    test_python_generator_reference()
    print("All static Netlify, localhost, and PNG spec checks passed.")
