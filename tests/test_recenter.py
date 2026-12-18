"""Se il panadapter viene ricentrato dalla radio (clic su una frequenza), i canali e i nominativi restano."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from test_dsp import run, synth
from flexcw.config import Config
from flexcw.dsp import SkimmerEngine


def test_channels_survive_recenter():
    eng, spots, words = run(secs=40)
    before = {c.id: (round(c.freq), dict(getattr(c, "calls", {}) or {}), c.text) for c in eng.channels.values()}
    assert len(before) >= 3, before
    eng.set_center(eng.center + 8000.0)                 # SmartSDR ricentra di 8 kHz
    after = {c.id: (round(c.freq), dict(getattr(c, "calls", {}) or {}), c.text) for c in eng.channels.values()}
    assert set(after) == set(before), (before, after)
    for cid in before:
        assert abs(after[cid][0] - before[cid][0]) < 1.0, (cid, before[cid], after[cid])
        assert after[cid][1] == before[cid][1] and after[cid][2] == before[cid][2]
    # ... e continuano a essere decodificati (nuovo IQ con le stesse stazioni, spostate di -8 kHz)
    fs = eng.fs
    x = synth(fs, 12, [(-30000 - 8000, 22, "CQ CQ CQ DE I3ABC I3ABC K ", 1.0)], seed=3)
    for i in range(0, len(x), 4800):
        eng.feed(x[i:i + 4800]); eng.process_pending()
    near = [c for c in eng.channels.values() if abs(c.freq - 14_020_000) < 300]
    assert len(near) == 1 and near[0].id in before, [(c.id, c.freq) for c in eng.channels.values()]
    # cambio banda: i canali di un'altra banda spariscono
    eng.set_center(7_030_000.0)
    assert not eng.channels
    print("OK")


if __name__ == "__main__":
    test_channels_survive_recenter()
