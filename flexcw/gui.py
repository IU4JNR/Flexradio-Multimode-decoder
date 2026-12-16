"""Interfaccia grafica Tk per Flex CW Skimmer."""
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox

from . import __version__, APP_NAME
from .app import Controller, BANDS
from .config import Config
from .flexapi import discover

REFRESH_MS = 250


class SettingsDialog(tk.Toplevel):
    def __init__(self, parent, cfg):
        super().__init__(parent)
        self.title("Impostazioni")
        self.resizable(False, False)
        self.transient(parent)
        self.cfg = cfg
        self.vars = {}
        rows = [
            ("Nominativo (spotter)", "my_call", str),
            ("Sample rate DAX IQ (Hz)", "rate", int),
            ("Ordine byte float IQ", "iq_endian", str),
            ("Canale DAX IQ", "iq_channel", int),
            ("Soglia rilevamento (dB)", "detect_db", float),
            ("SNR minimo per lo spot (dB)", "min_spot_snr", float),
            ("Porta cluster telnet (0 = off)", "telnet_port", int),
            ("Durata spot sulla radio (s)", "spot_lifetime", int),
        ]
        f = ttk.Frame(self, padding=12)
        f.pack()
        for i, (label, key, typ) in enumerate(rows):
            ttk.Label(f, text=label).grid(row=i, column=0, sticky="w", pady=3)
            v = tk.StringVar(value=str(getattr(cfg, key)))
            if key == "rate":
                w = ttk.Combobox(f, textvariable=v, width=12, state="readonly",
                                 values=["24000", "48000", "96000", "192000"])
            elif key == "iq_endian":
                w = ttk.Combobox(f, textvariable=v, width=12, state="readonly",
                                 values=["auto", "be", "le"])
            else:
                w = ttk.Entry(f, textvariable=v, width=14)
            w.grid(row=i, column=1, padx=(10, 0))
            self.vars[key] = (v, typ)
        n = len(rows)
        self.inv = tk.BooleanVar(value=cfg.invert_iq)
        self.rad = tk.BooleanVar(value=cfg.spot_to_radio)
        ttk.Checkbutton(f, text="Inverti I/Q (se i segnali sono specchiati)",
                        variable=self.inv).grid(row=n, column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Checkbutton(f, text="Invia gli spot al panadapter della radio",
                        variable=self.rad).grid(row=n + 1, column=0, columnspan=2, sticky="w")
        b = ttk.Frame(f)
        b.grid(row=n + 2, column=0, columnspan=2, pady=(12, 0), sticky="e")
        ttk.Button(b, text="Annulla", command=self.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(b, text="Salva", command=self.save).pack(side="right")
        ttk.Label(f, text="Le modifiche a rate/canale/porta valgono alla prossima connessione.",
                  foreground="#666").grid(row=n + 3, column=0, columnspan=2, pady=(8, 0))
        self.grab_set()

    def save(self):
        try:
            for key, (v, typ) in self.vars.items():
                setattr(self.cfg, key, typ(v.get().strip()))
        except ValueError:
            messagebox.showerror(APP_NAME, "Valore non valido.", parent=self)
            return
        self.cfg.my_call = self.cfg.my_call.upper() or "N0CALL"
        self.cfg.invert_iq = self.inv.get()
        self.cfg.spot_to_radio = self.rad.get()
        self.cfg.save()
        self.destroy()


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_NAME} {__version__}")
        self.geometry("1180x760")
        self.minsize(900, 600)
        self.cfg = Config.load()
        self.q = queue.Queue()
        self.ctl = Controller(self.cfg, lambda m: self.q.put(("log", m)),
                              lambda s: self.q.put(("spot", s)))
        self._busy = False
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.after(REFRESH_MS, self._tick)
        self._set_status()

    # ------------------------------------------------------------------ UI
    def _build(self):
        top = ttk.Frame(self, padding=(8, 8, 8, 4))
        top.pack(fill="x")
        ttk.Label(top, text="Radio IP:").pack(side="left")
        self.ip = tk.StringVar(value=self.cfg.radio_ip)
        self.ip_cb = ttk.Combobox(top, textvariable=self.ip, width=18)
        self.ip_cb.pack(side="left", padx=(4, 4))
        ttk.Button(top, text="Cerca", command=self._discover).pack(side="left")
        self.btn = ttk.Button(top, text="Connetti", command=self._toggle)
        self.btn.pack(side="left", padx=8)
        ttk.Button(top, text="Impostazioni…", command=self._settings).pack(side="left")
        self.status = ttk.Label(top, text="")
        self.status.pack(side="right")

        bands = ttk.Frame(self, padding=(8, 0, 8, 4))
        bands.pack(fill="x")
        ttk.Label(bands, text="Banda:").pack(side="left", padx=(0, 6))
        for name in BANDS:
            ttk.Button(bands, text=name, width=5,
                       command=lambda n=name: self._band(n)).pack(side="left", padx=1)

        self.canvas = tk.Canvas(self, height=220, bg="#10151c", highlightthickness=0)
        self.canvas.pack(fill="x", padx=8, pady=4)

        pw = ttk.PanedWindow(self, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=8, pady=4)

        left = ttk.Labelframe(pw, text="Spot")
        cols = ("utc", "call", "freq", "snr", "wpm")
        self.spot_tv = ttk.Treeview(left, columns=cols, show="headings", height=10)
        for c, t, w in (("utc", "UTC", 60), ("call", "Nominativo", 110),
                        ("freq", "kHz", 90), ("snr", "dB", 50), ("wpm", "WPM", 50)):
            self.spot_tv.heading(c, text=t)
            self.spot_tv.column(c, width=w, anchor="center")
        self.spot_tv.pack(fill="both", expand=True)
        pw.add(left, weight=1)

        right = ttk.Labelframe(pw, text="Canali attivi")
        cols = ("freq", "call", "snr", "wpm", "text")
        self.ch_tv = ttk.Treeview(right, columns=cols, show="headings", height=10)
        for c, t, w in (("freq", "kHz", 85), ("call", "Call", 90), ("snr", "dB", 45),
                        ("wpm", "WPM", 45), ("text", "Testo decodificato", 360)):
            self.ch_tv.heading(c, text=t)
            self.ch_tv.column(c, width=w, anchor="w" if c == "text" else "center")
        self.ch_tv.pack(fill="both", expand=True)
        pw.add(right, weight=2)

        logf = ttk.Labelframe(self, text="Log")
        logf.pack(fill="x", padx=8, pady=(0, 8))
        self.log = tk.Text(logf, height=6, state="disabled", wrap="word")
        self.log.pack(fill="x")

    # ------------------------------------------------------------- azioni
    def _log(self, msg):
        self.log.configure(state="normal")
        self.log.insert("end", time.strftime("%H:%M:%S ") + msg + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _discover(self):
        self._log("Ricerca radio in rete (3 s)…")

        def work():
            r = discover(3.0)
            self.q.put(("radios", r))
        threading.Thread(target=work, daemon=True).start()

    def _toggle(self):
        if self._busy:
            return
        if self.ctl.connected:
            self.ctl.disconnect()
            self._log("Disconnesso")
            self._set_status()
            return
        ip = self.ip.get().strip().split(" ")[0]
        if not ip:
            messagebox.showinfo(APP_NAME, "Inserisci l'IP della radio o premi Cerca.")
            return
        self.cfg.radio_ip = ip
        self.cfg.save()
        self._busy = True
        self.btn.configure(state="disabled", text="Connessione…")

        def work():
            try:
                self.ctl.connect(ip)
                self.q.put(("connected", None))
            except Exception as e:
                self.ctl.disconnect()
                self.q.put(("error", str(e)))
        threading.Thread(target=work, daemon=True).start()

    def _band(self, name):
        if not self.ctl.connected:
            return
        threading.Thread(target=self.ctl.go_band, args=(name,), daemon=True).start()

    def _settings(self):
        SettingsDialog(self, self.cfg)

    def _close(self):
        try:
            self.ctl.disconnect()
        finally:
            self.cfg.save()
            self.destroy()

    def _set_status(self):
        if self.ctl.connected:
            s = self.ctl.stats()
            self.status.configure(
                text=f"Connesso · pacchetti {s['pkts']} (persi {s['lost']}) · spot {s['spots']}")
            self.btn.configure(text="Disconnetti", state="normal")
        else:
            self.status.configure(text="Non connesso")
            self.btn.configure(text="Connetti", state="normal")

    # ------------------------------------------------------------ refresh
    def _tick(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "log":
                    self._log(val)
                elif kind == "spot":
                    self._add_spot(val)
                elif kind == "radios":
                    items = [f"{r.get('ip', '?')}  {r.get('model', '')} {r.get('nickname', '')}".strip()
                             for r in val]
                    self.ip_cb["values"] = items
                    if items:
                        self.ip.set(items[0])
                    self._log(f"Trovate {len(items)} radio" if items else
                              "Nessuna radio trovata (inserisci l'IP a mano)")
                elif kind == "connected":
                    self._busy = False
                    self._set_status()
                elif kind == "error":
                    self._busy = False
                    self._set_status()
                    self._log("ERRORE: " + val)
                    messagebox.showerror(APP_NAME, val)
        except queue.Empty:
            pass
        if self.ctl.connected and self.ctl.engine:
            snap = self.ctl.engine.snapshot()
            if snap:
                self._draw(snap)
                self._fill_channels(snap)
            self._set_status()
        self.after(REFRESH_MS, self._tick)

    def _add_spot(self, sp):
        utc = time.strftime("%H:%M", time.gmtime(sp["time"]))
        self.spot_tv.insert("", 0, values=(utc, sp["call"], f"{sp['freq_khz']:.1f}",
                                           sp["snr"], sp["wpm"]))
        kids = self.spot_tv.get_children()
        for k in kids[300:]:
            self.spot_tv.delete(k)
        self._log(f"SPOT {sp['call']} {sp['freq_khz']:.1f} kHz {sp['snr']} dB {sp['wpm']} WPM")

    def _fill_channels(self, snap):
        self.ch_tv.delete(*self.ch_tv.get_children())
        for c in sorted(snap["channels"], key=lambda c: c["freq"]):
            self.ch_tv.insert("", "end", values=(f"{c['freq'] / 1000:.2f}", c["call"],
                                                 f"{c['snr']:.0f}", f"{c['wpm']:.0f}",
                                                 c["text"].strip()))

    def _draw(self, snap):
        cv = self.canvas
        cv.delete("all")
        w = max(cv.winfo_width(), 200)
        h = max(cv.winfo_height(), 100)
        spec = snap["spec"]
        n = len(spec)
        lo, hi = float(spec.min()), float(spec.max())
        lo = min(lo, hi - 20)
        rng = max(hi - lo, 1.0)
        pts = []
        for i in range(0, n, max(1, n // w)):
            x = i * w / n
            y = h - 16 - (spec[i] - lo) / rng * (h - 40)
            pts += [x, y]
        if len(pts) >= 4:
            cv.create_line(*pts, fill="#4cc2ff")
        fs, cen = snap["fs"], snap["center"]
        for c in snap["channels"]:
            x = (c["freq"] - cen) / fs * w + w / 2
            col = "#7CFC00" if c["call"] else "#ffb347"
            cv.create_line(x, 14, x, h - 16, fill=col)
            cv.create_text(x, 8, text=c["call"] or f"{c['freq'] / 1000:.1f}", fill=col,
                           font=("Segoe UI", 7))
        step = 20000 if fs >= 96000 else 5000
        f = int((cen - fs / 2) // step * step) + step
        while f < cen + fs / 2:
            x = (f - cen) / fs * w + w / 2
            cv.create_line(x, h - 16, x, h - 12, fill="#8899aa")
            cv.create_text(x, h - 5, text=f"{f / 1000:.0f}", fill="#8899aa", font=("Segoe UI", 7))
            f += step


def main():
    App().mainloop()
