"""Packet AX.25 / APRS 1200 baud: AFSK + FM sintetici, motore e limite dei 30 MHz."""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np

from flexcw import packet
from flexcw.config import Config
from flexcw.wide import WideEngine


def _signal(fs, snr, off=0.0, seed=1):
    rng = np.random.default_rng(seed)
    frames = [packet.ax25_frame("APRS", "IU4JNR-9", "!4527.00N/01059.00E>MMDEC test", ("WIDE1-1",)),
              packet.ax25_frame("APRS", "N0CALL", "=hello world 123")]
    aud = np.concatenate([np.zeros(6000)] + sum([[packet.afsk_audio(f, flags=30) * 0.9, np.zeros(8000)]
                                                  for f in frames], []))
    x = packet.fm_modulate(aud, packet.AFS, fs, off_hz=off)
    n = (rng.normal(size=len(x)) + 1j * rng.normal(size=len(x))) * np.sqrt(10 ** (-snr / 10) / 2)
    return (x + n).astype(np.complex64)


def test_channel():
    for fs, snr, off in ((192000, 30, 0.0), (250000, 18, 1500.0), (192000, 14, -2000.0)):
        out = []
        ch = packet.PacketChannel(fs, 0.0, out.append)
        y = _signal(fs, snr, off)
        for i in range(0, len(y), 9600):
            ch.feed(y[i:i + 9600])
        print("packet", fs, snr, off, ch.stats, out)
        assert out == ["IU4JNR-9>APRS,WIDE1-1: !4527.00N/01059.00E>MMDEC test", "N0CALL>APRS: =hello world 123"]
    out = []
    ch = packet.PacketChannel(192000, 0.0, out.append)
    rng = np.random.default_rng(2)
    n = (rng.normal(size=192000 * 3) + 1j * rng.normal(size=192000 * 3)).astype(np.complex64)
    for i in range(0, len(n), 9600):
        ch.feed(n[i:i + 9600])
    assert not out


def test_engine_30mhz_limit():
    fs = 192000
    cfg = Config()
    cfg.mode_rds = cfg.mode_acars = cfg.mode_vdl2 = False
    cfg.mode_packet = True
    y = _signal(fs, 25.0)
    for center, vfo, expect in ((144_800_000.0, 144_800_000.0, 2), (14_100_000.0, 14_100_000.0, 0)):
        items = []
        eng = WideEngine(fs, cfg, lambda c=center, v=vfo: (c, v), items.append, print)
        for i in range(0, len(y), 9600):
            eng.process(y[i:i + 9600])
        got = [it for it in items if it["kind"] == "Packet"]
        print("Packet", center / 1e6, len(got), [g["text"][:40] for g in got])
        assert len(got) == expect, (center, len(got))


TESTS = [test_channel, test_engine_30mhz_limit]
if __name__ == "__main__":
    for t in TESTS:
        t0 = time.time()
        t()
        print(f"ok  {t.__name__} ({time.time() - t0:.1f}s)")
    print("OK")
