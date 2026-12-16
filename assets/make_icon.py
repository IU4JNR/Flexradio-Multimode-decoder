"""Genera l'icona di Flex CW Skimmer (waterfall + scritta CWSK): assets/icon.ico, icon.png, flexcw/icon_data.py."""
import base64
import io
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
S = 1024                      # disegno in alta risoluzione, poi riduzione


def lut():
    # blu scuro -> blu -> ciano -> verde -> giallo -> rosso (come il waterfall dell'app)
    stops = [(0.0, (3, 8, 40)), (0.30, (10, 40, 140)), (0.55, (0, 190, 220)),
             (0.75, (240, 230, 40)), (1.0, (255, 70, 30))]
    xs = [s[0] for s in stops]
    out = np.zeros((256, 3), np.uint8)
    for i in range(256):
        t = i / 255
        for k in range(len(stops) - 1):
            if xs[k] <= t <= xs[k + 1]:
                u = (t - xs[k]) / (xs[k + 1] - xs[k])
                a, b = np.array(stops[k][1]), np.array(stops[k + 1][1])
                out[i] = (a + (b - a) * u).astype(np.uint8)
                break
    return out


def draw():
    rng = np.random.default_rng(7)
    h = w = S
    # waterfall: rumore di fondo + tracce verticali (segnali CW a tratti)
    img = rng.random((h, w)) * 0.22 + 0.14
    for x0, amp, per, duty, ph in [(0.16, 0.95, 120, 0.6, 5), (0.34, 0.75, 84, 0.55, 20), (0.52, 1.0, 150, 0.65, 0),
                                    (0.70, 0.85, 96, 0.5, 31), (0.86, 0.65, 70, 0.55, 9)]:
        xs = int(x0 * w)
        y = np.arange(h)
        on = ((y + ph) % per) < per * duty
        for dx in range(-60, 61):
            g = float(np.exp(-(dx / 24.0) ** 2))
            img[on, xs + dx] = np.maximum(img[on, xs + dx], amp * g)
    img = np.clip(img, 0, 1)
    rgb = lut()[(img * 255).astype(np.uint8)]
    base = Image.fromarray(rgb, "RGB")
    # dissolvenza scura in basso per la scritta
    shade = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    for i in range(int(h * 0.42)):
        a = int(235 * (i / (h * 0.42)) ** 1.6)
        sd.line([(0, h - 1 - int(h * 0.42) + i), (w, h - 1 - int(h * 0.42) + i)], fill=(2, 6, 18, a))
    base = Image.alpha_composite(base.convert("RGBA"), shade)
    d = ImageDraw.Draw(base)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 270)
    text = "CWSK"
    bb = d.textbbox((0, 0), text, font=font)
    tx, ty = (w - (bb[2] - bb[0])) // 2 - bb[0], int(h * 0.60)
    for off, col in ((10, (0, 0, 0, 200)),):
        d.text((tx + off, ty + off), text, font=font, fill=col)
    d.text((tx, ty), text, font=font, fill=(255, 255, 255, 255))
    # riga di luce sottile sopra la scritta
    d.rectangle([int(w * 0.08), int(h * 0.585), int(w * 0.92), int(h * 0.595)], fill=(0, 190, 220, 255))
    # angoli arrotondati
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=int(w * 0.18), fill=255)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.paste(base, (0, 0), mask)
    return out


def main():
    big = draw()
    png = big.resize((256, 256), Image.LANCZOS)
    png.save(os.path.join(HERE, "icon.png"))
    big.resize((512, 512), Image.LANCZOS).save(os.path.join(HERE, "icon_512.png"))
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    big.save(os.path.join(HERE, "icon.ico"), sizes=sizes)
    # icona incorporata nel programma (finestra e barra del titolo), 64 px
    b = io.BytesIO()
    big.resize((64, 64), Image.LANCZOS).save(b, "PNG", optimize=True)
    data = base64.b64encode(b.getvalue()).decode()
    with open(os.path.join(HERE, "..", "flexcw", "icon_data.py"), "w") as f:
        f.write('"""Icona dell\'app (PNG 64x64, base64). Generata da assets/make_icon.py."""\n\nICON_PNG_B64 = (\n')
        for i in range(0, len(data), 88):
            f.write(f'    "{data[i:i + 88]}"\n')
        f.write(")\n")


if __name__ == "__main__":
    main()
