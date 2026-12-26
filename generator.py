"""Sticker set generator that replaces 'YOUR NAME' across all 4 Charkhi sticker templates."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

DPI = 300
PX_PER_CM = DPI / 2.54

WORKSPACE_DIR = Path(__file__).resolve().parent
TEMPLATE_DIR = WORKSPACE_DIR / "Your name Photos"
FONTS_DIR = Path(r"C:\Windows\Fonts")


@dataclass(frozen=True)
class StickerSpec:
    key: str
    label: str
    source_filename: str
    output_filename: str
    width_cm: float
    height_cm: float
    # Crop box on source image (x0, y0, x1, y1), or None if full image
    crop_box: tuple[int, int, int, int] | None
    # Erase box on cropped source image (normalized 0..1: x0, y0, x1, y1)
    erase_box_norm: tuple[float, float, float, float]
    # Target text placement box on final image (normalized 0..1: cx, cy, max_w, max_h)
    text_box_norm: tuple[float, float, float, float]
    style: str  # "serif_chrome" or "sans_chrome"

    @property
    def target_size(self) -> tuple[int, int]:
        return (round(self.width_cm * PX_PER_CM), round(self.height_cm * PX_PER_CM))


SPECS: tuple[StickerSpec, ...] = (
    StickerSpec(
        key="main",
        label="Main Sticker (20.5 × 36 cm)",
        source_filename="Main sticker 36cm x 20.5cm.jpeg",
        output_filename="Main.png",
        width_cm=20.5,
        height_cm=36.0,
        crop_box=None,
        erase_box_norm=(0.04, 0.554, 0.96, 0.630),
        text_box_norm=(0.50, 0.594, 0.87, 0.076),
        style="serif_chrome",
    ),
    StickerSpec(
        key="square",
        label="Square Sticker (10 × 10 cm)",
        source_filename="Square sticker 10cm x 10cm.jpeg",
        output_filename="Square.png",
        width_cm=10.0,
        height_cm=10.0,
        crop_box=None,
        erase_box_norm=(0.11, 0.562, 0.905, 0.662),
        text_box_norm=(0.505, 0.614, 0.84, 0.102),
        style="serif_chrome",
    ),
    StickerSpec(
        key="left",
        label="Left Side Charging (9.4 × 5.3 cm)",
        source_filename="Left side ( charging ) - 9.4 x 5.3cm.jpeg",
        output_filename="Left side (charging).png",
        width_cm=9.4,
        height_cm=5.3,
        crop_box=(19, 570, 1020, 1131),
        erase_box_norm=(0.125, 0.295, 0.906, 0.458),
        text_box_norm=(0.50, 0.376, 0.72, 0.132),
        style="sans_chrome",
    ),
    StickerSpec(
        key="right",
        label="Right Side Button (14.7 × 5.3 cm)",
        source_filename="Right side ( button ) - 14.7 x 5.3cm.jpeg",
        output_filename="Right side (button).png",
        width_cm=14.7,
        height_cm=5.3,
        crop_box=(14, 675, 978, 1017),
        erase_box_norm=(0.125, 0.295, 0.905, 0.458),
        text_box_norm=(0.50, 0.376, 0.72, 0.142),
        style="sans_chrome",
    ),
)


def sanitize_folder_name(name: str) -> str:
    """Return a clean Windows-safe folder name for the given customer name."""
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", name.strip())
    cleaned = cleaned.rstrip(". ")
    if not cleaned:
        raise ValueError("Name cannot be empty.")
    return cleaned


def _pick_font_path(style: str) -> Path:
    candidates = (
        ["georgiaz.ttf", "palabi.ttf", "ANTQUABI.TTF", "timesbi.ttf"]
        if style == "serif_chrome"
        else ["seguibli.ttf", "arialbi.ttf", "verdanaz.ttf"]
    )
    for fname in candidates:
        p = FONTS_DIR / fname
        if p.exists():
            return p
    raise FileNotFoundError(f"No matching font found in {FONTS_DIR} for style {style}")


def _clean_template_base(spec: StickerSpec) -> Image.Image:
    """Load, crop, erase 'YOUR NAME' (preserving red glows), and resize to exact 300 DPI cm size."""
    src_path = TEMPLATE_DIR / spec.source_filename
    if not src_path.exists():
        raise FileNotFoundError(f"Missing template image: {src_path}")

    im = Image.open(src_path).convert("RGB")
    if spec.crop_box is not None:
        im = im.crop(spec.crop_box)

    arr = np.array(im, dtype=np.int16)
    h, w, _ = arr.shape
    ex0, ey0, ex1, ey1 = spec.erase_box_norm
    x0, y0, x1, y1 = int(w * ex0), int(h * ey0), int(w * ex1), int(h * ey1)

    roi = arr[y0:y1, x0:x1]
    r, g, b = roi[:, :, 0], roi[:, :, 1], roi[:, :, 2]
    if spec.style == "sans_chrome":
        # Wipe neutral silver/grey text while preserving the subtle red ambient glow near edges.
        red_excess = r - np.maximum(g, b)
        roi[:, :, 0] = np.where((red_excess > 8) & (g < 35) & (b < 35), r, 0)
        roi[:, :, 1] = 0
        roi[:, :, 2] = 0
    else:
        # Remove old text & faint shadow while preserving bright red kite tail and flare glow.
        bright_red = (r > 120) & (g < 42) & (b < 42)
        roi[:, :, 0] = np.where(bright_red, r, 0)
        roi[:, :, 1] = 0
        roi[:, :, 2] = 0

    cleaned = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
    return cleaned.resize(spec.target_size, Image.Resampling.LANCZOS)


def _render_chrome_text(
    text: str,
    style: str,
    max_width: int,
    max_height: int,
) -> Image.Image:
    """Render crisp metallic 3D chrome text sized to fit within (max_width, max_height)."""
    font_path = _pick_font_path(style)
    horiz_stretch = 1.10 if style == "serif_chrome" else 1.24

    # Measure at a large reference size first, then compute exact target font size.
    ref_size = 240
    ref_font = ImageFont.truetype(str(font_path), ref_size)
    dummy = Image.new("L", (10, 10), 0)
    bbox = ImageDraw.Draw(dummy).textbbox((0, 0), text, font=ref_font)
    raw_w = max(1, (bbox[2] - bbox[0]) * horiz_stretch)
    raw_h = max(1, bbox[3] - bbox[1])

    scale = min(max_width / raw_w, max_height / raw_h)
    font_size = max(16, int(ref_size * scale))
    font = ImageFont.truetype(str(font_path), font_size)

    bbox = ImageDraw.Draw(dummy).textbbox((0, 0), text, font=font)
    text_w = max(1, bbox[2] - bbox[0])
    text_h = max(1, bbox[3] - bbox[1])
    pad = max(24, int(font_size * 0.25))

    # Draw glyph mask unstretched, then apply horizontal stretch cleanly with LANCZOS.
    mask_canvas = Image.new("L", (text_w + pad * 2, text_h + pad * 2), 0)
    ImageDraw.Draw(mask_canvas).text(
        (pad - bbox[0], pad - bbox[1]),
        text,
        font=font,
        fill=255,
    )
    stretched_w = max(1, round(mask_canvas.width * horiz_stretch))
    mask = mask_canvas.resize((stretched_w, mask_canvas.height), Image.Resampling.LANCZOS)

    # Tight alpha bounds for accurate gradient mapping across the glyph height.
    nz = mask.getbbox()
    if not nz:
        return Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    gx0, gy0, gx1, gy1 = nz
    gh = max(1, gy1 - gy0)
    gw = max(1, gx1 - gx0)

    mw, mh = mask.size
    yy = np.linspace(0.0, 1.0, mh, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, mw, dtype=np.float32)[None, :]
    # Normalize y strictly across glyph height [gy0..gy1].
    ny = np.clip((np.arange(mh, dtype=np.float32)[:, None] - gy0) / gh, 0.0, 1.0)
    nx = np.clip((np.arange(mw, dtype=np.float32)[None, :] - gx0) / gw, 0.0, 1.0)

    # Multi-stop brushed silver chrome gradient + subtle diagonal specular sheen.
    stops_y = np.array([0.00, 0.20, 0.47, 0.52, 0.70, 0.89, 1.00], dtype=np.float32)
    stops_v = np.array([255.0, 232.0, 102.0, 252.0, 206.0, 104.0, 232.0], dtype=np.float32)
    base_v = np.interp(ny, stops_y, stops_v)

    sheen = 22.0 * np.sin((nx * 3.4 - ny * 1.1) * np.pi)
    val = np.clip(base_v + sheen, 82, 255)

    # Cool silver tint (slightly brighter blue/neutral channel).
    chrome_rgb = np.stack(
        [
            np.clip(val * 0.98, 0, 255),
            np.clip(val * 0.99, 0, 255),
            np.clip(val * 1.00, 0, 255),
        ],
        axis=2,
    ).astype(np.uint8)

    # Inner bevel highlight (top-left bright rim) and bottom-right dark metallic bevel.
    mask_arr = np.array(mask, dtype=np.float32) / 255.0
    shift_px = max(1, round(font_size * 0.018))
    tl_mask = np.array(ImageChops.offset(mask, shift_px, shift_px), dtype=np.float32) / 255.0
    br_mask = np.array(ImageChops.offset(mask, -shift_px, -shift_px), dtype=np.float32) / 255.0

    top_bevel = np.clip(mask_arr - tl_mask, 0.0, 1.0)[:, :, None]
    bot_bevel = np.clip(mask_arr - br_mask, 0.0, 1.0)[:, :, None]

    lit = chrome_rgb.astype(np.float32)
    lit = np.clip(lit + top_bevel * 55.0 - bot_bevel * 95.0, 0, 255).astype(np.uint8)

    fg = Image.fromarray(lit, mode="RGB").convert("RGBA")
    fg.putalpha(mask)

    # Crisp 3D dark extrusion + soft drop shadow behind chrome letters.
    shadow_offset_x = max(2, round(font_size * 0.025))
    shadow_offset_y = max(3, round(font_size * 0.035))
    shadow_alpha = ImageChops.offset(mask, shadow_offset_x, shadow_offset_y).filter(
        ImageFilter.GaussianBlur(radius=max(1.5, font_size * 0.025))
    )
    shadow = Image.new("RGBA", (mw, mh), (5, 5, 8, 220))
    shadow.putalpha(shadow_alpha.point(lambda p: int(p * 0.85)))

    composed = Image.alpha_composite(shadow, fg)
    tight = composed.getbbox()
    return composed.crop(tight) if tight else composed


def _draw_top_right_order_number(img: Image.Image, order_text: str) -> None:
    """Draw white order text in the top-right corner of the square sticker."""
    clean = " ".join(order_text.strip().split())
    if not clean:
        return
    bw, bh = img.size
    font_path = _pick_font_path("sans_chrome")
    max_w = round(bw * 0.28)
    font_size = max(16, round(bh * 0.038))
    font = ImageFont.truetype(str(font_path), font_size)
    draw = ImageDraw.Draw(img)
    bbox = draw.textbbox((0, 0), clean, font=font)
    text_w = max(1, bbox[2] - bbox[0])
    if text_w > max_w:
        font_size = max(14, int(font_size * (max_w / text_w)))
        font = ImageFont.truetype(str(font_path), font_size)
    draw.text(
        (round(bw * 0.965), round(bh * 0.035)),
        clean,
        font=font,
        fill=(255, 255, 255, 255),
        anchor="ra",
    )


def generate_sticker_set_bytes(name: str, order_number: str = "") -> dict:
    """Generate all 4 PNG stickers in memory for `name` without writing to disk."""
    display_name = " ".join(name.strip().split())
    clean_order = " ".join(order_number.strip().split())
    if not display_name:
        raise ValueError("Please enter a valid name.")

    folder_name = sanitize_folder_name(display_name)
    results = []

    for spec in SPECS:
        base = _clean_template_base(spec).convert("RGBA")
        bw, bh = base.size

        cx_n, cy_n, max_w_n, max_h_n = spec.text_box_norm
        text_img = _render_chrome_text(
            display_name,
            spec.style,
            max_width=round(bw * max_w_n),
            max_height=round(bh * max_h_n),
        )
        tw, th = text_img.size
        paste_x = round(bw * cx_n - tw / 2)
        paste_y = round(bh * cy_n - th / 2)

        layer = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        layer.paste(text_img, (paste_x, paste_y), text_img)
        if spec.key == "square" and clean_order:
            _draw_top_right_order_number(layer, clean_order)
        final_img = Image.alpha_composite(base, layer).convert("RGB")

        buf = io.BytesIO()
        final_img.save(buf, format="PNG", dpi=(DPI, DPI), optimize=True)
        png_bytes = buf.getvalue()

        results.append(
            {
                "key": spec.key,
                "label": spec.label,
                "filename": spec.output_filename,
                "bytes": png_bytes,
                "width_px": bw,
                "height_px": bh,
                "width_cm": spec.width_cm,
                "height_cm": spec.height_cm,
                "dpi": DPI,
                "size_bytes": len(png_bytes),
            }
        )

    return {
        "name": display_name,
        "folder_name": folder_name,
        "images": results,
    }


if __name__ == "__main__":
    import sys

    test_name = " ".join(sys.argv[1:]) or "SHIVA"
    info = generate_sticker_set_bytes(test_name)
    print(f"Generated in-memory set for {info['name']} (folder={info['folder_name']})")
    for item in info["images"]:
        print(
            f"  - {item['filename']}: {item['width_px']}x{item['height_px']} px "
            f"({item['width_cm']}x{item['height_cm']} cm @ {item['dpi']} DPI, {item['size_bytes']} bytes)"
        )
