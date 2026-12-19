"""Collaudo del percorso radio con una radio SmartSDR simulata (TCP + VITA-49 su UDP)."""
import os
import socket
import struct
import sys
import threading
import time

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

from flexcw import flexapi
from flexcw.app import Controller
from flexcw.config import Config
from test_dsp import synth


def vita_packet(sid, count, iq, cc=0x02E6, little=False):
    fl = iq.astype(np.complex64).view(np.float32)
    payload = fl.astype("<f4" if little else ">f4").tobytes()
    words = 7 + len(payload) // 4
    w0 = (1 << 28) | (1 << 27) | (1 << 22) | (1 << 20) | ((count & 0xF) << 16) | words
    hdr = struct.pack(">IIIIIII", w0, sid, 0x001C2D00, 0x534C0000 | cc, 0, 0, 0)
    return hdr + payload


class FakeRadio:
    def __init__(self, port, little=False, stations=None, secs=40):
        self.little = little
        self.srv = socket.socket()
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind(("127.0.0.1", port))
        self.srv.listen(1)
        self.cmds = []
        self.pan_center = 14.05          # MHz; cambia "dalla radio" senza notifiche spontanee
        self.udp_port = None
        self.sid = 0x20000001
        # il segnale si prepara prima, cosi' i pacchetti spuri iniziali partono subito come sulla radio vera
        x = synth(192000, secs, stations or [(-20000, 20, "CQ CQ DE I3ABC I3ABC K ", 1.0)], seed=3)
        if little:      # come il 6600: ampiezze grandi, interi multipli di 16
            x = (np.round(x.view(np.float32) * 1500 / 16) * 16).astype(np.float32).view(np.complex64)
        self.x = x
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        c, _ = self.srv.accept()
        c.sendall(b"V1.4.0.0\nH12345678\n")
        self.conn = c
        c.sendall(f"S12345678|display pan 0x40000000 center={self.pan_center:.6f} bandwidth=0.192000\n".encode())
        buf = b""
        while True:
            d = c.recv(4096)
            if not d:
                return
            buf += d
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                self._cmd(c, line.decode().strip())

    def _cmd(self, c, line):
        seq, _, cmd = line[1:].partition("|")
        self.cmds.append(cmd)
        msg = ""
        if cmd.startswith("client udpport"):
            self.udp_port = int(cmd.split()[-1])
        if cmd.startswith("stream create"):
            if cmd.count("pan=") or cmd.count("ip="):
                # come SmartSDR reale: risposta senza ID, l'ID arriva nello status
                c.sendall(f"R{seq}|00000000|\n".encode())
                c.sendall(f"S12345678|stream 0x{self.sid:08X} type=dax_iq daxiq_channel=1 "
                          f"pan=0x40000000 daxiq_rate=48\n".encode())
                threading.Thread(target=self._stream, daemon=True).start()
                return
            msg = f"{self.sid:08X}"
            threading.Thread(target=self._stream, daemon=True).start()
        c.sendall(f"R{seq}|00000000|{msg}\n".encode())
        if cmd.startswith("display pan set") and "center=" in cmd:       # la radio non notifica il cambio
            self.pan_center = float(cmd.split("center=")[1].split()[0])
        if cmd == "sub pan all":                                          # ma risponde con lo stato attuale
            c.sendall(f"S12345678|display pan 0x40000000 center={self.pan_center:.6f} bandwidth=0.192000\n".encode())
        if cmd.startswith("slice tune"):                                  # la radio sintonizza lo slice
            self.slice_mhz = float(cmd.split()[3])
        if cmd == "sub slice all":
            c.sendall(f"S12345678|slice 0 in_use=1 RF_frequency={getattr(self, 'slice_mhz', 14.03):.6f} active=1 pan=0x40000000\n".encode())

    def _stream(self):
        time.sleep(0.2)
        fs = 192000
        x = self.x
        u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # transitorio iniziale come sulla radio vera: pacchetti a 48 kHz con valori spuri
        rng = np.random.default_rng(0)
        for k in range(150):
            junk = (rng.normal(size=512) * 6 + 1j * rng.normal(size=512) * 6).astype(np.complex64)
            u.sendto(vita_packet(self.sid, k, junk, cc=0x02E4, little=self.little), ("127.0.0.1", self.udp_port))
        n, cnt = 1024, 0
        t0 = time.time()
        for i in range(0, len(x) - n, n):
            u.sendto(vita_packet(self.sid, cnt, x[i:i + n], little=self.little), ("127.0.0.1", self.udp_port))
            cnt += 1
            # ritmo ~ 2x tempo reale per accorciare il test
            target = t0 + (i + n) / fs / 2
            dt = target - time.time()
            if dt > 0:
                time.sleep(dt)


def test_controller_with_fake_radio(little=False, port=49920, warmup=1.0):
    flexapi.API_PORT = port
    radio = FakeRadio(port, little)
    cfg = Config()
    cfg.telnet_port = 0
    cfg.min_spot_snr = 3.0
    cfg.spot_to_radio = True
    logs, spots = [], []
    ctl = Controller(cfg, logs.append, spots.append)
    ctl.warmup = warmup
    ctl.connect("127.0.0.1")
    t0 = time.time()
    while not spots and time.time() - t0 < 45:
        time.sleep(0.2)
    st = ctl.stats()
    ctl.disconnect()
    print("pacchetti:", st, "spot:", spots)
    assert st["pkts"] > 100, "nessun pacchetto IQ ricevuto"
    assert spots and spots[0]["call"] == "I3ABC", spots
    assert abs(spots[0]["freq_khz"] - 14030.0) < 0.6, spots[0]
    assert any(c.startswith("spot add") for c in radio.cmds), radio.cmds
    assert any(c.startswith("stream create type=dax_iq") for c in radio.cmds)
    assert any(c.startswith("stream set 0x") and "daxiq_rate=192" in c for c in radio.cmds), radio.cmds
    assert any(c.startswith("display pan set") and "daxiq_channel=1" in c for c in radio.cmds)


def test_controller_little_endian_radio():
    test_controller_with_fake_radio(little=True, port=49921)


def test_class_change_without_warmup():
    """Senza scarto iniziale i pacchetti spuri a 48 kHz entrano: il cambio di classe deve resettare il motore."""
    test_controller_with_fake_radio(little=True, port=49922, warmup=0.0)


def test_tune_spot_sets_slice_mode():
    from flexcw.app import slice_mode_for_spot
    assert [slice_mode_for_spot(m) for m in ("CW", "NDB", "RTTY 45.45", "PSK31", "PACTOR", "AM?", None)] == \
        ["CW", "CW", "RTTY", "DIGU", "DIGU", None, None]
    flexapi.API_PORT = 49931
    radio = FakeRadio(49931, False)
    cfg = Config()
    cfg.telnet_port = 0
    ctl = Controller(cfg, lambda *_: None, lambda *_: None)
    ctl.warmup = 1.0
    ctl.connect("127.0.0.1")
    t0 = time.time()
    while time.time() - t0 < 10 and not any(d.get("in_use") == "1" for d in list(ctl.radio.slices.values())):
        time.sleep(0.2)
    assert ctl.tune(7040.0, "RTTY 45.45")
    assert ctl.tune(7025.0, "CW")
    assert ctl.tune(7045.0)                       # senza modo: il modo dello slice non cambia
    ctl.disconnect()
    sets = [c for c in radio.cmds if c.startswith("slice set") and "mode=" in c]
    print("slice set:", sets)
    assert [c.split("mode=")[1] for c in sets] == ["RTTY", "CW"], sets


if __name__ == "__main__":
    test_controller_with_fake_radio()
    test_tune_spot_sets_slice_mode()
    test_class_change_without_warmup()
    test_controller_little_endian_radio()
    print("OK")
