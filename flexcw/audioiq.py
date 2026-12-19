"""Audio demodulato (modo Compact di SDRconnect) -> IQ complesso, per poter usare lo stesso motore dello skimmer."""
import numpy as np


class AudioToIq:
    """Segnale analitico (FIR di Hilbert) dell'audio mono a 48 kHz, traslato in modo che la banda audio 0-24 kHz
    occupi -12..+12 kHz. USB/CW: audio f = RF vfo + f; LSB: audio f = RF vfo - f."""

    def __init__(self, fs=48000.0, lsb=False, shift=12000.0, taps=511):
        self.fs, self.lsb, self.shift = float(fs), bool(lsb), float(shift)
        m = (taps - 1) // 2
        self.m = m
        n = np.arange(-m, m + 1)
        h = np.zeros(taps)
        odd = (n % 2) != 0
        h[odd] = 2.0 / (np.pi * n[odd])
        self.h = (h * np.blackman(taps)).astype(np.float64)
        self.buf = np.zeros(taps - 1)
        self.n0 = 0

    def feed(self, x):
        x = np.asarray(x, dtype=np.float64)
        c = np.concatenate((self.buf, x))
        self.buf = c[-(len(self.h) - 1):]
        im = np.convolve(c, self.h, mode="valid")[:len(x)]
        re = c[self.m:self.m + len(x)]
        z = re + 1j * im
        t = (self.n0 + np.arange(len(x))) / self.fs
        self.n0 += len(x)
        if self.lsb:
            z = np.conj(z) * np.exp(2j * np.pi * self.shift * t)
        else:
            z = z * np.exp(-2j * np.pi * self.shift * t)
        return z.astype(np.complex64)

    def rf_center(self, vfo, pitch=0.0):
        """Frequenza RF corrispondente al centro del flusso IQ prodotto."""
        return vfo - self.shift if self.lsb else vfo + self.shift - pitch
