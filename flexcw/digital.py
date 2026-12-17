"""Decodifica RTTY (45.45/50/75/100 baud, autoselezione o manuale) e PSK31/PSK63.

Ogni canale digitale viene portato in banda base con un convertitore digitale (Ddc: mixer + media +
decimazione a ~2 kHz), poi passa ai decoder. Tutto in numpy, senza dipendenze extra.
"""
import numpy as np

BB_RATE_TARGET = 8000.0

# ----------------------------------------------------------------------------------- Ddc


class Ddc:
    """Porta un canale in banda base complessa a ~2000 Hz. Flusso continuo di blocchi consecutivi."""

    def __init__(self, fs):
        self.fs = float(fs)
        self.d1 = max(1, int(round(self.fs / BB_RATE_TARGET)))
        self.fs1 = self.fs / self.d1
        self.d2 = 4
        self.fs2 = self.fs1 / self.d2
        n = 101
        fc = 0.42 * self.fs2 / self.fs1               # taglio ~0.42*fs2: banda utile +-840 Hz a 2 kHz
        k = np.arange(n) - (n - 1) / 2
        h = np.sinc(2 * fc * k) * np.hamming(n)
        self.h = (h / h.sum()).astype(np.float64)
        self.phase = 0.0
        self.carry = np.zeros(0, np.complex64)      # campioni non ancora multipli di d1
        self.tail = np.zeros(n - 1, np.complex64)
        self.pos = 0

    def feed(self, x, freq_off):
        """x: IQ nuovi (complessi) alla frequenza fs; freq_off: frequenza del canale rispetto al centro (Hz)."""
        n = len(x)
        w = -2 * np.pi * freq_off / self.fs
        ph = self.phase + w * np.arange(n)
        self.phase = float((self.phase + w * n) % (2 * np.pi))
        y = x * np.exp(1j * ph).astype(np.complex64)
        if len(self.carry):
            y = np.concatenate([self.carry, y])
        m = (len(y) // self.d1) * self.d1
        self.carry = y[m:]
        if m == 0:
            return np.zeros(0, np.complex64)
        s1 = y[:m].reshape(-1, self.d1).mean(axis=1)
        z = np.concatenate([self.tail, s1])
        self.tail = z[-(len(self.h) - 1):]
        yf = np.convolve(z, self.h, mode="valid")           # lunghezza = len(s1)
        start = (self.d2 - self.pos % self.d2) % self.d2
        self.pos += len(yf)
        return yf[start::self.d2].astype(np.complex64)


# ----------------------------------------------------------------------------------- statistiche


class DigiStats:
    """Interfaccia compatibile con KeyDecoder per il resto del programma (qualita', velocita')."""

    def __init__(self, label, rate):
        self.label = label
        self.rate = rate            # baud
        self.letters = 0
        self.valid = 1.0            # (non usato per i modi digitali: il testo non viene filtrato)
        self.short = 0.0
        self.q = 0.0                # qualita' 0..1 (aggiornata dal decoder)

    @property
    def wpm(self):
        return self.rate

    @property
    def good(self):
        return self.q

    @property
    def quality(self):
        return max(0.0, min(1.0, self.q))


# ----------------------------------------------------------------------------------- Baudot

LTRS = ["\0", "E", "\n", "A", " ", "S", "I", "U", "\r", "D", "R", "J", "N", "F", "C", "K",
        "T", "Z", "L", "W", "H", "Y", "P", "Q", "O", "B", "G", "\x01", "M", "X", "V", "\x02"]
FIGS = ["\0", "3", "\n", "-", " ", "'", "8", "7", "\r", "$", "4", "'", ",", "!", ":", "(",
        "5", '"', ")", "2", "#", "6", "0", "1", "9", "?", "&", "\x01", ".", "/", ";", "\x02"]
CODE_FIGS, CODE_LTRS = 27, 31


class BaudotDecoder:
    def __init__(self, usos=True):
        self.figs = False
        self.usos = usos

    def feed(self, code):
        if code == CODE_FIGS:
            self.figs = True
            return ""
        if code == CODE_LTRS:
            self.figs = False
            return ""
        c = (FIGS if self.figs else LTRS)[code]
        if code == 4 and self.usos:
            self.figs = False
        if c in ("\0", "\x01", "\x02"):
            return ""
        if c == "\r":
            return ""
        if c == "\n":
            return " "
        return c


def plausible(c):
    return c.isalnum() or c in " .,/?-+=:;'()@!\"#$&"


# ----------------------------------------------------------------------------------- RTTY

RTTY_BAUDS = {"45.45": 45.45, "50": 50.0, "75": 75.0, "100": 100.0}
RTTY_SHIFT = 170.0


class _RttyOne:
    """Decoder RTTY asincrono 5N1 per un baud rate, su banda base centrata a meta' tra i due toni."""

    def __init__(self, fs, baud, reverse):
        self.fs, self.baud = float(fs), float(baud)
        self.Tb = fs / baud
        self.L = max(4, int(round(self.Tb)))
        self.Ls = max(8, int(round(self.Tb / 2.5)))
        self.reverse = reverse
        self.n = 0                              # indice globale del primo campione del buffer
        self.d_full = np.zeros(0)
        self.d_short = np.zeros(0)
        self.p = 0.0                             # puntatore di ricerca (indice globale)
        self.ok = 0
        self.bad = 0
        self.q = 0.0
        self.bd = BaudotDecoder()
        self.text = ""                          # testo decodificato (finche' non e' selezionato)
        self.chars = 0
        self.jn = 0
        self.jit = 0.25                         # scarto medio dei fronti dai multipli interi di Tb (basso = baud giusto)

    def _mean(self, sig, tail, L):
        z = np.concatenate([tail, sig])
        c = np.cumsum(np.concatenate([[0], z]))
        out = (c[L:] - c[:-L]) / L
        return out[-len(sig):], z[-(L - 1):] if L > 1 else z[:0]

    def feed(self, bb, t0_index):
        """bb: banda base (complessa) a fs; t0_index: indice globale del primo campione."""
        n = len(bb)
        if n == 0:
            return ""
        idx = t0_index + np.arange(n)
        sign = -1.0 if self.reverse else 1.0
        # mark = tono basso (convenzione LSB), space = tono alto; reverse inverte i ruoli
        fm, fs_ = -sign * RTTY_SHIFT / 2, sign * RTTY_SHIFT / 2
        mm = bb * np.exp(-2j * np.pi * fm * idx / self.fs).astype(np.complex64)
        ss = bb * np.exp(-2j * np.pi * fs_ * idx / self.fs).astype(np.complex64)
        # medie mobili: una lunga (un bit) per la decisione, una corta per il fronte di partenza
        out = {}
        for key, L in (("f", self.L), ("s", self.Ls)):
            if key == "f":
                em, self.tm_f = self._mean(mm, getattr(self, "tm_f", np.zeros(L - 1, np.complex64)), L)
                es, self.ts_f = self._mean(ss, getattr(self, "ts_f", np.zeros(L - 1, np.complex64)), L)
            else:
                em, self.tm_s = self._mean(mm, getattr(self, "tm_s", np.zeros(L - 1, np.complex64)), L)
                es, self.ts_s = self._mean(ss, getattr(self, "ts_s", np.zeros(L - 1, np.complex64)), L)
            pm, ps = (em.real ** 2 + em.imag ** 2), (es.real ** 2 + es.imag ** 2)
            out[key] = (pm - ps) / (pm + ps + 1e-12)
        self.d_full = np.concatenate([self.d_full, out["f"]])
        self.d_short = np.concatenate([self.d_short, out["s"]])
        return self._scan()

    def _scan(self):
        Tb = self.Tb
        text = ""
        base = self.n
        end = base + len(self.d_full)
        if self.p < base:
            self.p = base
        need = int(8.2 * Tb) + self.L
        ds = self.d_short
        while True:
            lo = int(self.p - base)
            hi = len(ds) - need
            if hi <= lo + 2:
                break
            seg = ds[lo:hi]
            cross = np.where((seg[1:] < 0) & (seg[:-1] >= 0))[0] + 1
            if len(cross) == 0:
                self.p = base + hi
                break
            found = False
            for c in cross:
                gi = lo + int(c)                                      # indice locale del fronte
                a = max(0, gi - int(0.7 * Tb))
                if gi - a < int(0.5 * Tb) or ds[a:gi].mean() < 0.3:      # prima ci vuole il riposo (mark)
                    continue
                t0 = gi - self.Ls / 2.0                              # inizio del bit di start
                v = []
                for k in range(7):
                    cen = t0 + (k + 0.5) * Tb + (0.25 * Tb if k == 6 else 0.0)
                    j = int(round(cen + self.L / 2.0))
                    v.append(self.d_full[j] if 0 <= j < len(self.d_full) else 0.0)
                if v[0] < -0.1 and v[6] > 0.1:
                    code = 0
                    for k in range(5):
                        if v[1 + k] > 0:
                            code |= 1 << k
                    self.ok += 1
                    a0, a1 = int(t0), int(t0 + 6.5 * Tb)
                    sg = ds[a0:a1]
                    xs = np.where((sg[1:] < 0) != (sg[:-1] < 0))[0] + 1
                    if len(xs):
                        x = (xs + a0 - self.Ls / 2.0 - t0) / Tb
                        res = float(np.mean(np.abs(x - np.round(x))))
                        self.jit = res if self.jn == 0 else 0.9 * self.jit + 0.1 * res
                        self.jn += 1
                    self.q = 0.97 * self.q + 0.03 * 1.0
                    ch = self.bd.feed(code)
                    if ch:
                        text += ch
                        self.chars += 1
                    self.p = base + t0 + 6.9 * Tb
                else:
                    self.bad += 1
                    self.q = 0.97 * self.q + 0.03 * 0.0
                    self.p = base + gi + 0.5 * Tb
                found = True
                break
            if not found:
                self.p = base + hi
                break
        # scarta il buffer vecchio
        keep_from = int(min(self.p, end) - base - 2 * Tb)
        if keep_from > 4000:
            self.d_full = self.d_full[keep_from:]
            self.d_short = self.d_short[keep_from:]
            self.n += keep_from
        return text


class RttyDecoder:
    """RTTY con baud fisso oppure autoselezione tra 45.45/50/75/100 baud."""

    def __init__(self, fs, baud="auto", reverse=False):
        self.fs = fs
        self.reverse = reverse
        names = list(RTTY_BAUDS) if baud == "auto" else [baud if baud in RTTY_BAUDS else "45.45"]
        self.dec = {nm: _RttyOne(fs, RTTY_BAUDS[nm], reverse) for nm in names}
        self.auto = baud == "auto"
        self.locked = None if self.auto else names[0]
        self.stats = DigiStats("RTTY", RTTY_BAUDS[names[0]] if not self.auto else 0)
        self.index = 0
        self.pending = {nm: "" for nm in names}
        self.age = 0

    def baud_label(self):
        return self.locked or "auto"

    def feed(self, bb):
        txt = ""
        for nm, d in self.dec.items():
            t = d.feed(bb, self.index)
            if self.locked is None:
                self.pending[nm] += t
            elif nm == self.locked:
                txt += t
        self.index += len(bb)
        if self.locked is None:
            self._try_lock()
        d = self.dec[self.locked] if self.locked else max(self.dec.values(), key=lambda x: x.q)
        self.stats.q = d.q
        self.stats.letters = d.chars
        if self.locked:
            self.stats.rate = RTTY_BAUDS[self.locked]
        if self.locked and self.pending.get(self.locked):
            txt = self.pending[self.locked] + txt          # testo accumulato prima della selezione
            self.pending[self.locked] = ""
        return txt

    def _try_lock(self):
        """Sceglie il baud: tra quelli con framing corretto vince quello con i fronti meglio allineati ai bit."""
        good = {nm: d for nm, d in self.dec.items() if d.ok >= 24 and d.jn >= 20 and d.ok / max(1, d.ok + d.bad) >= 0.8}
        if not good:
            return
        order = sorted(good, key=lambda k: good[k].jit)
        best = order[0]
        if len(order) > 1 and good[best].jit > 0.7 * good[order[1]].jit:
            return                                    # ancora ambiguo (es. 45.45 contro 50)
        self.locked = best
        self.stats.rate = RTTY_BAUDS[best]
        for nm in list(self.dec):
            if nm != best:
                del self.dec[nm]
                self.pending.pop(nm, None)


# ----------------------------------------------------------------------------------- PSK

VARICODE = [
    "1010101011", "1011011011", "1011101101", "1101110111", "1011101011", "1101011111", "1011101111",
    "1011111101", "1011111111", "11101111", "11101", "1101101111", "1011011101", "11111", "1101110101",
    "1110101011", "1011110111", "1011110101", "1110101101", "1110101111", "1101011011", "1101101011",
    "1101101101", "1101010111", "1101111011", "1101111101", "1110110111", "1101010101", "1101011101",
    "1110111011", "1011111011", "1101111111", "1", "111111111", "101011111", "111110101", "111011011",
    "1011010101", "1010111011", "101111111", "11111011", "11110111", "101101111", "111011111", "1110101",
    "110101", "1010111", "110101111", "10110111", "10111101", "11101101", "11111111", "101110111",
    "101011011", "101101011", "110101101", "110101011", "110110111", "11110101", "110111101", "111101101",
    "1010101", "111010111", "1010101111", "1010111101", "1111101", "11101011", "10101101", "10110101",
    "1110111", "11011011", "11111101", "101010101", "1111111", "111111101", "101111101", "11010111",
    "10111011", "11011101", "10101011", "11010101", "111011101", "10101111", "1101111", "1101101",
    "101010111", "110110101", "101011101", "101110101", "101111011", "1010101101", "111110111",
    "111101111", "111111011", "1010111111", "101101101", "1011011111", "1011", "1011111", "101111",
    "101101", "11", "111101", "1011011", "101011", "1101", "111101011", "10111111", "11011", "111011",
    "1111", "111", "111111", "110111111", "10101", "10111", "101", "110111", "1111011", "1101011",
    "11011111", "1011101", "111010101", "1010110111", "110111011", "1010110101", "1011010111",
    "1110110101"]
VARI_DECODE = {code: chr(i) for i, code in enumerate(VARICODE)}
VARI_ENCODE = {chr(i): code for i, code in enumerate(VARICODE)}


class PskDecoder:
    """BPSK differenziale a 31.25 o 62.5 baud su banda base a ~2 kHz."""

    ACQ_N = 4096

    def __init__(self, fs, baud):
        self.fs = float(fs)
        self.baud = float(baud)
        self.sps = int(round(self.fs / self.baud))
        self.E = np.zeros(self.sps)                  # inviluppo^2 ripiegato sul periodo di simbolo
        self.gi = 0                                  # indice globale del prossimo campione
        self.buf = np.zeros(0, np.complex64)         # campioni corretti non ancora consumati
        self.buf0 = 0                                # indice globale di buf[0]
        self.raw = np.zeros(0, np.complex64)         # ultimi campioni grezzi per l'acquisizione
        self.fc = 0.0                                # correzione di frequenza (Hz)
        self.ph = 0.0
        self.nb = None                               # prossimo confine di simbolo (indice globale)
        self.prev = None
        self.cur = ""
        self.since_acq = 0
        self.coh = 0.0                               # coerenza decisioni (0 = rumore, 1 = ideale)
        self.chars = 0
        self.stats = DigiStats("PSK31" if baud < 40 else "PSK63", baud)
        self.acq_ok = False
        self.symbols = 0

    # -- acquisizione frequenza: la banda base al quadrato ha una riga a 2*offset
    def _acquire(self):
        r = self.raw[-self.ACQ_N:]
        if len(r) < self.ACQ_N:
            return
        z2 = (r * np.hanning(len(r))) ** 2
        nfft = 16384
        S = np.abs(np.fft.fft(z2, nfft))
        f = np.fft.fftfreq(nfft, 1.0 / self.fs)
        sel = np.abs(f) < 120.0                        # offset fino a +-60 Hz
        Ssel = S[sel]
        k = int(np.argmax(Ssel))
        if Ssel[k] > 6.0 * np.median(Ssel) + 1e-12:
            self.fc = float(f[sel][k] / 2.0)
            self.acq_ok = True

    def feed(self, bb):
        n = len(bb)
        if n == 0:
            return ""
        self.raw = np.concatenate([self.raw, bb])[-self.ACQ_N * 2:]
        self.since_acq += n
        if self.since_acq >= int(self.fs * 1.0):
            self.since_acq = 0
            self._acquire()
        w = -2 * np.pi * self.fc / self.fs
        z = bb * np.exp(1j * (self.ph + w * np.arange(n))).astype(np.complex64)
        self.ph = float((self.ph + w * n) % (2 * np.pi))
        # tempo dei simboli: media dell'inviluppo^2 per fase
        env = (z.real ** 2 + z.imag ** 2).astype(np.float64)
        ph_idx = (self.gi + np.arange(n)) % self.sps
        s = np.bincount(ph_idx, weights=env, minlength=self.sps)
        c = np.bincount(ph_idx, minlength=self.sps)
        m = np.where(c > 0, s / np.maximum(c, 1), self.E)
        self.E = 0.93 * self.E + 0.07 * m
        self.gi += n
        self.buf = np.concatenate([self.buf, z])
        text = ""
        if self.nb is None:
            if self.symbols == 0 and self.gi < self.sps * 12:
                return ""
            self.nb = float(self._boundary()) + (self.buf0 // self.sps) * self.sps
            while self.nb < self.buf0:
                self.nb += self.sps
        while True:
            a = int(round(self.nb)) - self.buf0
            if a < 0:
                self.nb += self.sps
                continue
            if a + self.sps > len(self.buf):
                break
            Z = self.buf[a:a + self.sps].sum()
            self.nb += self.sps
            # lieve inseguimento della fase di simbolo
            err = (self._boundary() - (self.nb % self.sps) + self.sps / 2) % self.sps - self.sps / 2
            self.nb += 0.05 * err
            text += self._symbol(Z)
        drop = int(round(self.nb)) - self.buf0 - 2
        if drop > 0:
            self.buf = self.buf[drop:]
            self.buf0 += drop
        self.stats.q = self.coh if self.acq_ok else 0.0
        self.stats.letters = self.chars
        return text if self.acq_ok else ""

    def _boundary(self):
        """Fase (campioni) del minimo dell'inviluppo = confine tra simboli."""
        k = np.arange(self.sps)
        F = np.sum(self.E * np.exp(-2j * np.pi * k / self.sps))
        pmax = (np.angle(F) / (2 * np.pi)) * self.sps
        return (pmax + self.sps / 2.0) % self.sps

    def _symbol(self, Z):
        self.symbols += 1
        if self.prev is None:
            self.prev = Z
            return ""
        d = Z * np.conj(self.prev)
        mag = abs(d)
        self.prev = Z
        if mag <= 1e-12:
            return ""
        conf = abs(d.real) / mag                       # 1 = fase esatta 0/pi, 0.64 = rumore
        self.coh = 0.97 * self.coh + 0.03 * max(0.0, min(1.0, (conf - 0.64) / 0.36))
        bit = "1" if d.real > 0 else "0"
        if bit == "0" and self.cur.endswith("0"):       # "00" = fine carattere
            code = self.cur[:-1] if self.cur else ""
            self.cur = ""
            if not code:
                return ""
            ch = VARI_DECODE.get(code)
            if ch is None:
                return ""
            self.chars += 1
            if ch in "\r\n\t":
                return " "
            if ord(ch) < 32 or ord(ch) == 127:
                return ""
            return ch
        if bit == "0" and not self.cur:
            return ""
        self.cur += bit
        if len(self.cur) > 12:
            self.cur = ""
        return ""


class PskMulti:
    """PSK31 e/o PSK63: con entrambi attivi prova i due baud e si blocca su quello che decodifica testo plausibile."""

    def __init__(self, fs, bauds=(31.25, 62.5)):
        self.dec = {b: PskDecoder(fs, b) for b in bauds}
        self.pending = {b: "" for b in bauds}
        self.good = {b: 0 for b in bauds}
        self.tot = {b: 0 for b in bauds}
        self.locked = bauds[0] if len(bauds) == 1 else None
        b0 = bauds[0]
        self.stats = DigiStats("PSK31" if b0 < 40 else "PSK63", b0)

    def baud_label(self):
        b = self.locked
        return "" if b is None else ("PSK31" if b < 40 else "PSK63")

    def feed(self, bb):
        out = ""
        for b, d in self.dec.items():
            t = d.feed(bb)
            if self.locked is None:
                self.pending[b] += t
                for c in t:
                    self.tot[b] += 1
                    self.good[b] += 1 if (c.isalnum() or c == " ") else 0
            elif b == self.locked:
                out += t
        if self.locked is None:
            ranked = sorted(self.dec, key=lambda b: self.good[b], reverse=True)
            b = ranked[0]
            other = self.good[ranked[1]] if len(ranked) > 1 else 0
            if self.good[b] >= 8 and self.good[b] >= 0.85 * self.tot[b] and self.good[b] >= 2 * other:
                self.locked = b
                for k in list(self.dec):
                    if k != b:
                        del self.dec[k]
                out = self.pending[b]
                self.pending = {}
        if self.locked is not None:
            d = self.dec[self.locked]
            self.stats.label = "PSK31" if self.locked < 40 else "PSK63"
            self.stats.rate = self.locked
        else:
            d = max(self.dec.values(), key=lambda x: x.coh)
        self.stats.q = d.stats.q
        self.stats.letters = d.chars
        return out
