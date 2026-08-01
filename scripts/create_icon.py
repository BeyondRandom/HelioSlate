from pathlib import Path

from PIL import Image, ImageDraw


def main() -> None:
    size = 256
    image = Image.new("RGBA", (size, size), (12, 16, 20, 255))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(
        (18, 18, size - 18, size - 18),
        radius=62,
        fill=(244, 201, 93, 255),
    )
    center = size // 2
    draw.ellipse((91, 91, 165, 165), fill=(23, 30, 37, 255))
    import math

    for angle in range(0, 360, 45):
        radians = math.radians(angle)
        start = (
            center + math.cos(radians) * 52,
            center + math.sin(radians) * 52,
        )
        end = (
            center + math.cos(radians) * 76,
            center + math.sin(radians) * 76,
        )
        draw.line((start, end), fill=(23, 30, 37, 255), width=12)
    output = Path(__file__).parents[1] / "packaging" / "icons" / "helioslate.ico"
    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


if __name__ == "__main__":
    main()

