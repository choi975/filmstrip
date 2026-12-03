from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
DOCS = ROOT / "docs"

BG = "#111113"
BORDER = "#2b2b2f"
ACCENT = "#e8b05c"
INK = "#09090b"
MOUNTAIN_DARK = "#6e5a37"
MOUNTAIN_LIGHT = "#a87d45"


def make_icon(size: int = 512) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    scale = size / 512

    def box(values):
        return tuple(round(value * scale) for value in values)

    draw.rounded_rectangle(
        box((28, 28, 484, 484)),
        radius=round(104 * scale),
        fill=BG,
        outline=BORDER,
        width=max(2, round(7 * scale)),
    )

    draw.rounded_rectangle(
        box((82, 146, 430, 368)),
        radius=round(42 * scale),
        fill="#1a1916",
        outline=ACCENT,
        width=max(2, round(10 * scale)),
    )

    hole_width = 34
    hole_height = 18
    for index in range(6):
        x = 112 + index * 49
        for y in (164, 330):
            draw.rounded_rectangle(
                box((x, y, x + hole_width, y + hole_height)),
                radius=round(5 * scale),
                fill=ACCENT,
            )

    draw.rounded_rectangle(
        box((108, 198, 404, 318)),
        radius=round(14 * scale),
        fill=INK,
        outline="#3b352a",
        width=max(1, round(3 * scale)),
    )

    draw.ellipse(
        box((326, 217, 370, 261)),
        fill=ACCENT,
    )
    draw.polygon(
        [
            (round(132 * scale), round(302 * scale)),
            (round(220 * scale), round(235 * scale)),
            (round(278 * scale), round(302 * scale)),
            (round(320 * scale), round(259 * scale)),
            (round(382 * scale), round(302 * scale)),
        ],
        fill=MOUNTAIN_DARK,
    )
    draw.polygon(
        [
            (round(258 * scale), round(302 * scale)),
            (round(320 * scale), round(259 * scale)),
            (round(382 * scale), round(302 * scale)),
        ],
        fill=MOUNTAIN_LIGHT,
    )

    return image


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    DOCS.mkdir(parents=True, exist_ok=True)
    image = make_icon(512)
    image.save(ASSETS / "filmstrip.png")
    image.save(DOCS / "icon.png")
    image.save(
        ASSETS / "filmstrip.ico",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(ASSETS / "filmstrip.ico")


if __name__ == "__main__":
    main()
