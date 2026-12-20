"""Firmware 2.7: Fader 3 "abholen" nach dem Neubelegen (wie Pickup am DJ-Controller).
Der PC schickt F3\t<name>\t1\t<Abholpunkt>; Fader 3 wird erst frei, wenn er den Punkt erreicht oder
überfährt. Ohne Punkt (-1 oder ältere App) gilt wie bisher "ganz runter".
Aufruf: cd tools/picosim && python3 test_abholen.py   (prüft OLED und rundes Display)"""
import os
import subprocess
import sys

if "SIM_DISPLAY" not in os.environ:
    for art in ("oled", "rund"):
        r = subprocess.run([sys.executable, __file__], env=dict(os.environ, SIM_DISPLAY=art))
        if r.returncode:
            sys.exit(r.returncode)
    sys.exit(0)

import sim
from sim import CLOCK, Stop
ART = os.environ["SIM_DISPLAY"]
ser = sim.usb_cdc.data
shots = []
PINS = ("GP28", "GP27", "GP26")
def setf(i, v): sim.ADC[PINS[i]] = int(400 + v * (65535 - 800))
def pc(line): ser.rx += (line + "\n").encode()
def shot(t): shots.append((t, sim.render_rund() if ART == "rund" else sim.render()))
def f_werte(n):
    """Alle Werte, die der Pico seit dem letzten Aufruf für Fader n gemeldet hat."""
    tx = "".join(ser.tx); ser.tx.clear()
    return [int(l.split("\t")[2]) for l in tx.split("\n") if l.startswith("F\t%d\t" % n)]
def f3_werte(): return f_werte(3)
def gesperrt(i=2): return sim.G["sperre"][i]

def steps():
    setf(0, 0.5); setf(1, 0.5); setf(2, 0.2)
    yield 3.0
    pc("PING"); pc("APPS\tSpotify\tDiscord"); pc("OUTS\t0\tLautsprecher"); pc("INS\t0\tUSB-Mikrofon")
    pc("F3\tSpotify\t0"); pc("LABELS\tSystem\tMikrofon\tSpotify"); pc("CFG\tbrightness\t100\tsaver\t0\toverlay\t1")
    yield 0.5
    f3_werte()

    # 1) Neues Programm steht lauter (60 %) als der Fader (20 %): erst hochschieben
    pc("F3\tDiscord\t1\t600"); yield 0.3
    assert gesperrt() and sim.G["sperr_ziel"][2] == 600, sim.G["sperr_ziel"]
    yield 2.0
    while not sim.G["ui"].lbl_hinweis.text:  # Hinweis blinkt: im sichtbaren Moment fotografieren
        yield 0.1
    shot("1 Startbild: hoch auf 60 %")
    setf(2, 0.4); yield 0.3
    assert gesperrt() and f3_werte() == [], "darf vor dem Abholpunkt nichts senden"
    shot("2 Fader bei 40 %, noch gesperrt")
    yield 2.0
    while not sim.G["ui"].lbl_hinweis.text:
        yield 0.1
    shot("3 Startbild bei 40 %")
    setf(2, 0.75); yield 0.3                  # Punkt überfahren (ohne genau zu treffen)
    w = f3_werte()
    assert not gesperrt() and w and w[-1] > 600, w
    shot("4 überfahren: frei")
    yield 2.0

    # 2) von oben: Fader 90 %, neues Ziel 30 % -> runter
    setf(2, 0.9); yield 0.3; f3_werte()
    pc("F3\tSpotify\t1\t300"); yield 0.3
    assert gesperrt()
    setf(2, 0.5); yield 0.3
    assert gesperrt() and f3_werte() == []
    shot("5 runter auf 30 %")
    yield 2.0
    while not sim.G["ui"].lbl_hinweis.text:
        yield 0.1
    shot("6 Startbild: runter auf 30 %")
    setf(2, 0.305); yield 0.3                 # knapp daneben reicht (FANG)
    assert not gesperrt() and f3_werte(), "Abholpunkt getroffen"
    yield 2.0

    # 3) Fader steht schon am Punkt: sofort frei
    w = sim.G["fader"][2].wert
    pc("F3\tDiscord\t1\t%d" % (w + 5)); yield 0.3
    assert not gesperrt(), "steht schon richtig"
    yield 2.0

    # 4) Punkt unbekannt (-1) und ältere App (ohne Feld): wie bisher ganz runter
    for zeile in ("F3\tSpotify\t1\t-1", "F3\tDiscord\t1"):
        pc(zeile); yield 0.3
        assert gesperrt() and sim.G["sperr_ziel"][2] is None, zeile
        setf(2, 0.6); yield 0.3
        assert gesperrt(), "ohne Punkt nur ganz unten frei"
        if zeile.count("\t") == 2:
            yield 2.0
            while not sim.G["ui"].lbl_hinweis.text:
                yield 0.1
            shot("7 ältere App: ganz runter")
        setf(2, 0.0); yield 0.3
        assert not gesperrt()
        setf(2, 0.5); yield 0.3
        yield 2.0
    

    # 5) ab App 2.9: Systemlautstärke am PC verstellt (Tastatur) -> Fader 1 abholen
    setf(0, 0.3); yield 0.5; f_werte(1)
    pc("LABELS\tSystem\tMikrofon\tDiscord"); pc("LOCK\t1\t700"); yield 0.3
    assert gesperrt(0) and sim.G["sperr_ziel"][0] == 700 and not gesperrt(), sim.G["sperre"]
    yield 2.0
    shot("8 System am PC auf 70 %: Startbild")
    setf(0, 0.5); yield 0.3
    assert gesperrt(0) and f_werte(1) == [], "Fader 1 darf vor dem Punkt nichts senden"
    shot("9 Fader 1 bei 50 %: hoch auf 70 %")
    pc("LOCK\t1\t400"); yield 0.3            # nochmal am PC verstellt: neuer Punkt, jetzt runter
    assert gesperrt(0) and sim.G["sperr_ziel"][0] == 400
    setf(0, 0.45); yield 0.3
    assert gesperrt(0)
    shot("10 neuer Punkt: runter auf 40 %")
    setf(0, 0.38); yield 0.3                   # überfahren
    w = f_werte(1)
    assert not gesperrt(0) and w and w[-1] < 400, w
    yield 2.0
    # Fader steht schon (fast) richtig: LOCK sperrt gar nicht erst
    w = sim.G["fader"][0].wert
    pc("LOCK\t1\t%d" % (w + 8)); yield 0.3
    assert not gesperrt(0)
    raise Stop

class Scen:
    def __init__(self): self.g = steps(); self.wait_until = 0
    def tick(self):
        if CLOCK[0] >= self.wait_until: self.wait_until = CLOCK[0] + next(self.g)

sim.run("../../firmware/code.py", Scen())
from PIL import Image, ImageDraw
W, H = shots[0][1].size
cols = 3
rows = (len(shots) + cols - 1) // cols
sheet = Image.new("RGB", (cols * (W + 16), rows * (H + 34)), (60, 60, 64)); d = ImageDraw.Draw(sheet)
for i, (t, im) in enumerate(shots):
    x, y = (i % cols) * (W + 16), (i // cols) * (H + 34)
    d.text((x + 8, y + 8), t, fill=(255, 255, 255)); sheet.paste(im.convert("RGB"), (x + 8, y + 26))
sheet.save("sheet_abholen_%s.png" % ART)
print("ok", ART, len(shots), "Bilder")
