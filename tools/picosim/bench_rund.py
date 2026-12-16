"""Misst, wie viele Pixel das runde Display beim Fader-Bewegen neu übertragen muss.
displayio schickt pro Bild nur die "schmutzigen" Bereiche; die Zahl ist ein gutes Maß für die
Zeit pro Bild auf dem Pico (240×240 = 57 600 Pixel = ganzer Bildschirm).
Aufruf: cd tools/picosim && python3 bench_rund.py   (Ausgabe: Pixel je Durchlauf, Mittel/Max)"""
import os
os.environ["SIM_DISPLAY"] = "rund"
import sim
from sim import CLOCK, Stop
assert sim.REAL, "bench_rund braucht adafruit-blinka-displayio"
ser = sim.usb_cdc.data
PINS = ("GP28", "GP27", "GP26")
def setf(i, v): sim.ADC[PINS[i]] = int(400 + v * (65535 - 800))
def pc(line): ser.rx += (line + "\n").encode()
messen = [False]; werte = []

def flaeche():
    from displayio._area import Area
    root = sim.DISPLAY["d"].root_group
    areas = []
    root._get_refresh_areas(areas)
    root._finish_refresh()
    # wie displayio: überlappende Bereiche werden vereinigt, wir nehmen die Hüllfläche je Bereich
    return sum((a.x2 - a.x1) * (a.y2 - a.y1) for a in areas)

def steps():
    setf(0, 0.2); setf(1, 0.35); setf(2, 0.5)
    yield 3.0
    pc("PING"); pc("F3\tSpotify\t0"); pc("LABELS\tSystem\tMikro\tSpotify"); pc("CFG\tbrightness\t100\tsaver\t0\toverlay\t1")
    yield 0.5
    flaeche()
    setf(0, 0.21); yield 0.6                 # Einblendung öffnen (erstes Bild darf groß sein)
    flaeche()
    messen[0] = True
    v = 0.21
    for _ in range(60):                       # langsam hochschieben: ~0,5 % pro Durchlauf
        v += 0.005; setf(0, v); yield 0.005
    messen[0] = False
    raise Stop

class Scen:
    def __init__(self): self.g = steps(); self.wait_until = 0
    def tick(self):
        if messen[0]:
            werte.append(flaeche())
        if CLOCK[0] >= self.wait_until: self.wait_until = CLOCK[0] + next(self.g)

sim.run("../../firmware/code.py", Scen())
bewegt = [w for w in werte if w]
print("Durchläufe mit Änderung: %d, Pixel je Bild: Mittel %d, Max %d (ganzer Bildschirm 57600)"
      % (len(bewegt), sum(bewegt) / max(1, len(bewegt)), max(bewegt or [0])))
