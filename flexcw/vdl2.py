"""VDL Mode 2 (VHF Digital Link, 136.975 MHz e altri canali da 25 kHz): D8PSK 10500 simboli/s, 31.5 kbit/s.

Catena: IQ del canale -> filtro adattato RRC (alfa 0.6) -> sincronismo di simbolo -> demodulazione differenziale a 8 fasi
-> ricerca del preambolo (16 simboli) -> intestazione di 25 bit (3 riservati + 17 di lunghezza + CRC 5 bit) ->
scrambler -> deinterleaver -> Reed-Solomon (255,249) -> HDLC/AVLC con FCS CRC-16.

ATTENZIONE: i parametri (preambolo, scrambler, layout dell'interleaver, RS GF 0x187 fcr 120) sono ricostruiti dal sorgente
pubblico di dumpvdl2 e dalle specifiche note; verificati solo con segnali sintetici costruiti con le stesse regole.
"""
import math

import numpy as np

SYMRATE = 10500.0
SPS = 8
FS = SYMRATE * SPS                      # 84 kHz: frequenza di lavoro del demodulatore
GRAY = [0, 1, 3, 2, 6, 7, 5, 4]         # indice di fase (differenza, multipli di 45 gradi) -> 3 bit
GRAY_INV = {v: i for i, v in enumerate(GRAY)}
PREAMBLE_BITS = [0, 0, 0, 0, 1, 0, 0, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 1, 1, 0, 1, 1, 1, 0, 0, 0, 1, 1, 0, 0, 0, 1, 1, 1, 1, 1, 1, 0, 1, 1, 1, 1, 1, 0, 0, 0, 1, 0]
PREAMBLE_SYM = [(PREAMBLE_BITS[3 * i] << 2) | (PREAMBLE_BITS[3 * i + 1] << 1) | PREAMBLE_BITS[3 * i + 2]
                for i in range(16)]
HEADER_LEN, CRCLEN, TRLEN = 25, 5, 17
H = [0x00FFF, 0x3F0FF, 0xC730F, 0xDB533, 0x69E55]
LFSR_IV = 0x6959
RS_N, RS_K, RS_NP = 255, 249, 6
RS_POLY, RS_FCR = 0x187, 120
MAX_PRE_ERR = 6                         # bit sbagliati tollerati nei 48 del preambolo

# ------------------------------------------------------------------------------------------ campo di Galois
EXP = [0] * 512
LOG = [0] * 256
_x = 1
for _i in range(255):
    EXP[_i] = _x
    LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= RS_POLY
for _i in range(255, 512):
    EXP[_i] = EXP[_i - 255]


def gmul(a, b):
    return 0 if a == 0 or b == 0 else EXP[LOG[a] + LOG[b]]


def _genpoly(nroots):
    g = [1]
    for i in range(nroots):
        r = EXP[(RS_FCR + i) % 255]
        ng = [0] * (len(g) + 1)
        for j, c in enumerate(g):
            ng[j] ^= c
            ng[j + 1] ^= gmul(c, r)
        g = ng
    return g                              # coefficienti dal grado piu' alto


GEN6 = _genpoly(RS_NP)


def rs_parity(data):
    """6 byte di parita' del codice (255,249) per i byte 'data' (blocco accorciato: zeri iniziali impliciti)."""
    reg = [0] * RS_NP
    for d in data:
        fb = d ^ reg[0]
        reg = reg[1:] + [0]
        if fb:
            for j in range(RS_NP):
                reg[j] ^= gmul(GEN6[j + 1], fb)
    return reg


def rs_correct(cw, nsyn=RS_NP):
    """Corregge fino a 3 byte errati in cw (dati+parita', blocco accorciato). Ritorna (cw, n_errori) o (None, -1)."""
    n = len(cw)
    syn = []
    for i in range(nsyn):
        a = EXP[(RS_FCR + i) % 255]
        s = 0
        for c in cw:
            s = gmul(s, a) ^ c
        syn.append(s)
    if not any(syn):
        return list(cw), 0
    # Berlekamp-Massey
    lam, b = [1], [1]
    L, m, bb = 0, 1, 1
    for k in range(nsyn):
        d = syn[k]
        for i in range(1, L + 1):
            if i < len(lam):
                d ^= gmul(lam[i], syn[k - i])
        if d == 0:
            m += 1
            continue
        t = lam[:]
        coef = gmul(d, EXP[255 - LOG[bb]])
        nl = lam + [0] * max(0, len(b) + m - len(lam))
        for i, c in enumerate(b):
            nl[i + m] ^= gmul(coef, c)
        if 2 * L <= k:
            L, b, bb, m = k + 1 - L, t, d, 1
        else:
            m += 1
        lam = nl
    lam = lam[:L + 1]
    if L == 0 or L > nsyn // 2:
        return None, -1
    pos = []
    for p in range(n):                                  # posizione p dal fondo -> X = alfa^p
        xi = EXP[(255 - p) % 255]
        v = 0
        for c in reversed(lam):
            v = gmul(v, xi) ^ c
        if v == 0:
            pos.append(p)
    if len(pos) != L:
        return None, -1
    omega = [0] * nsyn                                  # Omega = S*Lambda mod x^nsyn
    for i in range(nsyn):
        for j in range(min(i, L) + 1):
            omega[i] ^= gmul(lam[j], syn[i - j])
    out = list(cw)
    for p in pos:
        xinv = EXP[(255 - p) % 255]
        num = 0
        for c in reversed(omega):
            num = gmul(num, xinv) ^ c
        den = 0
        for j in range(1, len(lam), 2):                 # derivata formale: solo termini dispari
            den ^= gmul(lam[j], EXP[(LOG[xinv] * (j - 1)) % 255]) if xinv else 0
        if den == 0:
            return None, -1
        e = gmul(gmul(num, EXP[(p * (1 - RS_FCR)) % 255]), EXP[255 - LOG[den]])
        out[n - 1 - p] ^= e
    syn2 = 0
    for i in range(nsyn):                               # verifica finale
        a = EXP[(RS_FCR + i) % 255]
        s = 0
        for c in out:
            s = gmul(s, a) ^ c
        syn2 |= s
    return (out, L) if syn2 == 0 else (None, -1)


# ------------------------------------------------------------------------------------------ bit e trame
def parity(v):
    return bin(v).count("1") & 1


def hdr_crc(v20):
    r = 0
    for i in range(CRCLEN):
        r |= parity(v20 & H[i]) << (CRCLEN - 1 - i)
    return r


def scramble(bits, lfsr=LFSR_IV):
    out = []
    for b in bits:
        out.append(b ^ (lfsr & 1))
        fb = (lfsr ^ (lfsr >> 1)) & 1
        lfsr = (lfsr >> 1) | (fb << 14)
    return out


def fec_octets(n):
    return 0 if n < 3 else 2 if n < 31 else 4 if n < 68 else 6


def crc16_x25(data):
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return crc ^ 0xFFFF


def bytes_to_bits_lsb(bs):
    return [(b >> i) & 1 for b in bs for i in range(8)]


def bits_to_bytes_lsb(bits):
    n = len(bits) // 8
    return bytes(sum(bits[8 * i + j] << j for j in range(8)) for i in range(n))


def hdlc_stuff(bits):
    out, ones = [], 0
    for b in bits:
        out.append(b)
        ones = ones + 1 if b else 0
        if ones == 5:
            out.append(0)
            ones = 0
    return out


FLAG = [0, 1, 1, 1, 1, 1, 1, 0]


def hdlc_unstuff(bits):
    """Estrae la prima trama tra due flag e fa il de-stuffing. Ritorna i bit o None."""
    s = None
    n = len(bits)
    i = 0
    while i + 8 <= n:
        if bits[i:i + 8] == FLAG:
            if s is None:
                s = i + 8
                i += 8
                continue
            if i > s:
                break
            s = i + 8
        i += 1
    else:
        return None
    out, ones = [], 0
    for b in bits[s:i]:
        if ones == 5:
            ones = 0
            if b == 0:
                continue                                 # bit di stuffing
            return None
        out.append(b)
        ones = ones + 1 if b else 0
    return out


def build_frame_bits(payload):
    """payload (byte AVLC senza FCS) -> bit da trasmettere dopo il preambolo (header + dati + FEC, gia' scrambled)."""
    fcs = crc16_x25(payload)
    body = bytes(payload) + bytes([fcs & 0xFF, fcs >> 8])
    bits = FLAG + hdlc_stuff(bytes_to_bits_lsb(body)) + FLAG
    datalen = len(bits)
    bits = bits + [0] * ((-len(bits)) % 8)
    data = list(bits_to_bytes_lsb(bits))
    nblk = (len(data) + RS_K - 1) // RS_K
    blocks = [data[i * RS_K:(i + 1) * RS_K] for i in range(nblk)]
    par = []
    for bi, blk in enumerate(blocks):
        p = rs_parity(blk)
        par.append(p if len(blk) == RS_K else p[:fec_octets(len(blk))])
    inter = _interleave(blocks) + _interleave(par)
    fecbits = bytes_to_bits_lsb(inter)
    rev = int(format(datalen, "017b")[::-1], 2)               # 17 bit, LSB trasmesso per primo
    h20 = rev
    hdr = (h20 << CRCLEN) | hdr_crc(h20)
    hbits = [(hdr >> (HEADER_LEN - 1 - i)) & 1 for i in range(HEADER_LEN)]
    return scramble(hbits + fecbits)


def _interleave(rows):
    out = []
    width = max((len(r) for r in rows), default=0)
    for c in range(width):
        for r in rows:
            if c < len(r):
                out.append(r[c])
    return out


def _deinterleave(stream, lens):
    rows = [[0] * n for n in lens]
    i = 0
    for c in range(max(lens, default=0)):
        for r, n in enumerate(lens):
            if c < n:
                if i >= len(stream):
                    return None
                rows[r][c] = stream[i]
                i += 1
    return rows


def decode_frame_bits(bits):
    """bit dopo il preambolo (ancora scrambled). Ritorna dict(payload, fcs_ok, rs_ok, errors) o (None, motivo)."""
    if len(bits) < HEADER_LEN:
        return None, "corto"
    d = scramble(bits)
    hdr = 0
    for b in d[:HEADER_LEN]:
        hdr = (hdr << 1) | b
    crc = hdr & ((1 << CRCLEN) - 1)
    h20 = hdr >> CRCLEN
    if hdr_crc(h20) != crc:
        return None, "crc-header"
    datalen = int(format(h20 & ((1 << TRLEN) - 1), "017b")[::-1], 2)
    if datalen < 24 or datalen > 131071:
        return None, "lunghezza"
    nbytes = (datalen + 7) // 8
    nblk = nbytes // RS_K
    last = nbytes % RS_K
    lens = [RS_K] * nblk + ([last] if last else [])
    plens = [RS_NP] * nblk + ([fec_octets(last)] if last else [])
    need = HEADER_LEN + 8 * (nbytes + sum(plens))
    if len(d) < need:
        return None, "troncata"
    raw = bits_to_bytes_lsb(d[HEADER_LEN:need])
    data_rows = _deinterleave(list(raw[:nbytes]), lens)
    par_rows = _deinterleave(list(raw[nbytes:]), plens)
    if data_rows is None or par_rows is None:
        return None, "interleaver"
    rs_ok, nerr = True, 0
    out = []
    for blk, par in zip(data_rows, par_rows):
        if len(par) == RS_NP:
            fixed, ne = rs_correct(blk + par)
            if fixed is None:
                rs_ok = False
                out += blk
            else:
                nerr += ne
                out += fixed[:len(blk)]
        else:
            if par and rs_parity(blk)[:len(par)] != par:
                rs_ok = False
            out += blk
    bits2 = bytes_to_bits_lsb(out)[:datalen]
    body = hdlc_unstuff(bits2)
    if body is None or len(body) < 8 * 3 or len(body) % 8:
        return None, "hdlc"
    by = bits_to_bytes_lsb(body)
    fcs_ok = crc16_x25(by[:-2]) == (by[-2] | by[-1] << 8)
    return dict(payload=by[:-2], fcs_ok=fcs_ok, rs_ok=rs_ok, errors=nerr, datalen=datalen), ""


def preamble_with_ramp_symbols():
    return PREAMBLE_SYM


def bits_to_symbols(bits):
    """bit (dopo il preambolo) -> indici di fase differenziale."""
    b = list(bits) + [0] * ((-len(bits)) % 3)
    return [GRAY_INV[(b[i] << 2) | (b[i + 1] << 1) | b[i + 2]] for i in range(0, len(b), 3)]


# ------------------------------------------------------------------------------------------ modulazione (solo per i test)
def rrc(beta=0.6, sps=SPS, span=10):
    n = np.arange(-span * sps // 2, span * sps // 2 + 1)
    t = n / sps
    h = np.zeros(len(t))
    for i, x in enumerate(t):
        if abs(x) < 1e-9:
            h[i] = 1.0 - beta + 4 * beta / math.pi
        elif abs(abs(x) - 1.0 / (4 * beta)) < 1e-9:
            h[i] = beta / math.sqrt(2) * ((1 + 2 / math.pi) * math.sin(math.pi / (4 * beta))
                                          + (1 - 2 / math.pi) * math.cos(math.pi / (4 * beta)))
        else:
            h[i] = (math.sin(math.pi * x * (1 - beta)) + 4 * beta * x * math.cos(math.pi * x * (1 + beta))) / \
                   (math.pi * x * (1 - (4 * beta * x) ** 2))
    return h / math.sqrt(np.sum(h ** 2))


def modulate(payload, lead=6):
    """Segnale in banda base a 84 kHz di una trama VDL2 (rampa, preambolo, dati)."""
    syms = [0] * lead + [GRAY_INV[s] for s in PREAMBLE_SYM] + bits_to_symbols(build_frame_bits(payload))
    ph = np.cumsum(np.array([0] + syms) * (math.pi / 4))
    up = np.zeros(len(ph) * SPS, np.complex128)
    up[::SPS] = np.exp(1j * ph)
    x = np.convolve(up, rrc())
    return x / np.sqrt(np.mean(np.abs(x[len(x) // 4:3 * len(x) // 4]) ** 2))


# ------------------------------------------------------------------------------------------ demodulatore
class Vdl2Burst:
    """Demodula un burst (complesso a 84 kHz, gia' centrato sul canale) e prova a decodificare la trama."""

    def __init__(self):
        self.rrc = rrc()
        self.stats = dict(bursts=0, pre=0, hdr=0, frames=0, good=0)

    def process(self, u):
        self.stats["bursts"] += 1
        if len(u) < SPS * 80:
            return None, "corto"
        y = np.convolve(u, self.rrc, "same")
        n_sym = len(y) // SPS - 1
        # sincronismo: fase di campionamento con potenza massima, ricontrollata a blocchi
        pos = []
        ph = int(np.argmax([np.mean(np.abs(y[p::SPS]) ** 2) for p in range(SPS)]))
        step = 256
        cur = ph
        for k0 in range(0, n_sym, step):
            best, bp = -1.0, cur
            for dp in (-1, 0, 1):
                c = cur + dp
                idx = c + SPS * np.arange(k0, min(k0 + step, n_sym))
                idx = idx[(idx >= 0) & (idx < len(y))]
                if not len(idx):
                    continue
                pw = float(np.mean(np.abs(y[idx]) ** 2))
                if pw > best:
                    best, bp = pw, c
            cur = bp
            pos += [cur + SPS * k for k in range(k0, min(k0 + step, n_sym))]
        pos = np.array([p for p in pos if 0 <= p < len(y)])
        z = y[pos]
        if len(z) < 40:
            return None, "corto"
        d = z[1:] * np.conj(z[:-1])
        d = d / (np.abs(d) + 1e-12)
        delta = np.angle(np.sum(d ** 8)) / 8.0
        ang = np.angle(d)
        best = None
        pre = np.array(PREAMBLE_SYM)
        for r in range(8):
            idx = np.round((ang - delta) / (math.pi / 4)).astype(int) % 8
            idx = (idx + r) % 8
            g = np.array(GRAY)[idx]
            if len(g) < 16:
                continue
            win = np.lib.stride_tricks.sliding_window_view(g, 16)
            x = win ^ pre
            errs = ((x & 1) + ((x >> 1) & 1) + ((x >> 2) & 1)).sum(axis=1)
            k = int(np.argmin(errs))
            if best is None or errs[k] < best[0]:
                best = (int(errs[k]), r, k)
        if best is None or best[0] > MAX_PRE_ERR:
            return None, "preambolo"
        self.stats["pre"] += 1
        errs, r, k0 = best
        # inseguimento della deriva di frequenza: residuo medio mobile e nuova decisione
        idx = (np.round((ang - delta) / (math.pi / 4)).astype(int) + r) % 8
        res = np.angle(np.exp(1j * (ang - idx * (math.pi / 4))))
        c0 = np.angle(np.mean(np.exp(1j * res[k0:k0 + 16])))
        w = 64
        ker = np.ones(w) / w
        re = np.convolve(np.cos(res - c0), ker, "same")
        im = np.convolve(np.sin(res - c0), ker, "same")
        off = c0 + np.arctan2(im, re)
        idx = np.round((ang - off) / (math.pi / 4)).astype(int) % 8
        g = np.array(GRAY)[idx]
        bits = []
        for s in g[k0 + 16:]:
            bits += [(int(s) >> 2) & 1, (int(s) >> 1) & 1, int(s) & 1]
        res_, why = decode_frame_bits(bits)
        if res_ is None:
            return None, why
        self.stats["hdr"] += 1
        self.stats["frames"] += 1
        if res_["fcs_ok"]:
            self.stats["good"] += 1
        return res_, ""


class Vdl2Channel:
    """Canale VDL2 da 25 kHz a offset 'off_hz' dal centro del flusso IQ (frequenza fs). Rivela i burst e li decodifica."""

    def __init__(self, fs, off_hz, on_msg, log=lambda m: None):
        from .wide import Decimating, Resampler, kaiser_lp
        self.fs, self.off, self.on_msg, self.log = float(fs), float(off_hz), on_msg, log
        d1 = max(1, int(fs // 40000.0))
        self.d1 = d1
        self.dec = Decimating(kaiser_lp(11000.0, fs, 4 * int(fs / 5000.0) | 1, 7.0), d1)
        self.rs = Resampler(fs / d1, FS)
        self.phase = 0.0
        self.burst = Vdl2Burst()
        self.noise = None
        self.buf = []                       # campioni del burst corrente
        self.active = False
        self.quiet = 0
        self.pend = np.zeros(0, np.complex128)
        self.lead = np.zeros(0, np.complex128)
        self.stats = self.burst.stats

    def feed(self, x):
        n = len(x)
        t = np.arange(n)
        w = -2 * math.pi * self.off / self.fs
        y = np.asarray(x, np.complex128) * np.exp(1j * (self.phase + w * t))
        self.phase = (self.phase + w * n) % (2 * math.pi)
        y = self.dec.feed(y)
        u = self.rs.feed(y)
        if not len(u):
            return
        u = np.concatenate([self.pend, u])
        blk = int(FS * 0.002)                        # blocchi da 2 ms
        m = (len(u) // blk) * blk
        self.pend = u[m:]
        for i in range(0, m, blk):
            b = u[i:i + blk]
            p = float(np.mean(np.abs(b) ** 2))
            if self.noise is None:
                self.noise = p + 1e-20
            if not self.active:
                self.noise = 0.98 * self.noise + 0.02 * min(p, 4 * self.noise)
                if p > 6.0 * self.noise:
                    self.active, self.quiet = True, 0
                    self.buf = [self.lead, b]
                else:
                    self.lead = b
            else:
                self.buf.append(b)
                self.quiet = self.quiet + 1 if p < 3.0 * self.noise else 0
                tot = sum(len(a) for a in self.buf)
                if self.quiet >= 3 or tot > FS * 5:
                    self._finish()

    def _finish(self):
        u = np.concatenate(self.buf)
        self.active, self.buf, self.quiet = False, [], 0
        try:
            res, why = self.burst.process(u)
        except Exception as e:                       # mai fermare il flusso per un burst anomalo
            self.log(f"VDL2: errore demodulazione {type(e).__name__}: {e}")
            return
        if res is not None:
            self.on_msg(res)


def describe_avlc(p):
    """Descrizione sintetica di una trama AVLC: indirizzi (esadecimale), controllo, info in esadecimale/ASCII."""
    p = bytes(p)
    if len(p) < 9:
        return "-", p.hex(" ")
    dst, src, ctl, info = p[:4], p[4:8], p[8], p[9:]
    asc = "".join(chr(b) if 32 <= b < 127 else "." for b in info[:120])
    who = f"{src.hex()}>{dst.hex()}"
    return who, f"ctl {ctl:02X}  {info[:40].hex(' ')}  |{asc}|" if info else f"ctl {ctl:02X}"
