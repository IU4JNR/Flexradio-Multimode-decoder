"""Interfaccia di registrazione: disclaimer IT/EN, banner a 20 minuti, blocco a 30, attivazione con codice."""
import os, sys, tempfile, time
d = tempfile.mkdtemp()
os.environ["APPDATA"] = d
os.environ["HOME"] = d
os.environ["FMD_NO_STARTUP_DIALOG"] = "1"
os.environ["FMD_NO_UPDATE_CHECK"] = "1"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from flexcw import i18n, license as L, ed25519
from flexcw.gui import App, LicenseDialog


def texts(w, out):
    try:
        out.add(str(w.cget("text")))
    except Exception:
        pass
    for c in w.winfo_children():
        texts(c, out)


sk = os.urandom(32); pub = ed25519.public_key(sk).hex()
for lang in ("it", "en"):
    i18n.read_install_lang = lambda l=lang: l
    cfgf = os.path.join(d, "SDRMultimodeDecoder", "config.json")
    app = App("flex"); app.update()
    app.lic.pub_hex = pub
    assert app.cfg.ui_lang == lang
    assert not app.lic.licensed and app.btn_reg.winfo_ismapped()
    assert not app.lic_banner.winfo_ismapped()
    # disclaimer nella lingua dell'installazione
    dlg = LicenseDialog(app, startup=True); app.update()
    t = set(); texts(dlg, t); j = " ".join(t)
    if lang == "it":
        assert "GRATUITO" in j and "HARDWARE" in j and "Continua con la prova" in j, j[:300]
    else:
        assert "FREE software" in j and "HARDWARE" in j and "Continue with the trial" in j, j[:300]
    assert app.lic.__class__.__name__ == "LicenseState" and L.hardware_id() in str(dlg.hw.get())
    dlg.destroy()
    # banner dopo 20 minuti
    app.lic.t0 -= L.BANNER_AT + 5
    app._tick_body(); app.update()
    assert app.lic_banner.winfo_ismapped()
    txt = app.lic_text.cget("text")
    assert ("smetterà di funzionare" in txt) if lang == "it" else ("will stop working" in txt), txt
    # blocco a 30 minuti
    app.lic.t0 -= L.TRIAL_SECONDS
    app._tick_body(); app.update()
    assert app._blocked and not app.ctl.connected
    # attivazione col codice giusto: sblocca e nasconde banner/pulsante
    dlg = LicenseDialog(app); app.update()
    dlg.code.insert("1.0", "XXXX-YYYY"); dlg._activate()
    assert "XXXX" not in dlg.msg.cget("text") and dlg.msg.cget("text") == L.texts(lang)["bad"]
    dlg.code.delete("1.0", "end"); dlg.code.insert("1.0", L.make_code(sk, L.hardware_id()))
    dlg._activate(); app.update()
    assert app.lic.licensed and not app._blocked
    assert not app.lic_banner.winfo_ismapped() and not app.btn_reg.winfo_ismapped()
    app.after(2000, lambda: None)
    app.destroy()
    try:
        os.remove(L.key_path())
    except OSError:
        pass
    print("ok", lang)
print("OK")
