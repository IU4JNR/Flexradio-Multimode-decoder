"""Test dei decoder RTTY e PSK (livello banda base e catena completa con il motore)."""
import os, sys, time
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
from flexcw.digital import Ddc, RttyDecoder, PskDecoder, VARI_DECODE, VARI_ENCODE, BaudotDecoder
from digi_synth import rtty_iq, psk_iq, baudot_codes

TEXT = "CQ CQ DE IU4JNR IU4JNR K"
FS = 2000.0


def run(dec, x, chunk=200):
    out = ""
    for i in range(0, len(x), chunk):
        out += dec.feed(x[i:i + chunk])
    return out


def norm(s):
    return " ".join(s.upper().split())


def test_varicode_roundtrip():
    for i in range(128):
        assert VARI_DECODE[VARI_ENCODE[chr(i)]] == chr(i)
    b = BaudotDecoder()
    s = "".join(b.feed(c) for c in baudot_codes("CQ DE W1AW 599 K"))
    assert s == "CQ DE W1AW 599 K", s


def test_rtty_manual_each_baud():
    rng = np.random.default_rng(1)
    for baud, name in ((45.45, "45.45"), (50.0, "50"), (75.0, "75"), (100.0, "100")):
        x = rtty_iq(TEXT, baud, FS, 3.0, rng=rng, snr_db=14)
        got = norm(run(RttyDecoder(FS, name), x))
        print(f"RTTY {name}: {got!r}")
        assert "IU4JNR IU4JNR K" in got, (name, got)


def test_rtty_auto_selects_baud():
    rng = np.random.default_rng(2)
    text = TEXT + " " + TEXT + " " + TEXT
    for baud, name in ((45.45, "45.45"), (50.0, "50"), (75.0, "75"), (100.0, "100")):
        x = rtty_iq(text, baud, FS, -4.0, rng=rng, snr_db=14)
        d = RttyDecoder(FS, "auto")
        got = norm(run(d, x))
        print(f"auto {name}: locked={d.locked} {got[-40:]!r}")
        assert d.locked == name, (name, d.locked)
        assert "IU4JNR IU4JNR K" in got, got


def test_rtty_reverse():
    x = rtty_iq(TEXT, 45.45, FS, 0.0, reverse=True)
    assert "IU4JNR IU4JNR K" in norm(run(RttyDecoder(FS, "45.45", reverse=True), x))
    assert "IU4JNR IU4JNR K" not in norm(run(RttyDecoder(FS, "45.45", reverse=False), x))


def test_psk_baseband():
    rng = np.random.default_rng(3)
    text = TEXT + " " + TEXT
    for baud, off in ((31.25, 0.0), (31.25, 9.0), (31.25, -17.0), (62.5, 5.0), (62.5, -22.0)):
        x = psk_iq(text, baud, FS, off, rng=rng, snr_db=12)
        d = PskDecoder(FS, baud)
        got = norm(run(d, x))
        print(f"PSK {baud} off {off}: {got!r} q={d.stats.quality:.2f}")
        assert "IU4JNR IU4JNR K" in got, (baud, off, got)


def test_psk_wrong_baud_is_garbage():
    x = psk_iq(TEXT + " " + TEXT, 62.5, FS, 3.0)
    d = PskDecoder(FS, 31.25)
    got = norm(run(d, x))
    assert "IU4JNR" not in got


def test_ddc_chain_192k():
    """Dal flusso IQ a 192 kHz fino al testo: RTTY e PSK a offset diversi dal centro."""
    fs = 192000.0
    n = int(fs * 14)
    rng = np.random.default_rng(4)
    for kind, args, f0, expect in (("rtty", (45.45,), 23456.0, "IU4JNR IU4JNR K"),
                                    ("psk", (31.25,), -31234.0, "IU4JNR IU4JNR K")):
        if kind == "rtty":
            x = rtty_iq(TEXT + " " + TEXT, args[0], fs, 0.0, rng=None)
            dec = RttyDecoder(2000.0, "45.45")
        else:
            x = psk_iq(TEXT + " " + TEXT, args[0], fs, 0.0)
            dec = PskDecoder(2000.0, args[0])
        t = np.arange(len(x))
        x = x * np.exp(2j * np.pi * f0 * t / fs) * 0.3
        x = x + 0.05 * (rng.normal(size=len(x)) + 1j * rng.normal(size=len(x)))
        ddc = Ddc(fs)
        out = ""
        for i in range(0, len(x), 19200):
            out += dec.feed(ddc.feed(x[i:i + 19200].astype(np.complex64), f0 + 3.0))   # canale a +3 Hz dal vero
        got = norm(out)
        print(kind, repr(got))
        assert expect in got, (kind, got)


def _engine_run(stations, cfg, secs=40, fs=192000, center=14_085_000, scale=1e-4, noise=0.3, seed=5):
    from flexcw.dsp import SkimmerEngine
    from flexcw.spots import SpotManager
    from flexcw.bands import all_ranges
    spots = []
    sm = SpotManager(cfg, spots.append)
    eng = SkimmerEngine(fs, center, cfg, sm.on_word)
    cw, dig, _ = all_ranges(cfg, center, fs)
    eng.set_center(center, cw, dig)
    rng = np.random.default_rng(seed)
    n = int(fs * secs)
    x = (rng.normal(size=n) + 1j * rng.normal(size=n)).astype(np.complex64) * (noise / np.sqrt(2))
    for kind, off, baud, text, amp in stations:
        reps = text + " "
        if kind == "rtty":
            y = rtty_iq(reps * 12, baud, fs, off)
        else:
            y = psk_iq(reps * 6, baud, fs, off)
        y = y[:n]
        x[:len(y)] += (amp * y).astype(np.complex64)
    x = (x * scale).astype(np.complex64)
    for i in range(0, len(x), 4800):
        eng.feed(x[i:i + 4800])
        eng.process_pending()
    return eng, spots


def _cfg(**kw):
    from flexcw.config import Config
    c = Config()
    c.min_spot_snr = 3.0
    c.spot_to_radio = False
    c.mode_cw = False
    for k, v in kw.items():
        setattr(c, k, v)
    return c


def test_engine_rtty_and_psk_spots():
    cfg = _cfg(mode_rtty=True, mode_psk31=True, mode_psk63=True)
    st = [("rtty", -5000, 45.45, "CQ CQ DE IU4JNR IU4JNR K", 1.0),
          ("rtty", -9000, 75.0, "CQ CQ DE DL1XYZ DL1XYZ K", 0.9),
          ("psk", 5000, 31.25, "CQ CQ DE JA1QRS JA1QRS K", 1.0),
          ("psk", 9000, 62.5, "CQ CQ DE I3ABC I3ABC K", 1.0)]
    eng, spots = _engine_run(st, cfg, secs=45)
    got = {s["call"]: s for s in spots}
    print({k: (v["mode"], v["freq_khz"], v["snr"]) for k, v in got.items()})
    exp = {"IU4JNR": ("RTTY 45.45", 14080.0), "DL1XYZ": ("RTTY 75", 14076.0),
           "JA1QRS": ("PSK31", 14090.0), "I3ABC": ("PSK63", 14094.0)}
    for c, (m, f) in exp.items():
        assert c in got, (c, list(got))
        assert got[c]["mode"] == m, (c, got[c]["mode"])
        assert abs(got[c]["freq_khz"] - f) < 0.2, (c, got[c]["freq_khz"])


def test_engine_modes_off_and_plan_limits():
    # solo CW attivo: RTTY/PSK non vengono decodificati
    cfg = _cfg(mode_cw=True)
    st = [("rtty", -5000, 45.45, "CQ CQ DE IU4JNR IU4JNR K", 1.0), ("psk", 5000, 31.25, "CQ CQ DE JA1QRS JA1QRS K", 1.0)]
    eng, spots = _engine_run(st, cfg, secs=30)
    assert not spots and not [c for c in eng.channels.values() if c.mode != "CW"], spots
    # RTTY acceso ma segnale fuori dal bandplan digitale (14110): ignorato
    cfg = _cfg(mode_rtty=True)
    st = [("rtty", 25000, 45.45, "CQ CQ DE IU4JNR IU4JNR K", 1.0)]
    eng, spots = _engine_run(st, cfg, secs=30)
    assert not spots and not eng.channels, spots
    # RTTY manuale con baud sbagliato non produce spot
    cfg = _cfg(mode_rtty=True, rtty_baud="100")
    st = [("rtty", -5000, 45.45, "CQ CQ DE IU4JNR IU4JNR K", 1.0)]
    eng, spots = _engine_run(st, cfg, secs=30)
    assert not spots, spots


def test_engine_noise_gives_no_digital_channels():
    cfg = _cfg(mode_rtty=True, mode_psk31=True, mode_psk63=True)
    eng, spots = _engine_run([], cfg, secs=30, noise=1.0)
    assert not spots and len(eng.channels) <= 1, (spots, len(eng.channels))


def test_config_and_ranges_and_adif():
    import tempfile
    from flexcw.config import Config
    from flexcw.bands import all_ranges, active_plan, DEFAULT_DIGITAL_PLAN
    from flexcw.logbook import export_adif
    c = Config()
    assert c.mode_cw and not c.mode_rtty and c.bandplan_dig["20m"] == [14070.0, 14099.0]
    cw, dig, _ = all_ranges(c, 14_050_000, 192000)
    assert cw and not dig                       # solo CW di default
    c.mode_rtty = True
    cw, dig, _ = all_ranges(c, 14_085_000, 192000)
    assert dig == [(14_070_000.0, 14_099_000.0)], dig          # mai oltre il bandplan digitale
    assert all(hi <= 14_070_000.0 for lo, hi in cw)
    c.mode_cw = False
    assert active_plan(c) is c.bandplan_dig
    c.mode_rtty = False
    c.sanitize()
    assert c.mode_cw                                           # almeno un modo resta attivo
    c.bandplan_dig = {"20m": [14100, 14090]}
    c.sanitize()
    assert c.bandplan_dig["20m"] == DEFAULT_DIGITAL_PLAN["20m"]
    with tempfile.TemporaryDirectory() as d:
        f = d + "/a.adi"
        export_adif([dict(call="IU4JNR", time=0, freq_khz=14080.0, snr=20, wpm=45, mode="RTTY 45.45", band="20m"),
                     dict(call="I3ABC", time=0, freq_khz=14090.0, snr=20, wpm=31, mode="PSK31", band="20m"),
                     dict(call="DL1XYZ", time=0, freq_khz=14030.0, snr=20, wpm=20, band="20m")], f)
        t = open(f).read()
    assert "<MODE:4>RTTY" in t and "<MODE:3>PSK<SUBMODE:5>PSK31" in t.replace("<BAND", "<BAND") or "<MODE:3>PSK" in t
    assert "<MODE:2>CW" in t


def test_cq_flag_on_spots():
    from flexcw.config import Config
    from flexcw.spots import SpotManager

    class Ch:
        def __init__(self):
            self.words, self.votes, self.snr, self.freq, self.text, self.call = [], {}, 30.0, 14_030_000.0, "", ""
            self.mode, self.mode_label, self.wpm = "CW", "CW", 20.0
            class D: quality, wpm = 0.9, 20
            self.dec = D()
    c = Config(); c.min_votes = 1; c.verify_similar = False
    out = []
    sm = SpotManager(c, out.append)
    a = Ch(); a.words = ["CQ", "DE", "IU4JNR", "IU4JNR"]
    sm.on_word(a, "IU4JNR")
    b = Ch(); b.freq = 14_040_000.0; b.words = ["QSL", "TNX", "I3ABC", "73"]
    sm.on_word(b, "I3ABC")
    d = {s["call"]: s["cq"] for s in out}
    assert d == {"IU4JNR": True, "I3ABC": False}, d


TESTS = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
if __name__ == "__main__":
    for t in TESTS:
        t0 = time.time()
        t()
        print(f"ok  {t.__name__} ({time.time() - t0:.1f}s)")
    print("OK")
