"""Segnali sintetici per RDS (Wide FM completa con pilota e mono) e ACARS (AM + MSK 2400)."""
import math

import numpy as np

from flexcw.wide import RDS_OFFSETS, rds_block, acars_build, kaiser_lp


def rds_group_bits(blocks, c_prime=False):
    offs = ["A", "B", "C'" if c_prime else "C", "D"]
    bits = []
    for info, o in zip(blocks, offs):
        w = rds_block(info & 0xFFFF, RDS_OFFSETS[o])
        bits += [(w >> (25 - i)) & 1 for i in range(26)]
    return bits


def make_groups(pi, ps, rt, pty=10):
    ps = ps.ljust(8)[:8]
    rt = (rt + "\r").ljust(16)[:16]
    gs = []
    for seg in range(4):
        b = (0 << 12) | (0 << 11) | (pty << 5) | seg
        d = (ord(ps[2 * seg]) << 8) | ord(ps[2 * seg + 1])
        gs.append(rds_group_bits([pi, b, 0xE0CD, d]))
    for seg in range(4):
        b = (2 << 12) | (0 << 11) | (pty << 5) | (0 << 4) | seg
        t = rt[4 * seg:4 * seg + 4]
        c = (ord(t[0]) << 8) | ord(t[1])
        d = (ord(t[2]) << 8) | ord(t[3])
        gs.append(rds_group_bits([pi, b, c, d]))
    return gs


def rds_iq(fs, seconds, pi=0x5205, ps="TESTFM01", rt="CIAO MMDEC", off_hz=0.0, snr_db=30.0, rds_dev=2000.0,
           seed=1, carrier_phase=0.7):
    rng = np.random.default_rng(seed)
    groups = make_groups(pi, ps, rt)
    bits = []
    while len(bits) < int(seconds * 1187.5) + 200:
        for g in groups:
            bits += g
    t_enc, prev = [], 0
    for d in bits:                           # codifica differenziale
        prev = d ^ prev
        t_enc.append(prev)
    n = int(seconds * fs)
    t = np.arange(n) / fs
    k = np.floor(t * 1187.5).astype(int)
    u = t * 1187.5 - k
    sym = np.where(np.array(t_enc)[k] == 1, 1.0, -1.0) * np.where(u < 0.5, 1.0, -1.0)
    sym = np.convolve(sym, kaiser_lp(2000.0, fs, 401, 6.0), "same")           # limita la banda dei dati
    rds = sym * np.cos(2 * math.pi * 57000.0 * t + carrier_phase)
    mono = 0.4 * np.sin(2 * math.pi * 1000.0 * t) + 0.2 * np.sin(2 * math.pi * 3300.0 * t)
    pilot = 0.09 * np.cos(2 * math.pi * 19000.0 * t)
    lr = 0.15 * np.sin(2 * math.pi * 700.0 * t) * np.sin(2 * math.pi * 38000.0 * t)       # stereo L-R
    mpx = mono + pilot + lr + (rds_dev / 75000.0) * rds
    ph = 2 * math.pi * 75000.0 * np.cumsum(mpx) / fs
    x = np.exp(1j * (ph + 2 * math.pi * off_hz * t))
    sig = float(np.mean(np.abs(x) ** 2))
    npow = sig / (10 ** (snr_db / 10.0))
    x = x + (rng.standard_normal(n) + 1j * rng.standard_normal(n)) * math.sqrt(npow / 2)
    return x.astype(np.complex64)


def acars_iq(fs, off_hz=0.0, msgs=(), snr_db=30.0, invert=False, seed=2, lead=0.15, gap=0.2, mod=0.5):
    """AM con tono MSK. msgs: lista di (mode, addr, ack, label, bid, testo). invert=True: convenzione NRZI opposta."""
    rng = np.random.default_rng(seed)
    spb = fs / 2400.0
    audio = [np.zeros(int(lead * fs))]
    phase = 0.0
    tone = 1                                  # 1 = 2400 Hz, 0 = 1200 Hz
    for m in msgs:
        bits = acars_build(*m)
        raw = []
        for d in bits:
            dd = (1 - d) if invert else d
            if dd == 0:
                tone ^= 1                     # "0" = cambio di tono, "1" = nessun cambio
            raw.append(tone)
        n = int(len(raw) * spb)
        tt = np.arange(n)
        idx = np.minimum((tt / spb).astype(int), len(raw) - 1)
        f = np.where(np.array(raw)[idx] == 1, 2400.0, 1200.0)
        ph = phase + 2 * math.pi * np.cumsum(f) / fs
        phase = float(ph[-1]) % (2 * math.pi)
        audio.append(np.sin(ph))
        audio.append(np.zeros(int(gap * fs)))
    a = np.concatenate(audio)
    n = len(a)
    t = np.arange(n) / fs
    env = 1.0 + mod * a
    x = env * np.exp(2j * math.pi * off_hz * t)
    npow = float(np.mean(np.abs(x) ** 2)) / (10 ** (snr_db / 10.0))
    x = x + (rng.standard_normal(n) + 1j * rng.standard_normal(n)) * math.sqrt(npow / 2)
    return x.astype(np.complex64)


def vdl2_iq(fs, off_hz, payloads, snr_db=25.0, gap=0.25, seed=4, cfo=0.0):
    """Bursti VDL Mode 2 (D8PSK) in un flusso IQ a frequenza fs, canale a off_hz dal centro."""
    from math import gcd
    from scipy.signal import resample_poly
    from flexcw.vdl2 import modulate, FS
    rng = np.random.default_rng(seed)
    parts = [np.zeros(int(0.3 * FS), complex)]
    for p in payloads:
        parts += [modulate(bytes(p)), np.zeros(int(gap * FS), complex)]
    x = np.concatenate(parts)
    pw = float(np.mean(np.abs(modulate(bytes(payloads[0]))) ** 2))
    g = gcd(int(fs), int(FS))
    y = resample_poly(x, int(fs) // g, int(FS) // g)
    t = np.arange(len(y)) / fs
    y = y * np.exp(2j * math.pi * (off_hz + cfo) * t)
    sig = pw * (FS / fs)
    npow = sig / 10 ** (snr_db / 10.0) * (FS / fs) ** 0 
    y = y + (rng.standard_normal(len(y)) + 1j * rng.standard_normal(len(y))) * math.sqrt(sig / 10 ** (snr_db / 10.0) / 2)
    return y.astype(np.complex64)
