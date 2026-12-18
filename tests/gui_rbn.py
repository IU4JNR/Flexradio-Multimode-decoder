"""Prova GUI della scheda 'Spot RBN' con un finto server RBN (sotto xvfb)."""
import os
import sys
import tempfile
import time

os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["FLEXCW_NO_DISCLAIMER"] = "1"
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from test_rbn import FakeRbn
from flexcw import gui
from flexcw.config import SdrConfig

fake = FakeRbn()
c = SdrConfig()
c.rbn_enabled, c.rbn_host, c.rbn_port, c.my_call = True, "127.0.0.1", fake.port, "IU4JNR"
c.save()
app = gui.App("flex")
app.geometry("1280x900")
t0 = time.time()
while time.time() - t0 < 12:
    app.update()
    time.sleep(0.05)
    if len(app.rbn_all) >= 5 and app._tick_n > 30:
        break
app._refresh_rbn()
rows = [app.rbn_tv.item(i, "values") for i in app.rbn_tv.get_children()]
print("righe:", len(rows), rows[:2])
assert len(rows) == 5, rows
# filtro: solo NA -> EU
for k, v in app.rbn_from_v.items():
    v.set(k == "NA")
for k, v in app.rbn_to_v.items():
    v.set(k == "EU")
app._rbn_filters()
rows = [app.rbn_tv.item(i, "values") for i in app.rbn_tv.get_children()]
assert len(rows) == 1 and rows[0][2] == "IU4JNR" and rows[0][8] == "NA→EU", rows
assert app.cfg.rbn_from == "NA" and app.cfg.rbn_to == "EU"
assert app.view.rbn_marks and app.view.rbn_marks[0][1] == "IU4JNR"
# spento
app.rbn_on.set(False)
app._rbn_toggle()
assert not app.rbn_tv.get_children()
app.update()
if len(sys.argv) > 1:
    app.rbn_on.set(True)
    app._rbn_filters()
    app.update()
    try:
        from PIL import ImageGrab
    except Exception:
        pass
app._close()
print("OK")
