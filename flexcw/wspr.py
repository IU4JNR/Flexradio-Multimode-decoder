"""WSPR (Weak Signal Propagation Reporter): messaggio di tipo 1 (nominativo, locatore a 4 caratteri, potenza).

Segnale: 162 simboli 4-FSK a 1,4648 baud (8192/12000 s), spaziatura dei toni 1,4648 Hz, durata ~110,6 s, inizio
circa 1 s dopo il minuto pari.  Codice convoluzionale r=1/2, K=32 (poli 0xF2D05351 / 0xE4613C47), 50 bit di
informazione + 31 di coda; interleaving a bit invertiti; simbolo = 2*dato + sync.

NOTA: WSPR non ha CRC.  Il decoder a sequenza (stack) puo' quindi produrre falsi positivi: ogni risultato e' filtrato
da controlli di plausibilita' (formato del nominativo, locatore, potenza ammessa) e dalla coerenza col segnale.
"""
import heapq
import math
import threading
import time

import numpy as np

FS = 375.0                      # frequenza di campionamento dei dati complessi trattati (256 campioni per simbolo)
SYM = 256                       # campioni per simbolo
NSYM = 162
TONE = FS / SYM                 # 1.4648 Hz
POLY1, POLY2 = 0xF2D05351, 0xE4613C47
AUDIO_CENTER = 1500.0           # Hz audio al centro della banda di 200 Hz (1400-1600)
SYNC = np.array([int(c) for c in (
    "1,1,0,0,0,0,0,0,1,0,0,0,1,1,1,0,0,0,1,0,0,1,0,1,1,1,1,0,0,0,0,0,0,0,1,0,0,1,0,1,0,0,0,0,0,0,1,0,1,1,0,0,1,1,0,1,"
    "0,0,0,1,1,0,1,0,0,0,0,1,1,0,1,0,1,0,1,0,1,0,0,1,0,0,1,0,1,1,0,0,0,1,1,0,1,0,1,0,0,0,1,0,0,0,0,0,1,0,0,1,0,0,1,1,"
    "1,0,1,1,0,0,1,1,0,1,0,0,0,1,1,1,0,0,0,0,0,1,0,1,0,0,1,1,0,0,0,0,0,0,0,1,1,0,1,0,1,1,0,0,0,1,1,0,0,0").split(",")],
    np.int8)
assert len(SYNC) == NSYM


def _interleave():
    """pos[i] = posizione (nel vettore dei 162 simboli) del bit codificato i-esimo."""
    pos = []
    for i in range(256):
        r = int("{:08b}".format(i)[::-1], 2)
        if r < NSYM:
            pos.append(r)
    return np.array(pos)


INTER = _interleave()
assert len(INTER) == NSYM

# frequenze di dial (USB) WSPR, MHz: i segnali stanno 1400-1600 Hz sopra
WSPR_BANDS = (("2200m", 0.136000), ("630m", 0.474200), ("160m", 1.836600), ("80m", 3.568600), ("60m", 5.287200),
              ("40m", 7.038600), ("30m", 10.138700), ("20m", 14.095600), ("17m", 18.104600), ("15m", 21.094600),
              ("12m", 24.924600), ("10m", 28.124600), ("6m", 50.293000), ("4m", 70.091000), ("2m", 144.489000),
              ("70cm", 432.300000))


def band_labels(max_mhz=1e9):
    """Voci del menu WSPR (solo le bande fino a max_mhz)."""
    return [f"{n}  {mhz:.4f}" for n, mhz in WSPR_BANDS if mhz <= max_mhz]


def dial_of(label):
    """'20m  14.0956' -> 14095600.0 Hz (None se non e' una voce valida)"""
    for n, mhz in WSPR_BANDS:
        if label.split()[0] == n:
            return round(mhz * 1e6)
    return None


# ------------------------------------------------------------------------------------------ messaggio
_CH = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ "
VALID_DBM = [p for p in range(0, 61) if p % 10 in (0, 3, 7)]


def pack(call, grid, dbm):
    """-> intero di 50 bit"""
    call = call.upper().strip()
    if len(call) < 2 or len(call) > 6:
        raise ValueError("nominativo non valido")
    if not call[2:3].isdigit():
        call = " " + call
    call = (call + "      ")[:6]
    if not call[2].isdigit():
        raise ValueError("nominativo non codificabile")

    def cv(ch, letters_only=False, digits_ok=True):
        if ch == " ":
            return 36 if not letters_only else 26
        if ch.isdigit():
            if letters_only:
                raise ValueError("carattere non valido")
            return int(ch)
        return ord(ch) - 55 if not letters_only else ord(ch) - 65
    n = cv(call[0])
    n = n * 36 + cv(call[1])
    n = n * 10 + int(call[2])
    for c in call[3:]:
        n = n * 27 + cv(c, True)
    g = grid.upper().strip()[:4]
    if not (len(g) == 4 and "A" <= g[0] <= "R" and "A" <= g[1] <= "R" and g[2:].isdigit()):
        raise ValueError("locatore non valido")
    dbm = int(dbm)
    if dbm not in VALID_DBM:
        raise ValueError("potenza non valida")
    m = (179 - 10 * (ord(g[0]) - 65) - int(g[2])) * 180 + 10 * (ord(g[1]) - 65) + int(g[3])
    return (n << 22) | (m * 128 + dbm + 64)


def unpack(v):
    """intero di 50 bit -> (nominativo, locatore, dbm) oppure None se non e' un messaggio di tipo 1 plausibile."""
    n, m = v >> 22, v & 0x3FFFFF
    dbm = (m & 127) - 64
    g = m >> 7
    if dbm not in VALID_DBM or g >= 32400:
        return None
    ilat, ilong = g % 180, 179 - g // 180
    if not (0 <= ilong < 180):
        return None
    grid = chr(65 + ilong // 10) + chr(65 + ilat // 10) + str(ilong % 10) + str(ilat % 10)
    if grid[0] > "R" or grid[1] > "R":
        return None
    ch = []
    for _ in range(3):
        ch.append(n % 27 + 10)
        n //= 27
    d = n % 10
    n //= 10
    c2 = n % 36
    c1 = n // 36
    if c1 > 36:
        return None
    s = [_CH[c1], _CH[c2], str(d)] + [(_CH[i] if i < 36 else " ") for i in reversed(ch)]
    if any(i > 36 for i in ch):
        return None
    # le lettere finali possono essere 10..35 o spazio (36)
    call = "".join(s).strip()
    if not plausible_call("".join(s)):
        return None
    return call, grid, dbm


def plausible_call(padded):
    """padded: 6 caratteri (3o = cifra). Prefisso 1-2 caratteri, cifra, suffisso di 1-3 lettere senza buchi."""
    if len(padded) != 6 or not padded[2].isdigit() or padded[1] == " ":
        return False
    suf = padded[3:]
    stripped = suf.rstrip(" ")
    if not stripped or " " in stripped or not stripped.isalpha():
        return False
    pre = padded[:2].strip()
    if not pre or not pre.isalnum():
        return False
    return True


def _par(x):
    return x.bit_count() & 1


def encode_symbols(call, grid, dbm):
    """Messaggio -> 162 simboli (0..3)."""
    v = pack(call, grid, dbm)
    bits = [(v >> (49 - i)) & 1 for i in range(50)] + [0] * 31
    reg, coded = 0, []
    for b in bits:
        reg = ((reg << 1) | b) & 0xFFFFFFFF
        coded.append(_par(reg & POLY1))
        coded.append(_par(reg & POLY2))
    d = np.zeros(NSYM, np.int8)
    d[INTER] = coded
    return (2 * d + SYNC).astype(np.int8)


def synth(symbols, f0, fs=FS, t0=1.0, total=120.0, amp=1.0, noise=0.0, rng=None, drift=0.0):
    """Segnale complesso di prova: tono 0 a f0 Hz (rispetto al centro), inizio a t0 s; rumore bianco complesso
    con deviazione standard `noise` per componente."""
    n = int(total * fs)
    x = np.zeros(n, np.complex128)
    sps = int(round(fs * SYM / FS))
    a = int(t0 * fs)
    f = f0 + TONE * np.repeat(np.asarray(symbols, float), sps)
    f = f + drift * np.arange(len(f)) / len(f)
    ph = 2 * np.pi * np.cumsum(f) / fs
    seg = amp * np.exp(1j * ph)
    x[a:a + len(seg)] += seg[:n - a]
    if noise:
        rng = rng or np.random.default_rng(1)
        x += noise * (rng.standard_normal(n) + 1j * rng.standard_normal(n))
    return x


# ------------------------------------------------------------------------------------------ decodifica
def _branch_tables(r, sigma2):
    """Metriche di Fano per i 162 bit codificati: M[i][c] = log2(P(r|c)/P(r)) - R, R = 0,5."""
    L = 2.0 * r / sigma2
    M1 = 1.0 - np.log2(1.0 + np.exp(-np.clip(L, -60, 60))) - 0.5
    M0 = 1.0 - np.log2(1.0 + np.exp(np.clip(L, -60, 60))) - 0.5
    return M0, M1


def stack_decode(r, sigma2=1.0, max_nodes=60000):
    """r[i] = valore soffice (positivo = bit 1) dei 162 bit codificati, in ordine di codifica.
    Decodifica a pila (a sequenza); restituisce (v50, metrica) o None."""
    M0, M1 = _branch_tables(np.asarray(r, float), sigma2)
    M0, M1 = M0.tolist(), M1.tolist()
    heap = [(0.0, 0, 0)]               # (-metrica, profondita', bit del cammino)
    nodes = 0
    best = {}
    while heap and nodes < max_nodes:
        negm, d, bits = heapq.heappop(heap)
        nodes += 1
        if d == 81:
            return bits >> 31, -negm
        m = -negm
        for b in ((0, 1) if d < 50 else (0,)):
            nb = (bits << 1) | b
            reg = nb & 0xFFFFFFFF
            c1, c2 = _par(reg & POLY1), _par(reg & POLY2)
            nm = m + (M1[2 * d] if c1 else M0[2 * d]) + (M1[2 * d + 1] if c2 else M0[2 * d + 1])
            key = (d + 1, reg)
            if key in best and best[key] >= nm:       # stesso stato raggiunto con metrica migliore
                continue
            best[key] = nm
            heapq.heappush(heap, (-nm, d + 1, nb))
    return None


class WsprDecoder:
    """Decodifica una finestra di dati complessi a 375 Hz (centro = 1500 Hz audio)."""

    def __init__(self, max_cand=10, sigma2=1.0, min_z=4.0):
        self.max_cand, self.sigma2, self.min_z = max_cand, sigma2, min_z

    @staticmethod
    def _spectra(x, start):
        """FFT zero-padded a 512 punti dei 162 blocchi da 256 campioni -> potenza (162, 512) e valori complessi."""
        idx = start + SYM * np.arange(NSYM)[:, None] + np.arange(SYM)[None, :]
        if idx[0, 0] < 0 or idx[-1, -1] >= len(x):
            pad_l = max(0, -int(idx[0, 0]))
            pad_r = max(0, int(idx[-1, -1]) - len(x) + 1)
            xp = np.concatenate([np.zeros(pad_l, x.dtype), x, np.zeros(pad_r, x.dtype)])
            idx = idx + pad_l
            x = xp
        X = np.fft.fft(x[idx], n=2 * SYM, axis=1)
        return X

    def _scores(self, X):
        """Punteggio di sincronismo per ogni bin base b (0..511): somma dei simboli con segno."""
        P = np.abs(X) ** 2
        s = (2 * SYNC.astype(float) - 1.0)[:, None]
        Pw = np.concatenate([P, P[:, :8]], axis=1)         # avvolgimento
        n = P.shape[1]
        d = (Pw[:, 2:2 + n] + Pw[:, 6:6 + n]) - (Pw[:, 0:n] + Pw[:, 4:4 + n])
        return (s * d).sum(axis=0), P

    def decode(self, x, nominal=int(1.0 * FS) + int(3 * FS), span_s=2.5, step=32, now_t0=None):
        """x: complessi a 375 Hz. `nominal` = indice del campione di inizio atteso. Restituisce una lista di dict."""
        x = np.asarray(x, np.complex128)
        self._nominal = nominal
        span = int(span_s * FS)
        best = {}                                    # (bin) -> (score, start)
        meds, mads = [], []
        for start in range(nominal - span, nominal + span + 1, step):
            X = self._spectra(x, start)
            sc, P = self._scores(X)
            sc2 = sc
            md = float(np.median(sc))
            meds.append(md)
            mads.append(float(np.median(np.abs(sc - md))) * 1.4826)
            # solo i bin che cadono nella banda utile (±185 Hz): tutti, perche' i dati sono gia' filtrati
            top = np.argsort(sc2)[-6:]
            for b in top:
                v = float(sc2[b])
                if b not in best or v > best[b][0]:
                    best[b] = (v, start)
        if not best:
            return []
        # normalizzazione: il rumore dei punteggi si stima dalla mediana/dispersione sul miglior offset globale
        med = float(np.mean(meds))
        mad = float(np.mean(mads)) + 1e-12
        cands = sorted(best.items(), key=lambda kv: -kv[1][0])
        picked = []
        for b, (v, st) in cands:
            z = (v - med) / mad
            if z < self.min_z:
                break
            if any(abs(((b - pb + 256) % 512) - 256) <= 4 for pb, _, _ in picked):
                continue
            picked.append((b, v, st))
            if len(picked) >= self.max_cand:
                break
        out = []
        for b, v, st in picked:
            res = self._try(x, b, st)
            if res:
                out.append(res)
        # elimina doppioni (stesso messaggio)
        seen, uniq = set(), []
        for r in sorted(out, key=lambda r: -r["snr"]):
            k = (r["call"], r["grid"], r["dbm"])
            if k not in seen:
                seen.add(k)
                uniq.append(r)
        return uniq

    def _try(self, x, b, st):
        # raffina l'istante di inizio attorno al valore trovato
        bestv, bst = -1e30, st
        for s2 in range(st - 24, st + 25, 8):
            X = self._spectra(x, s2)
            sc, _ = self._scores(X)
            for bb in (b - 1, b, b + 1):
                v = float(sc[bb % 512])
                if v > bestv:
                    bestv, bst, b2 = v, s2, bb % 512
        X = self._spectra(x, bst)
        cols = [(b2 + 2 * k) % 512 for k in range(4)]
        mag = np.abs(X[:, cols])                            # (162, 4)
        s = SYNC.astype(int)
        rows = np.arange(NSYM)
        soft = mag[rows, 2 + s] - mag[rows, s]               # >0 => bit di dato 1
        ma = float(np.mean(np.abs(soft))) + 1e-12
        r_sym = soft / ma
        r = r_sym[INTER]                                     # ordine di codifica
        dec = stack_decode(r, self.sigma2)
        if dec is None:
            return None
        v50, metric = dec
        msg = unpack(v50)
        if not msg:
            return None
        # coerenza: rimodula e confronta i bit codificati con i simboli soffici
        sy = encode_symbols(*msg)
        hard = (sy >> 1)
        agree = float(np.mean((r_sym > 0) == (hard > 0)))
        if agree < 0.62:
            return None
        # SNR (riferimento 2500 Hz)
        P = np.abs(X) ** 2
        sig_idx = [(cols[int(t)]) for t in sy]
        ps = float(np.mean(P[rows, np.array(sig_idx)]))
        mask = np.ones(P.shape[1], bool)
        for k in range(-6, 14):
            mask[(b2 + k) % 512] = False
        pn = float(np.median(P[:, mask])) / 0.6931 + 1e-30
        snr = 10 * math.log10(max(ps - pn, 1e-12 * pn) / pn) - 10 * math.log10(2500.0 / TONE)
        f_bb = ((b2 + 256) % 512 - 256) / 512.0 * FS          # frequenza del tono 0 (Hz, rispetto al centro)
        return dict(call=msg[0], grid=msg[1], dbm=msg[2], snr=int(round(snr)), dt=(bst - self._nominal) / FS,
                    freq_audio=AUDIO_CENTER + f_bb + 1.5 * TONE, metric=round(metric, 1), agree=round(agree, 2))


# ------------------------------------------------------------------------------------------ canale in tempo reale
class WsprChannel:
    """Estrae la banda WSPR dal flusso IQ (offset_hz = frequenza del centro audio 1500 Hz rispetto al centro IQ),
    accumula i campioni a 375 Hz e a ogni minuto pari (+116 s) decodifica la finestra in un thread."""
    PRE = 3.0                    # secondi prima del minuto pari inclusi nella finestra
    LEN = 120.0

    def __init__(self, fs_in, offset_hz, on_spot, log=lambda m: None, clock=time.time):
        from .wide import Decimating, Resampler, kaiser_lp
        self.fs_in, self.off, self.on_spot, self.log, self.clock = float(fs_in), float(offset_hz), on_spot, log, clock
        d1 = max(1, int(self.fs_in // 6000))
        self.fs1 = self.fs_in / d1
        taps1 = int(min(1201, max(63, 4.0 * self.fs_in / 1500.0))) | 1
        self.s1 = Decimating(kaiser_lp(1000.0, self.fs_in, taps1), d1) if d1 > 1 else None
        m = max(1, int(self.fs1 // 750))
        self.fs2 = self.fs1 / m
        self.s2 = Decimating(kaiser_lp(190.0, self.fs1, 129), m)
        self.rs = Resampler(self.fs2, FS)
        self.phase = 0.0
        self.buf = np.zeros(0, np.complex128)
        self.t_end = None
        self.last_done = None
        self.busy = False
        self.dec = WsprDecoder()
        self.stats = dict(windows=0, spots=0)

    def feed(self, x):
        x = np.asarray(x, np.complex128)
        n = len(x)
        w = -2 * math.pi * self.off / self.fs_in
        ph = self.phase + w * np.arange(n)
        self.phase = (self.phase + w * n) % (2 * math.pi)
        y = x * np.exp(1j * ph)
        if self.s1 is not None:
            y = self.s1.feed(y)
        y = self.s2.feed(y)
        y = self.rs.feed(y)
        if len(y):
            self.buf = np.concatenate([self.buf, y])[-int(160 * FS):]
        now = self.clock()
        self.t_end = now
        e = math.floor(now / 120.0) * 120.0
        if now - e >= 116.0 and self.last_done != e and not self.busy and len(self.buf) > 100 * FS:
            self.last_done = e
            a = len(self.buf) - int(round((now - (e - self.PRE)) * FS))        # indice del campione a e - PRE
            seg = self.buf[max(a, 0):max(a, 0) + int(self.LEN * FS)]
            lag = max(0, -a)
            if lag:
                seg = np.concatenate([np.zeros(lag, np.complex128), seg])
            if len(seg) < 100 * FS:
                return
            self.busy = True
            threading.Thread(target=self._work, args=(seg.copy(), e), daemon=True).start()

    def _work(self, seg, e):
        try:
            res = self.dec.decode(seg, nominal=int((self.PRE + 1.0) * FS))
            self.stats["windows"] += 1
            for r in res:
                r["utc"] = e
                self.stats["spots"] += 1
                self.on_spot(r)
        except Exception as ex:
            self.log(f"WSPR: {type(ex).__name__}: {ex}")
        finally:
            self.busy = False
