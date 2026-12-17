"""Fumo GUI dell'edizione SDRconnect: avvio, titolo, impostazioni, manuale, collegamento a un finto server."""
import os, sys, time, tempfile
os.environ["FLEXCW_NO_DISCLAIMER"] = "1"
os.environ["APPDATA"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
from flexcw.gui import App
from flexcw.sdrconnect import SdrConnectController
from test_sdrconnect import FakeSdrConnect

fake = FakeSdrConnect(secs=20, stations=[(-20000, 22, "CQ CQ DE I3ABC I3ABC K ", 1.0)])
app = App("sdrconnect")
assert "SDRconnect" in app.title() and "1.0.1 beta" in app.title(), app.title()
assert isinstance(app.ctl, SdrConnectController) and app.cfg.telnet_port == 7301
app.cfg.telnet_port = 0
app.ctl.wait_s = 2.0
app.ip.set(f"127.0.0.1:{fake.port}")
app._toggle()
t0 = time.time()
while time.time() - t0 < 25:
    app.update(); time.sleep(0.05)
    if app.ctl.engine and any(s["call"] == "I3ABC" for s in app.spots_all):
        break
for i in range(40):
    app.update(); time.sleep(0.05)
print("spot:", [s["call"] for s in app.spots_all], "titolo:", app.title())
assert any(s["call"] == "I3ABC" for s in app.spots_all)
app._settings(); app.update(); app._dlg.destroy()
app._help(); app.update()
app._toggle(); app.update()
app.destroy()
print("OK")
