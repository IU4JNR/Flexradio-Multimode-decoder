"""Riconoscimento nominativi, gestione spot e server cluster telnet locale."""
import re
import socket
import threading
import time

from .bands import band_of, eff_plan
from .logbook import WorkedDB
from .master import similar

CALL_RE = re.compile(
    r"^(?:[A-Z0-9]{1,3}/)?(?:[A-Z]{1,2}|[0-9][A-Z]|[A-Z][0-9])[0-9][A-Z]{1,4}(?:/[A-Z0-9]{1,4})?$")
CONTEXT = {"CQ", "DE", "TEST", "QRZ"}


class SpotManager:
    def __init__(self, cfg, emit, dxcc=None, worked=None, on_touch=None, master=None, on_remove=None):
        self.cfg = cfg
        self.emit = emit
        self.master = master
        self.on_remove = on_remove    # chiamata quando uno spot viene ritirato perche' un call simile vince
        self.cands = {}               # call -> {freq, count, last}: conteggio decodifiche per la verifica
        self.on_touch = on_touch    # chiamata quando un nominativo gia' spottato viene ricevuto di nuovo
        self.dxcc = dxcc
        self.worked = worked if worked is not None else WorkedDB(path=None)
        self.seen = {}          # call -> (freq_khz, time)
        self.rejected = {}      # motivo -> conteggio (diagnostica)

    def _rej(self, why):
        self.rejected[why] = self.rejected.get(why, 0) + 1

    NDB_RE = re.compile(r"^[A-Z0-9]{2,4}$")

    def _ndb(self, ch, w):
        """10-500 kHz (radiofari NDB, LF): identificativi di 2-4 caratteri; vengono spottati solo se ripetuti
        almeno 2 volte sullo stesso canale (un singolo gruppo isolato e' quasi sempre rumore)."""
        if not self.NDB_RE.match(w) or not any(c.isalpha() for c in w):
            return
        hits = getattr(ch, "ndb_hits", None)
        if hits is None:
            hits = ch.ndb_hits = {}
        hits[w] = hits.get(w, 0) + 1
        if len(hits) > 12:
            hits.pop(min(hits, key=hits.get))
        ch_hits = getattr(ch, "call_hits", None)                 # per l'etichetta sul panadapter
        if ch_hits is not None:
            ch_hits[w] = hits[w]
            if len(ch_hits) > 12:
                ch_hits.pop(min(ch_hits, key=ch_hits.get))
        if hits[w] < 2:
            return
        if ch.dec is None or ch.snr < self.cfg.min_spot_snr:
            self._rej("SNR basso")
            return
        fk = ch.freq / 1000.0
        now = time.time()
        fk = self._ndb_carrier(ch, w, fk, now)
        prev = self.seen.get(w)
        if prev and abs(prev[0] - fk) < 0.3 and now - prev[1]["heard"] < self.cfg.dupe_minutes * 60:
            prev[1]["heard"] = now
            if self.on_touch:
                self.on_touch(prev[1])
            return
        ch.call = w
        sp = dict(call=w, freq_khz=round(fk, 1), snr=int(round(ch.snr)), mode="NDB", cq=False,
                  wpm=int(round(ch.wpm)), time=now, context=ch.text[-30:].strip(),
                  quality=int(round(ch.dec.quality * 100)), band="LF", entity="", cont="", status="", heard=now)
        self.seen[w] = (fk, sp)
        self.emit(sp)

    NDB_SIDE_MIN, NDB_SIDE_MAX = 150.0, 3000.0       # distanza (Hz) tra le due bande laterali della nota (es. 263 e 265 kHz)

    def _ndb_carrier(self, ch, w, fk, now):
        """Un radiofaro con nota (MCW) compare con lo stesso identificativo sulle due bande laterali (es. 263 e 265 kHz):
        si presenta UN solo nominativo, alla frequenza della portante centrale (264 kHz), e le due laterali non
        vengono spottate. Ritorna la frequenza (kHz) da usare per lo spot."""
        if getattr(ch, "ndb_carrier", None):
            return ch.ndb_carrier / 1000.0
        dets = self.__dict__.setdefault("ndb_seen", {}).setdefault(w, [])
        dets[:] = [d for d in dets if now - d["t"] < 300.0 and d["ch"] is not ch]
        dets.append(dict(ch=ch, f=ch.freq, t=now))
        for d in dets[:-1]:
            if self.NDB_SIDE_MIN <= abs(d["f"] - ch.freq) <= self.NDB_SIDE_MAX:
                carrier = 0.5 * (d["f"] + ch.freq)
                ch.ndb_carrier = d["ch"].ndb_carrier = carrier
                for old in [self.seen.get(w)]:                    # ritira lo spot fatto su una banda laterale
                    if old and abs(old[0] * 1000.0 - d["f"]) < 300.0 or old and abs(old[0] * 1000.0 - ch.freq) < 300.0:
                        old[1]["removed"] = True
                        if self.on_remove:
                            self.on_remove(old[1], w)
                        self.seen.pop(w, None)
                return carrier / 1000.0
        return fk

    def on_word(self, ch, word):
        cfg = self.cfg
        w = word.strip(".,?=")
        if 10.0 <= ch.freq / 1000.0 <= 500.0 and getattr(ch, "mode", "CW") == "CW":
            self._ndb(ch, w.upper())
            if len(w) <= 4 or not CALL_RE.match(w):
                return
        if len(w) < 4 or not CALL_RE.match(w):
            return
        hits = getattr(ch, "call_hits", None)
        if hits is not None:                                      # conteggio delle decodifiche (anche fuori bandplan)
            hits[w] = hits.get(w, 0) + 1
            if len(hits) > 12:
                hits.pop(min(hits, key=hits.get))
        ctx = any(x in CONTEXT for x in ch.words[-4:-1])
        if any(x in ("CQ", "TEST", "QRZ") for x in ch.words[-4:-1]):
            ch.cq_calls = getattr(ch, "cq_calls", set()) | {w}      # chi chiama CQ/TEST/QRZ
        ch.votes[w] = ch.votes.get(w, 0) + 1 + (1 if ctx else 0)
        if ctx:
            ch.ctx_calls = getattr(ch, "ctx_calls", set()) | {w}
        if ch.votes[w] < cfg.min_votes:
            return
        if cfg.require_context and w not in getattr(ch, "ctx_calls", set()):
            self._rej("senza CQ/DE")
            return
        if ch.dec is None or ch.dec.quality < cfg.min_quality:
            self._rej("qualita' bassa")
            return
        if ch.snr < cfg.min_spot_snr:
            self._rej("SNR basso")
            return
        fk = ch.freq / 1000.0
        mode = getattr(ch, "mode_label", "CW")
        kind = "CW" if getattr(ch, "mode", "CW") == "CW" else "DIG"
        band = band_of(fk, eff_plan(cfg, cfg.bandplan if kind == "CW" else cfg.bandplan_dig))
        if band is None:
            self._rej("fuori bandplan")      # mai spot fuori dal bandplan
            return
        ent = self.dxcc.lookup(w) if self.dxcc else None
        if cfg.strict_prefix and self.dxcc and self.dxcc.full and ent is None:
            self._rej("prefisso sconosciuto")
            return
        now = time.time()
        m = self.master
        if m is not None and m.count and cfg.use_master:
            if w not in m:
                near = m.near(w)
                if cfg.master_correct and len(near) == 1:
                    w = near[0]                         # correzione con il database
                elif cfg.master_only:
                    self._rej("non nel master")
                    return
        if cfg.verify_similar and not self._verify(w, fk, now):
            return
        prev = self.seen.get(w)
        window = cfg.dupe_minutes * 60
        if cfg.spot_max_age > 0:
            window = min(window, cfg.spot_max_age * 60)     # dopo la scadenza lo spot puo' ricomparire
        if prev and abs(prev[0] - fk) * 1000.0 < cfg.dupe_hz and now - prev[1]["heard"] < window:
            if w in getattr(ch, "cq_calls", ()):
                prev[1]["cq"] = True
            prev[1]["heard"] = now          # la vita dello spot riparte dall'ultima decodifica
            if self.on_touch:
                self.on_touch(prev[1])
            return
        ch.call = w
        sp = dict(call=w, freq_khz=round(fk, 1), snr=int(round(ch.snr)), mode=mode,
                  cq=w in getattr(ch, "cq_calls", ()),
                       wpm=int(round(ch.wpm)), time=now, context=ch.text[-30:].strip(),
                       quality=int(round(ch.dec.quality * 100)), band=band, entity=ent.name if ent else "", cont=ent.cont if ent else "",
                       status=self.worked.status(ent, band) if ent else "", heard=now)
        self.seen[w] = (fk, sp)
        self.emit(sp)


    # ------------------------------------------------------------ verifica call
    def _score(self, call):
        """(presente nel master, ripetizioni): il master decide per primo, poi vince il piu' ripetuto."""
        e = self.cands[call]
        known = bool(self.master is not None and self.master.count and self.cfg.use_master and call in self.master)
        return (1 if known else 0, e["count"])

    def _verify(self, w, fk, now):
        """Tra call simili sulla stessa frequenza resta quello decodificato piu' volte (o presente nel
        master, che ha la precedenza); lo spot dell'altro viene ritirato. Ritorna False se w perde."""
        for c in [c for c, e in self.cands.items() if now - e["last"] > 600]:
            del self.cands[c]
        e = self.cands.get(w)
        if e is None or abs(e["freq"] - fk) > 0.5:
            e = self.cands[w] = dict(freq=fk, count=0, last=now)
        e["count"] += 1
        e["freq"], e["last"] = fk, now
        rivals = [c for c, o in self.cands.items()
                  if c != w and abs(o["freq"] - fk) * 1000.0 <= 150.0 and similar(c, w)]
        mine = self._score(w)
        for r in rivals:
            rs = self._score(r)
            if rs > mine or (rs == mine and r in self.seen):
                self._rej("call simile")
                return False
        for r in rivals:                          # w vince: ritira gli spot degli altri
            old = self.seen.pop(r, None)
            if old:
                old[1]["removed"] = True
                if self.on_remove:
                    self.on_remove(old[1], w)
        return True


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
            c.sendall(b"Flex Multimode Decoder cluster\r\nlogin: ")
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
        mode = sp.get("mode", "CW")
        unit = "WPM" if mode == "CW" else "BAUD"
        line = (f"DX de {spotter:<12}{sp['freq_khz']:>9.1f}  {sp['call']:<12} {mode.replace(' ', ''):<6}"
                f"{sp['snr']:>2} dB {sp['wpm']:>2} {unit} CQ      {utc}Z\r\n").encode()
        with self.lock:
            for c in list(self.clients):
                try:
                    c.sendall(line)
                except Exception:
                    self.clients.remove(c)
