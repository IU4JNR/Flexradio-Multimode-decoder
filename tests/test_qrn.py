"""Disturbi impulsivi (fulmini): non devono creare canali; un vero segnale CW si riconosce comunque dopo la conferma."""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np

from flexcw.config import Config
from flexcw.dsp import SkimmerEngine


def _run(x, fs=192000, center=14_050_000):
    cfg = Config()
    cfg.mode_rtty = cfg.mode_psk31 = cfg.mode_psk63 = cfg.mode_amtor = cfg.mode_pactor = False
    eng = SkimmerEngine(fs, center, cfg, lambda *a: None)
    eng.set_center(center, None, [])
    seen = []
    for i in range(0, len(x), fs // 5):
        eng.feed(x[i:i + fs // 5])
        eng.process_pending()
        snap = eng.snapshot()
        if snap:
            seen.append(len(snap["channels"]))
    return eng, max(seen or [0])


def _noise(fs, secs, seed=1, level=0.05):
    rng = np.random.default_rng(seed)
    n = int(fs * secs)
    return ((rng.standard_normal(n) + 1j * rng.standard_normal(n)) * level / np.sqrt(2)).astype(np.complex64)


def test_lightning_creates_no_channels():
    fs = 192000
    x = _noise(fs, 20)
    rng = np.random.default_rng(2)
    for k in range(60):                                         # scariche a larga banda: 1-6 ms, +30..+50 dB
        s = int(rng.uniform(0.2, 19.5) * fs)
        L = int(rng.uniform(0.001, 0.006) * fs)
        x[s:s + L] += ((rng.standard_normal(L) + 1j * rng.standard_normal(L)) * 10 ** (rng.uniform(1.5, 2.5))
                       * 0.05).astype(np.complex64)
    eng, mx = _run(x, fs)
    print("canali massimi con fulmini:", mx, "blocchi bianchi:", eng.n_blank)
    assert mx == 0


def test_real_cw_still_detected_with_lightning():
    from test_dsp import synth
    fs = 192000
    x = synth(fs, 25, [(5000, 22, "CQ CQ DE I3ABC I3ABC K ", 1.0)], noise=0.3, seed=3) * 0.05
    rng = np.random.default_rng(4)
    for k in range(50):
        st = int(rng.uniform(0.2, 24.5) * fs)
        L = int(rng.uniform(0.001, 0.006) * fs)
        x[st:st + L] += ((rng.standard_normal(L) + 1j * rng.standard_normal(L)) * 3.0).astype(np.complex64)
    cfg = Config()
    cfg.mode_rtty = cfg.mode_psk31 = cfg.mode_psk63 = cfg.mode_amtor = cfg.mode_pactor = False
    words = []
    eng = SkimmerEngine(fs, 14_050_000, cfg, lambda ch, w: words.append(w))
    eng.set_center(14_050_000, None, [])
    mx = 0
    for i in range(0, len(x), fs // 5):
        eng.feed(x[i:i + fs // 5])
        eng.process_pending()
        mx = max(mx, len(eng.channels))
    print("parole:", words[:8], "canali max:", mx, "frame scartati:", eng.n_bad_frames)
    assert eng.n_bad_frames > 0
    assert "I3ABC" in words and mx <= 2


TESTS = [test_lightning_creates_no_channels, test_real_cw_still_detected_with_lightning]
if __name__ == "__main__":
    for t in TESTS:
        t0 = time.time()
        t()
        print(f"ok  {t.__name__} ({time.time() - t0:.1f}s)")
    print("OK")
