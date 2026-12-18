"""Database dei nominativi noti (MASTER.DTA / MASTER.SCP) per la verifica dei call decodificati."""
import os
import re
import sys
import urllib.request

from .config import config_dir

CALL_RE = re.compile(
    r"^(?:[A-Z0-9]{1,3}/)?(?:[A-Z]{1,2}|[0-9][A-Z]|[A-Z][0-9])[0-9][A-Z]{1,4}(?:/[A-Z0-9]{1,4})?$")

# Indirizzi tentati in ordine (non verificati dal sandbox di sviluppo: se falliscono si usa "Carica da file")
MASTER_URLS = (
    "https://www.supercheckpartial.com/MASTER.DTA",
    "https://www.supercheckpartial.com/MASTER.SCP",
    "https://www.supercheckpartial.com/master.scp",
)
ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


def base_call(c):
    """Parte principale del nominativo (senza prefisso/suffisso di portatile)."""
    parts = c.split("/")
    if len(parts) == 1:
        return c
    return max(parts, key=lambda p: (len(p) >= 3 and any(ch.isdigit() for ch in p), len(p)))


def similar(a, b):
    """True se i due nominativi differiscono per un solo carattere (sostituito, aggiunto, tolto o scambiato)."""
    a, b = base_call(a), base_call(b)
    if a == b:
        return False
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la == lb:
        diff = [i for i in range(la) if a[i] != b[i]]
        if len(diff) == 1:
            return True
        return len(diff) == 2 and diff[1] == diff[0] + 1 and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]]
    if la < lb:
        a, b = b, a
    for i in range(len(a)):                  # a e' piu' lungo di un carattere
        if a[:i] + a[i + 1:] == b:
            return True
    return False


def variants(call):
    """Tutti i nominativi a distanza 1 da `call`."""
    out = set()
    n = len(call)
    for i in range(n):
        out.add(call[:i] + call[i + 1:])
        for ch in ALPHABET:
            out.add(call[:i] + ch + call[i + 1:])
        if i + 1 < n:
            out.add(call[:i] + call[i + 1] + call[i] + call[i + 2:])
    for i in range(n + 1):
        for ch in ALPHABET:
            out.add(call[:i] + ch + call[i:])
    out.discard(call)
    return out


class MasterDB:
    def __init__(self):
        self.calls = set()
        self.source = "nessuno"

    @property
    def count(self):
        return len(self.calls)

    def __contains__(self, call):
        return call in self.calls

    def near(self, call):
        """Nominativi del database a distanza 1 dal call decodificato."""
        return sorted(v for v in variants(call) if v in self.calls)

    # ------------------------------------------------------------------ lettura
    @staticmethod
    def parse(data):
        """Estrae i nominativi da testo (una riga o piu' call per riga, '#' = commento) oppure da un
        file binario .DTA (cerca le sequenze ASCII che hanno la forma di un nominativo)."""
        if isinstance(data, str):
            data = data.encode("latin-1", "ignore")
        sample = data[:4096]
        printable = sum(1 for b in sample if 32 <= b < 127 or b in (9, 10, 13))
        calls = set()
        if sample and printable / len(sample) > 0.95:
            for line in data.decode("latin-1").splitlines():
                if line.startswith("#"):
                    continue
                for tok in re.split(r"[\s,;]+", line.upper()):
                    if tok and CALL_RE.match(tok):
                        calls.add(tok)
        else:
            for m in re.finditer(rb"[A-Za-z0-9/]{4,12}", data):
                tok = m.group().decode("ascii").upper()
                if CALL_RE.match(tok):
                    calls.add(tok)
        return calls

    def load_bytes(self, data, source="file"):
        calls = self.parse(data)
        if len(calls) < 500:
            raise ValueError(f"{len(calls)} nominativi riconosciuti: formato non supportato. "
                             "Esporta il database in testo (MEdit) oppure usa MASTER.SCP.")
        self.calls, self.source = calls, source
        return len(calls)

    def load_file(self, path):
        with open(path, "rb") as f:
            return self.load_bytes(f.read(), os.path.basename(path))

    def auto_load(self, cfg_path=""):
        cands = [cfg_path] if cfg_path else []
        d = config_dir()
        cands += [os.path.join(d, n) for n in ("master.dta", "MASTER.DTA", "master.scp", "MASTER.SCP")]
        for p in cands:
            if p and os.path.isfile(p):
                try:
                    self.load_file(p)
                    return p
                except Exception:
                    continue
        return None

    @staticmethod
    def download(dest=None, urls=MASTER_URLS, timeout=30):
        """Scarica il database; ritorna il percorso salvato oppure None."""
        d = dest
        for u in urls:
            try:
                req = urllib.request.Request(u, headers={"User-Agent": "FlexMultimodeDecoder"})
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    data = r.read()
                MasterDB().load_bytes(data)                 # verifica che sia leggibile
                path = d or os.path.join(config_dir(), "master" + os.path.splitext(u)[1].lower())
                with open(path, "wb") as f:
                    f.write(data)
                return path
            except Exception:
                continue
        return None
