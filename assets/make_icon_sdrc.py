"""Icona di SDRconnect CW Skimmer (disegno originale: waterfall viola/ambra + scritta MMDEC).
Genera assets/icon_sdrc.ico, icon_sdrc.png, flexcw/icon_data_sdrc.py."""
import base64
import io
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
S = 1024


def lut():
    stops = [(0.0, (14, 6, 38)), (0.30, (70, 20, 120)), (0.55, (190, 40, 150)),
             (0.78, (255, 140, 40)), (1.0, (255, 235, 150))]
    out = np.zeros((256, 3), np.uint8)
    for i in range(256):
        t = i / 255
        for k in range(len(stops) - 1):
            if stops[k][0] <= t <= stops[k + 1][0]:
                u = (t - stops[k][0]) / (stops[k + 1][0] - stops[k][0])
                a, b = np.array(stops[k][1]), np.array(stops[k + 1][1])
                out[i] = (a + (b - a) * u).astype(np.uint8)
                break
    return out


def draw():
    rng = np.random.default_rng(11)
    h = w = S
    img = rng.random((h, w)) * 0.22 + 0.12
    y = np.arange(h)
    for x0, amp, per, duty, ph in [(0.12, 0.8, 90, 0.55, 12), (0.30, 1.0, 140, 0.65, 0), (0.47, 0.7, 70, 0.5, 33),
                                    (0.64, 0.95, 110, 0.6, 18), (0.82, 0.75, 160, 0.55, 40)]:
        xs = int(x0 * w)
        on = ((y + ph) % per) < per * duty
        for dx in range(-60, 61):
            g = float(np.exp(-(dx / 22.0) ** 2))
            img[on, xs + dx] = np.maximum(img[on, xs + dx], amp * g)
    base = Image.fromarray(lut()[(np.clip(img, 0, 1) * 255).astype(np.uint8)], "RGB").convert("RGBA")
    shade = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    n = int(h * 0.42)
    for i in range(n):
        sd.line([(0, h - 1 - n + i), (w, h - 1 - n + i)], fill=(8, 3, 20, int(235 * (i / n) ** 1.6)))
    base = Image.alpha_composite(base, shade)
    d = ImageDraw.Draw(base)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 200)
    text = "MMDEC"
    bb = d.textbbox((0, 0), text, font=font)
    tx, ty = (w - (bb[2] - bb[0])) // 2 - bb[0], int(h * 0.63)
    d.text((tx + 9, ty + 9), text, font=font, fill=(0, 0, 0, 200))
    d.text((tx, ty), text, font=font, fill=(255, 255, 255, 255))
    d.rectangle([int(w * 0.08), int(h * 0.605), int(w * 0.92), int(h * 0.615)], fill=(255, 140, 40, 255))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=int(w * 0.18), fill=255)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.paste(base, (0, 0), mask)
    return out


def main():
    big = draw()
    big.resize((256, 256), Image.LANCZOS).save(os.path.join(HERE, "icon_sdrc.png"))
    big.resize((512, 512), Image.LANCZOS).save(os.path.join(HERE, "icon_sdrc_512.png"))
    big.save(os.path.join(HERE, "icon_sdrc.ico"), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    b = io.BytesIO()
    big.resize((64, 64), Image.LANCZOS).save(b, "PNG", optimize=True)
    data = base64.b64encode(b.getvalue()).decode()
    with open(os.path.join(HERE, "..", "flexcw", "icon_data_sdrc.py"), "w") as f:
        f.write('"""Icona SDRconnect CW Skimmer (PNG 64x64, base64). Generata da assets/make_icon_sdrc.py."""\n\nICON_PNG_B64 = (\n')
        for i in range(0, len(data), 88):
            f.write(f'    "{data[i:i + 88]}"\n')
        f.write(")\n")


if __name__ == "__main__":
    main()
