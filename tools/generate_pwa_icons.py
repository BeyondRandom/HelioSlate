from pathlib import Path

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "frontend" / "public"
YELLOW = "#f4c95d"
INK = "#15222d"
BACKGROUND = "#0c1014"


def draw_sun(draw: ImageDraw.ImageDraw, size: int, center: tuple[float, float], radius: float) -> None:
    cx, cy = center
    width = max(4, round(size * 0.055))
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), outline=INK, width=width)
    inner = radius * 1.9
    outer = radius * 2.75
    for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0), (-0.707, -0.707), (0.707, 0.707), (-0.707, 0.707), (0.707, -0.707)):
        draw.line((cx + dx * inner, cy + dy * inner, cx + dx * outer, cy + dy * outer), fill=INK, width=width)


def make_icon(size: int, filename: str, maskable: bool = False) -> None:
    image = Image.new("RGB", (size, size), YELLOW if maskable else BACKGROUND)
    draw = ImageDraw.Draw(image)
    if maskable:
        draw_sun(draw, size, (size / 2, size / 2), size * 0.14)
    else:
        inset = round(size * 0.055)
        corner = round(size * 0.255)
        draw.rounded_rectangle((inset, inset, size - inset, size - inset), radius=corner, fill=YELLOW)
        draw_sun(draw, size, (size / 2, size / 2), size * 0.14)
    image.save(PUBLIC / filename, "PNG", optimize=True)


make_icon(180, "apple-touch-icon.png")
make_icon(192, "icon-192.png")
make_icon(512, "icon-512.png")
make_icon(512, "icon-maskable-512.png", maskable=True)
