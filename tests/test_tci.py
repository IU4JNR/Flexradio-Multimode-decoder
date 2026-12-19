"""Collaudo del collegamento TCI (AetherSDR, ExpertSDR...) con un server TCI simulato: WebSocket, flusso IQ, sintonia, spot."""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

from flexcw.app import Controller
from flexcw.config import Config
from flexcw.tci import parse_tci
from test_dsp import synth
from tci_fake import FakeTciServer


def test_parse():
    assert parse_tci("vfo:0,0,7074000;modulation:0,USB;ready;") == [("vfo", ["0", "0", "7074000"]), ("modulation", ["0", "USB"]), ("ready", [])]


def _run(port, **kw):
    x = synth(192000, 40, [(-20000, 20, "CQ CQ DE I3ABC I3ABC K ", 1.0)], seed=3)
    srv = FakeTciServer(port, x, **kw)
    cfg = Config()
    cfg.protocol, cfg.tci_port, cfg.telnet_port = "tci", port, 0
    cfg.min_spot_snr, cfg.spot_to_radio = 3.0, True
    logs, spots = [], []
    ctl = Controller(cfg, logs.append, spots.append)
    ctl.connect("127.0.0.1")
    return srv, cfg, ctl, logs, spots


def _wait(cond, t=45):
    t0 = time.time()
    while not cond() and time.time() - t0 < t:
        time.sleep(0.2)


def test_tci_decodes_and_controls():
    srv, cfg, ctl, logs, spots = _run(50931)
    _wait(lambda: spots)
    assert spots and spots[0]["call"] == "I3ABC", (spots, logs[-5:])
    assert abs(spots[0]["freq_khz"] - 14030.0) < 0.6, spots[0]          # centro 14050 kHz dal comando dds, segnale a -20 kHz
    # sintonia + modo (clic su uno spot): vfo e modulation
    assert ctl.tune(14025.0, "CW")
    _wait(lambda: any(c.startswith("modulation:0,CW") for c in srv.cmds), 5)
    assert any(c == "vfo:0,0,14025000" for c in srv.cmds), srv.cmds[-8:]
    assert any(c.startswith("modulation:0,CWU") for c in srv.cmds), srv.cmds[-8:]
    # spot inviato al server TCI
    _wait(lambda: any(c.startswith("spot:I3ABC,CW,14030000") for c in srv.cmds), 8)
    assert any(c.startswith("spot:I3ABC,CW,14030000") for c in srv.cmds), [c for c in srv.cmds if c.startswith("spot")]
    # cambio centro (preset): dds
    assert ctl._preset_hf(7_038_300, "USB", "prova")
    assert any(c == "dds:0,7038300" for c in srv.cmds), srv.cmds[-6:]
    ctl.disconnect()
    _wait(lambda: any(c.startswith("iq_stop") for c in srv.cmds), 5)
    assert any(c.startswith("iq_stop") for c in srv.cmds), srv.cmds[-12:]


def test_tci_without_dds_uses_vfo_and_refuses_unapplied_center():
    srv, cfg, ctl, logs, spots = _run(50932, send_dds=False, center_hz=14_030_000, vfo_hz=14_050_000)
    assert any("non comunica il centro" in l for l in logs), logs
    assert abs(ctl.engine.center - 14_050_000) < 1.0, ctl.engine.center       # centro stimato dal VFO
    ctl.disconnect()
    srv, cfg, ctl, logs, spots = _run(50933, apply_dds=False)                  # il server ignora dds:0,Hz;
    ctl._preset_hf(7_038_300, "USB", "prova")
    time.sleep(0.5)
    cp = getattr(ctl.engine, "center_pending", None)
    assert cp is None or abs(cp - 14_050_000.0) < 1.0, cp                  # nessun finto ricentraggio
    assert abs(ctl.engine.center - 14_050_000) < 1.0, ctl.engine.center
    ctl.disconnect()


TESTS = [test_parse, test_tci_decodes_and_controls, test_tci_without_dds_uses_vfo_and_refuses_unapplied_center]
if __name__ == "__main__":
    for t in TESTS:
        t0 = time.time()
        t()
        print(f"ok  {t.__name__} ({time.time() - t0:.1f}s)")
    print("OK")
