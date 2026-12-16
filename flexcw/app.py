"""Controller: collega radio -> motore DSP -> spot (radio, cluster telnet, GUI)."""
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
        rx = IQReceiver(self._on_iq)
        rx.start()
        self.rx = rx
        ch, port, lip = cfg.iq_channel, rx.port, radio.local_ip
        self._cmd(f"client udpport {port}")
        sid = None
        for v in (f"stream create type=dax_iq daxiq_channel={ch} pan={pid} ip={lip} port={port}",
                  f"stream create type=dax_iq daxiq_channel={ch} ip={lip} port={port}",
                  f"stream create type=dax_iq daxiq_channel={ch}"):
            st, msg = self._cmd(v)
            if st == 0 and msg:
                try:
                    sid = int(msg.strip(), 16)
                    break
                except ValueError:
                    pass
        if sid is None:
            raise RuntimeError("Creazione stream DAX IQ rifiutata dalla radio (vedi log)")
        self.stream_id = sid
        rx.stream_id = sid
        st, _ = self._cmd(f"dax iq set {ch} pan={pid} rate={fs}")
        log(f"Stream DAX IQ 0x{sid:X}: pan {pid}, {fs} Hz, centro {center/1e6:.4f} MHz")
        if cfg.telnet_port:
            try:
                self.cluster = ClusterServer(cfg.telnet_port, cfg.my_call, log)
                self.cluster.start()
            except OSError as e:
                log(f"Cluster telnet non avviato: {e}")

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
