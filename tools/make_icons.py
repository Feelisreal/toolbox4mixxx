"""Generate the app icon set (requires Pillow, build-time only)."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "mixxx_studio" / "web" / "assets"
BUILD = ROOT / "build"

MASTER = 1024
BASE = (22, 21, 20, 255)
INK = (13, 12, 11, 255)
OCHRE = (200, 125, 50, 255)


def _scaled(points: list[tuple[float, float]]) -> list[tuple[int, int]]:
    return [(round(x * MASTER), round(y * MASTER)) for x, y in points]


def build_master() -> Image.Image:
    icon = Image.new("RGBA", (MASTER, MASTER), BASE)
    draw = ImageDraw.Draw(icon)

    # Tectonic gable field: broad ink contour around a flat ochre rhombus.
    draw.polygon(
        _scaled([(0.5, 0.065), (0.935, 0.5), (0.5, 0.935), (0.065, 0.5)]),
        fill=INK,
    )
    draw.polygon(
        _scaled([(0.5, 0.13), (0.87, 0.5), (0.5, 0.87), (0.13, 0.5)]),
        fill=OCHRE,
    )

    # One quiet gable in the centre of the rhombus.
    draw.polygon(
        _scaled([(0.5, 0.28125), (0.71875, 0.671875), (0.28125, 0.671875)]),
        fill=INK,
    )

    return icon


def main() -> int:
    ASSETS.mkdir(parents=True, exist_ok=True)
    BUILD.mkdir(parents=True, exist_ok=True)
    master = build_master()

    for size in (256, 512):
        master.resize((size, size), Image.Resampling.LANCZOS).save(
            ASSETS / f"icon-{size}.png"
        )

    ico_sizes = [16, 24, 32, 48, 64, 128, 256]
    ico_base = master.resize((256, 256), Image.Resampling.LANCZOS)
    ico_base.save(
        ASSETS / "favicon.ico",
        format="ICO",
        sizes=[(size, size) for size in ico_sizes],
    )
    ico_base.save(
        BUILD / "app.ico",
        format="ICO",
        sizes=[(size, size) for size in ico_sizes],
    )
    print("Icons written to", ASSETS)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
