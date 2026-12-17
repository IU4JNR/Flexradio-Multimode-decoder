"""Sorgente SDRconnect (SDRplay): IQ e controllo tramite la WebSocket API (porta 5454).

Protocollo (SDRconnect WebSocket API): messaggi JSON {event_type, property, value, device};
dati binari: tipo (uint16 little-endian) + IQ int16 little-endian intercalati (tipo 2 = dispositivo primario).
"""
import json
import threading
import time

import numpy as np

from .app import Controller
from .bands import active_plan, band_of, pan_center_for
from .dsp import SkimmerEngine
from .spots import ClusterServer
from .wsclient import WsClient, WsError

DEFAULT_PORT = 5454
TARGET_FS = 192000.0


def parse_target(text):
    t = (text or "").strip() or "127.0.0.1"
    t = t.replace("ws://", "").split("/")[0]
    host, _, port = t.partition(":")
    return host or "127.0.0.1", int(port) if port.isdigit() else DEFAULT_PORT


class Decimator:
    """Decimazione intera a media mobile (boxcar) di un flusso complesso continuo."""

    def __init__(self, d):
        self.d = max(1, int(d))
        self.carry = np.zeros(0, np.complex64)

    def feed(self, x):
        if self.d == 1:
            return x
        if len(self.carry):
            x = np.concatenate([self.carry, x])
        m = (len(x) // self.d) * self.d
        self.carry = x[m:]
        if m == 0:
            return np.zeros(0, np.complex64)
        return x[:m].reshape(-1, self.d).mean(axis=1).astype(np.complex64)


class SdrConnectController(Controller):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.ws = None
        self.props = {}
        self.pkts = 0
        self.dec = None
        self.rate_in = 0.0
        self._m0 = None
        self._mn = 0
        self._stop = False
        self.wait_s = 3.0

    @property
    def connected(self):
        return bool(self.ws and self.ws.alive)

    # ------------------------------------------------------------------ connessione
    def connect(self, target):
        cfg, log = self.cfg, self.log
        self.disconnect()
        host, port = parse_target(target)
        ws = WsClient(host, port, "/?application=FlexCWSkimmer")
        try:
            ws.connect()
        except Exception:
            ws = WsClient(host, port, "/")           # alcune versioni non gradiscono la query
            ws.connect()
        self.ws = ws
        self._stop = False
        self.props, self.pkts, self.engine, self.dec = {}, 0, None, None
        self._m0, self._mn = None, 0
        log(f"Connesso a SDRconnect {host}:{port}")
        threading.Thread(target=self._reader, args=(ws,), daemon=True).start()
        for p in ("device_center_frequency", "device_vfo_frequency", "device_sample_rate", "api_version"):
            self._get(p)
        self._event("iq_stream_enable", "true")
        self._event("device_stream_enable", "true")
        threading.Thread(target=self._poll, args=(ws,), daemon=True).start()
        if cfg.telnet_port:
            try:
                self.cluster = ClusterServer(cfg.telnet_port, cfg.my_call, log)
                self.cluster.start()
            except OSError as e:
                log(f"Cluster telnet non avviato: {e}")
        threading.Timer(self.wait_s + 8.0, self._watchdog).start()

    def disconnect(self):
        if self.ws and self.ws.alive:
            try:
                self._event("iq_stream_enable", "false")
                time.sleep(0.25)          # lascia partire il frame prima della chiusura
            except Exception:
                pass
        self._stop = True
        for o in (self.engine, self.cluster, self.ws):
            try:
                if o:
                    (o.close if o is self.ws else o.stop)()
            except Exception:
                pass
        self.ws = self.engine = self.cluster = self.rx = self.radio = None

    # ------------------------------------------------------------------ messaggi
    def _send(self, d):
        ws = self.ws
        if ws is None or self._stop:
            return
        try:
            ws.send_text(json.dumps(d))
        except Exception as e:
            self.log(f"Invio a SDRconnect fallito: {e}")

    def _get(self, prop):
        self._send({"event_type": "get_property", "property": prop, "device": "primary", "value": ""})

    def _set(self, prop, value):
        self._send({"event_type": "set_property", "property": prop, "device": "primary", "value": str(value)})

    def _event(self, name, value):
        self._send({"event_type": name, "property": "", "value": value})

    def _reader(self, ws):
        try:
            while ws.alive and not self._stop:
                op, data = ws.recv()
                if op == 1:
                    self._on_text(data)
                elif op == 2:
                    self._on_binary(data)
        except (WsError, OSError) as e:
            if not self._stop:
                self.log(f"Connessione a SDRconnect chiusa: {e}")
        finally:
            ws.alive = False

    def _on_text(self, data):
        try:
            m = json.loads(data.decode("utf-8", "replace"))
        except ValueError:
            return
        if m.get("event_type") not in ("property_changed", "get_property_response"):
            return
        p, v = m.get("property"), m.get("value")
        if p is None or (m.get("device") not in (None, "primary")):
            return
        old = self.props.get(p)
        self.props[p] = v
        if old == v:
            return
        try:
            if p == "device_center_frequency":
                self._center_changed(float(v))
            elif p == "device_vfo_frequency":
                if self.cfg.decode_mode == "slice":
                    self.update_ranges()
            elif p == "device_sample_rate" and self.engine is not None \
                    and abs(float(v) - self.rate_in) > 0.02 * self.rate_in:
                self.log(f"SDRconnect: nuova frequenza di campionamento {float(v) / 1e6:.3f} MHz")
                self._restart_engine()
        except ValueError:
            pass

    def _center_changed(self, c):
        if self.engine is not None:
            if abs(c - self._pan_logged) > 500.0:
                self._pan_logged = c
                self.log(f"SDRconnect: centro {c / 1e6:.4f} MHz")
            self.engine.center_pending = c
            self.update_ranges()

    def _on_binary(self, data):
        if len(data) < 6 or data[0] | data[1] << 8 != 2:       # solo IQ del dispositivo primario
            return
        n = (len(data) - 2) // 4
        raw = np.frombuffer(data, "<i2", count=2 * n, offset=2).astype(np.float32) * (1.0 / 32768.0)
        iq = (raw[0::2] + 1j * raw[1::2]).astype(np.complex64)
        self.pkts += 1
        now = time.time()
        if self.engine is None:
            if self._m0 is None:
                self._m0, self._mn = now, 0
            self._mn += n
            if now - self._m0 >= self.wait_s:
                self._start_engine(self._mn / (now - self._m0))
            return
        out = self.dec.feed(iq)
        if len(out):
            self.engine.feed(out)

    # ------------------------------------------------------------------ motore
    def _start_engine(self, measured):
        nominal = 0.0
        try:
            nominal = float(self.props.get("device_sample_rate", 0))
        except ValueError:
            pass
        if nominal > 0 and abs(measured - nominal) < 0.08 * nominal:
            rate = nominal
        else:
            rate = round(measured / 1000.0) * 1000.0
            self.log(f"Frequenza IQ misurata {measured / 1e3:.1f} kHz (SDRconnect dichiara {nominal / 1e3:.1f} kHz)")
        self.rate_in = rate
        d = 1 if rate <= 250000 else int(round(rate / TARGET_FS))
        fs = int(round(rate / d))
        self.dec = Decimator(d)
        try:
            center = float(self.props.get("device_center_frequency"))
        except (TypeError, ValueError):
            center = 14_050_000.0
            self.log("Frequenza centrale non comunicata da SDRconnect: uso 14.050 MHz")
        self.engine = SkimmerEngine(fs, center, self.cfg, self.spots.on_word)
        self.engine.on_info = self.log
        self._pan_logged = center
        self.update_ranges()
        self.engine.start()
        self.log(f"Flusso IQ: {rate / 1e6:.3f} MHz, decimazione {d} -> {fs} Hz, centro {center / 1e6:.4f} MHz")

    def _restart_engine(self):
        eng, self.engine = self.engine, None
        if eng:
            eng.stop()
        self._m0, self._mn = None, 0

    def _poll(self, ws):
        while self.ws is ws and ws.alive:
            time.sleep(2.0)
            self._get("device_center_frequency")
            self._get("device_vfo_frequency")

    def _watchdog(self):
        if not self.connected:
            return
        if self.pkts == 0:
            self.log("Diagnostica: NESSUN dato IQ ricevuto da SDRconnect. Controlla che il dispositivo sia "
                     "avviato (Start) e che la WebSocket API sia attiva (SDRconnect 1.0.6 o successivo).")
        else:
            d = self.engine.debug() if self.engine else None
            self.log(f"Diagnostica: {self.pkts} messaggi IQ; "
                     + (f"blocchi {d['blocks']}, canali {d['channels']}" if d and d.get('peak_db') is not None
                        else "motore in avvio"))

    # ------------------------------------------------------------------ comandi
    def slice_freqs_hz(self):
        try:
            return [float(self.props["device_vfo_frequency"])]
        except (KeyError, TypeError, ValueError):
            return []

    def go_band(self, name):
        plan = active_plan(self.cfg)
        if not self.connected or name not in plan or not self.engine:
            return
        center = pan_center_for(name, plan, self.engine.fs)
        self._set("device_center_frequency", int(center))
        self._pan_logged = center
        self.engine.center_pending = center
        self.props["device_center_frequency"] = str(int(center))
        self.update_ranges()
        if self.cfg.band_moves_slice:
            lo, hi = plan[name]
            f = self.last_freq.get(name) or min(lo + 10.0, 0.5 * (lo + hi))
            self.tune(f)

    def tune(self, freq_khz):
        from .bands import in_plan
        if not self.connected:
            return False
        if not (in_plan(freq_khz, self.cfg.bandplan) or in_plan(freq_khz, self.cfg.bandplan_dig)):
            self.log(f"Sintonia rifiutata: {freq_khz:.1f} kHz e' fuori dal bandplan")
            return False
        b = band_of(freq_khz, self.cfg.bandplan) or band_of(freq_khz, self.cfg.bandplan_dig)
        if b:
            self.last_freq[b] = freq_khz
        hz = int(round(freq_khz * 1000))
        eng = self.engine
        if eng and abs(hz - eng.center) > 0.45 * eng.fs:              # fuori dalla banda vista: sposta anche il centro
            self._set("device_center_frequency", hz)
            self.props["device_center_frequency"] = str(hz)
            eng.center_pending = float(hz)
            self.update_ranges()
        self._set("device_vfo_frequency", hz)
        self.props["device_vfo_frequency"] = str(hz)
        return True

    # niente spot sul "panadapter" (SDRconnect non li accetta) ne' ritiro dalla radio
    def _radio_spot(self, sp):
        sp["_sent"] = sp["heard"]

    def clear_spots(self):
        self.spots.seen.clear()
        eng = self.engine
        if eng:
            with eng.lock:
                for ch in eng.channels.values():
                    ch.votes, ch.call, ch.ctx_calls = {}, "", set()

    def _unspot(self, sp, winner):
        self.log(f"Verifica call: {sp['call']} scartato, consolidato {winner}")
        if self.on_remove:
            self.on_remove(sp)

    def stats(self):
        return dict(pkts=self.pkts, lost=0, spots=self.n_spots)
