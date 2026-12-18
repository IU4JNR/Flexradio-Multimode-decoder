"""NAVTEX = SITOR-B (AMTOR FEC, 100 baud, shift 170 Hz) su 518 kHz: riconoscimento e testo ZCZC...NNNN (segnale sintetico)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np

from digi_synth import fsk_bits_iq, amtor_fec_bits
from flexcw.bands import all_ranges, navtex_of
from flexcw.config import Config
from flexcw.dsp import SkimmerEngine
from flexcw.spots import SpotManager


def main():
    assert navtex_of(518_000.0) == 518.0 and navtex_of(4_209_500.0) == 4209.5 and navtex_of(7_030_000.0) is None
    cfg = Config()
    cfg.mode_auto = False
    for k in ("cw", "rtty", "psk31", "psk63", "pactor", "acars", "rds"):
        setattr(cfg, "mode_" + k, False)
    cfg.mode_amtor = True
    cfg.wide_band = "GEN HF"
    cfg.min_spot_snr = 3.0
    fs, center, secs = 192000, 518_000, 45
    eng = SkimmerEngine(fs, center, cfg, SpotManager(cfg, lambda s: None).on_word)
    cw, dig, _ = all_ranges(cfg, center, fs)
    eng.set_center(center, cw, dig)
    rng = np.random.default_rng(3)
    n = int(fs * secs)
    x = (rng.normal(size=n) + 1j * rng.normal(size=n)).astype(np.complex64) * (0.3 / np.sqrt(2))
    text = ("ZCZC FA01 GALE WARNING NR 12 ADRIATIC SEA SOUTHERLY WIND FORCE 8 NNNN ") * 6
    y = fsk_bits_iq(amtor_fec_bits(text), 100.0, fs, 0.0, 170.0)[:n]
    x[:len(y)] += y.astype(np.complex64)
    x = (x * 1e-4).astype(np.complex64)
    for i in range(0, len(x), 4800):
        eng.feed(x[i:i + 4800])
        eng.process_pending()
    snap = eng.snapshot()
    labs = [(c["mode"], c["freq"]) for c in snap["channels"]]
    print(labs)
    assert any(m == "NAVTEX" for m, _ in labs), labs
    raw = " ".join(c.get("raw", "") for c in snap["channels"])
    assert "ZCZC" in raw, raw[:200]
    print("OK")


if __name__ == "__main__":
    main()
