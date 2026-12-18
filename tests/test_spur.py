"""Portanti fisse (spur) e rumore a larga banda non devono creare canali; il CW vero si'."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np

from test_dsp import keying
from flexcw.bands import all_ranges
from flexcw.config import Config
from flexcw.dsp import SkimmerEngine


def run(kind, fs=192000, secs=25, center=14_040_000):
    cfg = Config()
    cfg.min_spot_snr = 3.0
    cfg.mode_cw, cfg.mode_rtty = True, False
    cfg.bandplan["20m"] = [14000, 14099]
    words, maxch = [], [0]
    eng = SkimmerEngine(fs, center, cfg, lambda ch, w: words.append(w))
    cw, dig, _ = all_ranges(cfg, center, fs)
    eng.set_center(center, cw, dig)
    rng = np.random.default_rng(3)
    n = int(fs * secs)
    t = np.arange(n) / fs
    x = (rng.normal(size=n) + 1j * rng.normal(size=n)) * 0.3 / np.sqrt(2)
    if kind == "carrier":
        x += 0.6 * np.exp(2j * np.pi * 8000 * t)
    elif kind == "noiseband":                      # banda larga di rumore piu' forte, 2 kHz
        z = rng.normal(size=n) + 1j * rng.normal(size=n)
        k = np.ones(40) / 40
        z = np.convolve(z, k, mode="same") * 3.0
        x += z * np.exp(2j * np.pi * 8000 * t)
    else:
        y = keying("CQ CQ DE IU4JNR IU4JNR K " * 40, 22, fs)[:n]
        x[:len(y)] += 0.6 * y * np.exp(2j * np.pi * 8000 * t[:len(y)])
    x = (x * 1e-4).astype(np.complex64)
    for i in range(0, n, 4800):
        eng.feed(x[i:i + 4800])
        eng.process_pending()
        sn = eng.snapshot()
        maxch[0] = max(maxch[0], len(sn["channels"]) if sn else 0)
    return maxch[0], sum("IU4JNR" in w for w in words)


def test_spur():
    mc, _ = run("carrier")
    print("portante fissa: canali max", mc)
    assert mc <= 1                                  # al massimo il tempo di riconoscerla (3 s)
    mc, _ = run("noiseband")
    print("rumore a larga banda: canali max", mc)
    assert mc == 0, mc
    mc, ok = run("cw")
    print("CW vero: canali", mc, "decodifiche", ok)
    assert mc >= 1 and ok >= 2


TESTS = [test_spur]
if __name__ == "__main__":
    for t in TESTS:
        t()
        print("ok ", t.__name__)
    print("OK")
