"""Popup di scelta SmartSDR / AetherSDR / TCI all'avvio, in italiano e in inglese."""
import os, sys, tempfile
d = tempfile.mkdtemp()
os.environ["APPDATA"] = d
os.environ["HOME"] = d
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from flexcw import i18n
from flexcw.gui import App, ClientChoiceDialog


def texts(w, out):
    for k in ("text",):
        try:
            out.add(str(w.cget(k)))
        except Exception:
            pass
    for c in w.winfo_children():
        texts(c, out)


for lang in ("it", "en"):
    i18n.read_install_lang = lambda l=lang: l
    if lang == "en":
        os.remove(os.path.join(d, "flexcw.json")) if os.path.exists(os.path.join(d, "flexcw.json")) else None
    app = App("flex")
    app.update()
    app.cfg.ui_lang_inst = ""
    dlg = ClientChoiceDialog(app)
    app.update()
    t = set(); texts(dlg, t)
    joined = " ".join(t)
    assert "SmartSDR" in t and "AetherSDR" in t and "TCI" in t, t
    if lang == "en":
        assert "Do not ask me again at startup" in t, t
        assert "Scegli" not in joined
    dlg.v.set("tci"); dlg.ask.set(True)
    dlg.ok(); app.update()
    assert app.cfg.client == "tci" and app.cfg.protocol == "tci" and app.cfg.ask_client is False
    app.destroy()
    print("ok", lang)
print("OK")

# pulsante di aggiornamento
from flexcw import updater
os.environ["FMD_NO_STARTUP_DIALOG"] = "1"
i18n.read_install_lang = lambda: "it"
app = App("flex"); app.update()
assert not app.btn_update.winfo_ismapped()
fake = {"tag_name": "v99.0", "assets": [{"browser_download_url": updater.ALLOWED_PREFIX + "v99.0/x.exe"}], "html_url": "u", "body": ""}
app._check_update_async(lambda url: fake)
import time
t0 = time.time()
while not app._update_info and time.time() - t0 < 5:
    app.update(); time.sleep(0.1)
    app._tick_body()
app.update()
assert app._update_info and app._update_info["version"] == "99.0", app._update_info
assert app.btn_update.winfo_ismapped() and "99.0" in app.btn_update.cget("text")
app.destroy()
print("ok update button")

# registrazione volontaria: nessuna limitazione, solo un'email pronta
from flexcw import registration
import urllib.parse
for lang in ("it", "en"):
    i18n.read_install_lang = lambda l=lang: l
    app = App("flex"); app.update()
    assert app.btn_reg.winfo_ismapped()
    from flexcw.gui import RegistrationDialog
    d = RegistrationDialog(app); app.update()
    d.call.set("IU4JNR"); d.name.set("Mario")
    u = registration.mailto_url(lang, "IU4JNR", "Mario")
    assert u.startswith("mailto:iu4jnr@gmail.com?") and "IU4JNR" in urllib.parse.unquote(u)
    assert ("VOLONTARIA" if lang == "it" else "VOLUNTARY") in registration.texts(lang)["info"]
    d.destroy()
    app.destroy()
print("ok registration")
