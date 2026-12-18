"""Test dei decoder RDS (Wide FM) e ACARS con segnali sintetici."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import numpy as np

from wide_synth import rds_iq, acars_iq, make_groups
from flexcw.config import Config
from flexcw.wide import (RdsDecoder, RdsGroups, WideEngine, rds_block, rds_syndrome, RDS_OFFSETS, acars_build,
                         AcarsFramer, AcarsChannel)

FS = 192000


def test_rds_block_math():
    for name, off in RDS_OFFSETS.items():
        for info in (0x0000, 0x5205, 0xFFFF, 0x1234):
            assert rds_syndrome(rds_block(info, off)) == off, (name, info)
    # un errore su un bit cambia il resto
    w = rds_block(0x5205, RDS_OFFSETS["A"]) ^ (1 << 7)
    assert rds_syndrome(w) != RDS_OFFSETS["A"]


def test_rds_groups_from_bits():
    got = []
    g = RdsGroups(got.append)
    bits = []
    for _ in range(6):
        for grp in make_groups(0x5205, "TESTFM01", "CIAO MMDEC"):
            bits += grp
    bits = [0, 1, 1, 0, 1] + bits                          # bit iniziali fuori sincronismo
    for b in bits:
        g.push(b)
    snap = g.snapshot()
    assert snap["pi"] == 0x5205 and snap["ps"] == "TESTFM01" and snap["rt"] == "CIAO MMDEC", snap


def run_rds(x, fs=FS, blk=19200):
    out = []
    d = RdsDecoder(fs, out.append)
    for i in range(0, len(x), blk):
        d.feed(x[i:i + blk])
    return d, out


def test_rds_demod_clean():
    x = rds_iq(FS, 6.0, snr_db=35)
    d, out = run_rds(x)
    assert out, "nessun gruppo RDS decodificato"
    last = out[-1]
    print("RDS pulito:", last)
    assert last["pi"] == 0x5205 and last["ps"] == "TESTFM01" and last["rt"] == "CIAO MMDEC", last


def test_rds_demod_noisy_and_other_rates():
    for fs, snr, ph in ((FS, 20, 2.1), (250000, 25, 0.2), (150000, 30, 1.3)):
        x = rds_iq(fs, 8.0, snr_db=snr, carrier_phase=ph, seed=5)
        d, out = run_rds(x, fs, blk=int(fs / 10))
        assert out, (fs, snr)
        last = out[-1]
        print(f"RDS fs={fs} snr={snr}:", last["pi"] and f"{last['pi']:04X}", last["ps"], last["rt"])
        assert last["pi"] == 0x5205 and last["ps"] == "TESTFM01", (fs, snr, last)


def test_acars_framer_bits():
    got = []
    fr = AcarsFramer(got.append)
    for b in acars_build("2", "N123AB", "\x15", "H1", "3", "TEST DI PROVA 123") + [0] * 5:
        fr.push(b)
    assert len(got) == 1, got
    m = got[0]
    assert m["reg"] == "N123AB" and m["label"] == "H1" and m["text"] == "TEST DI PROVA 123" and m["crc_ok"], m


def run_acars(x, fs=FS, off=0.0, blk=19200):
    out = []
    ch = AcarsChannel(fs, off, out.append)
    for i in range(0, len(x), blk):
        ch.feed(x[i:i + blk])
    return out


def test_acars_demod():
    msgs = [("2", "N123AB", "\x15", "H1", "3", "TEST ACARS MMDEC 12345"),
            ("2", "I-ABCD", "A", "Q0", "4", "")]
    for invert in (False, True):
        x = acars_iq(FS, off_hz=0.0, msgs=msgs, snr_db=30, invert=invert)
        out = run_acars(x)
        regs = [(m["reg"], m["label"], m["text"]) for m in out]
        print("ACARS invert=%s:" % invert, regs)
        assert ("N123AB", "H1", "TEST ACARS MMDEC 12345") in regs, regs
        assert ("I-ABCD", "Q0", "") in regs, regs
    x = acars_iq(FS, off_hz=25000.0, msgs=msgs[:1], snr_db=22, seed=9)
    out = run_acars(x, off=25000.0)
    assert any(m["text"] == "TEST ACARS MMDEC 12345" for m in out), out


def test_engine_rds_and_acars():
    items = []
    cfg = Config()
    cfg.mode_rds = cfg.mode_acars = True
    center = 100_000_000.0
    # RDS: la stazione e' a 100.0 MHz, il VFO ci punta
    eng = WideEngine(FS, cfg, lambda: (center, 100_000_000.0), items.append)
    eng.start()
    x = rds_iq(FS, 7.0, snr_db=30, off_hz=0.0, seed=3)
    for i in range(0, len(x), 19200):
        eng.feed(x[i:i + 19200])
        time.sleep(0.01)
    t0 = time.time()
    while time.time() - t0 < 20 and not any(i["kind"] == "RDS" and "TESTFM01" in i["text"] for i in items):
        time.sleep(0.2)
    eng.stop()
    r = [i for i in items if i["kind"] == "RDS"]
    assert r and "TESTFM01" in r[-1]["text"] and "CIAO MMDEC" in r[-1]["text"] and r[-1]["freq_khz"] == 100000.0, r[-1:]
    print("engine RDS:", r[-1]["text"])
    # ACARS: portante su 131.725 MHz, centro 131.7 MHz
    items.clear()
    center = 131_700_000.0
    eng = WideEngine(FS, cfg, lambda: (center, None), items.append)
    eng.start()
    msgs = [("2", "D-AIXY", "\x15", "H1", "1", "ACARS DA ENGINE")]
    x = acars_iq(FS, off_hz=25000.0, msgs=msgs, snr_db=30, seed=4)
    for i in range(0, len(x), 19200):
        eng.feed(x[i:i + 19200])
        time.sleep(0.01)
    t0 = time.time()
    while time.time() - t0 < 20 and not any(i["kind"] == "ACARS" for i in items):
        time.sleep(0.2)
    eng.stop()
    a = [i for i in items if i["kind"] == "ACARS"]
    assert a and a[0]["id"] == "D-AIXY" and "ACARS DA ENGINE" in a[0]["text"] and abs(a[0]["freq_khz"] - 131725.0) < 0.1, a


def test_noise_gives_nothing():
    rng = np.random.default_rng(42)
    n = FS * 20
    x = ((rng.standard_normal(n) + 1j * rng.standard_normal(n)) * 0.3).astype(np.complex64)
    assert run_acars(x) == []
    d, out = run_rds(x[:FS * 10])
    assert not out or all(not o["ps"] and not o["rt"] for o in out), out[-1:]


TESTS = [test_rds_block_math, test_rds_groups_from_bits, test_rds_demod_clean, test_rds_demod_noisy_and_other_rates,
         test_acars_framer_bits, test_acars_demod, test_engine_rds_and_acars, test_noise_gives_nothing]
if __name__ == "__main__":
    for t in TESTS:
        t0 = time.time()
        t()
        print(f"ok  {t.__name__} ({time.time() - t0:.1f}s)")
    print("OK")
