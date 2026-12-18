"""Test RBN: parsing, continenti (chi spotta / chi e' spottato), filtri, client con finto server telnet."""
import os
import socket
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from flexcw.config import Config
from flexcw.dxcc import Dxcc
from flexcw.rbn import RbnClient, parse_line, parse_conts, passes

LINES = [
    "DX de W1WW-#:     7030.0  IU4JNR        CW    25 dB  22 WPM  CQ      1210Z",
    "DX de OH6BG-#:    7025.3  DL1XYZ        CW    12 dB  30 WPM  CQ      1210Z",
    "DX de JA1XX-#:    14030.0  W3ABC         CW    18 dB  25 WPM  CQ      1211Z",
    "DX de W3LPL-2-#:  14033.0  JA1ABC        CW    20 dB  27 WPM  CQ      1211Z",
    "DX de K3LR-#:     14080.1  N2ABC         RTTY  22 dB  45 BPS  CQ      1212Z",
    "DX de W1WW-#:     7030.2  IU4JNR        CW    31 dB  22 WPM  CQ      1213Z",   # stesso call/banda: aggiorna
    "rumore non spot",
]


class FakeRbn:
    def __init__(self):
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(2)
        self.port = self.srv.getsockname()[1]
        self.login = None
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        c, _ = self.srv.accept()
        c.sendall(b"Welcome to RBN\r\nPlease enter your call: ")
        buf = b""
        while b"\n" not in buf:
            buf += c.recv(100)
        self.login = buf.decode().strip()
        for l in LINES:
            c.sendall(l.encode() + b"\r\n")
            time.sleep(0.05)
        time.sleep(2)
        c.close()


def test_parse_and_continents():
    d = parse_line(LINES[0])
    assert d["spotter"] == "W1WW" and d["call"] == "IU4JNR" and d["freq_khz"] == 7030.0 and d["snr"] == 25
    assert parse_line(LINES[3])["spotter"] == "W3LPL"            # -2-# rimosso
    assert parse_line(LINES[4])["mode"] == "RTTY" and parse_line(LINES[4])["speed"] == 45
    assert parse_line(LINES[-1]) is None
    assert parse_conts("eu, NA ;xx") == {"EU", "NA"}


def test_client_and_filters():
    fake = FakeRbn()
    cfg = Config()
    cfg.rbn_host, cfg.rbn_port, cfg.my_call = "127.0.0.1", fake.port, "IU4JNR"
    got = []
    cl = RbnClient(cfg, Dxcc(), lambda m: None, got.append)
    cl.start()
    t0 = time.time()
    while time.time() - t0 < 10 and cl.n_lines < len(LINES):
        time.sleep(0.1)
    cl.stop()
    assert fake.login == "IU4JNR", fake.login
    by = {s["call"]: s for s in got}
    assert len(got) == 5 and set(by) == {"IU4JNR", "DL1XYZ", "W3ABC", "JA1ABC", "N2ABC"}, by.keys()
    a = by["IU4JNR"]
    assert (a["spotter_cont"], a["cont"]) == ("NA", "EU") and a["snr"] == 31, a       # W1WW (NA) spotta IU4JNR (EU)
    assert (by["DL1XYZ"]["spotter_cont"], by["DL1XYZ"]["cont"]) == ("EU", "EU")
    assert (by["W3ABC"]["spotter_cont"], by["W3ABC"]["cont"]) == ("AS", "NA")
    assert (by["JA1ABC"]["spotter_cont"], by["JA1ABC"]["cont"]) == ("NA", "AS")
    assert by["N2ABC"]["mode"] == "RTTY" and by["IU4JNR"]["band"] == "40m"
    # filtri: NA spotta EU
    cfg.rbn_from, cfg.rbn_to = "NA", "EU"
    assert [s["call"] for s in got if passes(s, cfg)] == ["IU4JNR"]
    cfg.rbn_from, cfg.rbn_to = "EU", "EU"
    assert [s["call"] for s in got if passes(s, cfg)] == ["DL1XYZ"]
    cfg.rbn_from = cfg.rbn_to = "NA,SA,EU,AF,AS,OC,AN"
    cfg.rbn_band = "20m"
    assert {s["call"] for s in got if passes(s, cfg)} == {"W3ABC", "JA1ABC", "N2ABC"}
    cfg.rbn_band, cfg.rbn_min_snr = "Tutte", 21
    assert {s["call"] for s in got if passes(s, cfg)} == {"IU4JNR", "N2ABC"}


TESTS = [test_parse_and_continents, test_client_and_filters]
if __name__ == "__main__":
    for t in TESTS:
        t0 = time.time()
        t()
        print(f"ok  {t.__name__} ({time.time() - t0:.1f}s)")
    print("OK")
