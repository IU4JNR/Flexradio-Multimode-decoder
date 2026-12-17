"""Spot dal Reverse Beacon Network (telnet): client con riconoscimento del continente di chi spotta e di chi
viene spottato (es. W1WW spotta IU4JNR = NA spotta EU)."""
import re
import socket
import threading
import time

from .bands import wide_band_of

CONTINENTS = ("NA", "SA", "EU", "AF", "AS", "OC", "AN")
CONT_NAMES = {"NA": "Nord America", "SA": "Sud America", "EU": "Europa", "AF": "Africa",
              "AS": "Asia", "OC": "Oceania", "AN": "Antartide"}

# DX de W3LPL-#:    14033.0  EA8BH         CW    18 dB  26 WPM  CQ      1735Z
# DX de K3LR-#:     14080.1  N2ABC         RTTY  22 dB  45 BPS  CQ      1735Z
LINE_RE = re.compile(
    r"^DX de\s+(?P<spotter>[A-Z0-9/]+?)(?:-[#0-9]+)*-?#?:\s+(?P<freq>\d+(?:\.\d+)?)\s+(?P<call>[A-Z0-9/]+)\s+"
    r"(?P<mode>[A-Z0-9]+)\s+(?P<snr>-?\d+)\s+dB\s+(?P<speed>\d+)\s+(?P<unit>WPM|BPS|BAUD)?\s*(?P<type>[A-Z/ ]*?)\s+"
    r"(?P<utc>\d{4})Z", re.I)


def parse_line(line):
    """Ritorna dict(spotter, call, freq_khz, mode, snr, speed, kind, utc) oppure None."""
    m = LINE_RE.match(line.strip())
    if not m:
        return None
    d = m.groupdict()
    spotter = re.sub(r"(-[#0-9]+)+$", "", d["spotter"].upper().rstrip(":"))
    return dict(spotter=spotter, call=d["call"].upper(), freq_khz=float(d["freq"]), mode=d["mode"].upper(),
                snr=int(d["snr"]), speed=int(d["speed"]), kind=(d["type"] or "").strip().upper(), utc=d["utc"])


def parse_conts(s):
    """'EU, NA' -> {'EU','NA'} (solo continenti validi)."""
    return {x.strip().upper() for x in (s or "").replace(";", ",").split(",") if x.strip().upper() in CONTINENTS}


def passes(sp, cfg):
    """Filtri RBN su continente di chi spotta / di chi e' spottato, SNR e banda."""
    if sp.get("spotter_cont") not in parse_conts(cfg.rbn_from):
        return False
    if sp.get("cont") not in parse_conts(cfg.rbn_to):
        return False
    if sp["snr"] < cfg.rbn_min_snr:
        return False
    if cfg.rbn_band not in ("Tutte", "") and sp.get("band") != cfg.rbn_band:
        return False
    return True


class RbnClient:
    """Si collega a telnet.reversebeacon.net:7000 (CW/RTTY/PSK) e passa gli spot a on_spot(dict).
    Un nominativo spottato di nuovo sulla stessa banda e frequenza aggiorna lo spot esistente."""

    def __init__(self, cfg, dxcc, log, on_spot, on_update=None):
        self.cfg, self.dxcc, self.log, self.on_spot, self.on_update = cfg, dxcc, log, on_spot, on_update
        self.sock = None
        self.running = False
        self.seen = {}             # (call, banda) -> spot
        self.n_lines = self.n_spots = 0
        self.connected = False
        self._thread = None

    def start(self):
        if self.running:
            return
        self.running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self.running = False
        self.connected = False
        try:
            if self.sock:
                self.sock.close()
        except Exception:
            pass
        self.sock = None

    def _run(self):
        wait = 5
        while self.running:
            try:
                self._session()
                wait = 5
            except Exception as e:
                if self.running:
                    self.log(f"RBN: {e}")
            self.connected = False
            for _ in range(int(wait * 10)):
                if not self.running:
                    return
                time.sleep(0.1)
            wait = min(wait * 2, 60)

    def _session(self):
        host, port = self.cfg.rbn_host, int(self.cfg.rbn_port)
        s = socket.create_connection((host, port), timeout=15)
        self.sock = s
        s.settimeout(1.0)
        buf = b""
        logged = False
        t0 = time.time()
        self.log(f"RBN: connesso a {host}:{port}")
        while self.running:
            try:
                data = s.recv(4096)
            except socket.timeout:
                data = None
            except OSError:
                break
            if data == b"":
                break
            if data:
                buf += data.replace(b"\xff\xfb", b"").replace(b"\xff\xfd", b"")
            if not logged and (b"call" in buf.lower() or time.time() - t0 > 4):
                call = (self.cfg.my_call if self.cfg.my_call and self.cfg.my_call != "N0CALL" else "IU4JNR")
                s.sendall(call.encode() + b"\r\n")
                logged = True
                self.connected = True
                buf = b""
                continue
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                self.handle_line(line.decode("ascii", "ignore"))
            if len(buf) > 8192 and b"\n" not in buf:
                buf = b""
        self.log("RBN: connessione chiusa")

    def handle_line(self, line):
        self.n_lines += 1
        d = parse_line(line)
        if not d:
            return None
        now = time.time()
        fk = d["freq_khz"]
        band = wide_band_of(fk) or ""
        ent = self.dxcc.lookup(d["call"]) if self.dxcc else None
        sent = self.dxcc.lookup(d["spotter"]) if self.dxcc else None
        key = (d["call"], band)
        old = self.seen.get(key)
        if old and abs(old["freq_khz"] - fk) * 1000.0 < 500 and now - old["heard"] < 1800:
            old["heard"] = now
            if d["snr"] > old["snr"] or now - old["time"] > 300:
                old["snr"], old["spotter"] = d["snr"], d["spotter"]
                old["spotter_cont"] = sent.cont if sent else ""
            if d["kind"] in ("CQ", "TEST", "DX"):
                old["cq"] = True
            if self.on_update:
                self.on_update(old)
            return old
        sp = dict(call=d["call"], freq_khz=round(fk, 1), snr=d["snr"], mode=d["mode"], wpm=d["speed"], time=now,
                  heard=now, band=band, entity=ent.name if ent else "", cont=ent.cont if ent else "",
                  spotter=d["spotter"], spotter_cont=sent.cont if sent else "", src="RBN",
                  cq=d["kind"] in ("CQ", "TEST", "DX"), quality=100, status="")
        self.seen[key] = sp
        if len(self.seen) > 5000:
            for k in [k for k, v in self.seen.items() if now - v["heard"] > 1800]:
                del self.seen[k]
        self.n_spots += 1
        self.on_spot(sp)
        return sp
