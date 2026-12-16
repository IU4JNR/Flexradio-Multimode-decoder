"""Client SmartSDR API (TCP 4992) + ricevitore VITA-49 per stream DAX IQ (UDP)."""
import socket
import threading
import time
import numpy as np
from .vita import parse as vparse

API_PORT = 4992


def parse_discovery(data):
    p = vparse(data)
    payload = bytes(p[4]) if p else data
    txt = payload.decode("latin1", "ignore").strip("\x00 \r\n")
    kv = dict(t.split("=", 1) for t in txt.split() if "=" in t)
    return kv if ("model" in kv or "ip" in kv) else None


def discover(timeout=3.0):
    radios = {}
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.bind(("", API_PORT))
        s.settimeout(0.5)
    except OSError:
        s.close()
        return []
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            data, addr = s.recvfrom(4096)
        except socket.timeout:
            continue
        except OSError:
            break
        info = parse_discovery(data)
        if info:
            radios[info.get("ip", addr[0])] = info
    s.close()
    return list(radios.values())


def _kv(tokens):
    return dict(t.split("=", 1) for t in tokens if "=" in t)


class FlexRadio:
    def __init__(self, ip, log=print):
        self.ip, self.log = ip, log
        self.sock = None
        self.seq = 0
        self.handle = None
        self.version = "?"
        self.local_ip = None
        self.pans = {}              # "0x40000000" -> dict
        self.streams = {}           # "0x20000000" -> dict (status stream)
        self.slices = {}            # "0" -> dict (status slice)
        self.on_slice = None        # callback()
        self.on_pan = None          # callback(pan_id, dict)
        self._pending = {}
        self._lock = threading.Lock()
        self.alive = False

    def connect(self, timeout=5.0):
        self.sock = socket.create_connection((self.ip, API_PORT), timeout)
        self.sock.settimeout(None)
        self.local_ip = self.sock.getsockname()[0]
        self.alive = True
        threading.Thread(target=self._reader, daemon=True).start()
        t0 = time.time()
        while self.handle is None and time.time() - t0 < timeout:
            time.sleep(0.05)
        if self.handle is None:
            raise ConnectionError("La radio non ha risposto (nessun handle)")

    def close(self):
        self.alive = False
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass

    def send(self, cmd):
        ev = [threading.Event(), None, None]
        with self._lock:
            self.seq += 1
            seq = self.seq
            self._pending[seq] = ev
        self.sock.sendall(f"C{seq}|{cmd}\n".encode())
        return ev

    def command(self, cmd, timeout=5.0):
        ev = self.send(cmd)
        if not ev[0].wait(timeout):
            raise TimeoutError(f"Timeout comando: {cmd}")
        return ev[1], ev[2]

    # ------------------------------------------------------------------
    def _reader(self):
        buf = b""
        while self.alive:
            try:
                d = self.sock.recv(8192)
            except OSError:
                break
            if not d:
                break
            buf += d
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                try:
                    self._line(line.decode("utf-8", "ignore").strip())
                except Exception as e:
                    self.log(f"Errore parsing API: {e}")
        if self.alive:
            self.log("Connessione alla radio persa")
        self.alive = False

    def _line(self, s):
        if not s:
            return
        k, rest = s[0], s[1:]
        if k == "V":
            self.version = rest
        elif k == "H":
            self.handle = rest
        elif k == "R":
            p = rest.split("|", 2)
            ev = self._pending.pop(int(p[0]), None)
            if ev:
                ev[1] = int(p[1], 16) if len(p) > 1 and p[1] else 0
                ev[2] = p[2] if len(p) > 2 else ""
                ev[0].set()
        elif k == "S":
            self._status(rest.partition("|")[2])
        elif k == "M":
            self.log("Radio: " + rest.partition("|")[2])

    def _status(self, body):
        if body.startswith("slice "):
            tok = body[6:].split()
            if tok:
                if "removed" in tok:
                    self.slices.pop(tok[0], None)
                else:
                    self.slices.setdefault(tok[0], {}).update(_kv(tok[1:]))
                if self.on_slice:
                    self.on_slice()
            return
        if body.startswith("stream "):
            tok = body[7:].split()
            if tok:
                if "removed" in tok:
                    self.streams.pop(tok[0], None)
                else:
                    self.streams.setdefault(tok[0], {}).update(_kv(tok[1:]))
            return
        if not body.startswith("display pan "):
            return
        tok = body[12:].split()
        if not tok:
            return
        pid = tok[0]
        if "removed" in tok:
            self.pans.pop(pid, None)
            return
        d = self.pans.setdefault(pid, {})
        d.update(_kv(tok[1:]))
        if self.on_pan:
            self.on_pan(pid, d)


class IQReceiver:
    """Riceve pacchetti VITA-49 DAX IQ (float32 big-endian, I/Q interleaved)."""

    def __init__(self, on_samples, port=0, warmup=3.0, endian="auto"):
        self.on_samples = on_samples
        self._auto = endian not in ("be", "le")
        self.fmt = None if self._auto else endian               # ordine byte dei float
        self.warmup = warmup            # secondi iniziali scartati (transitorio all'avvio dello stream)
        self.t_start = time.time()
        self.cc_lock = None             # class code del flusso stabile
        self.on_restart = None          # callback: il tipo di flusso e' cambiato (es. altro rate)
        self._cc_prev = None
        self._cc_run = 0
        self.warm_dropped = 0
        self.wrong_cc = 0
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
        self.sock.bind(("0.0.0.0", port))
        self.sock.settimeout(0.5)
        self.port = self.sock.getsockname()[1]
        self.stream_id = None
        self.pkts = 0
        self.lost = 0
        self.unmatched = 0
        self.seen = {}              # stream id -> pacchetti (anche quelli scartati)
        self.first = None           # dettagli del primo pacchetto (diagnostica)
        self.tot = 0                # float ricevuti
        self.nz = 0                 # float diversi da zero
        self.bad = 0                # float non finiti
        self.sumsq = 0.0
        self.maxabs = 0.0
        self._last = None
        self._run = False

    @staticmethod
    def _pick(payload):
        """Sceglie big/little-endian: quella che da' valori finiti e di ampiezza sensata."""
        n = len(payload) // 4
        if n <= 0:
            return None
        b = bytes(payload[:n * 4])
        with np.errstate(all="ignore"):
            be = np.frombuffer(b, dtype=">f4").astype(np.float64)
            le = np.frombuffer(b, dtype="<f4").astype(np.float64)

        def rms(a):
            return float(np.sqrt(np.mean(a * a))) if np.all(np.isfinite(a)) else None

        rb, rl = rms(be), rms(le)
        ok = lambda r: r is not None and 1e-9 < r < 1e9
        if not ok(rb) and not ok(rl):
            return None                      # silenzio o dati non decidibili: riprova col pacchetto dopo
        if ok(rl) and not ok(rb):
            return "le"
        return "be"

    def start(self):
        self._run = True
        self.t_start = time.time()
        threading.Thread(target=self._loop, daemon=True).start()

    def stop(self):
        self._run = False
        try:
            self.sock.close()
        except Exception:
            pass

    def _loop(self):
        while self._run:
            try:
                data = self.sock.recv(65535)
            except socket.timeout:
                continue
            except OSError:
                return
            r = vparse(data)
            if not r:
                continue
            ptype, sid, cc, cnt, payload = r
            if self.stream_id is not None and sid != self.stream_id:
                self.unmatched += 1
                self.seen[sid] = self.seen.get(sid, 0) + 1
                continue
            if time.time() - self.t_start < self.warmup:
                self.warm_dropped += 1
                self._last = None
                continue
            if cc is not None:
                # accetta solo dopo 20 pacchetti consecutivi con la stessa classe (stabile)
                if cc != self._cc_prev:
                    self._cc_prev = cc
                    self._cc_run = 0
                self._cc_run += 1
                if self._cc_run < 20:
                    self.wrong_cc += 1
                    self._last = None
                    continue
                if cc != self.cc_lock:
                    if self.cc_lock is not None and self.on_restart:
                        self.on_restart()
                    self.cc_lock = cc
                    if self._auto:
                        self.fmt = None         # nuovo tipo di flusso: ridecidi il formato
            self.pkts += 1
            if self._last is not None and cnt != (self._last + 1) & 0xF:
                self.lost += (cnt - self._last - 1) & 0xF
            self._last = cnt
            n = len(payload) // 8 * 2
            if n <= 0:
                continue
            if self.fmt is None:
                self.fmt = self._pick(payload)
            dt = "<f4" if self.fmt == "le" else ">f4"
            arr = np.frombuffer(payload, dtype=dt, count=n).astype("<f4")
            with np.errstate(all="ignore"):
                fin = np.isfinite(arr)
            self.tot += arr.size
            self.nz += int(np.count_nonzero(arr))
            self.bad += int(arr.size - np.count_nonzero(fin))
            if fin.all():
                a64 = arr.astype(np.float64)
                self.sumsq += float(np.dot(a64, a64))
                self.maxabs = max(self.maxabs, float(np.abs(a64).max()))
            if self.first is None:
                self.first = dict(
                    ptype=ptype, cc=cc, plen=len(payload), total=len(data),
                    head=bytes(data[:32]).hex(),
                    be=[float(x) for x in arr[:6]],
                    le=[float(x) for x in np.frombuffer(bytes(payload), dtype="<f4", count=6)])
            self.on_samples(arr.view(np.complex64))
