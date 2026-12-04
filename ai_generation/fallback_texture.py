
"""Material-aware procedural texture generation for local fallback."""

import hashlib
import random
from pathlib import Path

from PIL import Image, ImageDraw


def generate_fallback_texture(
    prompt: str,
    output_path: str | Path,
    size: tuple[int, int] = (512, 512),
) -> dict:
    """Generate a deterministic procedural texture based on material keywords."""

    if not prompt or not prompt.strip():
        raise ValueError("Prompt cannot be empty.")

    if (
        len(size) != 2
        or not all(isinstance(value, int) and value > 0 for value in size)
    ):
        raise ValueError("Texture size must contain two positive integers.")

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    description = prompt.lower()

    seed = int.from_bytes(
        hashlib.sha256(description.encode("utf-8")).digest()[:8],
        "big",
    )
    rng = random.Random(seed)

    if any(word in description for word in ("wood", "oak", "timber")):
        material = "wood"
        base = (135, 88, 48)
    elif any(word in description for word in ("stone", "rock", "concrete")):
        material = "stone"
        base = (125, 125, 125)
    elif any(word in description for word in ("marble", "granite")):
        material = "marble"
        base = (210, 210, 205)
    elif any(word in description for word in ("metal", "steel", "iron")):
        material = "metal"
        base = (145, 150, 155)
    elif any(word in description for word in ("fabric", "cloth", "linen")):
        material = "fabric"
        base = (155, 145, 125)
    else:
        material = "generic"
        base = (130, 100, 70)

    image = Image.new("RGB", size, base)
    draw = ImageDraw.Draw(image)
    width, height = size

    if material == "wood":
        for _ in range(max(20, height // 3)):
            y = rng.randrange(height)
            shade = rng.randint(-35, 35)
            color = tuple(max(0, min(255, channel + shade)) for channel in base)
            draw.line(
                [(0, y), (width, y + rng.randint(-3, 3))],
                fill=color,
                width=rng.randint(1, 4),
            )

    elif material == "stone":
        for _ in range(max(300, width * height // 180)):
            x = rng.randrange(width)
            y = rng.randrange(height)
            shade = rng.randint(-55, 55)
            color = tuple(max(0, min(255, channel + shade)) for channel in base)
            radius = rng.randint(1, 3)
            draw.ellipse(
                (x - radius, y - radius, x + radius, y + radius),
                fill=color,
            )

    elif material == "marble":
        for _ in range(max(12, width // 20)):
            points = []
            x = rng.randrange(width)
            for y in range(0, height + 10, 10):
                x += rng.randint(-8, 8)
                points.append((x, y))
            shade = rng.randint(-90, -25)
            color = tuple(max(0, channel + shade) for channel in base)
            draw.line(points, fill=color, width=rng.randint(1, 3))

    elif material == "metal":
        for y in range(0, height, 5):
            shade = rng.randint(-18, 18)
            color = tuple(max(0, min(255, channel + shade)) for channel in base)
            draw.line([(0, y), (width, y)], fill=color, width=2)

    elif material == "fabric":
        for x in range(0, width, 5):
            draw.line([(x, 0), (x, height)], fill=(125, 115, 100), width=1)
        for y in range(0, height, 5):
            draw.line([(0, y), (width, y)], fill=(180, 170, 150), width=1)

    else:
        for y in range(0, height, 8):
            shade = rng.randint(-25, 25)
            color = tuple(max(0, min(255, channel + shade)) for channel in base)
            draw.line([(0, y), (width, y)], fill=color, width=3)

    image.save(output_path)

    return {
        "success": True,
        "prompt": prompt,
        "output_file": str(output_path.resolve()),
        "width": image.width,
        "height": image.height,
        "model": "procedural-fallback",
        "material": material,
    }
