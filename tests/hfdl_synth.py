"""Trasmettitore HFDL di prova (segnali SINTETICI): costruisce MPDU/SPDU, li codifica e produce IQ con difetti di canale."""
import math
import numpy as np
from flexcw import hfdl as H


def acars_block(reg=".N123AB", label="H1", text="POSITION TEST", blk="3"):
    body = bytes([ord("2")]) + reg.ljust(7, ".").encode()[:7] + b"\x15" + label.encode() + blk.encode() + b"\x02" + text.encode() + b"\x03"
    return body + b"\x00\x00"


def lpdu_data(acars):
    inner = bytes([0x0D, 0xFF, 0xFF, 0x01]) + acars
    return H.add_fcs(inner)


def mpdu_down(lpdus, src_ac=77, dst_gs=7):
    hdr = bytes([1 | 2 | (len(lpdus) << 2), dst_gs & 0x7F, src_ac, 0, 0, 0]) + bytes(len(l) - 1 for l in lpdus)
    return H.add_fcs(hdr) + b"".join(lpdus)


def spdu(gs=7, idx=1234):
    b = bytearray(64)
    b[0] = 0x00
    b[1] = gs & 0x7F
    b[2] = idx & 0xFF
    b[3] = (idx >> 8) & 0xF
    return H.add_fcs(bytes(b)) + b"\x00"


def frame_symbols(pdu, m1, rng):
    bps, seg, rate, _ = H.FRAME_PARAMS[m1]
    tx = H.encode_user_data(pdu, m1).astype(int)
    C = H.constellation(bps)
    s = (tx.reshape(-1, bps) * (1 << np.arange(bps - 1, -1, -1))).sum(axis=1)
    data = C[s] * (1.0 - 2.0 * H.scrambler_bits(len(s)))
    pre = (1.0 - 2.0 * rng.integers(0, 2, H.PREKEY_LEN)).astype(complex)
    m1b = H.M1_TEMPLATES[m1]
    out = [pre, H.A_SYM + 0j, H.A_SYM + 0j, 1.0 - 2.0 * m1b + 0j, 1.0 - 2.0 * m1b[:H.M2_LEN] + 0j]
    out += [H.T_SYM + 0j] * 9
    for i in range(seg):
        out.append(data[i * H.DATA_LEN:(i + 1) * H.DATA_LEN])
        out.append(H.T_SYM + 0j)
    return np.concatenate(out)


def to_iq(sym, fs_iq=54000.0, off_hz=0.0, f_err=0.0, snr_db=15.0, delay_sym=0.0, echo=0.0, lead=0.5, tail=0.5, seed=1,
          phase=0.7, shift=0):
    """sym a 1800 baud -> IQ a fs_iq (multiplo di 5400) con portante a off_hz+1440+f_err Hz."""
    from flexcw.wide import kaiser_lp
    rng = np.random.default_rng(seed)
    up = np.zeros(len(sym) * 3, complex)
    up[::3] = sym
    bb = np.convolve(up, H.MATCHED)                                   # impulso di trasmissione = stesso filtro
    k = int(round(fs_iq / 5400.0))
    n = len(bb) * k
    u = np.zeros(n, complex)
    u[::k] = bb * k
    h = kaiser_lp(2700.0, fs_iq, 241, 7.0)
    u = np.convolve(u, h, mode="same")
    if echo:
        d = int(round(delay_sym * 3 * k))
        u = u + echo * np.exp(1j * 1.1) * np.concatenate([np.zeros(d, complex), u[:len(u) - d]])
    if shift:
        u = np.concatenate([np.zeros(shift, complex), u])
    lead_n, tail_n = int(lead * fs_iq), int(tail * fs_iq)
    u = np.concatenate([np.zeros(lead_n, complex), u, np.zeros(tail_n, complex)])
    t = np.arange(len(u)) / fs_iq
    sig = u * np.exp(1j * (2 * math.pi * (off_hz + H.CARRIER_OFFSET_HZ + f_err) * t + phase))
    p = np.mean(np.abs(u[lead_n:lead_n + n]) ** 2)
    nz = (rng.standard_normal(len(u)) + 1j * rng.standard_normal(len(u))) / math.sqrt(2)
    # SNR nella banda del segnale (~2.7 kHz) riportata a tutta la banda IQ
    sigma2 = p / (10 ** (snr_db / 10.0)) * (fs_iq / 2700.0)
    return (sig + nz * math.sqrt(sigma2)).astype(np.complex64)
