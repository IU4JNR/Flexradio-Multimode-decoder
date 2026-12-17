"""Icona di SDR Connect MM decoder (disegno originale: sfondo bianco, sinusoide nera + scritta MMDEC).
Genera assets/icon_sdrc.ico, icon_sdrc.png, flexcw/icon_data_sdrc.py."""
import base64
import io
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
S = 1024


def draw():
    """Sfondo bianco, sinusoide nera, scritta MMDEC nera."""
    w = h = S
    base = Image.new("RGBA", (w, h), (255, 255, 255, 255))
    d = ImageDraw.Draw(base)
    # sinusoide nera (2.5 periodi) nella parte alta
    cy, amp, th = int(h * 0.32), int(h * 0.20), 44
    x0, x1 = int(w * 0.08), int(w * 0.92)
    pts = [(x, cy - amp * np.sin(2 * np.pi * 2.5 * (x - x0) / (x1 - x0))) for x in range(x0, x1 + 1)]
    d.line([(x0, cy), (x1, cy)], fill=(190, 190, 190, 255), width=6)      # asse sottile
    for x, y in pts:                                                       # tratto uniforme senza artefatti
        d.ellipse([x - th // 2, y - th // 2, x + th // 2, y + th // 2], fill=(0, 0, 0, 255))
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 215)
    text = "MMDEC"
    bb = d.textbbox((0, 0), text, font=font)
    tx, ty = (w - (bb[2] - bb[0])) // 2 - bb[0], int(h * 0.62)
    d.text((tx, ty), text, font=font, fill=(0, 0, 0, 255))
    mask = Image.new("L", (w, h), 0)
    r = int(w * 0.18)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=r, fill=255)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.paste(base, (0, 0), mask)
    # bordo grigio sottile per staccarsi dagli sfondi chiari
    ImageDraw.Draw(out).rounded_rectangle([3, 3, w - 4, h - 4], radius=r, outline=(150, 150, 150, 255), width=8)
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
        f.write('"""Icona SDR Connect MM decoder (PNG 64x64, base64). Generata da assets/make_icon_sdrc.py."""\n\nICON_PNG_B64 = (\n')
        for i in range(0, len(data), 88):
            f.write(f'    "{data[i:i + 88]}"\n')
        f.write(")\n")


if __name__ == "__main__":
    main()
