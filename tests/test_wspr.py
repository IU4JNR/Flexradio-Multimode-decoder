"""Test WSPR: codifica/decodifica con segnali sintetici (nessun segnale reale a disposizione)."""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np

from flexcw import wspr


def noise_sigma(snr_db):
    """deviazione per componente per ottenere snr_db in 2500 Hz con ampiezza del segnale 1 a 375 Hz di campionamento"""
    return float(np.sqrt(1.0 / (2 * (10 ** (snr_db / 10.0)) * 2500.0 / 375.0)))


def test_pack_roundtrip():
    for c, g, p in [("K1ABC", "FN42", 37), ("IU4JNR", "JN55", 23), ("G4XYZ", "IO91", 10), ("PA0A", "JO22", 0),
                    ("W1AW", "FN31", 30), ("VK2ABC", "QF56", 43)]:
        assert wspr.unpack(wspr.pack(c, g, p)) == (c, g, p), (c, g, p)
    assert len(wspr.encode_symbols("IU4JNR", "JN55", 23)) == 162
    try:
        wspr.pack("IU4JNR", "JN55", 22)
        raise SystemExit("potenza non valida accettata")
    except ValueError:
        pass
    print("ok  pack/unpack")


def test_decode_snr():
    d = wspr.WsprDecoder()
    sy = wspr.encode_symbols("IU4JNR", "JN55", 23)
    for snr in (-10, -20, -25):
        ok = 0
        for seed in range(3):
            x = wspr.synth(sy, -87.3, t0=4.4, noise=noise_sigma(snr), rng=np.random.default_rng(seed))
            r = d.decode(x)
            for m in r:
                if (m["call"], m["grid"], m["dbm"]) == ("IU4JNR", "JN55", 23):
                    ok += 1
                    assert abs(m["freq_audio"] - (1500 - 87.3 + 2.2)) < 1.0, m
                    assert abs(m["dt"] - 0.4) < 0.15, m
                    assert abs(m["snr"] - snr) < 4, (m["snr"], snr)
        assert ok == 3, (snr, ok)
    print("ok  decodifica da -10 a -25 dB")


def test_multi_and_no_false_positive():
    d = wspr.WsprDecoder()
    msgs = [("K1ABC", "FN42", 37, -120.0, 3.9), ("IU4JNR", "JN55", 23, 10.0, 4.6), ("G4XYZ", "IO91", 10, 80.0, 4.1)]
    x = None
    for c, g, p, f, t0 in msgs:
        s = wspr.synth(wspr.encode_symbols(c, g, p), f, t0=t0, amp=0.7)
        x = s if x is None else x + s
    x = x + noise_sigma(-8) * (np.random.default_rng(5).standard_normal(len(x)) + 1j * np.random.default_rng(6).standard_normal(len(x)))
    got = {(m["call"], m["grid"], m["dbm"]) for m in d.decode(x)}
    assert got == {(c, g, p) for c, g, p, _, _ in msgs}, got
    # solo rumore: nessun falso positivo
    fp = 0
    for seed in range(6):
        rng = np.random.default_rng(100 + seed)
        n = noise_sigma(-20) * (rng.standard_normal(45000) + 1j * rng.standard_normal(45000))
        fp += len(d.decode(n))
    assert fp == 0, f"falsi positivi sul solo rumore: {fp}"
    print("ok  piu' segnali + nessun falso positivo sul rumore")


def test_channel_realtime():
    """Flusso IQ a 250 kS/s con orologio simulato: il canale deve decodificare allo scadere del minuto pari."""
    fs_in = 250000.0
    center = 7_040_000.0
    dial = 7_038_600.0
    off = dial + 1500.0 - center
    clk = [1_800_000_000.0 - 150.0]          # 150 s prima di un minuto pari
    got = []
    ch = wspr.WsprChannel(fs_in, off, got.append, clock=lambda: clk[0])
    sy = wspr.encode_symbols("IU4JNR", "JN55", 23)
    # segnale a 375 Hz generato direttamente, poi portato a 250 kS/s con interpolazione per prova di tutta la catena
    from scipy.signal import resample_poly
    e = 1_800_000_000.0                        # multiplo di 120: minuto pari
    t_total = 300.0
    base = wspr.synth(sy, -60.0, t0=(e + 1.2) - (clk[0]), total=t_total, noise=noise_sigma(-15),
                      rng=np.random.default_rng(3))
    # porta a banda 250k: sovracampiona e trasla di off+1500 -> centro IQ
    up = resample_poly(base, 2000, 3)           # 375 * 2000/3 = 250000
    n = np.arange(len(up))
    iq = up * np.exp(2j * np.pi * (off) / fs_in * n)   # centro audio a +off rispetto al centro IQ
    blk = 25000
    for i in range(0, len(iq) - blk, blk):
        clk[0] = (e - 150.0) + (i + blk) / fs_in
        ch.feed(iq[i:i + blk].astype(np.complex64))
        if clk[0] > e + 118:
            break
    t = time.time()
    while ch.busy and time.time() - t < 20:
        time.sleep(0.1)
    assert got, "nessuna decodifica dal canale"
    m = got[0]
    assert (m["call"], m["grid"], m["dbm"]) == ("IU4JNR", "JN55", 23), m
    assert abs(m["freq_audio"] - (1500 - 60 + 2.2)) < 2.0, m
    print("ok  canale in tempo reale", {k: m[k] for k in ("call", "grid", "dbm", "snr", "dt", "freq_audio")})


def test_wide_engine_hook():
    from flexcw.config import Config
    from flexcw.wide import WideEngine
    cfg = Config()
    for k in ("mode_acars", "mode_rds", "mode_vdl2", "mode_packet"):
        setattr(cfg, k, False)
    cfg.mode_wspr = True
    items = []
    we = WideEngine(125000, cfg, lambda: (14_095_600.0, 14_095_600.0), items.append)
    we.process(np.zeros(12500, np.complex64))
    assert we.wspr is not None and we.wspr.off == 1500.0
    we.tuning = lambda: (14_095_600.0, None)        # senza VFO: usa cfg.wspr_dial
    cfg.wspr_dial = 14_095_600.0
    we.process(np.zeros(12500, np.complex64))
    assert we.wspr is not None
    we.tuning = lambda: (14_095_600.0 + 80000.0, 14_095_600.0)     # dial fuori dalla banda IQ: nessun canale
    we.process(np.zeros(12500, np.complex64))
    assert we.wspr is None
    print("ok  WideEngine -> WsprChannel")


if __name__ == "__main__":
    test_wide_engine_hook()
    test_pack_roundtrip()
    test_decode_snr()
    test_multi_and_no_false_positive()
    test_channel_realtime()
    print("OK")
