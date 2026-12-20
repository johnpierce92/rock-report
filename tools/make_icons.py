"""Draw the app icon: an original design in Devils colours (horned puck with a pointed tail)."""
from PIL import Image, ImageDraw, ImageFont
import os
RED, DARK, WHITE = (206, 17, 38), (20, 20, 22), (255, 255, 255)
FONT = "tools/BarlowCondensed-ExtraBoldItalic.ttf"

def bez(p0, p1, p2, n=40):
    return [((1-t)**2*p0[0]+2*(1-t)*t*p1[0]+t*t*p2[0], (1-t)**2*p0[1]+2*(1-t)*t*p1[1]+t*t*p2[1]) for t in (i/n for i in range(n+1))]

def shape(d, pts, fill, ow):
    """Filled shape with a smooth white outline."""
    d.line(pts + [pts[0], pts[1]], fill=WHITE, width=ow * 2, joint="curve")
    for q in pts[::4]:
        d.ellipse([q[0] - ow, q[1] - ow, q[0] + ow, q[1] + ow], fill=WHITE)
    d.polygon(pts, fill=fill)

def art(size, scale=1.0, bg=True):
    """Original design in Devils colours: a black puck wearing devil horns, with a pointed tail."""
    S = size * 4  # draw large, then shrink, for smooth edges
    im = Image.new("RGBA", (S, S), RED if bg else (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c, u = S / 2, S * scale
    P = lambda x, y: (c + x * u, c + y * u)
    ow = max(2, int(u * 0.022))  # white outline
    BLACK, TOP = (16, 16, 18), (40, 40, 44)
    # tail: from the puck's right side, curling up to a spade tip
    pts = bez(P(0.22, 0.27), P(0.46, 0.30), P(0.40, 0.02))
    for w, col in ((int(u * 0.075), WHITE), (int(u * 0.040), BLACK)):
        d.line(pts, fill=col, width=w, joint="curve")
        for q in (pts[0], pts[-1]):
            d.ellipse([q[0] - w / 2, q[1] - w / 2, q[0] + w / 2, q[1] + w / 2], fill=col)
    tip = [P(0.40, -0.10), P(0.33, 0.04), P(0.40, 0.01), P(0.47, 0.04)]
    shape(d, tip, BLACK, ow)
    # horns
    for sx in (-1, 1):
        q = lambda x, y: P(sx * x, y)
        horn = bez(q(0.25, 0.08), q(0.39, -0.12), q(0.19, -0.33)) + bez(q(0.19, -0.33), q(0.23, -0.12), q(0.07, 0.08))
        shape(d, horn, BLACK, ow)
    # puck: side band, then the top face
    pw, ph, th, py = 0.66, 0.21, 0.13, 0.14
    band = [P(-pw / 2, py), P(pw / 2, py), P(pw / 2, py + th), P(-pw / 2, py + th)]
    d.ellipse([*P(-pw / 2 - 0.011, py + th - ph / 2 - 0.011), *P(pw / 2 + 0.011, py + th + ph / 2 + 0.011)], fill=WHITE)
    d.rectangle([*P(-pw / 2 - 0.011, py), *P(pw / 2 + 0.011, py + th)], fill=WHITE)
    d.ellipse([*P(-pw / 2, py + th - ph / 2), *P(pw / 2, py + th + ph / 2)], fill=BLACK)
    d.rectangle([*P(-pw / 2, py), *P(pw / 2, py + th)], fill=BLACK)
    d.ellipse([*P(-pw / 2, py - ph / 2), *P(pw / 2, py + ph / 2)], fill=TOP, outline=WHITE, width=ow)
    return im.resize((size, size), Image.LANCZOS)

def rounded(im, r):
    m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, im.size[0] - 1, im.size[1] - 1], r, fill=255)
    out = Image.new("RGBA", im.size, (0, 0, 0, 0)); out.paste(im, (0, 0), m); return out

def circle(im):
    m = Image.new("L", im.size, 0); ImageDraw.Draw(m).ellipse([0, 0, im.size[0] - 1, im.size[1] - 1], fill=255)
    out = Image.new("RGBA", im.size, (0, 0, 0, 0)); out.paste(im, (0, 0), m); return out

os.makedirs("www/icons", exist_ok=True)
art(192).save("www/icons/icon-192.png")
art(512).save("www/icons/icon-512.png")
art(512, scale=0.78).save("www/icons/icon-512-maskable.png")
art(180).convert("RGB").save("www/icons/apple-touch-icon.png")
art(1024).convert("RGB").save("tools/icon-1024.png")

res = "android/app/src/main/res"
if os.path.isdir(res):
    for dens, px in {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}.items():
        dd = f"{res}/mipmap-{dens}"
        rounded(art(px, scale=0.92), px * 0.18).save(f"{dd}/ic_launcher.png")
        circle(art(px, scale=0.80)).save(f"{dd}/ic_launcher_round.png")
        fg = int(px * 108 / 48)
        art(fg, scale=0.66 * 0.95, bg=False).save(f"{dd}/ic_launcher_foreground.png")
    open(f"{res}/values/ic_launcher_background.xml", "w").write(
        '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n    <color name="ic_launcher_background">#CE1126</color>\n</resources>\n')
    print("android icons written")
print("web icons written")
