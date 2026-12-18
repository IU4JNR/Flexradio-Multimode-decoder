"""VDL Mode 2: Reed-Solomon, trama, demodulatore D8PSK e motore (segnali sintetici con le stesse regole del decoder)."""
import math
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np

from flexcw import vdl2
from flexcw.config import Config


def test_reed_solomon():
    rng = np.random.default_rng(1)
    data = [int(v) for v in rng.integers(0, 256, 249)]
    cw = data + vdl2.rs_parity(data)
    assert vdl2.rs_correct(cw)[1] == 0
    bad = list(cw)
    for p in (3, 100, 250):
        bad[p] ^= int(rng.integers(1, 256))
    fx, ne = vdl2.rs_correct(bad)
    assert ne == 3 and fx == cw
    bad[7] ^= 9                                   # 4 errori: non correggibile
    assert vdl2.rs_correct(bad)[0] is None
    short = data[:40]
    c2 = short + vdl2.rs_parity(short)
    b2 = list(c2)
    b2[5] ^= 0x55
    b2[44] ^= 1
    assert vdl2.rs_correct(b2)[0] == c2


def test_frame_roundtrip_and_errors():
    rng = np.random.default_rng(2)
    for n in (12, 40, 90, 700):
        pl = bytes(int(v) for v in rng.integers(0, 256, n))
        bits = vdl2.build_frame_bits(pl)
        r, why = vdl2.decode_frame_bits(bits)
        assert r and r["payload"] == pl and r["fcs_ok"] and r["rs_ok"], (n, why)
    pl = bytes(int(v) for v in rng.integers(0, 256, 700))      # 3 blocchi: errori sparsi corretti dal RS
    bits = vdl2.build_frame_bits(pl)
    for i in (100, 2000, 3500, 5000):
        bits[i] ^= 1
    r, why = vdl2.decode_frame_bits(bits)
    assert r and r["payload"] == pl and r["rs_ok"] and r["errors"] >= 1, why


def test_demod_noise_and_offset():
    rng = np.random.default_rng(3)
    pl = bytes(int(v) for v in rng.integers(0, 256, 90))
    x = vdl2.modulate(pl)
    t = np.arange(len(x)) / vdl2.FS
    for snr, fo in ((30, 0.0), (18, 800.0), (14, -1500.0)):
        y = np.concatenate([np.zeros(300), x * np.exp(2j * math.pi * fo * t + 0.9j), np.zeros(300)])
        y = y + (rng.normal(size=len(y)) + 1j * rng.normal(size=len(y))) * math.sqrt(1 / 10 ** (snr / 10) / 2)
        r, why = vdl2.Vdl2Burst().process(y)
        print("VDL2 snr", snr, "fo", fo, "->", why or (r["fcs_ok"], r["rs_ok"]))
        assert r and r["payload"] == pl and r["fcs_ok"]
    noise = rng.normal(size=20000) + 1j * rng.normal(size=20000)
    r, why = vdl2.Vdl2Burst().process(noise)
    assert r is None


def test_engine_channel():
    from wide_synth import vdl2_iq
    from flexcw.wide import WideEngine
    rng = np.random.default_rng(5)
    pls = [bytes(int(v) for v in rng.integers(0, 256, n)) for n in (40, 120, 64)]
    fs = 192000
    center = 136_900_000.0
    x = vdl2_iq(fs, 75000.0, pls, snr_db=22.0, cfo=300.0)          # canale 136.975, portante a +300 Hz
    cfg = Config()
    cfg.mode_rds = cfg.mode_acars = False
    cfg.mode_vdl2 = True
    items = []
    eng = WideEngine(fs, cfg, lambda: (center, 136_975_000.0), items.append, print)
    eng.process_blocks = None
    for i in range(0, len(x), 9600):
        eng.process(x[i:i + 9600])
    got = [it for it in items if it["kind"] == "VDL2"]
    print("VDL2 messaggi:", len(got), [it["text"][:50] for it in got])
    assert len(got) == 3 and all(it["ok"] for it in got)
    assert abs(got[0]["freq_khz"] - 136975.0) < 0.01
    # solo rumore: nessuna uscita
    items.clear()
    eng2 = WideEngine(fs, cfg, lambda: (center, 136_975_000.0), items.append, print)
    n = (rng.standard_normal(fs * 3) + 1j * rng.standard_normal(fs * 3)).astype(np.complex64) * 0.01
    for i in range(0, len(n), 9600):
        eng2.process(n[i:i + 9600])
    assert not items


TESTS = [test_reed_solomon, test_frame_roundtrip_and_errors, test_demod_noise_and_offset, test_engine_channel]
if __name__ == "__main__":
    for t in TESTS:
        t0 = time.time()
        t()
        print(f"ok  {t.__name__} ({time.time() - t0:.1f}s)")
    print("OK")
