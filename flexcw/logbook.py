"""Paesi/bande gia' lavorati (import da log ADIF) ed esportazione degli spot in CSV/ADIF."""
import csv
import json
import os
import re
import time

from . import __version__
from .bands import wide_band_of
from .config import config_dir

_FIELD = re.compile(r"<([A-Za-z0-9_]+):(\d+)(?::[A-Za-z0-9_]+)?>")

NEW_DXCC = "new_dxcc"
NEW_BAND = "new_band"
WORKED = "worked"
STATUS_LABEL = {NEW_DXCC: "NUOVO PAESE", NEW_BAND: "Nuova banda", WORKED: "Lavorato", "": ""}


def parse_adif(text):
    """Ritorna una lista di record (dict con chiavi in maiuscolo) da un testo ADIF."""
    i = text.upper().find("<EOH>")
    body = text[i + 5:] if i >= 0 else text
    recs, cur = [], {}
    pos = 0
    while True:
        m = _FIELD.search(body, pos)
        if not m:
            break
        name, n = m.group(1).upper(), int(m.group(2))
        start = m.end()
        cur[name] = body[start:start + n]
        pos = start + n
        # fine record?
        nxt = body[pos:pos + 8].upper()
        if nxt.lstrip().startswith("<EOR>"):
            recs.append(cur)
            cur = {}
            pos = body.upper().find("<EOR>", pos) + 5
    if cur.get("CALL"):
        recs.append(cur)
    return recs


def _band_of_record(r):
    b = (r.get("BAND") or "").strip().lower()
    if b:
        return b if b.endswith("m") else b + "m"
    try:
        return wide_band_of(float(r["FREQ"]) * 1000.0)
    except (KeyError, ValueError):
        return None


class WorkedDB:
    def __init__(self, path="default"):
        self.path = os.path.join(config_dir(), "worked.json") if path == "default" else path
        self.entities = set()
        self.slots = set()          # (entita', banda)
        self.qsos = 0
        self.load()

    def load(self):
        if not self.path or not os.path.isfile(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                d = json.load(f)
            self.entities = set(d.get("entities", []))
            self.slots = {tuple(x) for x in d.get("slots", [])}
            self.qsos = int(d.get("qsos", 0))
        except Exception:
            pass

    def save(self):
        if not self.path:
            return
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump({"entities": sorted(self.entities), "slots": sorted(self.slots),
                           "qsos": self.qsos}, f)
        except Exception:
            pass

    def clear(self):
        self.entities, self.slots, self.qsos = set(), set(), 0
        self.save()

    def import_adif_text(self, text, dxcc):
        recs = parse_adif(text)
        n = 0
        for r in recs:
            call = (r.get("CALL") or "").strip().upper()
            ent = dxcc.lookup(call)
            if not ent or not ent.valid:
                continue
            n += 1
            self.entities.add(ent.name)
            band = _band_of_record(r)
            if band:
                self.slots.add((ent.name, band))
        self.qsos += n
        self.save()
        return len(recs), n

    def import_adif_file(self, path, dxcc):
        with open(path, "r", encoding="latin-1") as f:
            return self.import_adif_text(f.read(), dxcc)

    @property
    def empty(self):
        return not self.entities

    def status(self, entity, band):
        """Stato di un Paese: '' se non c'e' un log importato (non si puo' dire se sia nuovo)."""
        if self.empty or entity is None or not entity.valid:
            return ""
        if entity.name not in self.entities:
            return NEW_DXCC
        if (entity.name, band) not in self.slots:
            return NEW_BAND
        return WORKED


# ---------------------------------------------------------------- esportazione
def export_csv(spots, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["utc", "nominativo", "kHz", "banda", "paese", "continente", "stato", "snr_db", "wpm"])
        for s in spots:
            w.writerow([time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(s["time"])), s["call"],
                        f"{s['freq_khz']:.1f}", s.get("band") or "", s.get("entity") or "",
                        s.get("cont") or "", STATUS_LABEL.get(s.get("status", ""), ""),
                        s["snr"], s["wpm"]])


def _adif_field(name, value):
    value = str(value)
    return f"<{name}:{len(value.encode('utf-8'))}>{value}"


def export_adif(spots, path, my_call=""):
    lines = [f"Spot CW esportati da Flex Multimode Decoder {__version__}",
             _adif_field("ADIF_VER", "3.1.4") + _adif_field("PROGRAMID", "FlexMultimodeDecoder")
             + _adif_field("PROGRAMVERSION", __version__) + "<EOH>"]
    for s in spots:
        t = time.gmtime(s["time"])
        parts = [_adif_field("CALL", s["call"]),
                 _adif_field("QSO_DATE", time.strftime("%Y%m%d", t)),
                 _adif_field("TIME_ON", time.strftime("%H%M%S", t)),
                 _adif_field("FREQ", f"{s['freq_khz'] / 1000.0:.6f}"),
                 ]
        m = s.get("mode", "CW")
        if m.startswith("PSK"):
            parts += [_adif_field("MODE", "PSK"), _adif_field("SUBMODE", m)]
        elif m.startswith("RTTY"):
            parts.append(_adif_field("MODE", "RTTY"))
        elif m.startswith("AMTOR"):
            parts.append(_adif_field("MODE", "AMTORFEC"))
        elif m.startswith("PACTOR"):
            parts.append(_adif_field("MODE", "PAC"))
        else:
            parts.append(_adif_field("MODE", "CW"))
        if s.get("band"):
            parts.append(_adif_field("BAND", s["band"]))
        if s.get("entity"):
            parts.append(_adif_field("COUNTRY", s["entity"]))
        if my_call:
            parts.append(_adif_field("STATION_CALLSIGN", my_call))
        parts.append(_adif_field("COMMENT", f"Spot skimmer: {s['snr']} dB, {s['wpm']} {'WPM' if m == 'CW' else 'Bd'}"))
        lines.append("".join(parts) + "<EOR>")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
