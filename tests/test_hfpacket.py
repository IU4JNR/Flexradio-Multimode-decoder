"""Packet HF 300 baud (AFSK 1600/1800 Hz USB): prova con segnali sintetici."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np

from flexcw.packet import HfPacketChannel, ax25_frame, hf_afsk_iq


def run(snr_db, fs=24000.0, off=3000.0, f_err=0.0, polarity=1, seed=1, chunk=2400):
    got = []
    ch = HfPacketChannel(fs, off, got.append)
    fr = ax25_frame("CQ", "IU4JNR-5", "HF packet test 14103", via=("WIDE1-1",))
    sig = hf_afsk_iq(fr, fs, off, f_err=f_err, polarity=polarity)
    sig = np.concatenate([np.zeros(int(fs * 0.5), np.complex64), sig, np.zeros(int(fs * 0.5), np.complex64)])
    # SNR nella banda di 300 Hz attorno ai toni: potenza segnale 1, rumore complesso su fs
    sigma = np.sqrt(10 ** (-snr_db / 10.0) * (fs / 300.0) / 2.0)
    rng = np.random.default_rng(seed)
    sig = sig + (sigma * (rng.standard_normal(len(sig)) + 1j * rng.standard_normal(len(sig)))).astype(np.complex64)
    for i in range(0, len(sig), chunk):
        ch.feed(sig[i:i + chunk])
    return got


def main():
    for args in (dict(snr_db=40), dict(snr_db=40, polarity=-1), dict(snr_db=40, f_err=40.0),
                 dict(snr_db=40, off=-5000.0, fs=125000.0, chunk=12500), dict(snr_db=20)):
        got = run(**args)
        assert any("IU4JNR-5>CQ,WIDE1-1" in g and "HF packet test 14103" in g for g in got), (args, got)
        print("ok ", args, "->", got[0])
    # solo rumore: nessuna trama valida (CRC-16 + AX.25)
    n = 0
    for seed in range(5):
        ch = HfPacketChannel(24000.0, 0.0, lambda t: None)
        rng = np.random.default_rng(seed)
        for _ in range(40):
            ch.feed((rng.standard_normal(2400) + 1j * rng.standard_normal(2400)).astype(np.complex64))
        n += ch.stats["good"]
    assert n == 0, n
    print("ok  rumore: nessuna trama valida")
    from flexcw.config import Config
    from flexcw.wide import WideEngine
    cfg = Config()
    for k in ("mode_acars", "mode_rds", "mode_vdl2", "mode_packet", "mode_wspr"):
        setattr(cfg, k, False)
    items = []
    fs, center, vfo = 24000.0, 14_100_000.0, 14_103_000.0
    we = WideEngine(fs, cfg, lambda: (center, vfo), items.append)
    fr = ax25_frame("CQ", "IU4JNR", "via WideEngine")
    sig = hf_afsk_iq(fr, fs, vfo - center)
    sig = np.concatenate([np.zeros(12000, np.complex64), sig, np.zeros(12000, np.complex64)])
    for i in range(0, len(sig), 2400):
        we.process(sig[i:i + 2400])
    assert any(it["kind"] == "PktHF" and "via WideEngine" in it["text"] and abs(it["freq_khz"] - 14103.0) < 0.01
               for it in items), items
    we.tuning = lambda: (center, 145_000_000.0)        # VHF: il canale HF si spegne
    we.process(sig[:2400])
    assert we.hfp is None
    print("ok  WideEngine -> PktHF")
    print("OK")


if __name__ == "__main__":
    main()
