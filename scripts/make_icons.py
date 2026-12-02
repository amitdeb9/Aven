#!/usr/bin/env python3
"""Generate assets/aven.icns and assets/menubarTemplate.png. Run: python3 scripts/make_icons.py"""
import os
import shutil
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")


def app_icon(size: int = 1024) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    pad = int(size * 0.1)
    bg = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(bg).rounded_rectangle([pad, pad, size - pad, size - pad], radius=int(size * 0.18), fill=(11, 14, 20, 255))
    img.alpha_composite(bg)
    c = size / 2
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([c - size * .26, c - size * .26, c + size * .26, c + size * .26], fill=(0, 240, 255, 150))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(size * 0.07)))
    orb = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(orb)
    r = size * 0.2
    for i in range(60, 0, -1):  # radial gradient: bright core to cyan rim
        t = i / 60
        col = (int(140 * (1 - t)), int(240 - 30 * t), 255, 255)
        rr = r * t
        d.ellipse([c - rr - size * .03 * (1 - t), c - rr - size * .03 * (1 - t), c + rr, c + rr], fill=col)
    img.alpha_composite(orb)
    return img


def menubar_template(size: int = 36) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    w = max(2, size // 12)
    d.ellipse([w, w, size - w - 1, size - w - 1], outline=(0, 0, 0, 255), width=w)
    k = size * 0.3
    d.ellipse([k, k, size - k - 1, size - k - 1], fill=(0, 0, 0, 255))
    return img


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
    shutil.rmtree(tmp)
    print("icons written to", ASSETS)


if __name__ == "__main__":
    main()
