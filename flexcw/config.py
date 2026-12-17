import json, os
from dataclasses import dataclass, asdict, fields, field

from .bands import default_plan, default_dig_plan, clean_plan, MODES


def config_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "FlexCWSkimmer")
    os.makedirs(d, exist_ok=True)
    return d


@dataclass
class Config:
    radio_ip: str = ""
    my_call: str = "N0CALL"
    rate: int = 192000          # sample rate DAX IQ (24000/48000/96000/192000)
    iq_channel: int = 1
    iq_endian: str = "auto"     # auto / be / le: ordine dei byte dei float IQ
    pan_id: str = ""
    band: str = ""
    invert_iq: bool = False
    band_moves_slice: bool = True   # cambiando banda dal programma sposta anche lo slice attivo
    split_words: bool = True    # separa le parole incollate (CQDX -> CQ DX) con i vocabolari EN/IT/radioamatori
    afc: bool = True            # il canale segue la deriva in frequenza del segnale
    detect_db: float = 8.0      # soglia di rilevamento segnale (dB sul rumore)
    max_channels: int = 120
    channel_timeout: float = 8.0
    spot_to_radio: bool = True
    spot_lifetime: int = 600
    spot_max_age: int = 30      # durata massima di uno spot in elenco e sulla radio (minuti, 0 = illimitata)
    telnet_port: int = 7300

    # --- bandplan e finestra di decodifica (kHz) ---
    bandplan: dict = field(default_factory=default_plan)
    decode_mode: str = "bandplan"            # bandplan / segment / slice
    segments: dict = field(default_factory=dict)   # banda -> [da, a] (modalita' segmento)
    slice_span: float = 3.0                  # kHz per lato intorno agli slice

    # --- modi di decodifica ---
    mode_cw: bool = True
    mode_rtty: bool = False
    mode_psk31: bool = False
    mode_psk63: bool = False
    mode_amtor: bool = False                 # AMTOR / SITOR (FEC e ARQ)
    mode_pactor: bool = False                # PACTOR-I
    mode_auto: bool = False                  # riconoscimento automatico del modo (prova tutto)
    rtty_baud: str = "auto"                  # auto / 45.45 / 50 / 75 / 100
    rtty_reverse: bool = False               # scambia mark e space
    bandplan_dig: dict = field(default_factory=default_dig_plan)   # limiti (kHz) per RTTY/PSK

    # --- qualita' degli spot ---
    min_spot_snr: float = 6.0
    min_quality: float = 0.50   # qualita' minima della decodifica (0..1)
    min_votes: int = 2          # conferme minime del nominativo
    require_context: bool = False   # richiede CQ/DE/TEST/QRZ prima del nominativo
    strict_prefix: bool = True      # scarta nominativi con prefisso sconosciuto (solo con cty.dat completo)
    dupe_minutes: int = 120     # finestra anti-duplicati
    dupe_hz: float = 200.0      # un nominativo si ripete solo se si sposta di almeno questi Hz

    # --- DXCC ---
    cty_path: str = ""
    master_path: str = ""
    use_master: bool = True         # verifica dei call con il database master
    master_only: bool = False       # spot solo per call presenti nel master
    master_correct: bool = False    # sostituisce un call sconosciuto con l'unico call del master a distanza 1
    verify_similar: bool = True     # tra call simili sulla stessa frequenza vince il piu' ripetuto

    # --- vista ---
    view_min_snr: float = 0.0
    win_geometry: str = ""
    sash_main: int = 0          # posizione separatori (pixel)
    sash_spec: int = 0
    show_spec: bool = True
    show_wf: bool = True
    show_bottom: bool = True
    view_min_quality: float = 0.0   # filtro di visualizzazione, % (0-100)
    view_band: str = "Tutte"
    view_only_new: bool = False
    view_only_cq: bool = False  # mostra solo chi chiama CQ/TEST/QRZ
    beep_new: bool = True       # avviso sonoro per un nuovo Paese

    # --- Reverse Beacon Network ---
    rbn_enabled: bool = False
    rbn_host: str = "telnet.reversebeacon.net"
    rbn_port: int = 7000
    rbn_from: str = "NA,SA,EU,AF,AS,OC,AN"   # continenti di chi spotta
    rbn_to: str = "NA,SA,EU,AF,AS,OC,AN"     # continenti di chi viene spottato
    rbn_min_snr: float = 0.0
    rbn_band: str = "Tutte"
    rbn_markers: bool = True                 # marcatori RBN sullo spettro

    @staticmethod
    def path():
        return os.path.join(config_dir(), "config.json")

    @classmethod
    def load(cls):
        c = cls()
        try:
            with open(cls.path(), "r", encoding="utf-8") as f:
                d = json.load(f)
        except Exception:
            return c
        for fl in fields(cls):
            if fl.name not in d:
                continue
            cur = getattr(c, fl.name)
            try:
                if isinstance(cur, dict):
                    setattr(c, fl.name, dict(d[fl.name]))
                else:
                    setattr(c, fl.name, type(cur)(d[fl.name]))
            except Exception:
                pass
        c.sanitize()
        return c

    def sanitize(self):
        """Riporta a valori validi cio' che e' stato letto dal file o dalla GUI."""
        try:
            self.bandplan = clean_plan(self.bandplan)
        except ValueError:
            self.bandplan = default_plan()
        try:
            self.bandplan_dig = clean_plan(self.bandplan_dig, default_dig_plan())
        except ValueError:
            self.bandplan_dig = default_dig_plan()
        if self.rtty_baud not in ("auto", "45.45", "50", "75", "100"):
            self.rtty_baud = "auto"
        if not (self.mode_cw or self.mode_rtty or self.mode_psk31 or self.mode_psk63 or self.mode_amtor
                or self.mode_pactor or self.mode_auto):
            self.mode_cw = True
        if self.decode_mode not in MODES:
            self.decode_mode = "bandplan"
        seg = {}
        for band, v in (self.segments or {}).items():
            try:
                lo, hi = float(v[0]), float(v[1])
            except (TypeError, ValueError, IndexError):
                continue
            if band in self.bandplan and lo < hi:
                seg[band] = [lo, hi]
        self.segments = seg
        self.slice_span = min(max(float(self.slice_span), 0.1), 50.0)
        self.min_quality = min(max(float(self.min_quality), 0.0), 1.0)
        self.view_min_quality = min(max(float(self.view_min_quality), 0.0), 100.0)
        self.spot_max_age = min(max(int(self.spot_max_age), 0), 1440)
        self.min_votes = max(1, int(self.min_votes))
        self.my_call = (self.my_call or "N0CALL").upper()

    def save(self):
        try:
            with open(self.path(), "w", encoding="utf-8") as f:
                json.dump(asdict(self), f, indent=2)
        except Exception:
            pass


@dataclass
class SdrConfig(Config):
    """Impostazioni dell'edizione SDRconnect (file separato, porta cluster diversa)."""
    radio_ip: str = "127.0.0.1:5454"
    telnet_port: int = 7301
    spot_to_radio: bool = False

    @staticmethod
    def path():
        return os.path.join(config_dir(), "config_sdrconnect.json")
