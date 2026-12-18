"""Test di bandplan, finestre di decodifica, DXCC, log ADIF, filtri spot e modalita' slice."""
import os
import sys
import tempfile
import time

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ["APPDATA"] = tempfile.mkdtemp()

from flexcw import flexapi
from flexcw.app import Controller
from flexcw.bands import (DEFAULT_PLAN, clean_plan, decode_ranges, band_of, in_plan,
                          pan_center_for, default_plan)
from flexcw.config import Config
from flexcw.dsp import SkimmerEngine
from flexcw.dxcc import Dxcc
from flexcw.logbook import (WorkedDB, parse_adif, export_csv, export_adif, NEW_DXCC, NEW_BAND, WORKED)
from flexcw.spots import SpotManager
from test_api import FakeRadio
from test_dsp import synth


class _Ch:
    """Canale minimo per provare SpotManager senza il motore."""

    def __init__(self, freq=14030000.0, snr=20.0, good=0.9, words=("AGN", "PSE", "I3ABC")):
        from flexcw.morse import KeyDecoder
        self.freq, self.snr, self.words, self.votes, self.text = freq, snr, list(words), {}, "CQ DE X"
        self.dec = KeyDecoder(0.005)
        self.dec.good = good
        self.dec.letters = 20
        self.dec.valid = 1.0
        self.dec.short = 0.0
        self.dec.dot = 0.06
        self.call = ""

    wpm = 20.0


# --------------------------------------------------------------------- bandplan
def test_default_bandplan_matches_spec():
    assert {k: DEFAULT_PLAN[k] for k in ("160m","80m","40m","30m","20m","17m","15m","12m","10m")} == {
        "160m": [1800.0, 1850.0], "80m": [3500.0, 3570.0], "40m": [7000.0, 7070.0],
        "30m": [10100.0, 10140.0], "20m": [14000.0, 14070.0], "17m": [18068.0, 18120.0],
        "15m": [21000.0, 21080.0], "12m": [24890.0, 24920.0], "10m": [28000.0, 28300.0]}


def test_clean_plan_validation():
    p = clean_plan({"20m": [14000, 14060]})
    assert p["20m"] == [14000.0, 14060.0] and p["40m"] == [7000.0, 7070.0]
    for bad in ({"20m": [14070, 14000]}, {"20m": ["a", "b"]}):
        try:
            clean_plan(bad)
        except ValueError:
            continue
        raise AssertionError(f"accettato piano non valido {bad}")


def test_decode_ranges_modes_never_exceed_plan():
    cfg = Config()
    fs, c = 192000, 14_050_000
    # modalita' bandplan: la finestra IQ copre 13954-14146 ma si decodifica solo 14000-14070
    r, note = decode_ranges(cfg, c, fs)
    assert r == [(14_000_000.0, 14_070_000.0)], r
    # fuori da ogni banda: niente
    r, note = decode_ranges(cfg, 14_300_000, 96000)
    assert r == [] and "bandplan" in note
    # segmento: viene tagliato al bandplan
    cfg.decode_mode = "segment"
    cfg.segments = {"20m": [14020.0, 14100.0]}
    r, _ = decode_ranges(cfg, c, fs)
    assert r == [(14_020_000.0, 14_070_000.0)], r
    cfg.segments = {"20m": [14100.0, 14200.0]}          # tutto fuori dal bandplan
    assert decode_ranges(cfg, c, fs)[0] == []
    # slice: ±3 kHz, tagliato al bandplan
    cfg.decode_mode, cfg.slice_span = "slice", 3.0
    r, _ = decode_ranges(cfg, c, fs, [14_030_000.0])
    assert r == [(14_027_000.0, 14_033_000.0)], r
    r, _ = decode_ranges(cfg, c, fs, [14_069_000.0])
    assert r == [(14_066_000.0, 14_070_000.0)], r       # non supera 14070
    r, _ = decode_ranges(cfg, c, fs, [14_090_000.0])    # slice fuori bandplan: ripiego sul bandplan
    assert r == [(14_000_000.0, 14_070_000.0)], r
    # senza slice: ripiego con nota
    r, note = decode_ranges(cfg, c, fs, [])
    assert r == [(14_000_000.0, 14_070_000.0)] and "slice" in note


def test_pan_center_for_band():
    plan = default_plan()
    assert pan_center_for("20m", plan, 192000) == 14_035_000.0
    assert abs(pan_center_for("10m", plan, 192000) - (28_000_000 + 192000 * 0.48)) < 1


def test_config_roundtrip_and_sanitize():
    cfg = Config()
    cfg.bandplan["20m"] = [14000.0, 14060.0]
    cfg.segments = {"20m": [14010.0, 14030.0], "99m": [1, 2]}
    cfg.decode_mode = "slice"
    cfg.save()
    c2 = Config.load()
    assert c2.bandplan["20m"] == [14000.0, 14060.0] and c2.bandplan["40m"] == [7000.0, 7070.0]
    assert c2.segments == {"20m": [14010.0, 14030.0]} and c2.decode_mode == "slice"
    cfg.decode_mode = "boh"
    cfg.sanitize()
    assert cfg.decode_mode == "bandplan"


# ----------------------------------------------------------------------- motore
def test_engine_ignores_signals_outside_plan():
    fs = 192000
    cfg = Config()
    cfg.min_spot_snr = 3.0
    spots = []
    sm = SpotManager(cfg, spots.append)
    eng = SkimmerEngine(fs, 14_050_000, cfg, sm.on_word)
    ranges, _ = decode_ranges(cfg, 14_050_000, fs)
    eng.set_ranges(ranges)
    st = [(-20000, 20, "CQ CQ DE I3ABC I3ABC K ", 1.0),        # 14030: dentro
          (40000, 20, "CQ CQ DE JA9OUT JA9OUT K ", 1.0)]       # 14090: fuori dal bandplan
    x = synth(fs, 50, st, seed=11)
    for i in range(0, len(x), 4800):
        eng.feed(x[i:i + 4800])
        eng.process_pending()
    calls = {s["call"] for s in spots}
    freqs = [c["freq"] for c in eng.snapshot()["channels"]]
    print("spot:", calls, "canali:", [round(f) for f in freqs])
    assert "I3ABC" in calls and "JA9OUT" not in calls
    assert all(14_000_000 <= f <= 14_070_000 for f in freqs), freqs
    assert eng.snapshot()["ranges"] == [(14_000_000.0, 14_070_000.0)]


def test_range_change_drops_channels_outside():
    fs = 192000
    cfg = Config()
    eng = SkimmerEngine(fs, 14_050_000, cfg, None)
    x = synth(fs, 25, [(-20000, 20, "CQ CQ DE I3ABC I3ABC K ", 1.0)], seed=2)
    for i in range(0, len(x), 4800):
        eng.feed(x[i:i + 4800])
        eng.process_pending()
    assert len(eng.channels) == 1
    eng.set_ranges([(14_040_000.0, 14_050_000.0)])      # il segnale a 14030 non e' piu' nella finestra
    assert len(eng.channels) == 0


def test_noise_is_not_decoded():
    """Portanti con keying casuale (rumore/QRM): niente spot e testo soppresso, la stazione vera resta."""
    fs = 192000
    cfg = Config()
    cfg.min_spot_snr = 3.0
    spots = []
    sm = SpotManager(cfg, spots.append)
    eng = SkimmerEngine(fs, 14_050_000, cfg, sm.on_word)
    eng.set_ranges(decode_ranges(cfg, 14_050_000, fs)[0])
    n = fs * 60
    t = np.arange(n) / fs
    rng = np.random.default_rng(5)
    x = (rng.normal(size=n) + 1j * rng.normal(size=n)) * 0.15
    for off in (-25000, 10000, 30000):
        key = np.zeros(n)
        i = 0
        while i < n:
            d = int(rng.uniform(0.01, 0.4) * fs)          # durate casuali, senza ritmo
            key[i:i + d] = rng.random() < 0.5
            i += d
        x = x + 0.8 * key * np.exp(2j * np.pi * off * t)
    st = [(-5000, 20, "CQ CQ DE I3ABC I3ABC K ", 1.0)]
    x = x + synth(fs, 60, st, noise=0.0)
    x = x.astype(np.complex64)
    for i in range(0, n, 4800):
        eng.feed(x[i:i + 4800])
        eng.process_pending()
    calls = {s["call"] for s in spots}
    print("spot:", calls, "rifiuti:", sm.rejected)
    assert calls == {"I3ABC"}, calls
    for c in eng.snapshot()["channels"]:
        if abs(c["freq"] - 14_045_000) > 500:
            assert c["good"] < 0.5 or c["text"].strip() == "", c


def _drift_signal(fs, secs, f0, f1, text, wpm=20, seed=3):
    from test_dsp import keying
    n = int(fs * secs)
    rng = np.random.default_rng(seed)
    x = (rng.normal(size=n) + 1j * rng.normal(size=n)) * 0.2 / np.sqrt(2)
    k = np.tile(keying(text, wpm, fs), n // len(keying(text, wpm, fs)) + 1)[:n]
    f = np.linspace(f0, f1, n)
    ph = 2 * np.pi * np.cumsum(f) / fs
    return (x + k * np.exp(1j * ph)).astype(np.complex64)


def test_afc_follows_drift():
    """Deriva di 120 Hz in 40 s: con AFC il canale segue e continua a decodificare; frequenza finale corretta."""
    fs = 192000
    res = {}
    for afc in (True, False):
        cfg = Config()
        cfg.afc = afc
        cfg.min_spot_snr = 3.0
        spots = []
        sm = SpotManager(cfg, spots.append)
        eng = SkimmerEngine(fs, 14_050_000, cfg, sm.on_word)
        eng.set_ranges(decode_ranges(cfg, 14_050_000, fs)[0])
        x = _drift_signal(fs, 40, -20000.0, -19880.0, "CQ CQ DE I3ABC I3ABC K ")
        for i in range(0, len(x), 4800):
            eng.feed(x[i:i + 4800])
            eng.process_pending()
        ch = eng.snapshot()["channels"]
        res[afc] = (ch, spots)
    ch, spots = res[True]
    assert ch and abs(ch[0]["freq"] - (14_050_000 - 19_880)) < 30.0, ch
    assert any(s["call"] == "I3ABC" for s in spots)
    ch2, _ = res[False]
    print("AFC on:", round(ch[0]["freq"]), "AFC off:", [round(c["freq"]) for c in ch2])


# ------------------------------------------------------------------------ DXCC
def test_dxcc_builtin_lookups():
    d = Dxcc()
    cases = {
        "I3ABC": "Italy", "IU4JNR": "Italy", "IS0ABC": "Sardinia", "DL1XYZ": "Germany",
        "JA1QRS": "Japan", "W1AW": "United States", "KL7XX": "Alaska", "KH6XX": "Hawaii",
        "VK2ABC": "Australia", "ZS6XY": "South Africa", "PY2XX": "Brazil", "9H1AA": "Malta",
        "GM3ABC": "Scotland", "G3ABC": "England", "UA3XX": "European Russia",
        "UA9XX": "Asiatic Russia", "RA2FAA": "Kaliningrad", "EA8ABC": "Canary Islands",
        "3B8CF": "Mauritius", "VE3XX": "Canada",
        # portatili e prefissi
        "DL/I3ABC": "Germany", "I3ABC/P": "Italy", "EA8/DL1XYZ": "Canary Islands", "IU4JNR/QRP": "Italy",
    }
    for call, name in cases.items():
        e = d.lookup(call)
        assert e and e.name == name, (call, e)
    assert d.lookup("QQ9ZZ") is None and d.lookup("") is None


_CTY = "\n".join(
    ["Italy:                   15:  28:  EU:   42.00:   -12.00:    -1.0:  I:",
     "    I,IK,IZ,IW,IU,=IA1XYZ(14)[28];",
     "Sardinia:                15:  28:  EU:   40.00:    -9.00:    -1.0:  IS0:",
     "    IS0,IM0,=I0ABC;",
     "Germany:                 14:  28:  EU:   51.00:    -10.0:    -1.0:  DL:",
     "    DL,DA,DB,",
     "    DC,DD;",
     "Non Dxcc Thing:          14:  28:  EU:   51.00:    -10.0:    -1.0:  *XX:",
     "    XX1;"]
    + [f"Dummy{n}:               1:   1:  EU:    0.00:      0.0:     0.0:  Q{n}:\n    Q{n};" for n in range(120)])


def test_cty_parser_and_lookup():
    d = Dxcc()
    n = d.load_cty_text(_CTY)
    assert d.full and n >= 120
    assert d.lookup("I3ABC").name == "Italy"
    assert d.lookup("IA1XYZ").name == "Italy"               # chiamata esatta con override
    assert d.lookup("I0ABC").name == "Sardinia"              # esatta batte il prefisso "I"
    assert d.lookup("DC1XX").name == "Germany"               # elenco su due righe
    assert d.lookup("XX1ABC").valid is False                 # entita' non DXCC
    assert d.lookup("Q5ABC").name == "Dummy5"
    try:
        Dxcc().load_cty_text("niente di valido")
    except ValueError:
        pass
    else:
        raise AssertionError("cty.dat non valido accettato")


# --------------------------------------------------------------------- log ADIF
ADIF = """Esempio
<ADIF_VER:5>3.1.4 <EOH>
<CALL:5>I3ABC<BAND:3>20M<MODE:2>CW<QSO_DATE:8>20260101<EOR>
<CALL:6>DL5ABC<FREQ:8>7.030000<MODE:2>CW<EOR>
<CALL:5>JA1XX<BAND:3>20m<EOR>
<CALL:5>QQ9ZZ<BAND:3>20m<EOR>
"""


def test_adif_import_and_status():
    d = Dxcc()
    recs = parse_adif(ADIF)
    assert [r["CALL"] for r in recs] == ["I3ABC", "DL5ABC", "JA1XX", "QQ9ZZ"], recs
    w = WorkedDB(path=None)
    assert w.status(d.lookup("I3ABC"), "20m") == ""          # nessun log: non si puo' dire
    tot, ok = w.import_adif_text(ADIF, d)
    assert tot == 4 and ok == 3
    it, de, ja, vk = d.lookup("I3ABC"), d.lookup("DL1XYZ"), d.lookup("JA1QRS"), d.lookup("VK2ABC")
    assert w.status(it, "20m") == WORKED
    assert w.status(it, "40m") == NEW_BAND
    assert w.status(de, "40m") == WORKED                      # banda ricavata da FREQ=7.030
    assert w.status(de, "20m") == NEW_BAND
    assert w.status(vk, "20m") == NEW_DXCC
    assert w.status(ja, "20m") == WORKED


def test_worked_persistence():
    path = os.path.join(tempfile.mkdtemp(), "w.json")
    d = Dxcc()
    w = WorkedDB(path=path)
    w.import_adif_text(ADIF, d)
    w2 = WorkedDB(path=path)
    assert w2.entities == w.entities and w2.slots == w.slots and w2.qsos == w.qsos
    w2.clear()
    assert WorkedDB(path=path).empty


def test_exports():
    spots = [dict(call="I3ABC", freq_khz=14030.0, snr=30, wpm=22, time=1_800_000_000.0, band="20m",
                  entity="Italy", cont="EU", status=WORKED)]
    d = tempfile.mkdtemp()
    export_csv(spots, os.path.join(d, "s.csv"))
    export_adif(spots, os.path.join(d, "s.adi"), "IU4JNR")
    csv_txt = open(os.path.join(d, "s.csv"), encoding="utf-8").read()
    assert "I3ABC" in csv_txt and "14030.0" in csv_txt and "Italy" in csv_txt
    adi = open(os.path.join(d, "s.adi"), encoding="utf-8").read()
    recs = parse_adif(adi)
    assert recs[0]["CALL"] == "I3ABC" and recs[0]["BAND"] == "20m" and recs[0]["FREQ"] == "14.030000"
    assert recs[0]["MODE"] == "CW" and recs[0]["STATION_CALLSIGN"] == "IU4JNR"


# ------------------------------------------------------------------ filtri spot
def _manager(cfg=None, dxcc=None, worked=None):
    out = []
    return SpotManager(cfg or Config(), out.append, dxcc, worked), out


def _feed(sm, ch, word, times=2):
    for _ in range(times):
        sm.on_word(ch, word)


def test_spot_requires_votes_quality_snr_and_plan():
    cfg = Config()
    sm, out = _manager(cfg)
    ch = _Ch()
    sm.on_word(ch, "I3ABC")
    assert not out                                            # una sola conferma non basta
    sm.on_word(ch, "I3ABC")
    assert len(out) == 1 and out[0]["band"] == "20m"
    sm, out = _manager(cfg)
    _feed(sm, _Ch(good=0.3), "I3ABC")
    _feed(sm, _Ch(snr=1.0), "I3ABC")
    _feed(sm, _Ch(freq=14_090_000.0), "I3ABC")                # fuori bandplan: mai spot
    assert not out
    assert sm.rejected.get("qualita' bassa") and sm.rejected.get("SNR basso") and sm.rejected.get("fuori bandplan")


def test_spot_dupes_and_context():
    cfg = Config()
    sm, out = _manager(cfg)
    _feed(sm, _Ch(), "I3ABC", 3)
    _feed(sm, _Ch(), "I3ABC", 3)                              # stessa freq entro 10 min: duplicato
    assert len(out) == 1
    out[0]["heard"] -= 1000
    h0 = out[0]["heard"]
    _feed(sm, _Ch(freq=14_030_150.0), "I3ABC", 2)             # +150 Hz: ancora duplicato
    assert len(out) == 1
    assert out[0]["heard"] > h0 + 900, "la vita dello spot deve ripartire dall'ultima decodifica"
    _feed(sm, _Ch(freq=14_030_250.0), "I3ABC", 2)             # +250 Hz dall'ultimo spot: nuovo
    assert len(out) == 2
    _feed(sm, _Ch(freq=14_050_000.0), "I3ABC", 2)             # altra frequenza: nuovo spot
    assert len(out) == 3
    cfg.require_context = True
    sm, out = _manager(cfg)
    _feed(sm, _Ch(), "I3ABC", 3)
    assert not out and sm.rejected.get("senza CQ/DE")
    _feed(sm, _Ch(words=("CQ", "DE", "I3ABC")), "I3ABC", 1)   # con CQ DE davanti basta una parola
    assert len(out) == 1


def test_spot_strict_prefix_and_status():
    d = Dxcc()
    d.load_cty_text(_CTY)                                     # database completo ma senza JA
    w = WorkedDB(path=None)
    w.import_adif_text(ADIF, Dxcc())
    cfg = Config()
    sm, out = _manager(cfg, d, w)
    _feed(sm, _Ch(), "JA1QRS")                                # prefisso sconosciuto nel database
    assert not out and sm.rejected.get("prefisso sconosciuto")
    _feed(sm, _Ch(), "I3ABC")
    assert out[0]["entity"] == "Italy"
    cfg.strict_prefix = False
    _feed(sm, _Ch(freq=14_040_000.0), "JA1QRS")
    assert out[-1]["entity"] == "" and out[-1]["status"] == ""


def _master_db():
    from flexcw.master import MasterDB
    calls = [f"I{a}{b}{x}{y}" for a in "KUZ" for b in "123456" for x in "ABCDE" for y in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"]
    calls += ["IU4JNR", "DL1XYZ"]
    db = MasterDB()
    db.load_bytes("\n".join(calls).encode())
    return db


def test_similar_calls_consolidation():
    from flexcw.master import similar
    assert similar("IU4JNR", "IU4JNL") and similar("IU4JNR", "IU4JN") and not similar("IU4JNR", "IU4JNR")
    cfg = Config()
    cfg.use_master = False
    removed = []
    out = []
    sm = SpotManager(cfg, out.append, on_remove=lambda sp, w: removed.append((sp["call"], w)))
    ch = _Ch()
    # IU4JNR, poi IU4JNL, poi di nuovo IU4JNR: si consolida IU4JNR
    _feed(sm, ch, "IU4JNR", 2)
    _feed(sm, ch, "IU4JNL", 2)
    _feed(sm, ch, "IU4JNR", 2)
    assert [s["call"] for s in out] == ["IU4JNR"], out
    assert not removed and sm.rejected.get("call simile")
    # caso inverso: lo spot sbagliato esce per primo e poi viene ritirato
    sm2 = SpotManager(cfg, out.__class__().append, on_remove=lambda sp, w: removed.append((sp["call"], w)))
    spots2 = []
    sm2.emit = spots2.append
    ch = _Ch(freq=14_040_000.0)
    _feed(sm2, ch, "IU4JNL", 2)
    _feed(sm2, ch, "IU4JNR", 2)          # pari: resta il primo
    assert [s["call"] for s in spots2] == ["IU4JNL"]
    _feed(sm2, ch, "IU4JNR", 3)          # piu' ripetuto: vince
    assert [s["call"] for s in spots2] == ["IU4JNL", "IU4JNR"]
    assert removed == [("IU4JNL", "IU4JNR")] and spots2[0].get("removed")
    # frequenze diverse: nessuna interferenza
    sm3 = SpotManager(cfg, out.__class__().append)
    s3 = []
    sm3.emit = s3.append
    _feed(sm3, _Ch(freq=14_030_000.0), "IU4JNR", 2)
    _feed(sm3, _Ch(freq=14_050_000.0), "IU4JNL", 2)
    assert {s["call"] for s in s3} == {"IU4JNR", "IU4JNL"}


def test_master_verification():
    db = _master_db()
    cfg = Config()
    s = []
    sm = SpotManager(cfg, s.append, master=db)
    ch = _Ch()
    _feed(sm, ch, "IU4JNR", 2)           # nel master
    _feed(sm, ch, "IU4JNL", 3)           # simile, non nel master: perde anche con piu' decodifiche (+3 bonus)
    assert [x["call"] for x in s] == ["IU4JNR"]
    cfg2 = Config()
    cfg2.master_only = True
    s2 = []
    sm2 = SpotManager(cfg2, s2.append, master=db)
    _feed(sm2, _Ch(), "IU4JNL", 3)
    assert not s2 and sm2.rejected.get("non nel master")
    cfg3 = Config()
    cfg3.master_correct = True
    s3 = []
    sm3 = SpotManager(cfg3, s3.append, master=db)
    _feed(sm3, _Ch(), "IU4JNL", 3)       # IU4JNR e' l'unico call del master a distanza 1
    assert [x["call"] for x in s3] == ["IU4JNR"], s3


def test_master_parsing_formats():
    from flexcw.master import MasterDB
    calls = [f"I{a}{b}{x}{y}" for a in "KUZ" for b in "123456" for x in "ABCDE" for y in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"]
    t = MasterDB(); n1 = t.load_bytes(("# master\n" + "\n".join(calls)).encode())
    b = MasterDB(); n2 = b.load_bytes(b"\x00\x07" + b"\x00\x01".join(c.encode() for c in calls))
    assert n1 == n2 == len(set(calls))
    try:
        MasterDB().load_bytes(b"niente di utile\n")
    except ValueError:
        pass
    else:
        raise AssertionError("file non valido accettato")


# ----------------------------------------------------- modalita' slice e sintonia
def test_slice_mode_and_tune_with_fake_radio():
    port = 49923
    flexapi.API_PORT = port
    radio = FakeRadio(port, little=True, secs=45, stations=[
        (-20000, 20, "CQ CQ DE I3ABC I3ABC K ", 1.0),         # 14030: dentro lo slice (±3 kHz)
        (-5000, 22, "CQ CQ DE DL1XYZ DL1XYZ K ", 0.9)])       # 14045: fuori dallo slice
    cfg = Config()
    cfg.mode_rtty = cfg.mode_psk31 = cfg.mode_psk63 = cfg.mode_amtor = cfg.mode_pactor = cfg.mode_hfpacket = cfg.mode_auto = False   # solo CW come nel test originale
    cfg.telnet_port = 0
    cfg.min_spot_snr = 3.0
    cfg.decode_mode = "slice"
    cfg.spot_to_radio = False
    logs, spots = [], []
    ctl = Controller(cfg, logs.append, spots.append)
    ctl.warmup = 1.0
    ctl.connect("127.0.0.1")
    t0 = time.time()
    while time.time() - t0 < 50 and not any(s["call"] == "I3ABC" for s in spots):
        time.sleep(0.2)
    time.sleep(6)                                              # il DL1XYZ comparirebbe nello stesso tempo
    calls = {s["call"] for s in spots}
    ranges = list(ctl.ranges)
    ok = ctl.tune(14030.0)
    refused = ctl.tune(14110.0)                                # fuori da entrambi i bandplan: non va inviata
    ctl.disconnect()
    print("spot:", calls, "ranges:", ranges)
    assert "I3ABC" in calls and "DL1XYZ" not in calls, calls
    assert ranges == [(14_027_000.0, 14_033_000.0)], ranges
    assert ok and not refused
    assert "slice tune 0 14.030000" in radio.cmds, radio.cmds
    assert not any(c.startswith("slice tune 0 14.110") for c in radio.cmds)


def test_follows_band_change_from_radio():
    """Cambio banda fatto dalla radio senza notifica spontanea: il polling lo rileva; go_band lo applica subito."""
    port = 49925
    flexapi.API_PORT = port
    radio = FakeRadio(port, little=True, secs=30, stations=[])
    cfg = Config()
    cfg.mode_rtty = cfg.mode_psk31 = cfg.mode_psk63 = cfg.mode_amtor = cfg.mode_pactor = cfg.mode_hfpacket = cfg.mode_auto = False   # solo CW come nel test originale
    cfg.telnet_port = 0
    cfg.spot_to_radio = False
    ctl = Controller(cfg, lambda m: None, lambda s: None)
    ctl.warmup = 1.0
    ctl.connect("127.0.0.1")
    assert abs(ctl.engine.center - 14_050_000) < 1
    radio.pan_center = 7.035                                  # l'utente cambia banda sulla radio (40m)
    t0 = time.time()
    while time.time() - t0 < 8 and abs(ctl.engine.center - 7_035_000) > 1:
        time.sleep(0.2)
    assert abs(ctl.engine.center - 7_035_000) < 1, ctl.engine.center
    assert ctl.ranges and all(7_000_000 <= a and b <= 7_070_000 for a, b in ctl.ranges), ctl.ranges
    ctl.go_band("80m")                                        # cambio banda dal selettore dell'app
    assert any(c.startswith("slice tune 0 3.51") for c in radio.cmds), radio.cmds[-6:]   # anche lo slice
    ctl._on_pan(ctl.pan_id, {"center": "7.035"})              # stato vecchio in ritardo: ignorato
    assert abs(ctl.engine.center - ctl.engine.center_pending) < 1 and ctl.engine.center < 3_700_000
    assert abs(ctl.engine.center - ctl.engine.center_pending) < 1 and 3_500_000 < ctl.engine.center < 3_700_000
    assert ctl.ranges and all(3_500_000 <= a and b <= 3_570_000 for a, b in ctl.ranges), ctl.ranges
    ctl.disconnect()


TESTS = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]

if __name__ == "__main__":
    for t in TESTS:
        t0 = time.time()
        t()
        print(f"ok  {t.__name__} ({time.time() - t0:.1f}s)")
    print("OK")
