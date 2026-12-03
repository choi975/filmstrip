from __future__ import annotations

import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def lerp(a: int, b: int, fraction: float) -> int:
    return round(a + (b - a) * fraction)


def gradient(
    width: int,
    height: int,
    top: tuple[int, int, int],
    bottom: tuple[int, int, int],
) -> Image.Image:
    image = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(image)
    for y in range(height):
        fraction = y / max(1, height - 1)
        color = tuple(lerp(top[index], bottom[index], fraction) for index in range(3))
        draw.line((0, y, width, y), fill=color)
    return image


def font(size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        Path("C:/Windows/Fonts/segoeuib.ttf"),
        Path("C:/Windows/Fonts/segoeui.ttf"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return ImageFont.truetype(str(candidate), size)
    return ImageFont.load_default()


def add_series(image: Image.Image, number: str, caption: str) -> None:
    draw = ImageDraw.Draw(image, "RGBA")
    width, height = image.size
    margin = round(min(width, height) * 0.06)
    title_font = font(round(min(width, height) * 0.18))
    caption_font = font(round(min(width, height) * 0.032))
    draw.text(
        (margin, height - margin - title_font.size * 0.9),
        number,
        font=title_font,
        fill=(255, 255, 255, 225),
    )
    draw.text(
        (margin + round(title_font.size * 1.5), height - margin - caption_font.size * 1.8),
        caption,
        font=caption_font,
        fill=(255, 255, 255, 170),
    )


def save_image(
    image: Image.Image,
    path: Path,
    exif_date: str,
) -> None:
    exif = Image.Exif()
    exif[36867] = exif_date
    exif[306] = exif_date
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, quality=92, exif=exif)


def main() -> None:
    output = Path(sys.argv[1] if len(sys.argv) > 1 else ".test-images")
    output.mkdir(parents=True, exist_ok=True)

    image = gradient(1600, 1000, (238, 132, 91), (70, 42, 74))
    draw = ImageDraw.Draw(image)
    draw.ellipse((1080, 160, 1320, 400), fill=(255, 219, 148))
    draw.polygon(
        [(0, 790), (360, 430), (740, 800), (1070, 510), (1600, 850), (1600, 1000), (0, 1000)],
        fill=(51, 38, 53),
    )
    draw.polygon(
        [(0, 900), (470, 700), (900, 930), (1330, 710), (1600, 860), (1600, 1000), (0, 1000)],
        fill=(28, 25, 33),
    )
    add_series(image, "01", "AMBER HORIZON")
    save_image(image, output / "IMG_0001.jpg", "2023:04:12 18:12:00")

    image = gradient(1200, 1600, (33, 63, 98), (8, 13, 23))
    draw = ImageDraw.Draw(image)
    draw.ellipse((720, 210, 960, 450), fill=(217, 229, 242))
    draw.ellipse((790, 270, 1010, 430), fill=(25, 42, 68))
    for index in range(7):
        x = 140 + index * 150
        draw.line((x, 1600, x + 120, 950), fill=(84, 127, 160, 95), width=3)
    add_series(image, "02", "BLUE HOUR")
    save_image(image, output / "IMG_0002.jpg", "2023:04:12 18:16:00")

    image = gradient(1600, 1000, (35, 111, 108), (9, 38, 49))
    draw = ImageDraw.Draw(image)
    for index in range(11):
        y = 170 + index * 70
        points = [
            (0, y),
            (320, y - 80),
            (640, y + 40),
            (960, y - 60),
            (1280, y + 50),
            (1600, y - 40),
        ]
        draw.line(points, fill=(170, 222, 202, 48), width=3)
    for index in range(34):
        x = (index * 197) % 1500 + 50
        y = (index * 131) % 860 + 70
        radius = 2 + (index % 4)
        draw.ellipse((x, y, x + radius, y + radius), fill=(235, 244, 230, 120))
    add_series(image, "03", "TIDAL LINES")
    save_image(image, output / "IMG_0010.jpg", "2023:04:13 07:05:00")

    image = gradient(1600, 1000, (92, 55, 120), (26, 17, 44))
    draw = ImageDraw.Draw(image)
    for index in range(18):
        x = 170 + index * 78
        y = 500 + int(math.sin(index * 0.8) * 190)
        radius = 25 + index * 5
        draw.ellipse(
            (x - radius, y - radius, x + radius, y + radius),
            outline=(240, 181, 108, 80),
            width=3,
        )
    add_series(image, "04", "ORBITAL")
    save_image(image, output / "IMG_0011.jpg", "2023:04:13 07:09:00")

    image = gradient(1200, 1600, (104, 145, 91), (16, 48, 45))
    draw = ImageDraw.Draw(image)
    for index in range(16):
        x = 60 + index * 78
        base = 1450 - (index % 4) * 90
        draw.polygon(
            [(x, base), (x + 150, 520 + (index % 5) * 80), (x + 300, base)],
            fill=(16 + index * 5, 54 + index * 4, 43 + index * 3),
        )
    add_series(image, "05", "GREEN QUIET")
    save_image(image, output / "IMG_0012.jpg", "2024:02:22 10:40:00")

    image = gradient(1600, 1000, (226, 210, 183), (137, 111, 77))
    draw = ImageDraw.Draw(image)
    for index in range(8):
        inset = 90 + index * 38
        draw.rounded_rectangle(
            (inset, inset, 1600 - inset, 1000 - inset),
            radius=12,
            outline=(58, 45, 34, 80),
            width=2,
        )
    add_series(image, "06", "STILL FRAME")
    save_image(image, output / "IMG_0100.jpg", "2024:10:03 15:20:00")

    nested = output / "nested"
    nested.mkdir(exist_ok=True)
    save_image(
        gradient(800, 800, (80, 80, 80), (10, 10, 10)),
        nested / "nested_only.jpg",
        "2024:10:04 12:00:00",
    )
    (output / "notes.txt").write_text("Filmstrip sample folder", encoding="utf-8")


if __name__ == "__main__":
    main()
