#!/usr/bin/env python3
"""Render ByLX's default PNG branding assets from the project palette."""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets" / "wallpaper"
INCLUDES = ROOT / "config" / "includes.chroot" / "usr" / "share"

NAVY = (11, 16, 38)
NAVY_2 = (17, 24, 52)
CYAN = (34, 211, 238)
MAGENTA = (244, 114, 182)
ICE = (230, 246, 255)
DEEP = (6, 16, 31)

FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = FONT_CANDIDATES
    if bold:
        candidates = [p for p in candidates if "Bold" in p] + candidates
    else:
        candidates = [p for p in candidates if "Bold" not in p] + candidates
    for candidate in candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size=size)
    return ImageFont.load_default()


def centered_text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    text_font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    fill: tuple[int, ...],
) -> None:
    box = draw.textbbox((0, 0), text, font=text_font)
    width = box[2] - box[0]
    height = box[3] - box[1]
    draw.text((xy[0] - width / 2, xy[1] - height / 2 - box[1]), text, font=text_font, fill=fill)


def gradient_background(size: tuple[int, int]) -> Image.Image:
    width, height = size
    small = Image.new("RGB", (max(2, width // 4), max(2, height // 4)), NAVY)
    pixels = small.load()
    for y in range(small.height):
        for x in range(small.width):
            t = (x / max(1, small.width - 1)) * 0.65 + (y / max(1, small.height - 1)) * 0.35
            pixels[x, y] = (
                int(DEEP[0] * (1 - t) + NAVY_2[0] * t),
                int(DEEP[1] * (1 - t) + NAVY_2[1] * t),
                int(DEEP[2] * (1 - t) + NAVY_2[2] * t),
            )

    glow = Image.new("RGBA", small.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(glow)
    draw.ellipse((-small.width * 0.1, -small.height * 0.35, small.width * 0.62, small.height * 0.62), fill=(*CYAN, 125))
    draw.ellipse((small.width * 0.52, small.height * 0.18, small.width * 1.18, small.height * 1.12), fill=(*MAGENTA, 105))
    glow = glow.filter(ImageFilter.GaussianBlur(max(8, small.width // 18)))
    small = Image.alpha_composite(small.convert("RGBA"), glow).convert("RGB")
    return small.resize(size, Image.Resampling.LANCZOS).convert("RGBA")


def render_wallpaper() -> Image.Image:
    size = (1920, 1080)
    image = gradient_background(size)
    overlay = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    for x in range(0, size[0], 80):
        draw.line((x, 0, x, size[1]), fill=(*CYAN, 13), width=1)
    for y in range(0, size[1], 80):
        draw.line((0, y, size[0], y), fill=(*CYAN, 13), width=1)

    for radius, alpha in ((330, 35), (255, 55), (180, 80)):
        draw.arc((250 - radius, 540 - radius, 250 + radius, 540 + radius), 285, 75, fill=(*CYAN, alpha), width=5)
        draw.arc((1670 - radius, 540 - radius, 1670 + radius, 540 + radius), 105, 255, fill=(*MAGENTA, alpha), width=5)

    draw.rounded_rectangle((720, 350, 1200, 730), radius=54, fill=(*NAVY, 205), outline=(*CYAN, 190), width=4)
    draw.line((760, 680, 1160, 400), fill=(*MAGENTA, 115), width=22)
    centered_text(draw, (960, 500), "ByLX", font(128, bold=True), (*ICE, 255))
    centered_text(draw, (960, 620), "DEBIAN 13  ·  XFCE  ·  XLIBRE", font(30, bold=True), (*CYAN, 255))
    centered_text(draw, (960, 900), "A calm, focused desktop with broad hardware support.", font(28), (*ICE, 220))

    return Image.alpha_composite(image, overlay).convert("RGB")


def render_logo(size: int = 512) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    margin = size // 12
    draw.rounded_rectangle(
        (margin, margin, size - margin, size - margin),
        radius=size // 7,
        fill=(*NAVY, 255),
        outline=(*CYAN, 255),
        width=max(3, size // 64),
    )
    draw.line(
        (margin + size // 10, size - margin - size // 9, size - margin - size // 10, margin + size // 8),
        fill=(*MAGENTA, 180),
        width=max(5, size // 24),
    )
    center_x, center_y = size // 2, size // 2 - size // 24
    radius = size // 4
    points = []
    for index in range(6):
        angle = math.radians(60 * index - 90)
        points.append((center_x + radius * math.cos(angle), center_y + radius * math.sin(angle)))
    draw.line(points + [points[0]], fill=(*CYAN, 210), width=max(3, size // 80), joint="curve")
    for point in points:
        r = max(3, size // 70)
        draw.ellipse((point[0] - r, point[1] - r, point[0] + r, point[1] + r), fill=(*MAGENTA, 255))
    centered_text(draw, (size // 2, size * 0.76), "ByLX", font(int(size * 0.19), bold=True), (*ICE, 255))
    return image


def render_welcome() -> Image.Image:
    wallpaper = render_wallpaper().resize((1200, 800), Image.Resampling.LANCZOS).convert("RGBA")
    shade = Image.new("RGBA", wallpaper.size, (6, 16, 31, 95))
    wallpaper = Image.alpha_composite(wallpaper, shade)
    logo = render_logo(300)
    wallpaper.alpha_composite(logo, ((wallpaper.width - logo.width) // 2, 120))
    draw = ImageDraw.Draw(wallpaper)
    centered_text(draw, (600, 520), "Welcome to ByLX", font(52, bold=True), (*ICE, 255))
    centered_text(draw, (600, 600), "Debian 13 · XFCE · XLibre", font(28, bold=True), (*CYAN, 255))
    return wallpaper.convert("RGB")


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    wallpaper_dir = INCLUDES / "backgrounds" / "bylx"
    branding_dir = INCLUDES / "calamares" / "branding" / "bylx"
    icon_dir = INCLUDES / "icons" / "hicolor" / "scalable" / "apps"
    pixmap_dir = INCLUDES / "pixmaps"
    for directory in (wallpaper_dir, branding_dir, icon_dir, pixmap_dir):
        directory.mkdir(parents=True, exist_ok=True)

    wallpaper = render_wallpaper()
    wallpaper.save(ASSETS / "bylx-default.png", optimize=True)
    wallpaper.save(wallpaper_dir / "byLX-wallpaper.png", optimize=True)

    logo = render_logo()
    logo.save(branding_dir / "bylx-logo.png", optimize=True)
    logo.save(pixmap_dir / "bylx.png", optimize=True)
    logo.resize((256, 256), Image.Resampling.LANCZOS).save(branding_dir / "bylx-install.png", optimize=True)
    render_welcome().save(branding_dir / "welcome.png", optimize=True)

    print("Rendered ByLX wallpaper, logo, installer icon, and Calamares welcome image")


if __name__ == "__main__":
    main()
