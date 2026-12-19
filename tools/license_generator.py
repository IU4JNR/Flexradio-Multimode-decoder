"""Generatore dei codici di attivazione di SDR Multimode Decoder (solo per l'autore).

  python tools/license_generator.py                 -> finestra grafica
  python tools/license_generator.py genkey          -> crea la coppia di chiavi (privata su file, pubblica in flexcw/license_pub.py)
  python tools/license_generator.py issue --request "testo email"  (oppure --hw XXXX-XXXX-XXXX-XXXX)

La chiave PRIVATA (sdrmmd_private.key) NON va mai messa nel repository ne' inviata a nessuno: chi la possiede puo' generare codici.
Ogni codice emesso viene registrato in licenses.csv (data, codice hardware, nominativo, nome, codice) per le statistiche."""
import argparse
import csv
import json
import os
import re
import sys
import time

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from flexcw import ed25519, license as L                      # noqa: E402

DEFAULT_KEY = "sdrmmd_private.key"
LOG = "licenses.csv"
PUB_FILE = os.path.join(ROOT, "flexcw", "license_pub.py")


def genkey(path=DEFAULT_KEY, patch=True):
    if os.path.exists(path):
        raise SystemExit(f"{path} esiste gia': non lo sovrascrivo (rinominalo se vuoi una nuova coppia di chiavi: i programmi gia' distribuiti "
                         "con la vecchia chiave pubblica non accetterebbero piu' i nuovi codici).")
    sk = os.urandom(32)
    with open(path, "w") as f:
        f.write(sk.hex() + "\n")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    pub = ed25519.public_key(sk).hex()
    if patch:
        s = open(PUB_FILE, encoding="utf-8").read()
        s = re.sub(r'PUBLIC_KEY_HEX = "[0-9a-f]*"', f'PUBLIC_KEY_HEX = "{pub}"', s)
        open(PUB_FILE, "w", encoding="utf-8").write(s)
    return pub


def load_key(path):
    sk = bytes.fromhex(open(path).read().strip())
    if len(sk) != 32:
        raise SystemExit("chiave privata non valida")
    return sk


def parse_request(text):
    m = L.HW_RE.search((text or "").upper())
    if not m:
        raise ValueError("codice hardware non trovato nel testo (formato XXXX-XXXX-XXXX-XXXX)")
    def field(*names):
        for n in names:
            r = re.search(rf"^\s*{n}\s*:\s*(.*)$", text, re.I | re.M)
            if r:
                return r.group(1).strip()
        return ""
    return m.group(0), field("Nominativo", "Callsign"), field("Nome", "Name")


def issue(key_path, hw, call="", name="", log=LOG):
    sk = load_key(key_path)
    if not L.HW_RE.fullmatch(hw.upper()):
        raise ValueError("codice hardware non valido")
    code = L.make_code(sk, hw.upper())
    assert L.verify_code(code, hw.upper(), ed25519.public_key(sk).hex())
    new = not os.path.exists(log)
    with open(log, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["data", "codice_hardware", "nominativo", "nome", "codice_attivazione"])
        w.writerow([time.strftime("%Y-%m-%d %H:%M"), hw.upper(), call, name, code])
    return code


REPLY = {
    "it": "Ciao{who},\necco il codice di attivazione di SDR Multimode Decoder per il tuo computer (codice hardware {hw}).\n"
          "Menu Registrazione… -> incolla il codice -> Attiva.\n\nCodice:\n{code}\n\n73 de IU4JNR\n",
    "en": "Hello{who},\nhere is the SDR Multimode Decoder activation code for your computer (hardware code {hw}).\n"
          "Registration… -> paste the code -> Activate.\n\nCode:\n{code}\n\n73 de IU4JNR\n",
}


def reply_text(lang, hw, code, call=""):
    return REPLY[lang].format(who=f" {call}" if call else "", hw=hw, code=code)


def gui():
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    cfgp = os.path.join(os.path.expanduser("~"), ".sdrmmd_generator.json")
    try:
        cfg = json.load(open(cfgp))
    except Exception:
        cfg = {}
    r = tk.Tk()
    r.title("SDR Multimode Decoder - Generatore codici")
    fr = ttk.Frame(r, padding=12)
    fr.pack(fill="both", expand=True)
    kp = tk.StringVar(value=cfg.get("key", DEFAULT_KEY))
    ttk.Label(fr, text="Chiave privata:").grid(row=0, column=0, sticky="w")
    ttk.Entry(fr, textvariable=kp, width=56).grid(row=0, column=1, padx=6)

    def browse():
        p = filedialog.askopenfilename(title="Chiave privata", filetypes=[("Chiave", "*.key"), ("Tutti", "*.*")])
        if p:
            kp.set(p)
    ttk.Button(fr, text="Sfoglia…", command=browse).grid(row=0, column=2)

    def newkey():
        p = filedialog.asksaveasfilename(title="Dove salvare la nuova chiave privata", initialfile=DEFAULT_KEY, defaultextension=".key")
        if not p:
            return
        try:
            pub = genkey(p, patch=False)
        except SystemExit as e:
            messagebox.showerror("Chiave", str(e))
            return
        kp.set(p)
        r.clipboard_clear(); r.clipboard_append(pub)
        messagebox.showinfo("Nuova chiave", "Chiave privata salvata (NON condividerla).\nChiave pubblica (copiata negli appunti), da mettere in "
                            f"flexcw/license_pub.py prima di compilare:\n\n{pub}")
    ttk.Button(fr, text="Nuova chiave…", command=newkey).grid(row=0, column=3, padx=6)
    ttk.Label(fr, text="Testo della richiesta ricevuta per email (o solo il codice hardware):").grid(row=1, column=0, columnspan=4, sticky="w", pady=(10, 2))
    req = tk.Text(fr, height=6, width=84)
    req.grid(row=2, column=0, columnspan=4)
    lang = tk.StringVar(value="it")
    ttk.Radiobutton(fr, text="Risposta in italiano", value="it", variable=lang).grid(row=3, column=0, sticky="w", pady=6)
    ttk.Radiobutton(fr, text="Reply in English", value="en", variable=lang).grid(row=3, column=1, sticky="w")
    out = tk.Text(fr, height=9, width=84)
    state = {}

    def gen():
        try:
            hw, call, name = parse_request(req.get("1.0", "end"))
            code = issue(kp.get(), hw, call, name)
        except Exception as e:
            messagebox.showerror("Errore", str(e))
            return
        cfg["key"] = kp.get()
        try:
            json.dump(cfg, open(cfgp, "w"))
        except OSError:
            pass
        state.update(hw=hw, code=code, call=call)
        out.delete("1.0", "end")
        out.insert("1.0", reply_text(lang.get(), hw, code, call))

    def copy():
        r.clipboard_clear(); r.clipboard_append(out.get("1.0", "end"))

    def mail():
        import webbrowser
        from urllib.parse import quote
        webbrowser.open("mailto:?subject=" + quote("SDR Multimode Decoder - codice di attivazione") + "&body=" + quote(out.get("1.0", "end")))
    b = ttk.Frame(fr)
    b.grid(row=4, column=0, columnspan=4, sticky="w")
    ttk.Button(b, text="Genera codice", command=gen).pack(side="left")
    ttk.Button(b, text="Copia risposta", command=copy).pack(side="left", padx=6)
    ttk.Button(b, text="Apri email di risposta", command=mail).pack(side="left")
    out.grid(row=5, column=0, columnspan=4, pady=8)
    r.mainloop()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd")
    g = sp.add_parser("genkey")
    g.add_argument("--out", default=DEFAULT_KEY)
    i = sp.add_parser("issue")
    i.add_argument("--key", default=DEFAULT_KEY)
    i.add_argument("--request")
    i.add_argument("--hw")
    i.add_argument("--call", default="")
    i.add_argument("--name", default="")
    a = ap.parse_args()
    if a.cmd == "genkey":
        print("Chiave pubblica scritta in flexcw/license_pub.py:", genkey(a.out))
        print(f"Chiave privata: {a.out}  (NON metterla nel repository)")
    elif a.cmd == "issue":
        if a.request:
            hw, call, name = parse_request(a.request)
        elif a.hw:
            hw, call, name = a.hw, a.call, a.name
        else:
            raise SystemExit("serve --request oppure --hw")
        print(issue(a.key, hw, call or a.call, name or a.name))
    else:
        gui()


if __name__ == "__main__":
    main()
