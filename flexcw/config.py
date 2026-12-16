import json, os
from dataclasses import dataclass, asdict, fields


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
    pan_id: str = ""
    band: str = ""
    invert_iq: bool = False
    iq_endian: str = "auto"      # auto / be / le: ordine dei byte dei float IQ
    detect_db: float = 8.0      # soglia di rilevamento segnale (dB sul rumore)
    min_spot_snr: float = 6.0
    max_channels: int = 120
    channel_timeout: float = 8.0
    spot_to_radio: bool = True
    spot_lifetime: int = 600
    telnet_port: int = 7300

    @staticmethod
    def path():
        return os.path.join(config_dir(), "config.json")

    @classmethod
    def load(cls):
        c = cls()
        try:
            with open(cls.path(), "r", encoding="utf-8") as f:
                d = json.load(f)
            for fl in fields(cls):
                if fl.name in d:
                    setattr(c, fl.name, type(getattr(c, fl.name))(d[fl.name]))
        except Exception:
            pass
        return c

    def save(self):
        try:
            with open(self.path(), "w", encoding="utf-8") as f:
                json.dump(asdict(self), f, indent=2)
        except Exception:
            pass
