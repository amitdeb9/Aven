#!/usr/bin/env python3
"""Generate assets/aven.icns and assets/menubarTemplate.png. Run: python3 scripts/make_icons.py"""
import math
import os
import shutil
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")


def sparkle(cx: float, cy: float, r: float, power: float = 2.6, n: int = 240):
    """Four-point AI sparkle: an astroid-like star with smooth concave sides."""
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        c, s_ = math.cos(t), math.sin(t)
        pts.append((cx + r * math.copysign(abs(c) ** power, c), cy + r * math.copysign(abs(s_) ** power, s_)))
    return pts


def app_icon(size: int = 1024) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    pad = int(size * 0.1)
    bg = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(bg).rounded_rectangle([pad, pad, size - pad, size - pad], radius=int(size * 0.18), fill=(11, 14, 20, 255))
    img.alpha_composite(bg)
    c = size / 2
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([c - size * .24, c - size * .24, c + size * .24, c + size * .24], fill=(0, 240, 255, 120))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(size * 0.08)))
    # Gradient-filled sparkle: white-cyan core fading to electric cyan
    grad = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for i in range(80, 0, -1):
        t = i / 80
        gd.ellipse([c - size * .45 * t, c - size * .45 * t, c + size * .45 * t, c + size * .45 * t],
                   fill=(int(40 + 200 * (1 - t)), int(235 + 20 * (1 - t)), 255, 255))
    mask = Image.new("L", (size, size), 0)
    md = ImageDraw.Draw(mask)
    md.polygon(sparkle(c - size * .03, c + size * .03, size * .27), fill=255)
    md.polygon(sparkle(c + size * .2, c - size * .2, size * .085), fill=255)
    star = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    star.paste(grad, (0, 0), mask)
    img.alpha_composite(star)
    return img


def menubar_template(size: int = 44) -> Image.Image:
    """Black-on-transparent template image; macOS tints it for light/dark menu bars."""
    big = size * 4  # draw large, then downsample for smooth edges
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.polygon(sparkle(big * .44, big * .56, big * .42), fill=(0, 0, 0, 255))
    d.polygon(sparkle(big * .8, big * .2, big * .16), fill=(0, 0, 0, 255))
    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    os.makedirs(ASSETS, exist_ok=True)
    menubar_template().save(os.path.join(ASSETS, "menubarTemplate.png"))
    big = app_icon()
    tmp = tempfile.mkdtemp()
    iconset = os.path.join(tmp, "aven.iconset")
    os.makedirs(iconset)
    for s in (16, 32, 128, 256, 512):
        big.resize((s, s), Image.LANCZOS).save(os.path.join(iconset, f"icon_{s}x{s}.png"))
        big.resize((s * 2, s * 2), Image.LANCZOS).save(os.path.join(iconset, f"icon_{s}x{s}@2x.png"))
    subprocess.run(["iconutil", "-c", "icns", iconset, "-o", os.path.join(ASSETS, "aven.icns")], check=True)
    big.save(os.path.join(ASSETS, "aven.png"))
    big.resize((256, 256), Image.LANCZOS).save(os.path.join(ROOT, "src", "ui", "web", "aven.png"), optimize=True)
    shutil.rmtree(tmp)
    print("icons written to", ASSETS)


if __name__ == "__main__":
    main()
