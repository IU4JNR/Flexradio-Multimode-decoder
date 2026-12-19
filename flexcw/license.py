"""Registrazione del programma: codice hardware + codice di attivazione firmato (Ed25519) inviato dall'autore.

Il programma e' gratuito (donazione volontaria). La registrazione serve all'autore per conoscere diffusione e utilizzo.
Senza codice il programma funziona 30 minuti per ogni avvio (banner dopo 20 minuti), poi si blocca e va riavviato.
Le versioni "beta" non richiedono codice."""
import base64
import hashlib
import os
import re
import sys
import time

from . import __version__, ed25519
from .license_pub import PUBLIC_KEY_HEX

LICENSE_EMAIL = "iu4jnr@gmail.com"
TRIAL_SECONDS = 30 * 60          # durata della prova a ogni avvio
BANNER_AT = 20 * 60              # dopo 20 minuti compare l'avviso
MSG_PREFIX = b"SDRMMD1|"
HW_RE = re.compile(r"\b[0-9A-F]{4}(?:-[0-9A-F]{4}){3}\b")


# ------------------------------------------------------------------ hardware
def _hw_parts():
    parts = []
    if sys.platform.startswith("win"):
        try:
            import winreg
            def rd(root, key, name, view=0):
                try:
                    with winreg.OpenKey(root, key, 0, winreg.KEY_READ | view) as k:
                        return str(winreg.QueryValueEx(k, name)[0])
                except OSError:
                    return ""
            parts.append(rd(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", "MachineGuid", winreg.KEY_WOW64_64KEY))
            bios = r"HARDWARE\DESCRIPTION\System\BIOS"
            for n in ("SystemManufacturer", "SystemProductName", "BaseBoardManufacturer", "BaseBoardProduct", "BIOSVendor"):
                parts.append(rd(winreg.HKEY_LOCAL_MACHINE, bios, n))
            parts.append(rd(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString"))
        except Exception:
            pass
    else:
        for p in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
            try:
                parts.append(open(p).read().strip())
                break
            except OSError:
                continue
        try:
            for n in ("product_uuid", "board_name", "sys_vendor"):
                parts.append(open(f"/sys/class/dmi/id/{n}").read().strip())
        except OSError:
            pass
    if not any(parts):
        import uuid
        parts = [f"{uuid.getnode():012x}"]
    return parts


_hw_cache = None


def hardware_id():
    """Codice hardware nel formato XXXX-XXXX-XXXX-XXXX (impronta SHA-256 anonima di macchina, scheda madre e CPU)."""
    global _hw_cache
    if _hw_cache is None:
        h = hashlib.sha256((MSG_PREFIX.decode() + "|".join(p.strip().lower() for p in _hw_parts())).encode()).hexdigest()[:16].upper()
        _hw_cache = "-".join(h[i:i + 4] for i in range(0, 16, 4))
    return _hw_cache


# ------------------------------------------------------------------ codici
def _message(hw):
    return MSG_PREFIX + hw.replace("-", "").upper().encode()


def make_code(secret, hw):
    """Usata dal generatore dell'autore: firma il codice hardware e lo formatta a gruppi di 5 caratteri."""
    sig = ed25519.sign(secret, _message(hw))
    s = base64.b32encode(sig).decode().rstrip("=")
    return "-".join(s[i:i + 5] for i in range(0, len(s), 5))


def parse_code(text):
    s = re.sub(r"[^A-Za-z2-7]", "", text or "").upper()
    if len(s) < 100:
        return None
    s = s[:104] if len(s) >= 104 else s
    s += "=" * (-len(s) % 8)
    try:
        sig = base64.b32decode(s)
    except Exception:
        return None
    return sig if len(sig) == 64 else None


def verify_code(code, hw=None, pub_hex=None):
    sig = parse_code(code)
    if not sig:
        return False
    try:
        pub = bytes.fromhex(pub_hex or PUBLIC_KEY_HEX)
    except ValueError:
        return False
    return ed25519.verify(pub, _message(hw or hardware_id()), sig)


def is_beta():
    return "beta" in __version__.lower()


def key_path():
    from .config import config_dir
    return os.path.join(config_dir(), "license.key")


def load_saved():
    try:
        return open(key_path(), encoding="utf-8").read().strip()
    except OSError:
        return ""


def save_code(code):
    with open(key_path(), "w", encoding="utf-8") as f:
        f.write(code.strip() + "\n")


class LicenseState:
    """Stato della registrazione e del tempo di prova dell'avvio corrente (orologio monotono)."""

    def __init__(self, pub_hex=None):
        self.pub_hex = pub_hex
        self.t0 = time.monotonic()
        self.licensed = False
        self.reload()

    def reload(self):
        self.licensed = is_beta() or verify_code(load_saved(), pub_hex=self.pub_hex)
        return self.licensed

    def activate(self, code):
        if verify_code(code, pub_hex=self.pub_hex):
            save_code(code)
            self.licensed = True
            return True
        return False

    @property
    def needs_code(self):
        return not self.licensed

    def elapsed(self):
        return time.monotonic() - self.t0

    def remaining(self):
        return max(0.0, TRIAL_SECONDS - self.elapsed())

    def phase(self):
        """'ok' (registrata o prova iniziale) / 'banner' (ultimi 10 minuti) / 'expired'."""
        if self.licensed:
            return "ok"
        e = self.elapsed()
        if e >= TRIAL_SECONDS:
            return "expired"
        return "banner" if e >= BANNER_AT else "ok"


# ------------------------------------------------------------------ testi (lingua dell'installazione)
TEXTS = {
    "it": {
        "title": "Registrazione",
        "disclaimer": ("SDR Multimode Decoder è un software GRATUITO e tale resterà; una donazione è volontaria e non dà alcun vantaggio.\n\n"
                       "Per la piena funzionalità il programma richiede una REGISTRAZIONE gratuita: l'autore (IU4JNR) invia per email un codice "
                       "di attivazione e così conosce diffusione e utilizzo del software. Senza registrazione il programma funziona 30 minuti "
                       "a ogni avvio; dopo 20 minuti compare un avviso e allo scadere dei 30 minuti si blocca e va riavviato.\n\n"
                       "Il codice è legato all'HARDWARE: se cambi computer o componenti principali (scheda madre, processore) "
                       "o reinstalli Windows serve una nuova registrazione.\n\n"
                       "Privacy: all'autore arrivano solo i dati che invii tu con la richiesta (codice hardware, che è un'impronta anonima, "
                       "e facoltativamente nominativo e nome), usati solo per statistiche; puoi chiederne la cancellazione scrivendo allo stesso indirizzo."),
        "hw": "Codice hardware",
        "copy": "Copia",
        "call": "Nominativo (facoltativo)",
        "name": "Nome (facoltativo)",
        "request": "Richiedi il codice via email",
        "copyreq": "Copia il testo della richiesta",
        "code": "Codice di attivazione ricevuto",
        "activate": "Attiva",
        "later": "Continua con la prova (30 minuti)",
        "close": "Chiudi",
        "ok": "Registrazione completata. Grazie!",
        "bad": "Codice non valido per questo computer. Controlla di averlo copiato per intero.",
        "registered": "Programma registrato.",
        "banner": "Versione non registrata: smetterà di funzionare tra {m} min {s:02d} s. Registrati (gratis) per usarla senza limiti.",
        "banner_btn": "Registrati…",
        "expired_title": "Tempo di prova scaduto",
        "expired": "La versione non registrata ha esaurito i 30 minuti di funzionamento.\nRiavvia il programma (30 minuti a ogni avvio) oppure registrati: la registrazione è gratuita.",
        "mail_subject": "Richiesta registrazione SDR Multimode Decoder {v}",
        "mail_body": "Richiesta di registrazione - SDR Multimode Decoder {v}\nCodice hardware: {hw}\nNominativo: {call}\nNome: {name}\n",
        "btn": "Registrazione…",
        "trial": "Prova (non registrata)",
    },
    "en": {
        "title": "Registration",
        "disclaimer": ("SDR Multimode Decoder is FREE software and will remain so; a donation is voluntary and gives no advantage.\n\n"
                       "Full functionality requires a free REGISTRATION: the author (IU4JNR) sends an activation code by email, which lets him know "
                       "how widely the software is distributed and used. Without registration the program works for 30 minutes at every start; "
                       "after 20 minutes a notice appears and when the 30 minutes expire it stops and must be restarted.\n\n"
                       "The code is tied to the HARDWARE: if you change computer or main components (motherboard, processor) "
                       "or reinstall Windows, a new registration is required.\n\n"
                       "Privacy: the author only receives the data you send with the request (hardware code, an anonymous fingerprint, "
                       "and optionally callsign and name), used only for statistics; you can ask for its deletion by writing to the same address."),
        "hw": "Hardware code",
        "copy": "Copy",
        "call": "Callsign (optional)",
        "name": "Name (optional)",
        "request": "Request the code by email",
        "copyreq": "Copy the request text",
        "code": "Activation code received",
        "activate": "Activate",
        "later": "Continue with the trial (30 minutes)",
        "close": "Close",
        "ok": "Registration complete. Thank you!",
        "bad": "Code not valid for this computer. Check that you copied it in full.",
        "registered": "Program registered.",
        "banner": "Unregistered version: it will stop working in {m} min {s:02d} s. Register (free) to use it without limits.",
        "banner_btn": "Register…",
        "expired_title": "Trial time expired",
        "expired": "The unregistered version has used up its 30 minutes.\nRestart the program (30 minutes at every start) or register: registration is free.",
        "mail_subject": "SDR Multimode Decoder {v} registration request",
        "mail_body": "Registration request - SDR Multimode Decoder {v}\nHardware code: {hw}\nCallsign: {call}\nName: {name}\n",
        "btn": "Registration…",
        "trial": "Trial (unregistered)",
    },
}


def texts(lang):
    return TEXTS["en" if lang == "en" else "it"]


def request_text(lang, call="", name=""):
    t = texts(lang)
    return t["mail_body"].format(v=__version__, hw=hardware_id(), call=call.strip(), name=name.strip())


def mailto_url(lang, call="", name=""):
    from urllib.parse import quote
    t = texts(lang)
    return (f"mailto:{LICENSE_EMAIL}?subject={quote(t['mail_subject'].format(v=__version__))}"
            f"&body={quote(request_text(lang, call, name))}")
