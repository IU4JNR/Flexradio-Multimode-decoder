"""10-500 kHz: identificativi di 2-4 caratteri (radiofari) spottati solo se ripetuti almeno 2 volte."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from test_dsp import synth
from flexcw.config import Config
from flexcw.dsp import SkimmerEngine
from flexcw.bands import all_ranges, eff_plan
from flexcw.spots import SpotManager


def run(stations, secs=60, removed=None):
    cfg = Config()
    cfg.min_spot_snr = 3.0
    cfg.wide_band = "LF/NDB"
    cfg.mode_auto = False
    spots = []
    sm = SpotManager(cfg, spots.append, on_remove=(lambda sp, w: removed.append(sp)) if removed is not None else None)
    eng = SkimmerEngine(192000, 350_000, cfg, sm.on_word)
    cw, dig, _ = all_ranges(cfg, 350_000, 192000)
    assert cw and not dig, (cw, dig)
    eng.set_center(350_000, cw, dig)
    x = synth(192000, secs, stations)
    for i in range(0, len(x), 4800):
        eng.feed(x[i:i + 4800]); eng.process_pending()
    return spots, sm


def test_ndb_idents():
    # radiofaro a 330 kHz (ident ripetuto), un altro con 2 lettere a 370 kHz
    st = [(-20000, 12, "ABC ABC ABC ABC ", 1.0), (20000, 14, "XY XY XY XY XY ", 0.9)]
    spots, sm = run(st)
    got = {s["call"]: s for s in spots}
    print({k: (v["freq_khz"], v["mode"], v["band"]) for k, v in got.items()})
    assert "ABC" in got and abs(got["ABC"]["freq_khz"] - 330.0) < 0.6, got.keys()
    assert "XY" in got and abs(got["XY"]["freq_khz"] - 370.0) < 0.6, got.keys()
    assert got["ABC"]["mode"] == "NDB" and got["ABC"]["band"] == "LF"


def test_sidebands_give_one_call_on_carrier():
    """KAV: nota a 263 e 265 kHz, portante senza nota a 264: un solo nominativo, a 264."""
    st = [(-87000, 10, "KAV KAV KAV KAV KAV ", 1.0), (-85000, 10, "KAV KAV KAV KAV KAV ", 1.0)]   # 263 / 265 kHz (centro 350)
    # centro 350 kHz: 263 -> -87000, 265 -> -85000
    removed = []
    spots, sm = run(st, secs=70, removed=removed)
    live = [s for s in spots if not s.get("removed")]
    print("spot:", [(s["call"], s["freq_khz"]) for s in spots], "ritirati:", len(removed))
    assert len(live) == 1 and live[0]["call"] == "KAV", live
    assert abs(live[0]["freq_khz"] - 264.0) < 0.3, live[0]["freq_khz"]


def test_single_group_not_spotted():
    class Ch:                      # un gruppo isolato: nessuno spot
        freq = 330000.0; snr = 20.0; wpm = 12; text = "QRK"; dec = type("D", (), {"quality": 0.9})(); call = ""
        words = []; mode = "CW"; votes = {}; call_hits = {}
    spots = []
    cfg = Config(); cfg.min_spot_snr = 3.0
    sm = SpotManager(cfg, spots.append)
    c = Ch()
    sm.on_word(c, "QRK")
    assert not spots
    sm.on_word(c, "QRK")           # ripetuto 2 volte: spot
    assert [s["call"] for s in spots] == ["QRK"]
    c2 = Ch(); c2.freq = 14_030_000.0
    sm.on_word(c2, "ABC"); sm.on_word(c2, "ABC")        # sopra 500 kHz: nessuna regola NDB
    assert [s["call"] for s in spots] == ["QRK"]


if __name__ == "__main__":
    test_single_group_not_spotted()
    test_ndb_idents()
    test_sidebands_give_one_call_on_carrier()
    print("OK")
