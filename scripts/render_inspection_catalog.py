"""Author the private, aligned synthetic RGB and colorized IR catalog."""

import argparse
import json
import math
import random
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "backend/media/inspection_catalog"
STATES = (
    "clean", "soiled_light", "soiled_heavy", "partially_cleaned", "hotspot_cell",
    "hotspot_diode", "hotspot_string_uniform", "shading", "glare_inconclusive", "healthy_control",
)
SIZE = (1500, 850)
PANEL = (43, 126)
PALETTE = ((19, 16, 41), (44, 24, 79), (106, 40, 115), (174, 61, 96),
           (227, 107, 66), (252, 178, 78), (255, 238, 150), (255, 255, 231))


def thermal(level):
    index = max(0, min(6.999, level * 7))
    first, second = PALETTE[int(index):int(index) + 2]
    return tuple(round(a + (b - a) * (index % 1)) for a, b in zip(first, second, strict=True))


def panel_image(state, row, column, ir, seed):
    rng = random.Random(seed)
    width, height = PANEL
    glass = Image.new("RGB", PANEL)
    pixels = []
    for y in range(height):
        for x in range(width):
            cell_x, cell_y = (x - 3) % 13, (y - 3) % 15
            seam = cell_x == 0 or cell_y == 0
            edge = min(x, y, width - 1 - x, height - 1 - y)
            noise = rng.gauss(0, 1.8)
            if ir:
                value = 0.45 + 0.023 * math.sin(column * 1.7 + row) + noise / 155
                if state == "clean":
                    value -= 0.022 * math.sin((x + y) / 34)
                if state in ("soiled_light", "soiled_heavy", "partially_cleaned"):
                    value += (0.035 if state == "soiled_light" else 0.065) * (1 + math.sin(y / 39))
                if state == "hotspot_string_uniform":
                    value += 0.29
                if row == 0 and column == 6:
                    if state == "hotspot_cell":
                        value += 0.51 * math.exp(-((x - 25) ** 2 + (y - 55) ** 2) / 83)
                    if state == "hotspot_diode":
                        value += 0.34 * (5 < x < width - 6 and 47 < y < 86)
                color = thermal(value - (0.065 if seam else 0))
                if edge < 2:
                    color = thermal(0.25 + noise / 200)
            else:
                phase = math.sin(y / 31 + column * 0.35) * 7 + noise
                color = (round(22 + phase), round(38 + phase), round(59 + phase))
                if state == "clean":
                    color = tuple(c + max(0, round(4 * math.sin(y / 13 + x / 23))) for c in color)
                if state == "hotspot_string_uniform":
                    color = tuple(c + t for c, t in zip(color, (2, 5, 7), strict=True))
                if row == 0 and column == 6:
                    if state == "hotspot_cell" and 21 < x < 32 and 48 < y < 60:
                        color = tuple(c + t for c, t in zip(color, (13, 5, 1), strict=True))
                    if state == "hotspot_diode" and 47 < y < 86:
                        color = tuple(c + t for c, t in zip(color, (4, 7, 10), strict=True))
                if state in ("soiled_light", "soiled_heavy", "partially_cleaned"):
                    strength = 0.31 if state == "soiled_light" else 0.64
                    film = strength * (0.64 + 0.18 * math.sin(x / 8 + y / 29) + 0.14 * math.cos(y / 36 + column))
                    color = tuple(round(c * (1 - film) + soil * film) for c, soil in zip(color, (147, 120, 87), strict=True))
                if seam:
                    color = tuple(round(c * 0.56 + 50) for c in color)
                if edge < 2:
                    color = (156, 164, 162) if edge == 0 else (57, 66, 69)
            pixels.append(color)
    glass.putdata(pixels)
    return glass


def origin(string, row, column):
    return (117 + string * 650 + column * 47, 206 + row * 240)


def skew(variant):
    return (0.085, -0.034) if variant == 0 else (-0.115, 0.053)


def project(variant, x, y):
    slant_x, slant_y = skew(variant)
    return x + (y - 425) * slant_x, y + (x - 750) * slant_y


def box(variant, parts):
    corners = [project(variant, x + dx, y + dy) for x, y in parts
               for dx in (0, PANEL[0]) for dy in (0, PANEL[1])]
    return (math.floor(min(x for x, _ in corners)), math.floor(min(y for _, y in corners)),
            math.ceil(max(x for x, _ in corners)), math.ceil(max(y for _, y in corners)))


def projected(image, variant, resampling):
    a, b = skew(variant)
    denominator = 1 - a * b
    return image.transform(SIZE, Image.Transform.AFFINE, (
        1 / denominator, -a / denominator, a * (425 - b * 750) / denominator,
        -b / denominator, 1 / denominator, b * (750 - a * 425) / denominator,
    ), resample=resampling)


def scene(ground, state, variant, ir):
    ground = ImageOps.fit(ground.rotate(180 * variant), SIZE)
    if ir:
        ground = ImageOps.colorize(ImageOps.grayscale(ground), (31, 24, 55), (112, 72, 95))
    else:
        ground = ImageEnhance.Color(ground).enhance(0.81 + 0.22 * variant)
    panels = Image.new("RGBA", SIZE)
    shadows = Image.new("L", SIZE)
    draw = ImageDraw.Draw(shadows)
    for string in range(2):
        for row in range(2):
            for column in range(13):
                x, y = origin(string, row, column)
                draw.rectangle((x + 8, y + 11, x + PANEL[0] + 13, y + PANEL[1] + 17), fill=145)
                active = state if string == variant else "healthy_control"
                if active == "partially_cleaned" and column < 6:
                    active = "clean"
                glass = panel_image(active, row, column, ir, 1123 + (variant * 52 + string * 26 + row * 13 + column))
                if active in ("glare_inconclusive", "shading"):
                    apply_optics(glass, active, row, column, ir)
                panels.paste(glass, (x, y))
    shade = projected(shadows, variant, Image.Resampling.BICUBIC).filter(ImageFilter.GaussianBlur(2.2))
    ground.paste((22, 20, 31) if ir else (31, 28, 24), mask=shade)
    overlay = projected(panels, variant, Image.Resampling.BICUBIC)
    ground.paste(overlay, mask=overlay.getchannel("A"))
    return ground


def apply_optics(panel, state, row, column, ir):
    width, height = PANEL
    for y in range(2, height - 2):
        for x in range(2, width - 2):
            across = column + x / width
            along = row + y / height
            if state == "shading":
                weight = 0.69 / (1 + math.exp((4.9 + along * 3.0 - across) * 10))
                target = thermal(0.18) if ir else (9, 18, 27)
            else:
                weight = 0.92 * math.exp(-((across - 4.5 - along * 2.4) / 3.45) ** 4)
                weight *= 0.68 + 0.32 * math.sin(along * 1.22 + 0.47)
                target = (255, 239, 211) if ir else (248, 249, 234)
            pixel = panel.getpixel((x, y))
            panel.putpixel((x, y), tuple(round(a * (1 - weight) + b * weight) for a, b in zip(pixel, target, strict=True)))


def convert_roi(bounds, crop, size):
    x1, y1, x2, y2 = bounds
    cx, cy, rx, ry = crop
    return [math.floor((x1 - cx) * size[0] / (rx - cx)), math.floor((y1 - cy) * size[1] / (ry - cy)),
            math.ceil((x2 - cx) * size[0] / (rx - cx)), math.ceil((y2 - cy) * size[1] / (ry - cy))]


def render(ground, index, state, variant, random_ids):
    target = [origin(variant, row, col) for row in range(2) for col in range(13)]
    control = [origin(1 - variant, row, col) for row in range(2) for col in range(13)]
    detail_indices = tuple(range(3, 10))
    detail_box = box(variant, [target[i] for i in detail_indices])
    x1, y1, x2, y2 = detail_box
    detail_crop = (x1 - 35, y1 - 64, x2 + 35, y2 + 64)
    files = {}
    for ir in (False, True):
        wide = scene(ground, state, variant, ir).filter(ImageFilter.GaussianBlur(0.23 if ir else 0.12))
        for extent, crop, size, indices in (
            ("wide", (0, 0, *SIZE), (960, 544), tuple(range(26))),
            ("detail", detail_crop, (720, 480), detail_indices),
        ):
            frame = wide.crop(crop).resize(size, Image.Resampling.LANCZOS)
            frame_id = f"img_{random_ids.getrandbits(64):016x}"
            path = OUTPUT / f"{frame_id}.jpg"
            for quality in (87, 81, 75, 69):
                encoded = BytesIO()
                frame.save(encoded, format="JPEG", quality=quality, optimize=True)
                if encoded.tell() <= 150_000:
                    path.write_bytes(encoded.getvalue())
                    break
            else:
                raise ValueError("A rendered frame exceeded the Field Ops byte limit")
            key = f"{'ir' if ir else 'rgb'}_{extent}"
            files[key] = {
                "id": frame_id, "size": size, "sha256": sha256(path.read_bytes()).hexdigest(),
                "target_roi": convert_roi(box(variant, [target[i] for i in indices]), crop, size),
                "reference_roi": convert_roi(box(variant, control), crop, size) if extent == "wide" else None,
                "visible": [i + 1 for i in indices],
                "center_roi": convert_roi(box(variant, [target[6]]), crop, size),
            }
    return {"id": f"set_{index:02x}", "state": state, "target_position": variant, "frames": files}


def contact_sheets(catalog, destination):
    """Render one sheet for each geometry; labels are evaluator-only."""
    destination.mkdir(parents=True, exist_ok=True)
    for variant in range(2):
        sheet = Image.new("RGB", (1200, 10 * 199 + 36), "#151b29")
        draw = ImageDraw.Draw(sheet)
        for column, name in enumerate(("RGB wide", "RGB detail", "IR wide", "IR detail")):
            draw.text((column * 300 + 10, 12), name, fill="white")
        for row, entry in enumerate(item for item in catalog if item["target_position"] == variant):
            y = row * 199 + 36
            for column, key in enumerate(("rgb_wide", "rgb_detail", "ir_wide", "ir_detail")):
                with Image.open(OUTPUT / f"{entry['frames'][key]['id']}.jpg") as frame:
                    thumb = ImageOps.contain(frame, (294, 172))
                    sheet.paste(thumb, (column * 300 + (300 - thumb.width) // 2, y))
            draw.text((10, y + 175), f"{entry['id']}    {entry['state']}", fill="white")
        sheet.save(destination / f"scene-{variant + 1}.jpg", quality=87)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contact-sheets", type=Path)
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with Image.open(ROOT / "scripts/media/inspection-ground.jpg") as ground:
        ids = random.Random(23419)
        catalog = [render(ground, index, state, variant, ids)
                   for index, (state, variant) in enumerate(
                       [(state, side) for state in STATES for side in range(2)], start=1)]
    (OUTPUT / "manifest.json").write_text(json.dumps(catalog, indent=2) + "\n")
    if args.contact_sheets:
        contact_sheets(catalog, args.contact_sheets)
