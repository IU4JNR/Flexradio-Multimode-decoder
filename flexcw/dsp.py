"""Motore skimmer: banco di filtri FFT -> rilevamento segnali -> decodifica CW multicanale."""
import threading
from collections import deque
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from .morse import KeyDecoder

FRAME_RATE = 200.0       # frame/s per l'inviluppo (5 ms)
BLOCK_FRAMES = 20        # frame per blocco (100 ms)


class Channel:
    _next = 1

    def __init__(self, b, t):
        self.id = Channel._next
        Channel._next += 1
        self.bin = b
        self.freq = 0.0
        self.hi = 0.0
        self.noise = 1.0
        self.snr = 0.0
        self.created = t
        self.last_seen = t
        self.dec = None
        self.text = ""
        self.word = ""
        self.words = []
        self.afc = None          # stima di frequenza (bin frazionario) seguita dall'AFC
        self.raw = ""            # testo grezzo (anche '?'), per le finestre di decodifica
        self.rawn = 0            # caratteri grezzi emessi in totale
        self.votes = {}
        self.call = ""

    @property
    def wpm(self):
        return self.dec.wpm if self.dec else 0.0


class SkimmerEngine:
    def __init__(self, fs, center_hz, cfg, on_word=None):
        self.fs = int(fs)
        self.center = float(center_hz)
        self.cfg = cfg
        self.on_word = on_word
        n = int(2 ** round(np.log2(self.fs / 46.875)))
        self.N = n
        self.df = self.fs / n
        self.hop = int(round(self.fs / FRAME_RATE))
        self.dt = self.hop / self.fs
        self.F = BLOCK_FRAMES
        self.need = n + (self.F - 1) * self.hop
        self.step = self.F * self.hop
        self.win = np.hanning(n).astype(np.float32)
        self.norm = float(self.win.sum() ** 2)
        self.lock = threading.RLock()
        self.ranges = None              # [(da_Hz, a_Hz)] finestre di decodifica; None = tutto
        self.rows = deque(maxlen=200)   # righe di spettro (dB) per il waterfall
        self.valid = np.zeros(n, bool)
        self.channels = {}
        self._rebuild_valid()
        self._plock = threading.Lock()
        self._pending = []
        self._pending_n = 0
        self._evt = threading.Event()
        self._buf = np.zeros(0, np.complex64)
        self._run = False
        self._thr = None
        self.reset()

    # ---------------------------------------------------------------- stato
    def reset(self):
        with self.lock:
            self.channels = {}
            self.ignored = {}       # bin -> istante fino a cui e' ignorato (rumore)
            self.dead = set()
            self.avg = None
            self.nf = None
            self.blk = 0
            self.clock = 0.0

    def _rebuild_valid(self):
        """Bin in cui si puo' decodificare: dentro le finestre, lontano da bordi e spike DC."""
        n = self.N
        f = self.center + (np.arange(n) - n // 2) * self.df
        if self.ranges is None:
            v = np.ones(n, bool)
        else:
            v = np.zeros(n, bool)
            for lo, hi in self.ranges:
                v |= (f >= lo) & (f <= hi)
        v[:int(0.04 * n)] = False
        v[int(0.96 * n):] = False
        v[n // 2 - 1:n // 2 + 2] = False         # spike DC
        with self.lock:
            self.valid = v
            for cid in [i for i, c in self.channels.items() if not v[c.bin]]:
                self.channels.pop(cid)           # fuori dalle finestre: via

    def set_ranges(self, ranges):
        self.ranges = None if ranges is None else [(float(a), float(b)) for a, b in ranges]
        self._rebuild_valid()

    def flush(self):
        """Scarta campioni in coda e stato (es. cambio di rate del flusso)."""
        with self._plock:
            self._pending, self._pending_n = [], 0
        self._buf = np.zeros(0, np.complex64)
        self.reset()

    def set_center(self, hz, ranges="keep"):
        changed = abs(hz - self.center) > 1.0
        if changed:
            self.center = float(hz)
            self.reset()
            self.rows.clear()
        if ranges != "keep":
            self.ranges = None if ranges is None else [(float(a), float(b)) for a, b in ranges]
        if changed or ranges != "keep":
            self._rebuild_valid()

    def drain_rows(self):
        """Righe di spettro (dB, piena risoluzione) accumulate dall'ultima chiamata."""
        out = []
        while True:
            try:
                out.append(self.rows.popleft())
            except IndexError:
                return out

    # ---------------------------------------------------------------- input
    def feed(self, iq):
        with self._plock:
            self._pending.append(iq)
            self._pending_n += len(iq)
            while self._pending_n > self.fs * 2 and len(self._pending) > 1:   # overrun
                self._pending_n -= len(self._pending.pop(0))
        self._evt.set()

    def start(self):
        self._run = True
        self._thr = threading.Thread(target=self._worker, daemon=True)
        self._thr.start()

    def stop(self):
        self._run = False
        self._evt.set()

    def _worker(self):
        while self._run:
            self._evt.wait(0.2)
            self._evt.clear()
            try:
                self.process_pending()
            except Exception:      # non fermare mai il thread
                import traceback
                traceback.print_exc()

    def process_pending(self):
        with self._plock:
            chunks, self._pending, self._pending_n = self._pending, [], 0
        if chunks:
            self._buf = np.concatenate([self._buf] + chunks)
        buf = self._buf
        pos = 0
        while len(buf) - pos >= self.need:
            self._block(buf[pos:pos + self.need])
            pos += self.step
        self._buf = buf[pos:].copy()

    # ------------------------------------------------------------------ DSP
    def _block(self, x):
        if self.cfg.invert_iq:
            x = np.conj(x)
        fr = sliding_window_view(x, self.N)[::self.hop] * self.win
        X = np.fft.fft(fr, axis=1)
        P = (X.real ** 2 + X.imag ** 2).astype(np.float32)
        P = np.fft.fftshift(P, axes=1)
        with self.lock:
            self.clock += self.step / self.fs
            self._update(P)

    def _noise_floor(self, a):
        w = 129
        pad = np.pad(a, w // 2, mode="edge")
        win = sliding_window_view(pad, w)
        k = int(0.4 * w)
        return np.partition(win, k, axis=1)[:, k]

    def _update(self, P):
        avgp = P.mean(axis=0)
        self.avg = avgp.copy() if self.avg is None else 0.75 * self.avg + 0.25 * avgp
        self.blk += 1
        if self.blk % 2 == 0:
            self.rows.append((10 * np.log10(self.avg / self.norm + 1e-20)).astype(np.float32))
        if self.nf is None or self.blk % 5 == 0:
            nf = self._noise_floor(self.avg)
            if self.nf is None:
                self.nf = nf
            else:
                # sale lentamente, ma se la stima e' molto troppo alta (transitorio) scende subito
                self.nf = np.where(self.nf > 4.0 * nf, nf, 0.8 * self.nf + 0.2 * nf)
        if self.blk < 8:
            return
        if self.blk % 2 == 0:
            self._detect()
        self._decode(P)

    def _detect(self):
        a, nf, N, t = self.avg, np.maximum(self.nf, 1e-20), self.N, self.clock
        thr = 10 ** (self.cfg.detect_db / 10)
        mx = np.maximum.reduce([np.roll(a, k) for k in (-2, -1, 1, 2)])
        cand = np.where((a / nf > thr) & (a >= mx) & self.valid)[0]
        for k in [k for k, v in self.ignored.items() if v < t]:
            del self.ignored[k]
        for cid in self.dead:
            self.channels.pop(cid, None)
        self.dead = set()
        for b in cand:
            if any(abs(b - k) <= 2 for k in self.ignored):
                continue
            ch = None
            for c in self.channels.values():
                if abs(c.bin - b) <= 2:
                    ch = c
                    break
            if ch is None:
                if len(self.channels) >= self.cfg.max_channels:
                    continue
                ch = Channel(int(b), t)
                ch.dec = KeyDecoder(self.dt)
                ch.hi = float(np.sqrt(2.0 * a[b - 1:b + 2].sum()))
                self.channels[ch.id] = ch
            elif not self.cfg.afc and ch.afc is not None:
                pass                                       # AFC spento: il canale resta dov'e'
            elif b != ch.bin and a[b] > 1.2 * a[ch.bin]:
                ch.bin = int(b)
            ch.last_seen = t
            if self.cfg.afc or ch.afc is None:
                self._afc_update(ch, a)
            ch.freq = self.center + (ch.afc - N // 2) * self.df
        for cid in [i for i, c in self.channels.items()
                    if t - c.last_seen > self.cfg.channel_timeout]:
            c = self.channels.pop(cid)
            if c.word and self.on_word:
                self.on_word(c, c.word)

    def _afc_update(self, ch, a):
        """AFC: stima fine della frequenza (interpolazione parabolica) filtrata, cosi' il canale
        segue la deriva senza saltare tra i bin quando il segnale e' a riposo."""
        b = ch.bin
        y0, y1, y2 = np.log(a[b - 1:b + 2] + 1e-30)
        den = y0 - 2 * y1 + y2
        d = 0.0 if den == 0 else float(np.clip(0.5 * (y0 - y2) / den, -0.5, 0.5))
        est = b + d
        if ch.afc is None or abs(est - ch.afc) > 2.5:
            ch.afc = est
        else:
            ch.afc += 0.25 * (est - ch.afc)
        # il bin del canale segue la stima (con isteresi) quando la deriva supera mezzo bin
        nb = int(round(ch.afc))
        if nb != b and 2 <= nb < len(a) - 2 and a[nb] >= 0.6 * a[b]:
            ch.bin = nb

    def _decode(self, P):
        nf = self.nf
        for ch in list(self.channels.values()):
            b = ch.bin
            a = np.sqrt(P[:, b - 1:b + 2].sum(axis=1))
            top = float(np.partition(a, -3)[-3])
            ch.hi = 0.4 * ch.hi + 0.6 * top if top > ch.hi else 0.985 * ch.hi + 0.015 * top
            n = float(np.sqrt(nf[b - 1:b + 2].sum()))
            ch.noise = n
            ch.snr = 20 * np.log10(max(ch.hi, 1e-12) / max(n, 1e-12))
            if ch.hi < 2.0 * n:
                continue
            thi = n + 0.5 * (ch.hi - n)
            tlo = n + 0.35 * (ch.hi - n)
            txt = ch.dec.feed(a.tolist(), thi, tlo)
            if txt:
                self._text(ch, txt)

    def _text(self, ch, txt):
        # caratteri spuri: se il canale sembra rumore (qualita' bassa) il testo non viene mostrato
        # ne' usato per gli spot; i contatori continuano ad aggiornarsi
        ch.raw = (ch.raw + txt)[-4000:]
        ch.rawn += len(txt)
        qmin = getattr(self.cfg, "min_quality", 0.0)
        if ch.dec.letters >= 10 and ch.dec.quality < 0.6 * qmin:
            self.ignored[ch.bin] = self.clock + 30.0       # blocca il rumore per 30 s
            self.dead.add(ch.id)
        if ch.dec.letters >= 6 and ch.dec.quality < qmin:
            ch.word = ""
            return
        txt = txt.replace("?", "") if ch.dec.valid < 0.8 else txt
        ch.text = (ch.text + txt)[-160:]
        for c in txt:
            if c == " ":
                if ch.word:
                    ch.words = (ch.words + [ch.word])[-12:]
                    if self.on_word:
                        self.on_word(ch, ch.word)
                    ch.word = ""
            else:
                ch.word += c

    def debug(self):
        with self.lock:
            if self.avg is None or self.nf is None:
                return dict(blocks=self.blk, channels=0, peak_db=None)
            r = (self.avg / np.maximum(self.nf, 1e-20))[self.valid]
            return dict(blocks=self.blk, channels=len(self.channels),
                        peak_db=float(10 * np.log10(max(float(r.max()), 1e-12))))

    # ------------------------------------------------------------- snapshot
    def snapshot(self):
        with self.lock:
            if self.avg is None:
                return None
            spec = (10 * np.log10(self.avg / self.norm + 1e-20)).astype(np.float32)
            chans = [dict(id=c.id, freq=c.freq, snr=c.snr, wpm=c.wpm, text=c.text[-48:],
                          call=c.call, good=c.dec.quality if c.dec else 0.0,
                          raw=c.raw[-1500:], rawn=c.rawn)
                     for c in self.channels.values()]
            ranges = None if self.ranges is None else list(self.ranges)
        return dict(spec=spec, center=self.center, fs=self.fs, N=self.N, df=self.df,
                    ranges=ranges, channels=chans)
