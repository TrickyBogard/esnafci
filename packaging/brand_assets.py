"""Derive all raster/native icon formats offline from the canonical vector geometry."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import branding


def render_icon(size):
    from PIL import Image, ImageDraw
    scale = max(8, (size + branding.VIEWBOX - 1) // branding.VIEWBOX)
    side = branding.VIEWBOX * scale
    img = Image.new("RGBA", (side, side))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((0, 0, side-1, side-1), radius=branding.RADIUS*scale,
                           fill=branding.BACKGROUND)
    for points, color in ((branding.SEAL, branding.GOLD), (branding.LETTER, branding.BACKGROUND)):
        draw.polygon([(x*scale, y*scale) for x, y in points], fill=color)
    return img.resize((size, size), Image.Resampling.LANCZOS)


def write_ico(path):
    render_icon(256).save(path, format="ICO", sizes=[(n,n) for n in (16,24,32,48,64,128,256)])


def write_icns(path):
    render_icon(1024).save(path, format="ICNS")
