"""Interfaccia Tk: tema scuro, spettro + waterfall, spot DX con filtri, sintonia con doppio clic."""
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import numpy as np

from . import __version__, APP_NAME
from .app import Controller
from .bands import (BAND_ORDER, MODES, MODE_LABELS, default_plan, clean_plan, describe_ranges)
from .config import Config
from .dxcc import Dxcc
from .flexapi import discover
from .logbook import WorkedDB, export_csv, export_adif, NEW_DXCC, NEW_BAND, WORKED, STATUS_LABEL

REFRESH_MS = 200

# --- colori (tema scuro) ---
BG = "#10151c"
PANEL = "#171d26"
PANEL2 = "#1f2733"
FG = "#e6edf3"
MUTED = "#8b98a5"
ACCENT = "#4cc2ff"
GOOD = "#3fb950"
WARN = "#e3b341"
BAD = "#f85149"
LINE = "#2d3745"

FONT = ("Segoe UI", 10)
FONT_B = ("Segoe UI", 10, "bold")
FONT_S = ("Segoe UI", 8)
FONT_MONO = ("Consolas", 10)


def _make_lut():
    stops = [(0.0, (6, 8, 24)), (0.22, (18, 36, 130)), (0.45, (0, 160, 200)),
             (0.65, (70, 200, 90)), (0.82, (240, 220, 40)), (1.0, (255, 70, 40))]
    xs = np.linspace(0, 1, 256)
    lut = np.zeros((256, 3), np.uint8)
    for c in range(3):
        lut[:, c] = np.interp(xs, [s[0] for s in stops], [s[1][c] for s in stops])
    return lut


LUT = _make_lut()


def apply_theme(root):
    root.configure(bg=BG)
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except tk.TclError:
        pass
    st.configure(".", background=BG, foreground=FG, fieldbackground=PANEL2, font=FONT,
                 bordercolor=LINE, lightcolor=PANEL2, darkcolor=PANEL2, troughcolor=PANEL)
    st.configure("TFrame", background=BG)
    st.configure("Panel.TFrame", background=PANEL)
    st.configure("TLabel", background=BG, foreground=FG)
    st.configure("Muted.TLabel", foreground=MUTED)
    st.configure("Panel.TLabel", background=PANEL)
    st.configure("TButton", background=PANEL2, foreground=FG, padding=(10, 4), borderwidth=1)
    st.map("TButton", background=[("active", "#2b3748"), ("pressed", "#34455b")],
           foreground=[("disabled", MUTED)])
    st.configure("Accent.TButton", background="#1f6feb", foreground="white", font=FONT_B)
    st.map("Accent.TButton", background=[("active", "#388bfd"), ("pressed", "#1158c7")])
    st.configure("Band.TButton", padding=(7, 3), font=FONT)
    st.configure("BandOn.TButton", padding=(7, 3), font=FONT_B, background="#1f6feb", foreground="white")
    st.map("BandOn.TButton", background=[("active", "#388bfd")])
    st.configure("TCheckbutton", background=BG, foreground=FG, indicatorbackground=PANEL2,
                 indicatorforeground=FG, bordercolor=LINE)
    st.map("TCheckbutton", background=[("active", BG)], foreground=[("active", FG)],
           indicatorbackground=[("selected", "#1f6feb"), ("!selected", PANEL2)])
    st.configure("TRadiobutton", background=BG, foreground=FG, indicatorbackground=PANEL2,
                 indicatorforeground=FG, bordercolor=LINE)
    st.map("TRadiobutton", background=[("active", BG)],
           indicatorbackground=[("selected", "#1f6feb"), ("!selected", PANEL2)])
    st.configure("TEntry", fieldbackground=PANEL2, foreground=FG, insertcolor=FG)
    st.configure("TCombobox", fieldbackground=PANEL2, background=PANEL2, foreground=FG,
                 arrowcolor=FG, selectbackground=PANEL2, selectforeground=FG)
    st.map("TCombobox", fieldbackground=[("readonly", PANEL2)], foreground=[("readonly", FG)])
    st.configure("TSpinbox", fieldbackground=PANEL2, foreground=FG, arrowcolor=FG, background=PANEL2)
    st.configure("TNotebook", background=BG, borderwidth=0, bordercolor=BG, lightcolor=BG, darkcolor=BG)
    st.configure("TNotebook.Tab", background=PANEL, foreground=MUTED, padding=(14, 6), font=FONT,
                 bordercolor=BG, lightcolor=PANEL, darkcolor=PANEL)
    st.map("TNotebook.Tab", bordercolor=[("selected", BG)], lightcolor=[("selected", PANEL2)],
           darkcolor=[("selected", PANEL2)])
    st.map("TNotebook.Tab", background=[("selected", PANEL2)], foreground=[("selected", FG)])
    st.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=FG, rowheight=26,
                 borderwidth=0, font=FONT)
    st.map("Treeview", background=[("selected", "#1f4a7a")], foreground=[("selected", "white")])
    st.configure("Treeview.Heading", background=PANEL2, foreground=FG, font=FONT_B, relief="flat",
                 padding=(6, 4))
    st.map("Treeview.Heading", background=[("active", "#2b3748")])
    st.configure("TLabelframe", background=BG, bordercolor=LINE)
    st.configure("TLabelframe.Label", background=BG, foreground=MUTED)
    st.configure("TPanedwindow", background=BG)
    for sb in ("Vertical.TScrollbar", "Horizontal.TScrollbar"):
        st.configure(sb, background="#2b3748", troughcolor=PANEL, bordercolor=PANEL, arrowcolor=FG,
                     lightcolor="#2b3748", darkcolor="#2b3748", gripcount=0)
        st.map(sb, background=[("active", "#3a4a60")])
    root.option_add("*TCombobox*Listbox.background", PANEL2)
    root.option_add("*TCombobox*Listbox.foreground", FG)
    root.option_add("*TCombobox*Listbox.selectBackground", "#1f4a7a")


# ============================================================ spettro + waterfall
class SpectrumView(ttk.Frame):
    """Spettro e waterfall zoomati sulla finestra di decodifica (mai oltre il bandplan)."""

    SPEC_H = 150
    WF_H = 170

    def __init__(self, master, on_tune, on_motion):
        super().__init__(master)
        self.on_tune, self.on_motion = on_tune, on_motion
        self.spec = tk.Canvas(self, height=self.SPEC_H, bg="#0c1016", highlightthickness=0)
        self.wf = tk.Canvas(self, height=self.WF_H, bg="#000000", highlightthickness=0)
        self.spec.pack(fill="x")
        self.wf.pack(fill="x", pady=(1, 0))
        for cv in (self.spec, self.wf):
            cv.bind("<Double-Button-1>", self._dbl)
            cv.bind("<Motion>", self._motion)
        self.lo_db, self.hi_db = -110.0, -70.0
        self.key = None
        self.win = (0.0, 1.0)
        self.W = 1
        self.img = None
        self.photo = None
        self.mask = None
        self.idx = None
        self.msg = "Non connesso"

    # ------------------------------------------------------------------ util
    def _freq_at(self, x):
        lo, hi = self.win
        return lo + max(0.0, min(1.0, x / max(self.W, 1))) * (hi - lo)

    def _dbl(self, ev):
        if self.key:
            self.on_tune(self._freq_at(ev.x) / 1000.0)

    def _motion(self, ev):
        if self.key:
            self.on_motion(self._freq_at(ev.x) / 1000.0)

    def show_message(self, text):
        self.msg = text
        self.key = None
        for cv in (self.spec, self.wf):
            cv.delete("all")
        w = max(self.spec.winfo_width(), 300)
        self.spec.create_text(w / 2, self.SPEC_H / 2, text=text, fill=MUTED, font=("Segoe UI", 12))

    @staticmethod
    def _window(snap):
        c, fs = snap["center"], snap["fs"]
        rg = snap["ranges"]
        if rg:
            lo, hi = min(a for a, b in rg), max(b for a, b in rg)
            pad = max((hi - lo) * 0.02, 300.0)
            lo, hi = lo - pad, hi + pad
        else:
            lo, hi = c - fs * 0.46, c + fs * 0.46
        return max(lo, c - fs * 0.48), min(hi, c + fs * 0.48)

    def _cols(self, row):
        """Riduce la riga di spettro a una colonna per pixel mantenendo i picchi (max)."""
        return np.maximum.reduceat(row, self.idx)[:self.W]

    def _reset(self, snap, lo, hi, W):
        self.win, self.W = (lo, hi), W
        N, df, c = snap["N"], snap["df"], snap["center"]
        edges = lo + np.arange(W + 1) * (hi - lo) / W
        self.idx = np.clip(np.floor((edges - c) / df + N / 2).astype(np.int64), 0, N - 1)
        self.img = np.zeros((self.WF_H, W, 3), np.uint8)
        # colonne fuori dalle finestre di decodifica: attenuate
        rg = snap["ranges"]
        cols = lo + (np.arange(W) + 0.5) * (hi - lo) / W
        if rg is None:
            ok = np.ones(W, bool)
        else:
            ok = np.zeros(W, bool)
            for a, b in rg:
                ok |= (cols >= a) & (cols <= b)
        self.mask = np.where(ok, 1.0, 0.3).astype(np.float32)[None, :, None]
        self.ok_cols = ok

    # ----------------------------------------------------------------- draw
    def update(self, snap, rows):
        W = max(self.spec.winfo_width(), 300)
        lo, hi = self._window(snap)
        key = (round(lo), round(hi), W, snap["N"], round(snap["center"]),
               tuple(snap["ranges"] or ()))
        if key != self.key:
            self._reset(snap, lo, hi, W)
            self.key = key
        spec_cols = self._cols(snap["spec"])
        ok = self.ok_cols
        ref = spec_cols[ok] if ok.any() else spec_cols
        lo_t = float(np.percentile(ref, 8)) - 4.0
        hi_t = max(float(ref.max()) + 3.0, lo_t + 30.0)
        self.lo_db += 0.15 * (lo_t - self.lo_db)
        self.hi_db += 0.15 * (hi_t - self.hi_db)
        span = max(self.hi_db - self.lo_db, 10.0)

        for r in rows[-self.WF_H:]:
            col = self._cols(r)
            ix = np.clip((col - self.lo_db) / span, 0.0, 1.0)
            line = LUT[(ix * 255).astype(np.uint8)]
            self.img[1:] = self.img[:-1]
            self.img[0] = line
        if rows:
            shown = (self.img * self.mask).astype(np.uint8)
            ppm = b"P6 %d %d 255\n" % (W, self.WF_H) + shown.tobytes()
            self.photo = tk.PhotoImage(data=ppm, format="PPM")
            self.wf.delete("img")
            self.wf.create_image(0, 0, image=self.photo, anchor="nw", tags="img")
            self.wf.tag_lower("img")

        self._draw_spec(snap, spec_cols, lo, hi, W, span)

    def _x(self, f):
        lo, hi = self.win
        return (f - lo) / (hi - lo) * self.W

    def _draw_spec(self, snap, cols, lo, hi, W, span):
        cv, H = self.spec, self.SPEC_H
        cv.delete("all")
        top, bot = 30, H - 16
        # fasce fuori dalle finestre di decodifica
        ok = self.ok_cols
        x = 0
        while x < W:
            if not ok[x]:
                x2 = x
                while x2 < W and not ok[x2]:
                    x2 += 1
                cv.create_rectangle(x, top - 4, x2, bot, fill="#05070a", outline="")
                x = x2
            else:
                x += 1
        # griglia e scala delle frequenze
        sp_khz = (hi - lo) / 1000.0
        step = next((s for s in (0.5, 1, 2, 5, 10, 20, 50, 100) if sp_khz / s <= 11), 100)
        f = np.ceil(lo / 1000.0 / step) * step
        while f * 1000.0 < hi:
            x = self._x(f * 1000.0)
            cv.create_line(x, top - 4, x, bot, fill="#1b2330")
            cv.create_text(x, H - 7, text=f"{f:g}", fill=MUTED, font=FONT_S)
            f += step
        # spettro
        y = bot - (cols - self.lo_db) / span * (bot - top)
        y = np.clip(y, top - 4, bot)
        pts = np.empty(len(y) * 2, np.float64)
        pts[0::2] = np.arange(len(y)) + 0.5
        pts[1::2] = y
        cv.create_line(*pts.tolist(), fill=ACCENT, width=1)
        # marcatori dei canali
        chans = sorted(snap["channels"], key=lambda c: c["freq"])
        for i, c in enumerate(chans):
            if not (lo <= c["freq"] <= hi):
                continue
            x = self._x(c["freq"])
            col = GOOD if c["call"] else WARN
            cv.create_line(x, top - 2, x, bot, fill=col)
            label = c["call"] or f"{c['freq'] / 1000:.1f}"
            cv.create_text(x + 2, 4 + (i % 3) * 8, text=label, fill=col, font=FONT_S, anchor="nw")
            self.wf.delete(f"m{c['id']}")
            self.wf.create_line(x, 0, x, 8, fill=col, tags=f"m{c['id']}")
        if snap["ranges"] is not None and not snap["ranges"]:
            cv.create_text(W / 2, H / 2, text="Fuori bandplan: nessuna decodifica", fill=WARN,
                           font=("Segoe UI", 12))


# =============================================================== impostazioni
class SettingsDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app, self.cfg = app, app.cfg
        self.title("Impostazioni")
        self.configure(bg=BG)
        self.transient(app)
        self.resizable(False, False)
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=10, pady=(10, 4))
        self.v = {}
        self._tab_general(nb)
        self._tab_bandplan(nb)
        self._tab_filters(nb)
        self._tab_dxcc(nb)
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=10, pady=(4, 10))
        ttk.Button(bar, text="Annulla", command=self.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(bar, text="Salva", style="Accent.TButton", command=self.save).pack(side="right")
        self.update_idletasks()
        x = app.winfo_rootx() + max(0, (app.winfo_width() - self.winfo_reqwidth()) // 2)
        y = app.winfo_rooty() + 40
        self.geometry(f"+{x}+{y}")
        self.grab_set()

    # ---------------------------------------------------------------- schede
    def _row(self, parent, r, label, key, values=None, width=14, hint=None):
        ttk.Label(parent, text=label).grid(row=r, column=0, sticky="w", pady=4, padx=(0, 12))
        v = tk.StringVar(value=str(getattr(self.cfg, key)))
        if values:
            w = ttk.Combobox(parent, textvariable=v, width=width - 2, state="readonly", values=values)
        else:
            w = ttk.Entry(parent, textvariable=v, width=width)
        w.grid(row=r, column=1, sticky="w")
        if hint:
            ttk.Label(parent, text=hint, style="Muted.TLabel").grid(row=r, column=2, sticky="w", padx=8)
        self.v[key] = (v, type(getattr(self.cfg, key)))

    def _check(self, parent, r, label, key):
        v = tk.BooleanVar(value=bool(getattr(self.cfg, key)))
        ttk.Checkbutton(parent, text=label, variable=v).grid(row=r, column=0, columnspan=3,
                                                              sticky="w", pady=3)
        self.v[key] = (v, bool)

    def _tab_general(self, nb):
        f = ttk.Frame(nb, padding=14)
        nb.add(f, text="Generale")
        self._row(f, 0, "Nominativo (spotter)", "my_call")
        self._row(f, 1, "Sample rate DAX IQ (Hz)", "rate", ["24000", "48000", "96000", "192000"])
        self._row(f, 2, "Canale DAX IQ", "iq_channel", ["1", "2", "3", "4"])
        self._row(f, 3, "Ordine byte dei float IQ", "iq_endian", ["auto", "be", "le"])
        self._row(f, 4, "Soglia di rilevamento (dB)", "detect_db", hint="sul rumore")
        self._row(f, 5, "Porta cluster telnet", "telnet_port", hint="0 = disattivato")
        self._row(f, 6, "Durata spot sulla radio (s)", "spot_lifetime")
        self._check(f, 7, "Inverti I/Q (se i segnali sono specchiati)", "invert_iq")
        self._check(f, 8, "Invia gli spot al panadapter della radio", "spot_to_radio")
        self._check(f, 9, "Avviso sonoro per un nuovo Paese", "beep_new")
        ttk.Label(f, text="Rate, canale, endian e porta valgono alla prossima connessione.",
                  style="Muted.TLabel").grid(row=10, column=0, columnspan=3, sticky="w", pady=(10, 0))

    def _tab_bandplan(self, nb):
        f = ttk.Frame(nb, padding=14)
        nb.add(f, text="Bandplan e decodifica")
        ttk.Label(f, text="Cosa decodificare", font=FONT_B).grid(row=0, column=0, columnspan=6, sticky="w")
        self.mode = tk.StringVar(value=self.cfg.decode_mode)
        desc = {
            "bandplan": "Tutto il bandplan della banda (limiti qui sotto)",
            "segment": "Solo il segmento scelto per ogni banda (colonne 'Decodifica')",
            "slice": "Solo intorno agli slice aperti nella radio",
        }
        for i, m in enumerate(MODES):
            ttk.Radiobutton(f, text=f"{MODE_LABELS[m]}: {desc[m]}", variable=self.mode,
                            value=m).grid(row=1 + i, column=0, columnspan=6, sticky="w", pady=1)
        self.span = tk.StringVar(value=f"{self.cfg.slice_span:g}")
        ttk.Label(f, text="Ampiezza intorno allo slice (± kHz)").grid(row=4, column=0, columnspan=3,
                                                                        sticky="w", pady=(6, 8))
        ttk.Entry(f, textvariable=self.span, width=7).grid(row=4, column=3, sticky="w", pady=(6, 8))

        hdr = ["Banda", "Bandplan da", "a (kHz)", "", "Decodifica da", "a (kHz)"]
        for c, t in enumerate(hdr):
            ttk.Label(f, text=t, style="Muted.TLabel").grid(row=5, column=c, sticky="w", padx=4)
        self.plan_v, self.seg_v = {}, {}
        for r, band in enumerate(BAND_ORDER):
            lo, hi = self.cfg.bandplan[band]
            seg = self.cfg.segments.get(band)
            ttk.Label(f, text=band, font=FONT_B).grid(row=6 + r, column=0, sticky="w", padx=4, pady=2)
            a, b = tk.StringVar(value=f"{lo:g}"), tk.StringVar(value=f"{hi:g}")
            ttk.Entry(f, textvariable=a, width=9).grid(row=6 + r, column=1, padx=4)
            ttk.Entry(f, textvariable=b, width=9).grid(row=6 + r, column=2, padx=4)
            self.plan_v[band] = (a, b)
            c_, d_ = (tk.StringVar(value=f"{seg[0]:g}" if seg else ""),
                      tk.StringVar(value=f"{seg[1]:g}" if seg else ""))
            ttk.Entry(f, textvariable=c_, width=9).grid(row=6 + r, column=4, padx=4)
            ttk.Entry(f, textvariable=d_, width=9).grid(row=6 + r, column=5, padx=4)
            self.seg_v[band] = (c_, d_)
        ttk.Label(f, text="Il bandplan e' il limite massimo: nessuna modalita' decodifica fuori da esso.\n"
                          "'Decodifica' vuoto = tutto il bandplan; valori fuori dal bandplan vengono tagliati.",
                  style="Muted.TLabel", justify="left").grid(row=16, column=0, columnspan=6,
                                                             sticky="w", pady=(10, 4))
        ttk.Button(f, text="Ripristina bandplan predefinito", command=self._reset_plan).grid(
            row=17, column=0, columnspan=4, sticky="w", pady=(4, 0))

    def _reset_plan(self):
        for band, (lo, hi) in default_plan().items():
            self.plan_v[band][0].set(f"{lo:g}")
            self.plan_v[band][1].set(f"{hi:g}")

    def _tab_filters(self, nb):
        f = ttk.Frame(nb, padding=14)
        nb.add(f, text="Filtri spot")
        self._row(f, 0, "SNR minimo (dB)", "min_spot_snr")
        self._row(f, 1, "Qualita' minima del keying (0-1)", "min_quality", hint="piu' alto = meno falsi")
        self._row(f, 2, "Conferme del nominativo", "min_votes", hint="quante volte va decodificato")
        self._row(f, 3, "Blocco duplicati (minuti)", "dupe_minutes")
        self._row(f, 4, "Stessa frequenza entro (kHz)", "dupe_khz")
        self._check(f, 5, "Richiedi CQ / DE / TEST / QRZ prima del nominativo", "require_context")
        self._check(f, 6, "Scarta nominativi con prefisso sconosciuto (con cty.dat completo)", "strict_prefix")

    def _tab_dxcc(self, nb):
        f = ttk.Frame(nb, padding=14)
        nb.add(f, text="DXCC e log")
        self.dx_info = tk.StringVar()
        ttk.Label(f, textvariable=self.dx_info, justify="left").grid(row=0, column=0, columnspan=2,
                                                                      sticky="w", pady=(0, 10))
        ttk.Button(f, text="Scarica cty.dat", command=self.app.download_cty).grid(row=1, column=0, sticky="w", pady=3)
        ttk.Button(f, text="Carica cty.dat da file…", command=self.app.load_cty_file).grid(
            row=1, column=1, sticky="w", padx=8)
        ttk.Button(f, text="Importa log ADIF…", command=self.app.import_adif).grid(row=2, column=0, sticky="w", pady=3)
        ttk.Button(f, text="Azzera Paesi lavorati", command=self.app.clear_worked).grid(
            row=2, column=1, sticky="w", padx=8)
        ttk.Label(f, text="Con il log importato gli spot sono colorati: nuovo Paese, nuova banda, lavorato.\n"
                          "Senza log non si puo' sapere cosa e' nuovo e la colonna Stato resta vuota.",
                  style="Muted.TLabel", justify="left").grid(row=3, column=0, columnspan=2, sticky="w", pady=(12, 0))
        self.refresh_dxcc_info()

    def refresh_dxcc_info(self):
        d, w = self.app.dxcc, self.app.worked
        self.dx_info.set(f"Paesi: {d.source} ({d.count} entita')\n"
                         f"Log importato: {w.qsos} QSO, {len(w.entities)} Paesi, {len(w.slots)} Paesi/banda")

    # ---------------------------------------------------------------- salva
    @staticmethod
    def _num(s, typ, name):
        try:
            return typ(str(s).strip().replace(",", "."))
        except ValueError:
            raise ValueError(f"{name}: valore non valido")

    def save(self):
        cfg = self.cfg
        try:
            new = {}
            for key, (v, typ) in self.v.items():
                val = v.get()
                if typ is bool:
                    new[key] = bool(val)
                elif typ is int:
                    new[key] = int(self._num(val, float, key))
                elif typ is float:
                    new[key] = self._num(val, float, key)
                else:
                    new[key] = str(val).strip()
            plan, seg = {}, {}
            for band in BAND_ORDER:
                a, b = self.plan_v[band]
                plan[band] = [self._num(a.get(), float, f"Bandplan {band} da"),
                              self._num(b.get(), float, f"Bandplan {band} a")]
            plan = clean_plan(plan)
            for band in BAND_ORDER:
                c, d = self.seg_v[band]
                if c.get().strip() or d.get().strip():
                    lo, hi = (self._num(c.get(), float, f"Decodifica {band} da"),
                              self._num(d.get(), float, f"Decodifica {band} a"))
                    if lo >= hi:
                        raise ValueError(f"Decodifica {band}: 'da' deve essere minore di 'a'")
                    seg[band] = [lo, hi]
            span = self._num(self.span.get(), float, "Ampiezza slice")
            if not 0.1 <= span <= 50:
                raise ValueError("Ampiezza slice: tra 0,1 e 50 kHz")
        except ValueError as e:
            messagebox.showerror(APP_NAME, str(e), parent=self)
            return
        for k, v in new.items():
            setattr(cfg, k, v)
        cfg.bandplan, cfg.segments = plan, seg
        cfg.decode_mode, cfg.slice_span = self.mode.get(), span
        cfg.sanitize()
        cfg.save()
        self.app.config_changed()
        self.destroy()


# ===================================================================== finestra
SORT_KEYS = {
    "utc": lambda s: s["time"], "age": lambda s: s["time"],
    "call": lambda s: s["call"], "freq": lambda s: s["freq_khz"],
    "band": lambda s: BAND_ORDER.index(s["band"]) if s.get("band") in BAND_ORDER else 99,
    "entity": lambda s: s.get("entity") or "~", "snr": lambda s: s["snr"], "wpm": lambda s: s["wpm"],
    "status": lambda s: {NEW_DXCC: 0, NEW_BAND: 1, WORKED: 2}.get(s.get("status", ""), 3),
}
SPOT_COLS = (("utc", "UTC", 62, "center"), ("age", "Età", 56, "center"),
             ("call", "Nominativo", 120, "w"), ("freq", "kHz", 86, "e"), ("band", "Banda", 56, "center"),
             ("entity", "Paese", 200, "w"), ("status", "Stato", 120, "w"),
             ("snr", "dB", 44, "center"), ("wpm", "WPM", 50, "center"))


def fmt_age(sec):
    sec = int(max(0, sec))
    if sec < 60:
        return f"{sec}s"
    if sec < 3600:
        return f"{sec // 60}m{sec % 60:02d}"
    return f"{sec // 3600}h{(sec % 3600) // 60:02d}"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_NAME} {__version__}")
        self.geometry("1280x900")
        self.minsize(1000, 700)
        apply_theme(self)
        self.cfg = Config.load()
        self.dxcc = Dxcc()
        self.dxcc.auto_load(self.cfg.cty_path)
        self.worked = WorkedDB()
        self.q = queue.Queue()
        self.ctl = Controller(self.cfg, lambda m: self.q.put(("log", m)),
                              lambda s: self.q.put(("spot", s)), self.dxcc, self.worked)
        self.spots_all = []
        self.iid_spot = {}
        self.sort = ("utc", True)
        self._busy = False
        self._tick_n = 0
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.after(REFRESH_MS, self._tick)
        self._set_status()
        self.view.show_message("Non connesso: premi Connetti")
        self._log(f"Paesi: {self.dxcc.source} ({self.dxcc.count} entità)")
        self._update_band_buttons()

    # ------------------------------------------------------------------ UI
    def _build(self):
        top = ttk.Frame(self, padding=(10, 8, 10, 2))
        top.pack(fill="x")
        ttk.Label(top, text="Radio").pack(side="left")
        self.ip = tk.StringVar(value=self.cfg.radio_ip)
        self.ip_cb = ttk.Combobox(top, textvariable=self.ip, width=26)
        self.ip_cb.pack(side="left", padx=(6, 4))
        ttk.Button(top, text="Cerca", command=self._discover).pack(side="left")
        self.btn = ttk.Button(top, text="Connetti", style="Accent.TButton", command=self._toggle)
        self.btn.pack(side="left", padx=8)
        self.led = tk.Label(top, text="●", fg=MUTED, bg=BG, font=("Segoe UI", 14))
        self.led.pack(side="left")
        self.status = ttk.Label(top, text="", style="Muted.TLabel")
        self.status.pack(side="left", padx=6)
        ttk.Button(top, text="Impostazioni…", command=self._settings).pack(side="right")

        bar = ttk.Frame(self, padding=(10, 6, 10, 2))
        bar.pack(fill="x")
        self.band_btns = {}
        for name in BAND_ORDER:
            b = ttk.Button(bar, text=name, style="Band.TButton", width=4,
                           command=lambda n=name: self._band(n))
            b.pack(side="left", padx=1)
            self.band_btns[name] = b
        ttk.Label(bar, text="  Decodifica").pack(side="left", padx=(14, 4))
        self.mode_var = tk.StringVar(value=MODE_LABELS[self.cfg.decode_mode])
        cb = ttk.Combobox(bar, textvariable=self.mode_var, state="readonly", width=18,
                          values=[MODE_LABELS[m] for m in MODES])
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", self._mode_changed)
        self.range_lbl = ttk.Label(bar, text="", style="Muted.TLabel")
        self.range_lbl.pack(side="left", padx=10)
        self.cursor_lbl = ttk.Label(bar, text="", font=FONT_MONO)
        self.cursor_lbl.pack(side="right")

        self.view = SpectrumView(self, self._tune, self._motion)
        self.view.pack(fill="x", padx=10, pady=(4, 6))

        flt = ttk.Frame(self, padding=(10, 0, 10, 4))
        flt.pack(fill="x")
        ttk.Label(flt, text="SNR ≥").pack(side="left")
        self.f_snr = tk.StringVar(value=f"{self.cfg.view_min_snr:g}")
        sp = ttk.Spinbox(flt, from_=0, to=60, width=4, textvariable=self.f_snr, command=self._filters_changed)
        sp.pack(side="left", padx=(4, 10))
        sp.bind("<KeyRelease>", lambda e: self._filters_changed())
        ttk.Label(flt, text="Banda").pack(side="left")
        self.f_band = tk.StringVar(value=self.cfg.view_band)
        fb = ttk.Combobox(flt, textvariable=self.f_band, width=7, state="readonly",
                          values=["Tutte"] + BAND_ORDER)
        fb.pack(side="left", padx=(4, 10))
        fb.bind("<<ComboboxSelected>>", lambda e: self._filters_changed())
        self.f_new = tk.BooleanVar(value=self.cfg.view_only_new)
        ttk.Checkbutton(flt, text="Solo nuovi", variable=self.f_new, command=self._filters_changed).pack(side="left", padx=(0, 10))
        ttk.Label(flt, text="Cerca").pack(side="left")
        self.f_text = tk.StringVar()
        ent = ttk.Entry(flt, textvariable=self.f_text, width=16)
        ent.pack(side="left", padx=4)
        ent.bind("<KeyRelease>", lambda e: self._filters_changed())
        ttk.Button(flt, text="Svuota", command=self._clear_spots).pack(side="right")
        ttk.Button(flt, text="Esporta ADIF", command=lambda: self._export("adi")).pack(side="right", padx=4)
        ttk.Button(flt, text="Esporta CSV", command=lambda: self._export("csv")).pack(side="right", padx=4)
        ttk.Button(flt, text="Importa log ADIF…", command=self.import_adif).pack(side="right", padx=4)

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=10, pady=(0, 4))
        self.nb = nb
        tab = ttk.Frame(nb)
        nb.add(tab, text="Spot DX")
        self.spot_tv = ttk.Treeview(tab, columns=[c[0] for c in SPOT_COLS], show="headings")
        for c, t, w, a in SPOT_COLS:
            self.spot_tv.heading(c, text=t, command=lambda c=c: self._sort_by(c))
            self.spot_tv.column(c, width=w, anchor=a, stretch=(c == "entity"))
        sb = ttk.Scrollbar(tab, orient="vertical", command=self.spot_tv.yview)
        self.spot_tv.configure(yscrollcommand=sb.set)
        self.spot_tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.spot_tv.tag_configure(NEW_DXCC, background="#7a3b00", foreground="#ffe6c2", font=FONT_B)
        self.spot_tv.tag_configure(NEW_BAND, background="#52480a", foreground="#fff2a8")
        self.spot_tv.tag_configure(WORKED, foreground="#7d8a97")
        self.spot_tv.bind("<Double-Button-1>", self._spot_dbl)
        self.spot_tv.bind("<Button-3>", self._spot_menu)
        self.menu = tk.Menu(self, tearoff=0, bg=PANEL2, fg=FG)
        self.menu.add_command(label="Sintonizza", command=self._menu_tune)
        self.menu.add_command(label="Copia nominativo", command=self._menu_copy)
        self._menu_spot = None

        tab2 = ttk.Frame(nb)
        nb.add(tab2, text="Canali attivi")
        cols = ("freq", "call", "snr", "wpm", "q", "text")
        self.ch_tv = ttk.Treeview(tab2, columns=cols, show="headings")
        for c, t, w, a in (("freq", "kHz", 90, "e"), ("call", "Call", 100, "center"), ("snr", "dB", 50, "center"),
                           ("wpm", "WPM", 50, "center"), ("q", "Qualità", 70, "center"),
                           ("text", "Testo decodificato", 520, "w")):
            self.ch_tv.heading(c, text=t)
            self.ch_tv.column(c, width=w, anchor=a, stretch=(c == "text"))
        self.ch_tv.pack(fill="both", expand=True)
        self.ch_tv.bind("<Double-Button-1>", self._ch_dbl)

        tab3 = ttk.Frame(nb)
        nb.add(tab3, text="Log")
        self.log = tk.Text(tab3, state="disabled", wrap="word", bg=PANEL, fg=FG, insertbackground=FG,
                           relief="flat", font=FONT_MONO, borderwidth=0)
        self.log.pack(fill="both", expand=True)

        self.footer = ttk.Label(self, text="", style="Muted.TLabel", padding=(10, 0, 10, 6))
        self.footer.pack(fill="x")

    # ------------------------------------------------------------- utilita'
    def _log(self, msg):
        self.log.configure(state="normal")
        self.log.insert("end", time.strftime("%H:%M:%S ") + msg + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _settings(self):
        self._dlg = SettingsDialog(self)

    def config_changed(self):
        self.mode_var.set(MODE_LABELS[self.cfg.decode_mode])
        self.dxcc.auto_load(self.cfg.cty_path) if not self.dxcc.full else None
        if self.ctl.connected:
            self.ctl.apply_config()
        self._update_band_buttons()
        self._refresh_spots()

    def _mode_changed(self, _e=None):
        rev = {v: k for k, v in MODE_LABELS.items()}
        self.cfg.decode_mode = rev.get(self.mode_var.get(), "bandplan")
        self.cfg.save()
        if self.ctl.connected:
            self.ctl.apply_config()

    def _band(self, name):
        if self.ctl.connected:
            threading.Thread(target=self.ctl.go_band, args=(name,), daemon=True).start()

    def _update_band_buttons(self):
        cur = None
        if self.ctl.engine:
            from .bands import band_of
            cur = band_of(self.ctl.engine.center / 1000.0, self.cfg.bandplan)
        for n, b in self.band_btns.items():
            b.configure(style="BandOn.TButton" if n == cur else "Band.TButton")
        self._cur_band = cur

    def _tune(self, khz):
        if not self.ctl.connected:
            return
        threading.Thread(target=self.ctl.tune, args=(khz,), daemon=True).start()

    def _motion(self, khz):
        self.cursor_lbl.configure(text=f"{khz:,.2f} kHz".replace(",", " "))

    def _set_status(self):
        if self.ctl.connected:
            s = self.ctl.stats()
            self.led.configure(fg=GOOD)
            self.status.configure(text=f"Connesso · pacchetti {s['pkts']} (persi {s['lost']}) · spot {s['spots']}")
            self.btn.configure(text="Disconnetti", state="normal")
        else:
            self.led.configure(fg=MUTED if not self._busy else WARN)
            self.status.configure(text="Non connesso" if not self._busy else "Connessione…")
            self.btn.configure(text="Connetti" if not self._busy else "Connessione…",
                               state="normal" if not self._busy else "disabled")
        w = self.worked
        self.footer.configure(
            text=f"Paesi: {self.dxcc.source} · Log: {w.qsos} QSO, {len(w.entities)} Paesi"
                 if not w.empty else f"Paesi: {self.dxcc.source} · Nessun log importato (stato nuovo/lavorato non disponibile)")

    # ------------------------------------------------------------- radio
    def _discover(self):
        self._log("Ricerca radio in rete (3 s)…")
        threading.Thread(target=lambda: self.q.put(("radios", discover(3.0))), daemon=True).start()

    def _toggle(self):
        if self._busy:
            return
        if self.ctl.connected:
            self.ctl.disconnect()
            self._log("Disconnesso")
            self.view.show_message("Non connesso: premi Connetti")
            self._set_status()
            return
        ip = self.ip.get().strip().split(" ")[0]
        if not ip:
            messagebox.showinfo(APP_NAME, "Inserisci l'IP della radio o premi Cerca.")
            return
        self.cfg.radio_ip = ip
        self.cfg.save()
        self._busy = True
        self._set_status()

        def work():
            try:
                self.ctl.connect(ip)
                self.q.put(("connected", None))
            except Exception as e:
                self.ctl.disconnect()
                self.q.put(("error", str(e)))
        threading.Thread(target=work, daemon=True).start()

    def _close(self):
        try:
            self.ctl.disconnect()
        finally:
            self.cfg.view_min_snr = self._snr_filter()
            self.cfg.view_band = self.f_band.get()
            self.cfg.view_only_new = self.f_new.get()
            self.cfg.save()
            self.destroy()

    # --------------------------------------------------------------- spot
    def _snr_filter(self):
        try:
            return float(self.f_snr.get().replace(",", "."))
        except ValueError:
            return 0.0

    def _passes(self, s):
        if s["snr"] < self._snr_filter():
            return False
        if self.f_band.get() not in ("Tutte", "") and s.get("band") != self.f_band.get():
            return False
        if self.f_new.get() and s.get("status") not in (NEW_DXCC, NEW_BAND):
            return False
        t = self.f_text.get().strip().upper()
        if t and t not in s["call"] and t not in (s.get("entity") or "").upper():
            return False
        return True

    def _filters_changed(self):
        self._refresh_spots()

    def _sort_by(self, col):
        key, rev = self.sort
        self.sort = (col, not rev if key == col else (col in ("utc", "age", "snr", "wpm")))
        self._refresh_spots()

    def _spot_values(self, s, now):
        return (time.strftime("%H:%M", time.gmtime(s["time"])), fmt_age(now - s["time"]), s["call"],
                f"{s['freq_khz']:.1f}", s.get("band") or "", s.get("entity") or "",
                STATUS_LABEL.get(s.get("status", ""), ""), s["snr"], s["wpm"])

    def _refresh_spots(self):
        tv, now = self.spot_tv, time.time()
        key, rev = self.sort
        rows = [s for s in self.spots_all if self._passes(s)]
        rows.sort(key=SORT_KEYS[key], reverse=rev)
        tv.delete(*tv.get_children())
        self.iid_spot = {}
        for s in rows[:600]:
            tag = s.get("status") or ""
            iid = tv.insert("", "end", values=self._spot_values(s, now), tags=(tag,) if tag else ())
            self.iid_spot[iid] = s
        for c, t, *_ in SPOT_COLS:
            arrow = (" ▼" if rev else " ▲") if c == key else ""
            tv.heading(c, text=t + arrow)

    def _add_spot(self, sp):
        self.spots_all.insert(0, sp)
        del self.spots_all[3000:]
        self._refresh_spots()
        self._log(f"SPOT {sp['call']} {sp['freq_khz']:.1f} kHz {sp['entity'] or '?'} {sp['snr']} dB {sp['wpm']} WPM"
                  + (f" [{STATUS_LABEL[sp['status']]}]" if sp.get("status") else ""))
        if sp.get("status") == NEW_DXCC and self.cfg.beep_new and self._passes(sp):
            self.bell()

    def _clear_spots(self):
        self.spots_all.clear()
        self._refresh_spots()

    def _selected_spot(self):
        sel = self.spot_tv.selection()
        return self.iid_spot.get(sel[0]) if sel else None

    def _spot_dbl(self, _e):
        s = self._selected_spot()
        if s:
            self._tune(s["freq_khz"])

    def _spot_menu(self, ev):
        iid = self.spot_tv.identify_row(ev.y)
        if iid:
            self.spot_tv.selection_set(iid)
            self._menu_spot = self.iid_spot.get(iid)
            self.menu.tk_popup(ev.x_root, ev.y_root)

    def _menu_tune(self):
        if self._menu_spot:
            self._tune(self._menu_spot["freq_khz"])

    def _menu_copy(self):
        if self._menu_spot:
            self.clipboard_clear()
            self.clipboard_append(self._menu_spot["call"])

    def _ch_dbl(self, _e):
        sel = self.ch_tv.selection()
        if sel:
            try:
                self._tune(float(self.ch_tv.set(sel[0], "freq")))
            except ValueError:
                pass

    def _export(self, kind):
        rows = [s for s in self.spots_all if self._passes(s)]
        if not rows:
            messagebox.showinfo(APP_NAME, "Nessuno spot da esportare (controlla i filtri).")
            return
        ext = ".csv" if kind == "csv" else ".adi"
        path = filedialog.asksaveasfilename(defaultextension=ext, initialfile="spot_cw" + ext,
                                            filetypes=[("CSV" if kind == "csv" else "ADIF", "*" + ext)])
        if not path:
            return
        try:
            (export_csv(rows, path) if kind == "csv" else export_adif(rows, path, self.cfg.my_call))
            self._log(f"Esportati {len(rows)} spot in {path}")
        except OSError as e:
            messagebox.showerror(APP_NAME, f"Esportazione non riuscita: {e}")

    # ------------------------------------------------------------ DXCC / log
    def download_cty(self):
        self._log("Scarico cty.dat…")

        def work():
            p = Dxcc.download_cty()
            self.q.put(("cty", p))
        threading.Thread(target=work, daemon=True).start()

    def load_cty_file(self):
        path = filedialog.askopenfilename(title="cty.dat", filetypes=[("cty.dat", "*.dat"), ("Tutti", "*.*")])
        if path:
            try:
                n = self.dxcc.load_cty_file(path)
                self.cfg.cty_path = path
                self.cfg.save()
                self._log(f"cty.dat caricato: {n} entità")
            except Exception as e:
                messagebox.showerror(APP_NAME, f"File non valido: {e}")
            self._cty_refresh()

    def import_adif(self):
        path = filedialog.askopenfilename(title="Log ADIF",
                                          filetypes=[("ADIF", "*.adi *.adif"), ("Tutti", "*.*")])
        if not path:
            return
        try:
            tot, ok = self.worked.import_adif_file(path, self.dxcc)
        except OSError as e:
            messagebox.showerror(APP_NAME, f"Importazione non riuscita: {e}")
            return
        self._log(f"Log importato: {tot} record, {ok} con Paese riconosciuto; "
                  f"{len(self.worked.entities)} Paesi lavorati")
        self._cty_refresh()
        self._refresh_spots()

    def clear_worked(self):
        if messagebox.askyesno(APP_NAME, "Azzerare i Paesi lavorati importati?"):
            self.worked.clear()
            self._cty_refresh()
            self._refresh_spots()

    def _cty_refresh(self):
        dlg = getattr(self, "_dlg", None)
        try:
            if dlg and dlg.winfo_exists():
                dlg.refresh_dxcc_info()
        except tk.TclError:
            pass
        self._set_status()

    # ------------------------------------------------------------ refresh
    def _tick(self):
        self._tick_n += 1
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
                    self._update_band_buttons()
                elif kind == "error":
                    self._busy = False
                    self._set_status()
                    self._log("ERRORE: " + val)
                    messagebox.showerror(APP_NAME, val)
                elif kind == "cty":
                    if val:
                        self.dxcc.load_cty_file(val)
                        self._log(f"cty.dat scaricato: {self.dxcc.count} entità")
                    else:
                        self._log("Download di cty.dat non riuscito: usa 'Carica cty.dat da file…'")
                    self._cty_refresh()
        except queue.Empty:
            pass

        eng = self.ctl.engine if self.ctl.connected else None
        if eng:
            snap = eng.snapshot()
            if snap:
                self.view.update(snap, eng.drain_rows())
                self._fill_channels(snap)
                self.range_lbl.configure(
                    text=describe_ranges(snap["ranges"] or []) if snap["ranges"] is not None else "tutto")
            if self._tick_n % 5 == 0:
                self._set_status()
                self._update_band_buttons()
        if self._tick_n % 5 == 0:
            now = time.time()
            for iid, s in list(self.iid_spot.items())[:300]:
                try:
                    self.spot_tv.set(iid, "age", fmt_age(now - s["time"]))
                except tk.TclError:
                    pass
        self.after(REFRESH_MS, self._tick)

    def _fill_channels(self, snap):
        if self.nb.index(self.nb.select()) != 1:
            return
        tv = self.ch_tv
        tv.delete(*tv.get_children())
        for c in sorted(snap["channels"], key=lambda c: c["freq"]):
            tv.insert("", "end", values=(f"{c['freq'] / 1000:.2f}", c["call"], f"{c['snr']:.0f}",
                                         f"{c['wpm']:.0f}", f"{c['good'] * 100:.0f}%", c["text"].strip()))


def main():
    App().mainloop()
