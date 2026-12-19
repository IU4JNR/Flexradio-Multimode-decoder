"""V/U/SHF: spettro a banda piena come SDRconnect e decodifica (RDS) di piu' stazioni lungo la banda IQ."""
import os
import sys
import time

os.environ["FLEXCW_NO_DISCLAIMER"] = "1"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np
from scipy.signal import resample_poly

from flexcw.config import Config
from flexcw.sdrconnect import SdrConnectController
from flexcw.vfoddc import VfoDdc, WideSpectrum, choose_decimation


def test_ddc_translates_and_rejects_alias():
    R = 2_400_000.0
    d = choose_decimation(R)
    ddc = VfoDdc(R, d)
    n = int(R * 0.5)
    t = np.arange(n) / R
    x = (np.exp(2j * np.pi * 300000.0 * t) + np.exp(2j * np.pi * 900000.0 * t)).astype(np.complex64)
    y = ddc.feed(x, 250000.0)                         # il tono a +300 kHz va a +50 kHz, quello a +900 kHz fuori banda
    y = y[len(y) // 4:]
    fs = R / d
    S = np.abs(np.fft.fftshift(np.fft.fft(y * np.hanning(len(y))))) ** 2
    f = np.fft.fftshift(np.fft.fftfreq(len(y), 1 / fs))
    k = int(np.argmax(S))
    print("DDC: picco a %.1f Hz, fs %.0f" % (f[k], fs))
    assert abs(f[k] - 50000.0) < 100.0
    mask = np.abs(f - 50000.0) > 2000.0
    assert 10 * np.log10(S[k] / S[mask].max()) > 45


def test_wide_spectrum_span():
    R = 10_000_000.0
    ws = WideSpectrum(R, 145_000_000.0)
    n = int(R * 0.2)
    t = np.arange(n) / R
    x = (0.5 * np.exp(2j * np.pi * 2_000_000.0 * t)).astype(np.complex64)
    ws.feed(x)
    s = ws.snapshot()
    f = s["center"] + (np.arange(s["N"]) - s["N"] / 2) * s["df"]
    k = int(np.argmax(s["spec"]))
    print("WideSpectrum: fs %.0f, picco a %.3f MHz" % (s["fs"], f[k] / 1e6))
    assert s["fs"] == R and abs(f[k] - 147_000_000.0) < 3 * s["df"]
    assert abs(s["ranges"][0][0] - 140_000_000.0) < 1 and abs(s["ranges"][0][1] - 150_000_000.0) < 1


def _fm_multi(R, secs, offs):
    from wide_synth import rds_iq
    names = [(0x5201, "ALPHAFM1", "PRIMA STAZIONE"), (0x5202, "BRAVOFM2", "SECONDA STAZIONE"),
             (0x5203, "CHARLIE3", "TERZA STAZIONE")]
    up = int(R // 300000)
    n = int(secs * R)
    out = np.zeros(n, np.complex64)
    for (pi, ps, rt), off in zip(names, offs):
        x = rds_iq(300000, secs, pi=pi, ps=ps, rt=rt, snr_db=35, seed=pi)
        y = resample_poly(x, up, 1).astype(np.complex64)[:n]
        out[:len(y)] += y * np.exp(2j * np.pi * off * np.arange(len(y)) / R).astype(np.complex64)
        del x, y
    return out * (1.0 / 2.0)


def test_controller_wide_multi_rds():
    from test_sdrconnect import FakeSdrConnect
    R = 1_200_000
    offs = [-400000.0, 0.0, 400000.0]
    x = _fm_multi(R, 40.0, offs)
    fake = FakeSdrConnect(rate=R, center=100_000_000, vfo=99_600_000, iq=x)
    del x
    cfg = Config()
    cfg.telnet_port = 0
    cfg.mode_rds = True
    cfg.wide_band = "V/U/SHF"
    items = []
    ctl = SdrConnectController(cfg, lambda m: None, lambda s: None)
    ctl.on_wide = items.append
    ctl.wait_s = 1.0
    ctl.connect(f"127.0.0.1:{fake.port}")
    got = {}
    t0 = time.time()
    while time.time() - t0 < 20 and ctl.engine is None:
        time.sleep(0.2)
    assert ctl.engine is not None
    snap = ctl.engine.snapshot()
    vs, rows = ctl.view_snapshot(snap or dict(ranges=[], channels=[]))
    for want, mhz, ps in ((0, 99600.0, "ALPHAFM1"), (1, 100000.0, "BRAVOFM2"), (2, 100400.0, "CHARLIE3")):
        if want:
            assert ctl.tune(mhz)
        t1 = time.time()
        while time.time() - t1 < 14 and not any(i["kind"] == "RDS" and ps in i["text"] for i in items):
            time.sleep(0.3)
        got[ps] = any(i["kind"] == "RDS" and ps in i["text"] for i in items)
        print("RDS", ps, got[ps], "| centro motore %.3f MHz" % (ctl.engine.center_pending / 1e6))
    s2, _ = ctl.view_snapshot(ctl.engine.snapshot() or dict(ranges=[], channels=[]))
    ctl.disconnect()
    print("vista:", s2.get("wide"), s2.get("fs"), s2.get("center"))
    assert s2.get("wide") and s2["fs"] == R and s2["center"] == 100_000_000
    assert all(got.values()), got


def test_preset_buttons():
    from test_sdrconnect import FakeSdrConnect
    R = 1_200_000
    fake = FakeSdrConnect(rate=R, center=14_050_000, secs=12)
    cfg = Config()
    cfg.telnet_port = 0
    ctl = SdrConnectController(cfg, lambda m: None, lambda s: None)
    ctl.wait_s = 1.0
    ctl.connect(f"127.0.0.1:{fake.port}")
    t0 = time.time()
    while time.time() - t0 < 15 and ctl.engine is None:
        time.sleep(0.2)
    assert ctl.preset_wide("ACARS")
    assert ctl.tune(131_900.0)                      # cambio frequenza: il modo non viene piu' toccato
    assert ctl.preset_wide("VDL2")
    assert ctl.tune(136_925.0)
    assert ctl.preset_wide("RDS")
    assert ctl.tune(101_500.0)
    time.sleep(0.5)
    ctl.disconnect()
    sets = [(c["property"], c["value"]) for c in list(fake.cmds) if c["event_type"] == "set_property"]
    print(sets)
    modes = [v for p, v in sets if p == "demodulator"]
    assert modes == ["AM", "AM", "WFM"], modes
    rates = [v for p, v in sets if p == "device_sample_rate"]
    assert rates and rates[0] == "1000000" and rates[-1] == "10000000", rates   # ACARS e VDL2 1 MS/s, RDS 10 MS/s
    assert set(rates) <= {"1000000", "10000000"}, rates
    assert ("device_center_frequency", "136975000") in sets and ("device_vfo_frequency", "136925000") in sets
    assert ("device_center_frequency", "131725000") in sets and ("device_vfo_frequency", "131900000") in sets
    assert ("device_center_frequency", "100000000") in sets and ("device_vfo_frequency", "101500000") in sets
    assert cfg.wide_band == "V/U/SHF"


def test_backlog_is_dropped():
    """Se l'elaborazione e' in ritardo, i pacchetti vecchi si scartano e il thread di lettura non si blocca."""
    from test_sdrconnect import FakeSdrConnect
    R = 1_200_000
    rng = np.random.default_rng(7)
    noise = (rng.standard_normal(R * 10) + 1j * rng.standard_normal(R * 10)).astype(np.complex64) * 0.01
    fake = FakeSdrConnect(rate=R, center=14_050_000, iq=noise)
    cfg = Config()
    cfg.telnet_port = 0
    ctl = SdrConnectController(cfg, lambda m: None, lambda s: None)
    ctl.wait_s = 1.0
    ctl.connect(f"127.0.0.1:{fake.port}")
    t0 = time.time()
    while time.time() - t0 < 15 and ctl.engine is None:
        time.sleep(0.2)
    assert ctl.engine is not None
    pkt = b"\x02\x00" + (np.random.default_rng(1).integers(-3000, 3000, 2 * 60000).astype("<i2")).tobytes()
    t1 = time.time()
    for _ in range(60):                                   # 3.6 MS in un colpo solo: 3 s di arretrato
        ctl._on_binary(pkt)
    dt = time.time() - t1
    lim = max(ctl.rate_in * 0.6, 60000.0)
    print("arretrato accodato in %.3f s, coda %d campioni, scartati %d" % (dt, ctl._qn, ctl._dropped))
    assert dt < 1.0 and ctl._qn <= lim + 60000
    assert ctl._dropped > 0 or ctl._qn < 60 * 60000
    ctl.disconnect()


TESTS = [test_backlog_is_dropped, test_preset_buttons, test_ddc_translates_and_rejects_alias, test_wide_spectrum_span, test_controller_wide_multi_rds]
if __name__ == "__main__":
    for t in TESTS:
        t0 = time.time()
        t()
        print(f"ok  {t.__name__} ({time.time() - t0:.1f}s)")
    print("OK")
