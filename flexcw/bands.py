"""Bandplan per banda e calcolo delle finestre di decodifica.

Tutte le frequenze del bandplan sono in kHz. Le finestre di decodifica che escono da qui
sono in Hz e stanno SEMPRE dentro il bandplan: nessuna modalita' puo' superarlo.
"""

# Limiti predefiniti (kHz) della parte CW di ogni banda
DEFAULT_PLAN = {
    "160m": [1800.0, 1850.0],
    "80m": [3500.0, 3570.0],
    "40m": [7000.0, 7070.0],
    "30m": [10100.0, 10140.0],
    "20m": [14000.0, 14070.0],
    "17m": [18068.0, 18120.0],
    "15m": [21000.0, 21080.0],
    "12m": [24890.0, 24920.0],
    "10m": [28000.0, 28300.0],
}
BAND_ORDER = list(DEFAULT_PLAN)

# Limiti predefiniti (kHz) per RTTY/PSK: sono una proposta (zone digitali usuali), modificabili
DEFAULT_DIGITAL_PLAN = {
    "160m": [1838.0, 1843.0],
    "80m": [3570.0, 3600.0],
    "40m": [7035.0, 7060.0],
    "30m": [10130.0, 10150.0],
    "20m": [14070.0, 14099.0],
    "17m": [18095.0, 18109.0],
    "15m": [21070.0, 21110.0],
    "12m": [24910.0, 24929.0],
    "10m": [28070.0, 28150.0],
}

# Estremi "larghi" delle bande radioamatoriali (kHz): servono solo per assegnare la banda
# ai nominativi importati da un log ADIF.
WIDE_BANDS = {
    "160m": (1800.0, 2000.0), "80m": (3500.0, 4000.0), "60m": (5250.0, 5450.0),
    "40m": (7000.0, 7300.0), "30m": (10100.0, 10150.0), "20m": (14000.0, 14350.0),
    "17m": (18068.0, 18168.0), "15m": (21000.0, 21450.0), "12m": (24890.0, 24990.0),
    "10m": (28000.0, 29700.0), "6m": (50000.0, 54000.0),
}

MODE_BANDPLAN = "bandplan"      # tutto il bandplan della banda
MODE_SEGMENT = "segment"        # un segmento scelto dall'utente per banda (dentro il bandplan)
MODE_SLICE = "slice"            # intorno agli slice della radio (dentro il bandplan)
MODES = (MODE_BANDPLAN, MODE_SEGMENT, MODE_SLICE)
MODE_LABELS = {
    MODE_BANDPLAN: "Bandplan",
    MODE_SEGMENT: "Segmento",
    MODE_SLICE: "Intorno allo slice",
}


def default_plan():
    return {b: list(v) for b, v in DEFAULT_PLAN.items()}


def default_dig_plan():
    return {b: list(v) for b, v in DEFAULT_DIGITAL_PLAN.items()}


def clean_plan(plan, base=None):
    """Valida un bandplan {banda: [da, a]} (kHz). Le bande mancanti riprendono i valori predefiniti."""
    out = default_plan() if base is None else {b: list(v) for b, v in base.items()}
    for band, lim in (plan or {}).items():
        if band not in out:
            continue
        try:
            lo, hi = float(lim[0]), float(lim[1])
        except (TypeError, ValueError, IndexError):
            raise ValueError(f"Bandplan {band}: valori non validi")
        if not (0 < lo < hi):
            raise ValueError(f"Bandplan {band}: 'da' deve essere minore di 'a'")
        out[band] = [lo, hi]
    return out


def band_of(freq_khz, plan):
    """Banda del bandplan che contiene la frequenza (kHz), oppure None."""
    for band, (lo, hi) in plan.items():
        if lo <= freq_khz <= hi:
            return band
    return None


def wide_band_of(freq_khz):
    for band, (lo, hi) in WIDE_BANDS.items():
        if lo <= freq_khz <= hi:
            return band
    return None


def in_plan(freq_khz, plan):
    return band_of(freq_khz, plan) is not None


def _intersect(a, b):
    lo, hi = max(a[0], b[0]), min(a[1], b[1])
    return (lo, hi) if lo < hi else None


def _merge(ranges):
    out = []
    for lo, hi in sorted(ranges):
        if out and lo <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], hi))
        else:
            out.append((lo, hi))
    return out


def decode_ranges(cfg, center_hz, fs, slice_freqs_hz=(), plan=None, segments=True):
    """Finestre di decodifica [(da_Hz, a_Hz)] dentro la finestra IQ e dentro il bandplan.

    Restituisce (ranges, nota). Con una lista vuota non si decodifica nulla.
    `plan` seleziona il bandplan (CW per default); per i modi digitali si passa quello digitale.
    """
    plan = cfg.bandplan if plan is None else plan
    win = (center_hz - fs / 2.0, center_hz + fs / 2.0)
    mode = cfg.decode_mode
    note = ""
    parts = []
    # 1) il bandplan, sempre, e' il limite massimo
    plan_hz = {}
    for band, (lo, hi) in plan.items():
        seg = _intersect((lo * 1e3, hi * 1e3), win)
        if seg:
            plan_hz[band] = seg
    if mode == MODE_SEGMENT and segments:
        for band, seg in plan_hz.items():
            custom = cfg.segments.get(band)
            if custom:
                c = _intersect((float(custom[0]) * 1e3, float(custom[1]) * 1e3), seg)
                if c:
                    parts.append(c)
            else:
                parts.append(seg)
    elif mode == MODE_SLICE:
        span = max(0.1, float(cfg.slice_span)) * 1e3
        for f in slice_freqs_hz:
            for seg in plan_hz.values():
                c = _intersect((f - span, f + span), seg)
                if c:
                    parts.append(c)
        if not parts:
            parts = list(plan_hz.values())
            note = "nessuno slice nel bandplan: uso il bandplan"
    else:
        parts = list(plan_hz.values())
    if not parts and not plan_hz:
        note = "fuori dal bandplan: nessuna decodifica"
    return _merge(parts), note


def describe_ranges(ranges):
    if not ranges:
        return "nessuna"
    return " + ".join(f"{lo / 1e3:.1f}-{hi / 1e3:.1f} kHz" for lo, hi in ranges)


def pan_center_for(band, plan, fs_hz):
    """Centro (Hz) del panadapter per vedere il bandplan della banda con la finestra IQ data."""
    lo, hi = plan[band][0] * 1e3, plan[band][1] * 1e3
    if hi - lo <= fs_hz * 0.92:
        return (lo + hi) / 2.0
    return lo + fs_hz * 0.48


def mode_on(cfg, name):
    """Modo attivo: acceso a mano oppure perche' il riconoscimento automatico li prova tutti."""
    return bool(getattr(cfg, "mode_auto", False) or getattr(cfg, "mode_" + name, name == "cw"))


def digital_on(cfg):
    return any(mode_on(cfg, k) for k in ("rtty", "psk31", "psk63", "amtor", "pactor"))


def all_ranges(cfg, center_hz, fs, slice_freqs_hz=()):
    """(finestre CW, finestre digitali, nota). Ogni modo resta dentro il proprio bandplan."""
    cw, note = [], ""
    if mode_on(cfg, "cw"):
        cw, note = decode_ranges(cfg, center_hz, fs, slice_freqs_hz)
    dig = []
    if digital_on(cfg):
        dig, n2 = decode_ranges(cfg, center_hz, fs, slice_freqs_hz, plan=cfg.bandplan_dig, segments=False)
        note = note or n2
    return cw, dig, note


def active_plan(cfg):
    """Bandplan che guida la scelta della banda: CW se attivo, altrimenti quello digitale."""
    return cfg.bandplan if mode_on(cfg, "cw") or not digital_on(cfg) else cfg.bandplan_dig


def mode_plan(cfg, mode):
    return cfg.bandplan if mode == "CW" else cfg.bandplan_dig
