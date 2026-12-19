"""Modo V/U/SHF: spettro a banda piena (come SDRconnect) e conversione/decimazione verso il VFO.

- WideSpectrum: FFT dell'IQ alla frequenza di campionamento intera (es. 10 MHz) per panadapter e waterfall.
- VfoDdc: porta l'IQ intero a ~250-330 kHz centrato su una frequenza scelta (il VFO) con filtro anti-alias,
  cosi' CW/RTTY/RDS/ACARS lavorano attorno al cursore e non sulla finestra stretta al centro di SDRconnect.
"""
import math
import threading
import time
from collections import deque

import numpy as np

from .wide import kaiser_lp, Decimating

TARGET_FS = 250000.0


def choose_decimation(rate):
    """Fattore totale D: multiplo di 4 se >= 4 (stadio finale FIR 4:1), cosi' fs_out e' tra 250 e 333 kHz."""
    d = int(rate // TARGET_FS)
    if d >= 4:
        d = (d // 4) * 4
    return max(1, d)


def _stage_factors(d):
    """Scompone d in fattori primi e li raggruppa in al massimo 3 stadi bilanciati (piu' stadi = migliore anti-alias)."""
    primes, n, p = [], d, 2
    while n > 1 and p * p <= n:
        while n % p == 0:
            primes.append(p)
            n //= p
        p += 1
    if n > 1:
        primes.append(n)
    groups = [1, 1, 1]
    for f in sorted(primes, reverse=True):
        i = groups.index(min(groups))
        groups[i] *= f
    return sorted([g for g in groups if g > 1], reverse=True)


class _Box:
    """Media mobile con decimazione intera, flusso continuo."""

    def __init__(self, d):
        self.d = d
        self.carry = np.zeros(0, np.complex64)

    def feed(self, x):
        if len(self.carry):
            x = np.concatenate([self.carry, x])
        m = (len(x) // self.d) * self.d
        self.carry = x[m:]
        if m == 0:
            return np.zeros(0, np.complex64)
        return x[:m].reshape(-1, self.d).mean(axis=1).astype(np.complex64)


class VfoDdc:
    def __init__(self, rate, d):
        self.rate, self.d = float(rate), int(d)
        d1 = d // 4 if d >= 4 else 1
        self.boxes = [_Box(f) for f in _stage_factors(d1)] if d1 > 1 else []
        rate_fir = self.rate / d1
        d2 = d // d1
        self.fir = None
        if d2 > 1:
            fc = 0.42 * TARGET_FS if rate_fir / d2 >= 240000 else 0.4 * rate_fir / d2
            taps = int(4.0 * rate_fir / 40000.0) | 1
            self.fir = Decimating(kaiser_lp(fc, rate_fir, min(max(taps, 33), 257), 7.0), d2)
        self.fs_out = self.rate / self.d
        self.phi = 0.0
        self.w = None
        self.table = None
        self.B = 8192

    def feed(self, x, off_hz):
        """x: IQ alla frequenza intera; off_hz: frequenza da portare a zero rispetto al centro del flusso."""
        n = len(x)
        w = -2.0 * math.pi * off_hz / self.rate
        if self.table is None or w != self.w:
            self.w = w
            self.table = np.exp(1j * w * np.arange(self.B)).astype(np.complex64)
        y = np.empty(n, np.complex64)
        i = 0
        while i < n:
            m = min(self.B, n - i)
            y[i:i + m] = x[i:i + m] * (self.table[:m] * np.complex64(np.exp(1j * self.phi)))
            self.phi = (self.phi + w * m) % (2 * math.pi)
            i += m
        for b in self.boxes:
            y = b.feed(y)
            if len(y) == 0:
                return y
        if self.fir is not None:
            y = self.fir.feed(y).astype(np.complex64)
        return y


class WideSpectrum:
    """Spettro dell'IQ a banda piena con la stessa interfaccia del motore (snapshot / drain_rows)."""

    def __init__(self, rate, center, nfft=None):
        self.rate = float(rate)
        self.center = float(center)
        self.N = int(nfft or (4096 if rate > 1.5e6 else 2048))
        self.df = self.rate / self.N
        self.win = np.hanning(self.N).astype(np.float32)
        self.buf = np.zeros(0, np.complex64)
        self.avg = None
        self.rows = deque(maxlen=200)
        self.lock = threading.Lock()
        self.last = 0.0
        self.span = None

    def feed(self, iq):
        self.buf = np.concatenate([self.buf, iq]) if len(self.buf) else iq
        n = self.N
        if len(self.buf) < n:
            return
        now = time.time()
        if now - self.last < 0.03:               # al massimo ~30 righe/s
            self.buf = self.buf[-n:]
            return
        self.last = now
        k = min(len(self.buf) // n, 6)
        fr = self.buf[:k * n].reshape(k, n) * self.win
        X = np.fft.fft(fr, axis=1)
        P = (X.real ** 2 + X.imag ** 2).mean(axis=0).astype(np.float32)
        P = np.fft.fftshift(P)
        db = (10.0 * np.log10(P / (n * n) + 1e-20)).astype(np.float32)
        self.buf = self.buf[:0]
        with self.lock:
            self.avg = P if self.avg is None else 0.6 * self.avg + 0.4 * P
            self.rows.append(db)

    def snapshot(self):
        with self.lock:
            if self.avg is None:
                return None
            spec = (10.0 * np.log10(self.avg / (self.N * self.N) + 1e-20)).astype(np.float32)
        c, fs = self.center, self.rate
        return dict(spec=spec, center=c, fs=fs, N=self.N, df=self.df,
                    ranges=self.span if self.span is not None else [(c - fs / 2, c + fs / 2)], channels=[])

    def drain_rows(self):
        out = []
        with self.lock:
            while self.rows:
                out.append(self.rows.popleft())
        return out
