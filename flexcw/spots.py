"""Riconoscimento nominativi, gestione spot e server cluster telnet locale."""
import re
import socket
import threading
import time

CALL_RE = re.compile(
    r"^(?:[A-Z0-9]{1,3}/)?(?:[A-Z]{1,2}|[0-9][A-Z]|[A-Z][0-9])[0-9][A-Z]{1,4}(?:/[A-Z0-9]{1,4})?$")
CONTEXT = {"CQ", "DE", "TEST", "QRZ"}


class SpotManager:
    def __init__(self, cfg, emit):
        self.cfg = cfg
        self.emit = emit
        self.seen = {}          # call -> (freq_khz, time)

    def on_word(self, ch, word):
        w = word.strip(".,?=")
        if len(w) < 4 or not CALL_RE.match(w):
            return
        ctx = any(x in CONTEXT for x in ch.words[-4:-1])
        ch.votes[w] = ch.votes.get(w, 0) + 1 + (1 if ctx else 0)
        if ch.votes[w] < 2 or ch.dec is None or ch.dec.good < 0.55:
            return
        if ch.snr < self.cfg.min_spot_snr:
            return
        fk = ch.freq / 1000.0
        now = time.time()
        prev = self.seen.get(w)
        if prev and abs(prev[0] - fk) < 1.0 and now - prev[1] < 600:
            return
        self.seen[w] = (fk, now)
        ch.call = w
        self.emit(dict(call=w, freq_khz=round(fk, 1), snr=int(round(ch.snr)),
                       wpm=int(round(ch.wpm)), time=now, context=ch.text[-30:].strip()))


class ClusterServer:
    """Server telnet in stile DX cluster: collegare N1MM, DXLab, Logger32, ecc. a localhost:porta."""

    def __init__(self, port, mycall, log):
        self.port, self.mycall, self.log = port, mycall, log
        self.clients = []
        self.lock = threading.Lock()
        self.srv = None

    def start(self):
        self.srv = socket.socket()
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind(("0.0.0.0", self.port))
        self.srv.listen(5)
        threading.Thread(target=self._accept, daemon=True).start()
        self.log(f"Cluster telnet in ascolto sulla porta {self.port}")

    def stop(self):
        try:
            self.srv.close()
        except Exception:
            pass
        with self.lock:
            for c in self.clients:
                try:
                    c.close()
                except Exception:
                    pass
            self.clients = []

    def _accept(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            threading.Thread(target=self._client, args=(c,), daemon=True).start()

    def _client(self, c):
        try:
            c.sendall(b"Flex CW Skimmer cluster\r\nlogin: ")
            f = c.makefile("rb")
            call = f.readline().decode(errors="ignore").strip() or "USER"
            c.sendall(f"Hello {call}, benvenuto.\r\n{self.mycall} de FLEXCW >\r\n".encode())
            with self.lock:
                self.clients.append(c)
            while f.readline():
                pass
        except Exception:
            pass
        finally:
            with self.lock:
                if c in self.clients:
                    self.clients.remove(c)
            try:
                c.close()
            except Exception:
                pass

    def broadcast(self, sp):
        utc = time.strftime("%H%M", time.gmtime(sp["time"]))
        spotter = (self.mycall + "-#:")
        line = (f"DX de {spotter:<12}{sp['freq_khz']:>9.1f}  {sp['call']:<12} CW    "
                f"{sp['snr']:>2} dB {sp['wpm']:>2} WPM CQ      {utc}Z\r\n").encode()
        with self.lock:
            for c in list(self.clients):
                try:
                    c.sendall(line)
                except Exception:
                    self.clients.remove(c)
