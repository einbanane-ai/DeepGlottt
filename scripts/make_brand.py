"""Render DeepGlottt's brand images into assets/brand/ (sources for web/scripts/sync-logo-assets.mjs).

    python scripts/make_brand.py path/to/Nunito.ttf

The mark: four overlapping circles in the language colours used across the app
(German gold, French blue, Polish red, Japanese pink). Where they overlap is the
point of the project: what your languages share. The wordmark is Nunito ExtraBold
(SIL Open Font License, https://github.com/googlefonts/nunito).
"""

from __future__ import annotations

from pathlib import Path
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets/brand"
COLORS = {
    "de": (212, 167, 44),
    "fr": (79, 127, 214),
    "pl": (217, 83, 79),
    "ja": (194, 71, 122),
}
INK = (24, 24, 27)
SCALE = 4  # draw large, downsample for smooth edges


def mark(size: int = 1024, mono: tuple[int, int, int] | None = None) -> Image.Image:
    big = size * SCALE
    canvas = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    radius = big * 0.27
    offset = big * 0.165
    centre = big / 2
    # Diamond arrangement: top, right, bottom, left.
    spots = [(0, -1), (1, 0), (0, 1), (-1, 0)]
    for (dx, dy), colour in zip(spots, COLORS.values()):
        cx, cy = centre + dx * offset, centre + dy * offset
        layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        fill = (*(mono or colour), 200 if mono is None else 150)
        ImageDraw.Draw(layer).ellipse(
            (cx - radius, cy - radius, cx + radius, cy + radius), fill=fill
        )
        canvas = Image.alpha_composite(canvas, layer)
    # The shared centre: where all four overlap.
    core = big * 0.075
    ImageDraw.Draw(canvas).ellipse(
        (centre - core, centre - core, centre + core, centre + core),
        fill=(255, 255, 255, 235) if mono is None else (*mono, 255),
    )
    return canvas.resize((size, size), Image.LANCZOS)


def font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    face = ImageFont.truetype(str(path), size)
    try:
        face.set_variation_by_name("ExtraBold")
    except (OSError, ValueError):
        pass
    return face


def word(font_path: Path, height: int, colour: str) -> Image.Image:
    text = "DeepGlottt"
    face = font(font_path, height * SCALE)
    left, top, right, bottom = face.getbbox(text)
    w, h = right - left, bottom - top
    mask = Image.new("L", (w + 8 * SCALE, h + 8 * SCALE), 0)
    ImageDraw.Draw(mask).text((4 * SCALE - left, 4 * SCALE - top), text, font=face, fill=255)
    if colour == "color":
        # "Deep" in ink-blue, "Glottt" sweeping through the four language colours.
        fill = Image.new("RGBA", mask.size, (0, 0, 0, 0))
        split = face.getbbox("Deep")[2] - left + 4 * SCALE
        stops = list(COLORS.values())
        px = fill.load()
        for x in range(mask.size[0]):
            if x < split:
                c = (96, 132, 210)
            else:
                t = (x - split) / max(1, mask.size[0] - split) * (len(stops) - 1)
                i = min(int(t), len(stops) - 2)
                f = t - i
                c = tuple(
                    round(stops[i][k] + (stops[i + 1][k] - stops[i][k]) * f) for k in range(3)
                )
            for y in range(mask.size[1]):
                px[x, y] = (*c, 255)
    else:
        fill = Image.new("RGBA", mask.size, (*INK, 255))
    fill.putalpha(ImageChops.multiply(fill.getchannel("A"), mask))
    return fill.resize((mask.size[0] // SCALE, mask.size[1] // SCALE), Image.LANCZOS)


def full(font_path: Path, colour: str) -> Image.Image:
    height = 300
    icon = mark(height, None if colour == "color" else INK)
    text = word(font_path, int(height * 0.48), colour)
    gap = int(height * 0.12)
    canvas = Image.new("RGBA", (icon.width + gap + text.width, height), (0, 0, 0, 0))
    canvas.alpha_composite(icon, (0, 0))
    canvas.alpha_composite(text, (icon.width + gap, (height - text.height) // 2))
    return canvas


def main() -> int:
    font_path = Path(sys.argv[1])
    OUT.mkdir(parents=True, exist_ok=True)
    mark(1024).save(OUT / "color-logo.png")
    mark(1024, INK).save(OUT / "black-logo.png")
    for colour in ("color", "black"):
        word(font_path, 260, colour).save(OUT / f"{colour}-word.png")
        full(font_path, colour).save(OUT / f"{colour}-full.png")
    print(f"Wrote brand images to {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
