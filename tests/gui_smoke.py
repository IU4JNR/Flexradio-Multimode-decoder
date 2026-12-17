"""Prova manuale della GUI con una radio simulata (serve un display: xvfb-run su Linux).

Uso: xvfb-run -a -s "-screen 0 1400x1000x24" python tests/gui_smoke.py [screenshot.png]
"""
import os
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ["APPDATA"] = tempfile.mkdtemp()

from flexcw import flexapi
from test_api import FakeRadio

STATIONS = [
    (-40000, 20, "CQ CQ DE I3ABC I3ABC K ", 1.0),
    (-22000, 24, "CQ DX DE JA1QRS JA1QRS K ", 0.7),
    (-8000, 18, "CQ TEST DE DL1XYZ DL1XYZ K ", 0.9),
    (6000, 22, "CQ CQ DE VK2ABC VK2ABC K ", 0.5),
    (18000, 26, "CQ DE ZS6XY ZS6XY K ", 0.6),
    (40000, 20, "CQ CQ DE JA9OUT JA9OUT K ", 1.0),      # 14090 kHz: FUORI dal bandplan, va ignorata
]
ADIF = ("<EOH>\n<CALL:5>I3ABC<BAND:3>20m<MODE:2>CW<EOR>\n"
        "<CALL:6>DL5ABC<BAND:3>40m<MODE:2>CW<EOR>\n")

out = sys.argv[1] if len(sys.argv) > 1 else "/tmp/gui.png"
port = 49950
flexapi.API_PORT = port
radio = FakeRadio(port, little=True, stations=STATIONS, secs=60)

from flexcw.gui import App

app = App()
app.cfg.telnet_port = 0
app.cfg.min_spot_snr = 3.0
app.ctl.warmup = 0.5
app.worked.path = None
app.worked.import_adif_text(ADIF, app.dxcc)
app.ip.set("127.0.0.1")
app._toggle()
t0 = time.time()
while time.time() - t0 < 38:
    app.update()
    time.sleep(0.05)
app.update()
subprocess.run(["import", "-window", "root", out], check=False)
base = out.rsplit(".", 1)[0]
# finestre regolabili
h0 = app.view.wf.winfo_height()
app.view.pw.sash_place(0, 0, app.view.spec.winfo_height() + 60)
for i in range(20):
    app.update(); time.sleep(0.05)
assert app.view.wf.winfo_height() < h0, "il separatore non ridimensiona il waterfall"
app.v_out.set(False); app._apply_layout(); app.update()
assert not app.main_pw.panes()[1:], "output nascosto"
app.v_wf.set(False); app._apply_layout(); app.update()
for i in range(20):
    app.update(); time.sleep(0.05)
subprocess.run(["import", "-window", "root", out.rsplit(".", 1)[0] + "_nowf.png"], check=False)
app.v_wf.set(True); app.v_out.set(True); app._apply_layout(); app.update()
assert len(app.view.pw.panes()) == 2 and len(app.main_pw.panes()) == 2
app._save_layout()
assert app.cfg.sash_spec > 0 and app.cfg.sash_main > 0
app._help(); app.update()
subprocess.run(["import", "-window", "root", out.rsplit(".", 1)[0] + "_help.png"], check=False)
for w in list(app.children.values()):
    if isinstance(w, __import__("tkinter").Toplevel):
        w.destroy()
# menu Modi: attiva RTTY e PSK, scegli il baud
app.mv["mode_rtty"].set(True); app.mv["mode_psk31"].set(True); app.baud_var.set("75")
app._modes_changed()
assert app.cfg.mode_rtty and app.cfg.mode_psk31 and app.cfg.rtty_baud == "75" and app.modes_btn.cget("text") == "Modi"
app.mv["mode_cw"].set(False); app.mv["mode_rtty"].set(False); app.mv["mode_psk31"].set(False)
app._modes_changed()
assert app.cfg.mode_cw                       # almeno un modo resta attivo
app.baud_var.set("auto"); app.mv["mode_rtty"].set(True); app._modes_changed()
app._settings()
for i in range(20):
    app.update(); time.sleep(0.05)
subprocess.run(["import", "-window", "root", base + "_set1.png"], check=False)
nb = app._dlg.children[[k for k in app._dlg.children if "notebook" in k][0]]
nb.select(1)
for i in range(20):
    app.update(); time.sleep(0.05)
subprocess.run(["import", "-window", "root", base + "_set2.png"], check=False)
nb.select(2)
subprocess.run(["import", "-window", "root", base + "_set3.png"], check=False)
for i in range(10):
    app.update(); time.sleep(0.05)
nb.select(3)
for i in range(10):
    app.update(); time.sleep(0.05)
subprocess.run(["import", "-window", "root", base + "_set4.png"], check=False)
app._dlg.destroy()
n0 = len(app.spots_all)
app.spots_all[0]["time"] -= 3600; app.spots_all[0]["heard"] -= 3600          # spot di un'ora fa: oltre la durata massima (30 min)
app._expire_spots()
assert len(app.spots_all) == n0 - 1, "max spot life non applicato"
assert not any(s["call"] == "JA9OUT" for s in app.spots_all), "spot fuori bandplan!"
print("spot:", [(s["call"], s["freq_khz"], s["entity"], s["status"]) for s in app.spots_all])
# zoom del panadapter
w0 = app.view.win[1] - app.view.win[0]
cx = int(app.view._x(14_010_000.0))
app.view.spec.event_generate("<MouseWheel>", delta=120, x=cx, y=60)
for i in range(15):
    app.update(); time.sleep(0.05)
app.view.spec.event_generate("<MouseWheel>", delta=120, x=cx, y=60)
for i in range(15):
    app.update(); time.sleep(0.05)
w1 = app.view.win[1] - app.view.win[0]
assert w1 < w0 * 0.7 and app.view.zoom, (w0, w1)
f0 = app.view._freq_at(cx)
assert abs(f0 - 14_010_000) < 1500, f0        # il punto sotto il cursore resta circa fermo
subprocess.run(["import", "-window", "root", out.rsplit(".", 1)[0] + "_zoom.png"], check=False)
app.view.reset_zoom()
for i in range(15):
    app.update(); time.sleep(0.05)
assert not app.view.zoom
# finestra di decodifica flottante: tasto destro sul panadapter vicino a I3ABC (14010 kHz)
from flexcw.gui import highlight_calls
t = "CQ CQ DE I3ABC K DL1XYZ DE I3ABC KN"
r, g = highlight_calls(t)
assert [t[a:b] for a, b in r] == ["I3ABC", "I3ABC"] and [t[a:b] for a, b in g] == ["DL1XYZ"], (r, g)
cx = app.view._x(14_010_000.0) if hasattr(app.view, "_x") else 100
app.view.spec.event_generate("<Button-3>", x=int(cx), y=60)
for i in range(30):
    app.update(); time.sleep(0.05)
assert len(app.decoders) == 1, "finestra di decodifica non aperta"
dw = app.decoders[0]
subprocess.run(["import", "-window", "root", out.rsplit(".", 1)[0] + "_dec.png"], check=False)
print("decoder:", repr(dw.text_all[-80:]), dw.txt.get("1.0", "end").strip()[-40:])
assert dw.text_all.strip(), "la finestra non mostra testo"
dw.geometry("600x300+100+100"); app.update()
assert dw.winfo_width() >= 500
app.view.spec.event_generate("<Button-3>", x=int(cx), y=60); app.update()
assert len(app.decoders) == 1                    # stesso canale: non duplica
dw.close()
app._clear_spots(); app.update()
assert not app.spots_all and not app.ctl.spots.seen and not app.spot_tv.get_children()
print("log:", app.log.get("1.0", "end").strip().splitlines()[-6:])
app.ctl.disconnect()
app.destroy()
