import json, os
from dataclasses import dataclass, asdict, fields, field

from .bands import default_plan, default_dig_plan, clean_plan, MODES


def config_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "FlexMultimodeDecoder")
    os.makedirs(d, exist_ok=True)
    return d


@dataclass
class Config:
    radio_ip: str = ""
    client: str = "smartsdr"     # smartsdr / aethersdr / tci: come ci si collega (scelto nel popup all'avvio)
    check_updates: bool = True   # all'avvio cerca su GitHub una release piu' recente
    ask_client: bool = True      # mostra il popup di scelta all'avvio
    protocol: str = "smartsdr"   # smartsdr (API SmartSDR + DAX IQ) / tci (WebSocket TCI: AetherSDR, ExpertSDR, ...)
    tci_port: int = 50001
    my_call: str = "N0CALL"
    my_grid: str = "JN55"                    # il tuo locatore Maidenhead (per la direzione in Spot DX)
    rate: int = 192000          # sample rate DAX IQ (24000/48000/96000/192000)
    iq_channel: int = 1
    iq_endian: str = "auto"     # auto / be / le: ordine dei byte dei float IQ
    pan_id: str = ""
    band: str = ""
    invert_iq: bool = False
    band_moves_slice: bool = True   # cambiando banda dal programma sposta anche lo slice attivo
    split_words: bool = True    # separa le parole incollate (CQDX -> CQ DX) con i vocabolari EN/IT/radioamatori
    cw_bw: float = 150.0        # larghezza del filtro di decodifica CW (Hz): 50, 150, 250, 350
    dec_font: str = "Consolas"  # finestre di decodifica: carattere, dimensione, colore del testo e dello sfondo
    dec_size: int = 13
    dec_fg: str = "#ffffff"
    dec_bg: str = "#000000"
    spot_cols: str = ""         # colonne della tabella Spot DX: ordine, larghezze e allineamento (JSON)
    donate_url: str = "https://paypal.me/vitoMassimilano"   # pulsante "Buy me a coffee"
    autotune: bool = False      # il doppio clic si aggancia al segnale CW/RTTY piu' vicino
    afc: bool = True            # il canale segue la deriva in frequenza del segnale
    detect_db: float = 8.0      # soglia di rilevamento segnale (dB sul rumore)
    max_channels: int = 120
    channel_timeout: float = 8.0
    confirm_s: float = 0.6      # un picco deve restare presente tanto a lungo prima di diventare un canale decodificato
    dbm_offset: float = 0.0     # correzione (dB) dal livello in dBFS del panadapter a dBm
    spot_to_radio: bool = True
    spot_lifetime: int = 600
    spot_max_age: int = 30      # durata massima di uno spot in elenco e sulla radio (minuti, 0 = illimitata)
    telnet_port: int = 7300

    # --- bandplan e finestra di decodifica (kHz) ---
    bandplan: dict = field(default_factory=default_plan)
    wide_band: str = ""                      # "", "GEN HF" o "V/U/SHF": intervallo largo scelto
    decode_mode: str = "bandplan"            # bandplan / segment / slice
    segments: dict = field(default_factory=dict)   # banda -> [da, a] (modalita' segmento)
    slice_span: float = 3.0                  # kHz per lato intorno agli slice

    # --- modi di decodifica ---
    mode_cw: bool = True
    mode_rtty: bool = True
    mode_psk31: bool = True
    mode_psk63: bool = True
    mode_amtor: bool = True                 # AMTOR / SITOR (FEC e ARQ)
    mode_pactor: bool = True                # PACTOR-I
    mode_acars: bool = False                # ACARS (VHF aeronautico, AM + MSK 2400)
    mode_packet: bool = False               # Packet AX.25 / APRS 1200 baud (da 30 MHz in su)
    mode_hfpacket: bool = True              # Packet HF 300 baud (AFSK 1600/1800 Hz in USB sul VFO)
    ui_lang: str = ""                        # lingua dell'interfaccia (it / en); vuoto = quella scelta nell'installer
    ui_lang_inst: str = ""                   # ultima lingua letta da lang.txt (per rilevare una nuova scelta nell'installer)
    help_lang: str = "it"                    # lingua della guida in linea: it / en
    mode_wspr: bool = False                 # WSPR (solo se scelto con il menu WSPR)
    wspr_dial: float = 0.0                  # frequenza di dial WSPR (Hz) scelta nel menu
    mode_vdl2: bool = False                 # VDL Mode 2 (D8PSK 31.5 kbit/s, 136.975 MHz)
    mode_rds: bool = False                  # RDS sulla Wide FM (87.5-108 MHz)
    mode_auto: bool = True                   # riconoscimento automatico del modo (di default attivo, dalla 1.9)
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
        try:                                             # dalla 1.09 i 30 m digitali partono da 10100 kHz (stazioni meteo come DDK9)
            if [float(x) for x in c.bandplan_dig.get("30m", [])] == [10130.0, 10150.0]:
                c.bandplan_dig["30m"] = [10100.0, 10150.0]
        except Exception:
            pass
        for k in ("acars", "vdl2", "rds", "packet"):     # decoder VHF/a banda larga: non disponibili con il DAX IQ (max 192 kHz)
            setattr(c, "mode_" + k, False)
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
        if self.client not in ("smartsdr", "aethersdr", "tci"):
            self.client = "tci" if self.protocol == "tci" else "smartsdr"
        self.protocol = "tci" if self.client == "tci" else "smartsdr"      # AetherSDR usa l'API SmartSDR (Multi-Flex)
        try:
            self.tci_port = int(self.tci_port)
        except (TypeError, ValueError):
            self.tci_port = 50001
        if not 1 <= self.tci_port <= 65535:
            self.tci_port = 50001
        if self.rtty_baud not in ("auto", "45.45", "50", "75", "100"):
            self.rtty_baud = "auto"
        if not (self.mode_cw or self.mode_rtty or self.mode_psk31 or self.mode_psk63 or self.mode_amtor
                or self.mode_pactor or self.mode_auto or self.mode_acars or self.mode_rds or self.mode_vdl2 or self.mode_packet or self.mode_wspr or self.mode_hfpacket):
            self.mode_cw = True
        from .bands import EXTRA_PLAN
        if self.wide_band not in ("GEN HF", "LF/NDB"):    # GEN HF (0-30 MHz) e LF/NDB (10-500 kHz): niente V/U/SHF con il DAX IQ
            self.wide_band = ""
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
