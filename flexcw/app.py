"""Controller: collega radio -> motore DSP -> spot (radio, cluster telnet, GUI)."""
import threading
import time
from .flexapi import FlexRadio, IQReceiver
from .dsp import SkimmerEngine
from .spots import SpotManager, ClusterServer

# centro (MHz) della finestra CW/digitale di ogni banda (coperta da 192 kHz di IQ)
BANDS = {
    "160m": 1.820, "80m": 3.550, "40m": 7.050, "30m": 10.125, "20m": 14.050,
    "17m": 18.089, "15m": 21.075, "12m": 24.910, "10m": 28.075,
}


class Controller:
    def __init__(self, cfg, log, on_spot):
        self.cfg, self.log, self.on_spot = cfg, log, on_spot
        self.radio = self.rx = self.engine = self.cluster = None
        self.pan_id = None
        self.stream_id = None
        self.spots = SpotManager(cfg, self._spot)
        self.n_spots = 0
        self.warmup = 3.0

    @property
    def connected(self):
        return bool(self.radio and self.radio.alive)

    # ------------------------------------------------------------------
    def connect(self, ip):
        cfg, log = self.cfg, self.log
        self.disconnect()
        radio = FlexRadio(ip, log)
        radio.on_pan = self._on_pan
        radio.connect()
        self.radio = radio
        log(f"Connesso a {ip} (SmartSDR API v{radio.version})")
        radio.command("client program FlexCWSkimmer")
        radio.command("sub pan all")
        self._wait_pans(3.0)
        if not radio.pans:
            log("Nessun panadapter: provo a crearne uno")
            try:
                radio.command("display panafall create x=800 y=400")
            except Exception as e:
                log(f"Creazione panadapter fallita: {e}")
            self._wait_pans(3.0)
        if not radio.pans:
            raise RuntimeError("Nessun panadapter disponibile: aprine uno in SmartSDR")
        pid = cfg.pan_id if cfg.pan_id in radio.pans else sorted(radio.pans)[0]
        self.pan_id = pid
        pan = radio.pans[pid]
        center = float(pan.get("center", "14.05")) * 1e6
        fs = int(cfg.rate)

        self.engine = SkimmerEngine(fs, center, cfg, self.spots.on_word)
        self.engine.start()
        rx = IQReceiver(self._on_iq, warmup=self.warmup, endian=cfg.iq_endian)
        rx.on_restart = lambda: self.engine and self.engine.flush()
        rx.start()
        self.rx = rx
        ch, port, lip = cfg.iq_channel, rx.port, radio.local_ip
        self._cmd("sub dax_iq all")
        self._cmd(f"client udpport {port}")
        sid, created = None, False
        for v in (f"stream create type=dax_iq daxiq_channel={ch} pan={pid} ip={lip} port={port}",
                  f"stream create type=dax_iq daxiq_channel={ch} ip={lip} port={port}",
                  f"stream create type=dax_iq daxiq_channel={ch}"):
            st, msg = self._cmd(v)
            if st != 0:
                continue
            created = True
            sid = self._parse_sid(msg) or self._wait_stream(ch, 2.5)
            break
        if not created:
            raise RuntimeError("Creazione stream DAX IQ rifiutata dalla radio (vedi log)")
        if sid is None:
            log("ID dello stream non comunicato dalla radio: accetto qualsiasi pacchetto IQ")
        self.stream_id = sid
        rx.stream_id = sid
        # associa il canale DAX IQ al panadapter e imposta la velocita' (kHz)
        self._cmd(f"display pan set {pid} daxiq_channel={ch}")
        ok = False
        if sid is not None:
            st, _ = self._cmd(f"stream set 0x{sid:X} daxiq_rate={fs // 1000}")
            ok = st == 0
        if not ok:
            self._cmd(f"dax iq set {ch} pan={pid} rate={fs}")
        sidtxt = f"0x{sid:X}" if sid is not None else "?"
        log(f"Stream DAX IQ {sidtxt}: pan {pid}, {fs} Hz, centro {center/1e6:.4f} MHz")
        threading.Timer(6.0, self._watchdog_iq).start()
        threading.Timer(15.0, self._watchdog_iq, args=(False,)).start()
        threading.Timer(20.0, self._watchdog_dsp).start()
        if cfg.telnet_port:
            try:
                self.cluster = ClusterServer(cfg.telnet_port, cfg.my_call, log)
                self.cluster.start()
            except OSError as e:
                log(f"Cluster telnet non avviato: {e}")

    @staticmethod
    def _parse_sid(msg):
        try:
            return int(msg.strip().split()[0], 16) if msg and msg.strip() else None
        except ValueError:
            return None

    def _wait_stream(self, ch, timeout):
        """Se la risposta non contiene l'ID, lo ricava dal messaggio di stato dello stream."""
        t0 = time.time()
        while time.time() - t0 < timeout and self.radio:
            for sid, d in list(self.radio.streams.items()):
                if d.get("type") == "dax_iq" and d.get("daxiq_channel") == str(ch):
                    try:
                        return int(sid, 16)
                    except ValueError:
                        pass
            time.sleep(0.1)
        return None

    def _watchdog_iq(self, first=True):
        rx = self.rx
        if not rx or not self.connected:
            return
        if rx.pkts > 0:
            rms = (rx.sumsq / rx.tot) ** 0.5 if rx.tot else 0.0
            nzp = 100.0 * rx.nz / rx.tot if rx.tot else 0.0
            self.log(f"Diagnostica: flusso IQ: {rx.pkts} pacchetti ({rx.lost} persi), "
                     f"campioni non nulli {nzp:.1f}%, RMS {rms:.3g}, max {rx.maxabs:.3g}, "
                     f"non finiti {rx.bad}; scartati: {rx.warm_dropped} all'avvio, {rx.wrong_cc} di altro tipo; "
                     f"class 0x{(rx.cc_lock or 0):04X}; formato float {({'be': 'big-endian', 'le': 'little-endian'}).get(rx.fmt, 'non ancora deciso')}")
            f = rx.first
            if first and f:
                self.log(f"Diagnostica: primo pacchetto: tipo {f['ptype']}, class 0x{(f['cc'] or 0):04X}, "
                         f"{f['total']} byte (payload {f['plen']} = {f['plen'] // 8} campioni IQ)")
                self.log("Diagnostica: header " + f["head"])
                self.log("Diagnostica: primi valori big-endian " +
                         " ".join(f"{v:.3g}" for v in f["be"]))
                self.log("Diagnostica: primi valori little-endian " +
                         " ".join(f"{v:.3g}" for v in f["le"]))
        elif rx.unmatched:
            self.log(f"Diagnostica: arrivano pacchetti con ID stream diverso da quello atteso: "
                     f"{', '.join('0x%X' % k for k in rx.seen)}. Riconnetti per riprovare.")
        else:
            self.log("Diagnostica: NESSUN pacchetto IQ ricevuto. Controlla il firewall di "
                     "Windows (UDP in ingresso per FlexCWSkimmer.exe), che DAX IQ sia abilitato "
                     "e che PC e radio siano sulla stessa rete.")

    def _watchdog_dsp(self):
        eng = self.engine
        if not eng or not self.connected:
            return
        d = eng.debug()
        if d is None or d.get("peak_db") is None:
            self.log("Diagnostica: il motore non ha ancora elaborato campioni")
            return
        self.log(f"Diagnostica: blocchi elaborati {d['blocks']}, canali CW {d['channels']}, "
                 f"picco {d['peak_db']:.0f} dB sul rumore")

    def _cmd(self, cmd):
        try:
            st, msg = self.radio.command(cmd)
        except Exception as e:
            self.log(f"[{cmd}] -> {e}")
            return -1, ""
        self.log(f"[{cmd}] -> {st:08X} {msg}")
        return st, msg

    def _wait_pans(self, t):
        t0 = time.time()
        while not self.radio.pans and time.time() - t0 < t:
            time.sleep(0.1)

    def disconnect(self):
        if self.radio and self.radio.alive and self.stream_id:
            try:
                self.radio.command(f"stream remove 0x{self.stream_id:X}", timeout=2)
            except Exception:
                pass
        for o in (self.rx, self.engine, self.cluster, self.radio):
            try:
                if o:
                    (o.close if o is self.radio else o.stop)()
            except Exception:
                pass
        self.radio = self.rx = self.engine = self.cluster = None
        self.stream_id = None

    # ------------------------------------------------------------------
    def _on_iq(self, iq):
        if self.engine:
            self.engine.feed(iq)

    def _on_pan(self, pid, d):
        if pid == self.pan_id and self.engine and "center" in d:
            try:
                self.engine.set_center(float(d["center"]) * 1e6)
            except ValueError:
                pass

    def go_band(self, name):
        if not self.connected or name not in BANDS:
            return
        bw = self.cfg.rate / 1e6
        for kind in ("pan", "panafall"):
            st, _ = self._cmd(f"display {kind} set {self.pan_id} center={BANDS[name]:.6f} bandwidth={bw:.6f}")
            if st == 0:
                return

    def _spot(self, sp):
        self.n_spots += 1
        self.on_spot(sp)
        if self.cluster:
            self.cluster.broadcast(sp)
        if self.cfg.spot_to_radio and self.connected:
            f = lambda s: s.replace(" ", "\x7f")
            try:
                self.radio.send(
                    f"spot add rx_freq={sp['freq_khz']/1000:.6f} callsign={sp['call']} mode=CW "
                    f"source=FlexCWSkimmer spotter_callsign={f(self.cfg.my_call)} "
                    f"comment={f('%d dB %d WPM' % (sp['snr'], sp['wpm']))} "
                    f"timestamp={int(sp['time'])} lifetime_seconds={self.cfg.spot_lifetime}")
            except Exception as e:
                self.log(f"Invio spot fallito: {e}")

    def stats(self):
        r = self.rx
        return dict(pkts=r.pkts if r else 0, lost=r.lost if r else 0, spots=self.n_spots)
