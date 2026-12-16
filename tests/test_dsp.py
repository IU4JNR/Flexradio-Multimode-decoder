"""Collaudo end-to-end del motore: IQ sintetico con piu' stazioni CW + rumore."""
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from flexcw.config import Config
from flexcw.dsp import SkimmerEngine
from flexcw.morse import MORSE
from flexcw.spots import SpotManager

REV = {v: k for k, v in MORSE.items() if len(v) == 1}


def keying(text, wpm, fs):
    dot = 1.2 / wpm
    d = int(dot * fs)
    out = []
    for w in text.split(" "):
        for ch in w:
            for el in REV[ch]:
                out += [1] * (d if el == "." else 3 * d) + [0] * d
            out += [0] * (2 * d)
        out += [0] * (4 * d)
    k = np.array(out, np.float32)
    # smussa i fronti (5 ms) per evitare click
    n = max(1, int(0.005 * fs))
    return np.convolve(k, np.ones(n) / n, mode="same")


def synth(fs, secs, stations, noise=0.3, seed=1):
    rng = np.random.default_rng(seed)
    n = int(fs * secs)
    t = np.arange(n) / fs
    x = (rng.normal(size=n) + 1j * rng.normal(size=n)) * noise / np.sqrt(2)
    for off, wpm, text, amp in stations:
        k = keying(text, wpm, fs)
        k = np.tile(k, int(np.ceil(n / len(k))))[:n]
        x += amp * k * np.exp(2j * np.pi * off * t)
    return x.astype(np.complex64)


def run(fs=192000, secs=60):
    cfg = Config()
    cfg.min_spot_snr = 3.0
    spots, words = [], []
    sm = SpotManager(cfg, spots.append)

    def on_word(ch, w):
        words.append((round(ch.freq), w))
        sm.on_word(ch, w)

    eng = SkimmerEngine(fs, 14_050_000, cfg, on_word)
    stations = [
        (-30000, 22, "CQ CQ CQ DE I3ABC I3ABC K ", 1.0),
        (-5000, 28, "CQ TEST DE DL1XYZ DL1XYZ TEST ", 0.8),
        (41000, 18, "CQ DE JA1QRS JA1QRS PSE K ", 0.6),
    ]
    x = synth(fs, secs, stations)
    chunk = 4800
    for i in range(0, len(x), chunk):
        eng.feed(x[i:i + chunk])
        eng.process_pending()
    return eng, spots, words


def test_engine_spots_all_calls():
    eng, spots, words = run()
    calls = {s["call"] for s in spots}
    print("canali attivi:", len(eng.channels))
    print("spot:", [(s["call"], s["freq_khz"], s["snr"], s["wpm"]) for s in spots])
    assert {"I3ABC", "DL1XYZ", "JA1QRS"} <= calls, f"spot mancanti: {calls}"
    for s in spots:
        exp = {"I3ABC": 14020.0, "DL1XYZ": 14045.0, "JA1QRS": 14091.0}.get(s["call"])
        if exp:
            assert abs(s["freq_khz"] - exp) < 0.6, (s, exp)


def test_weak_signals_and_rates():
    """Ampiezze reali (molto piccole), segnali piu' deboli e sample rate diversi."""
    for fs, scale in ((192000, 1e-4), (96000, 3e-5), (48000, 1e-3)):
        cfg = Config()
        cfg.min_spot_snr = 3.0
        spots = []
        sm = SpotManager(cfg, spots.append)
        eng = SkimmerEngine(fs, 7_030_000, cfg, sm.on_word)
        st = [(-12000 if fs > 48000 else -6000, 20, "CQ CQ DE IU4JNR IU4JNR K ", 0.35)]
        x = (synth(fs, 60, st, noise=0.3, seed=7) * scale).astype(np.complex64)
        for i in range(0, len(x), 4800):
            eng.feed(x[i:i + 4800])
            eng.process_pending()
        calls = {s["call"] for s in spots}
        print(f"fs={fs} scala={scale}: {calls}  debug={eng.debug()}")
        assert "IU4JNR" in calls, (fs, calls)


if __name__ == "__main__":
    t0 = time.time()
    test_engine_spots_all_calls()
    test_weak_signals_and_rates()
    print(f"OK in {time.time() - t0:.1f}s")
