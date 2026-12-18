"""Packet radio AX.25 / APRS a 1200 baud (AFSK Bell 202: 1200/2200 Hz su FM stretta), operativo da 30 MHz in su.

IQ del canale -> demodulatore FM -> correlatori 1200/2200 Hz -> recupero del clock -> NRZI -> HDLC (bit stuffing,
flag 0x7E) -> FCS CRC-16 -> indirizzi AX.25 e testo APRS.  Frequenze tipiche: 144.800 MHz (APRS Europa), 144.390 MHz (USA).
"""
import math

import numpy as np

AFS = 24000.0                    # frequenza audio interna
BAUD = 1200.0
SPB = int(AFS / BAUD)            # 20 campioni per bit
MARK, SPACE = 1200.0, 2200.0


def crc16_x25(data):
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return crc ^ 0xFFFF


def parse_ax25(fr):
    """Trama AX.25 (senza FCS) -> (testo 'SRC>DST,VIA: info', ok)."""
    if len(fr) < 16:
        return "", False
    addrs, i = [], 0
    while i + 7 <= len(fr) and len(addrs) < 10:
        a = fr[i:i + 7]
        call = "".join(chr(b >> 1) for b in a[:6]).strip()
        ssid = (a[6] >> 1) & 0x0F
        addrs.append(call + (f"-{ssid}" if ssid else "") + ("*" if (a[6] & 0x80 and len(addrs) >= 2) else ""))
        i += 7
        if a[6] & 1:
            break
    else:
        return "", False
    if len(addrs) < 2 or i + 2 > len(fr):
        return "", False
    info = fr[i + 2:]
    txt = "".join(chr(b) if 32 <= b < 127 else "." for b in info)
    via = ("," + ",".join(addrs[2:])) if len(addrs) > 2 else ""
    return f"{addrs[1]}>{addrs[0]}{via}: {txt}", True


# ------------------------------------------------------------------------------------------ modulazione (test)
def ax25_frame(dst, src, info, via=()):
    def a(call, last):
        name, _, ssid = call.partition("-")
        b = [ord(c) << 1 for c in name.ljust(6)[:6]] + [0x60 | (int(ssid or 0) << 1)]
        if last:
            b[6] |= 1
        return b
    addrs = [a(dst, False), a(src, not via)] + [a(v, i == len(via) - 1) for i, v in enumerate(via)]
    body = bytes(sum(addrs, [])) + bytes([0x03, 0xF0]) + info.encode("latin-1")
    fcs = crc16_x25(body)
    return body + bytes([fcs & 0xFF, fcs >> 8])


def afsk_audio(frame, fs=AFS, flags=24, tail=6):
    bits = [0, 1, 1, 1, 1, 1, 1, 0] * flags
    data = [(b >> i) & 1 for b in frame for i in range(8)]
    ones = 0
    for b in data:
        bits.append(b)
        ones = ones + 1 if b else 0
        if ones == 5:
            bits.append(0)
            ones = 0
    bits += [0, 1, 1, 1, 1, 1, 1, 0] * tail
    tone, level = [], 1
    for b in bits:                               # NRZI: 0 = cambio di tono
        if b == 0:
            level ^= 1
        tone.append(MARK if level else SPACE)
    f = np.repeat(np.array(tone), int(round(fs / BAUD)))
    ph = 2 * math.pi * np.cumsum(f) / fs
    return np.sin(ph)


def fm_modulate(audio, fs_audio, fs_out, dev=3000.0, off_hz=0.0):
    from math import gcd
    from scipy.signal import resample_poly
    g = gcd(int(fs_out), int(fs_audio))
    a = resample_poly(audio, int(fs_out) // g, int(fs_audio) // g)
    ph = 2 * math.pi * dev * np.cumsum(a) / fs_out + 2 * math.pi * off_hz * np.arange(len(a)) / fs_out
    return np.exp(1j * ph).astype(np.complex64)


# ------------------------------------------------------------------------------------------ demodulatore
class Hdlc:
    def __init__(self, on_frame):
        self.on_frame = on_frame
        self.reg = 0
        self.ones = 0
        self.fr = []
        self.prev = 1
        self.n_flags = 0

    def push_raw(self, raw):
        """raw: bit campionato (tono); NRZI: nessun cambio = 1."""
        bit = 1 if raw == self.prev else 0
        self.prev = raw
        self.push(bit)

    def push(self, bit):
        self.reg = (self.reg >> 1) | (bit << 7)
        if self.reg == 0x7E:
            fr = self.fr[:-7] if len(self.fr) >= 7 else []
            if len(fr) >= 17 * 8 and len(fr) % 8 == 0:
                self.on_frame(bytes(sum(fr[8 * i + j] << j for j in range(8)) for i in range(len(fr) // 8)))
            self.fr, self.ones = [], 0
            return
        if bit:
            self.ones += 1
            if self.ones > 6:
                self.fr, self.ones = [], 0
                return
            self.fr.append(1)
        else:
            if self.ones == 5:
                self.ones = 0
                return
            self.ones = 0
            self.fr.append(0)
        if len(self.fr) > 8 * 400:
            self.fr = []


class PacketChannel:
    """Canale FM stretto a offset 'off_hz' dal centro del flusso IQ (frequenza fs)."""

    def __init__(self, fs, off_hz, on_msg):
        from .wide import Decimating, Resampler, kaiser_lp
        self.fs, self.off, self.on_msg = float(fs), float(off_hz), on_msg
        d1 = max(1, int(fs // AFS))
        self.dec = Decimating(kaiser_lp(7500.0, fs, 4 * int(fs / 3000.0) | 1, 7.0), d1)
        self.rs = Resampler(fs / d1, AFS)
        self.phase = 0.0
        self.prev = 0j
        self.carry = np.zeros(0)
        n = np.arange(SPB)
        self.km = np.exp(-2j * math.pi * MARK * n / AFS)
        self.ks = np.exp(-2j * math.pi * SPACE * n / AFS)
        self.hdlc = Hdlc(self._frame)
        self.c = 0.0
        self.last = 1
        self.tail = np.zeros(SPB - 1)
        self.stats = dict(frames=0, good=0, bad=0)
        self.seen = {}

    def _frame(self, raw):
        self.stats["frames"] += 1
        fcs = raw[-2] | raw[-1] << 8
        ok = crc16_x25(raw[:-2]) == fcs
        if not ok:
            self.stats["bad"] += 1
            return
        txt, valid = parse_ax25(raw[:-2])
        if not valid:
            self.stats["bad"] += 1
            return
        self.stats["good"] += 1
        self.on_msg(txt)

    def feed(self, x):
        n = len(x)
        w = -2 * math.pi * self.off / self.fs
        y = np.asarray(x, np.complex128) * np.exp(1j * (self.phase + w * np.arange(n)))
        self.phase = (self.phase + w * n) % (2 * math.pi)
        y = self.dec.feed(y)
        u = self.rs.feed(y)
        if len(u) < 2:
            return
        z = np.concatenate([[self.prev], u])
        self.prev = u[-1]
        a = np.angle(z[1:] * np.conj(z[:-1]))                 # discriminatore FM (rad/campione)
        sd = float(np.sqrt(np.mean(a * a))) + 1e-12
        a = a / sd
        a = np.concatenate([self.tail, a])
        self.tail = a[-(SPB - 1):]
        # correlatori su una finestra di un bit: energia a 1200 e 2200 Hz per ogni campione
        idx = np.arange(len(a) - SPB + 1)
        win = np.lib.stride_tricks.sliding_window_view(a, SPB)
        em = np.abs(win @ self.km) ** 2
        es = np.abs(win @ self.ks) ** 2
        d = (em - es) / (em + es + 1e-9)
        c, last = self.c, self.last
        h = self.hdlc
        for v in d:
            s = 1 if v > 0 else 0
            if s != last:                      # transizione: il campionamento ideale e' SPB/2 campioni dopo
                err = c - SPB / 2.0
                c -= 0.3 * err
                last = s
            c += 1.0
            if c >= SPB:
                c -= SPB
                h.push_raw(s)
        self.c, self.last = c, last


# ------------------------------------------------------------------------------------------ packet HF 300 baud
HF_BAUD = 300.0
HF_FS = 2400.0                    # frequenza interna (8 campioni per bit)
HF_SPB = 8
HF_CENTER = 1700.0                # toni 1600 / 1800 Hz (shift 200 Hz) in USB sopra il VFO


def hf_afsk_iq(frame, fs, off_hz=0.0, flags=40, tail=8, f_err=0.0, polarity=1):
    """Segnale complesso di prova: packet HF 300 baud, toni a off_hz + 1600/1800 Hz (USB)."""
    bits = [0, 1, 1, 1, 1, 1, 1, 0] * flags
    data = [(b >> i) & 1 for b in frame for i in range(8)]
    ones = 0
    for b in data:
        bits.append(b)
        ones = ones + 1 if b else 0
        if ones == 5:
            bits.append(0)
            ones = 0
    bits += [0, 1, 1, 1, 1, 1, 1, 0] * tail
    level, tone = 1, []
    for b in bits:
        if b == 0:
            level ^= 1
        tone.append(1600.0 if (level if polarity > 0 else 1 - level) else 1800.0)
    f = off_hz + f_err + np.repeat(np.array(tone), int(round(fs / HF_BAUD)))
    return np.exp(2j * math.pi * np.cumsum(f) / fs).astype(np.complex64)


class HfPacketChannel:
    """Packet AX.25 a 300 baud in USB sul VFO (AFSK 1600/1800 Hz, es. 14.103 MHz): stessa catena HDLC/CRC del VHF.
    off_hz = frequenza del VFO rispetto al centro del flusso IQ."""

    def __init__(self, fs, off_hz, on_msg):
        from .wide import Decimating, Resampler, kaiser_lp
        self.fs, self.off, self.on_msg = float(fs), float(off_hz), on_msg
        d1 = max(1, int(self.fs // 9600))
        fa = self.fs / d1
        t1 = int(min(1201, max(63, 4.0 * self.fs / 1500.0))) | 1
        self.s1 = Decimating(kaiser_lp(1000.0, self.fs, t1, 7.0), d1) if d1 > 1 else None
        m = max(1, int(fa // HF_FS))
        self.s2 = Decimating(kaiser_lp(450.0, fa, 129, 7.0), m)
        self.rs = Resampler(fa / m, HF_FS)
        self.phase = 0.0
        self.mean = 0.0
        n = np.arange(HF_SPB)
        self.k1 = np.exp(2j * math.pi * 100.0 * n / HF_FS)     # correlatori sui toni 1600 / 1800 Hz (±100 Hz dal centro)
        self.k2 = np.exp(-2j * math.pi * 100.0 * n / HF_FS)
        self.tail = np.zeros(HF_SPB - 1, np.complex128)
        self.hdlc = Hdlc(self._frame)
        self.c = 0.0
        self.last = 1
        self.stats = dict(frames=0, good=0, bad=0)

    _frame = PacketChannel._frame

    def feed(self, x):
        n = len(x)
        w = -2 * math.pi * (self.off + HF_CENTER) / self.fs
        y = np.asarray(x, np.complex128) * np.exp(1j * (self.phase + w * np.arange(n)))
        self.phase = (self.phase + w * n) % (2 * math.pi)
        if self.s1 is not None:
            y = self.s1.feed(y)
        y = self.s2.feed(y)
        u = self.rs.feed(y)
        if len(u) < 2:
            return
        a = np.concatenate([self.tail, u])
        self.tail = a[-(HF_SPB - 1):]
        win = np.lib.stride_tricks.sliding_window_view(a, HF_SPB)
        em = np.abs(win @ self.k1) ** 2                       # energia del tono a -100 Hz (1600)
        es = np.abs(win @ self.k2) ** 2                       # energia del tono a +100 Hz (1800)
        d = (es - em) / (es + em + 1e-12)
        h = self.hdlc
        c, last, mean = self.c, self.last, self.mean
        k = 1.0 / (HF_FS * 0.5)
        for v in d:
            mean += k * (v - mean)                             # segue eventuali squilibri di sintonia
            s = 1 if v > mean else 0
            if s != last:
                c -= 0.3 * (c - HF_SPB / 2.0)
                last = s
            c += 1.0
            if c >= HF_SPB:
                c -= HF_SPB
                h.push_raw(s)
        self.c, self.last, self.mean = c, last, mean
