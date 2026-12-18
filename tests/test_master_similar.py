"""Due call simili sulla stessa frequenza: vince quello presente nel master, anche se l'altro e' piu' ripetuto."""
import os
import sys
import types

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from flexcw.config import Config
from flexcw.master import MasterDB
from flexcw.spots import SpotManager


def _ch(f=14030000.0):
    dec = types.SimpleNamespace(quality=1.0)
    return types.SimpleNamespace(freq=f, snr=20.0, wpm=22, dec=dec, text="CQ DE", words=["CQ", "DE", "X"],
                                 votes={}, mode="CW", mode_label="CW")


def run(order, master_calls):
    cfg = Config()
    cfg.min_votes, cfg.require_context, cfg.strict_prefix = 1, False, False
    cfg.bandplan["20m"] = [14000, 14099]
    m = MasterDB()
    m.calls = set(master_calls)
    spots, removed = [], []
    sm = SpotManager(cfg, spots.append, master=m, on_remove=lambda sp, by: removed.append(sp["call"]))
    for w in order:
        ch = _ch()
        ch.words = ["CQ", "DE", w]
        sm.on_word(ch, w)
    alive = [s["call"] for s in spots if not s.get("removed")]
    return alive


def test_master_wins_over_repeated():
    # IU4JNR e' nel master; IU4JMR (errato) viene decodificato piu' volte prima
    alive = run(["IU4JMR"] * 8 + ["IU4JNR"], ["IU4JNR"])
    print("vivi:", alive)
    assert alive == ["IU4JNR"], alive
    # il call del master arriva per primo: quello errato non viene spottato
    alive = run(["IU4JNR"] + ["IU4JMR"] * 8, ["IU4JNR"])
    assert alive == ["IU4JNR"], alive


def test_without_master_most_repeated():
    alive = run(["IU4JMR", "IU4JNR", "IU4JNR", "IU4JNR"], [])
    assert "IU4JNR" in alive and "IU4JMR" not in alive, alive


TESTS = [test_master_wins_over_repeated, test_without_master_most_repeated]
if __name__ == "__main__":
    for t in TESTS:
        t()
        print("ok ", t.__name__)
    print("OK")
