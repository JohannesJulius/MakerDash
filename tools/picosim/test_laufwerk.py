"""Firmware 2.9: Laufwerk CIRCUITPY ausgeblendet, Befehl DRIVE, PONG-Felder, STATS, Fader-Bremse.
Aufruf: cd tools/picosim && python3 test_laufwerk.py"""
import os
import subprocess
import sys

FALL = os.environ.get("FALL")
if not FALL:
    for fall in ("versteckt", "app"):
        r = subprocess.run([sys.executable, __file__], env=dict(os.environ, FALL=fall))
        if r.returncode:
            sys.exit(r.returncode)
    print("ok test_laufwerk")
    sys.exit(0)

import sim
from sim import CLOCK, Stop

SETTINGS = 'DASH_DISPLAY = "oled"\nDASH_FADER1 = "GP28"\n'
sim.SIM_FILES["/settings.toml"] = SETTINGS
sim.SIM_FILES["/boot_out.txt"] = "Adafruit CircuitPython 10\nboot.py output:\nDASHBOOT 3 %s\n" % (
    "LAUFWERK APP" if FALL == "app" else "")


def fnv(text):
    h = 0x811C9DC5
    for b in text.encode():
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return "%08x" % h


ser = sim.usb_cdc.data
PINS = ("GP28", "GP27", "GP26")
def setf(i, v): sim.ADC[PINS[i]] = int(400 + v * (65535 - 800))
def pc(line): ser.rx += (line + "\n").encode()
def zeilen():
    tx = "".join(ser.tx); ser.tx.clear()
    return [l for l in tx.split("\n") if l]
ergebnis = {}
mitschnitt = []
mitschreiben = [False]


def steps():
    setf(0, 0.2); setf(1, 0.5); setf(2, 0.5)
    yield 3.0
    assert sim.sup.runtime.autoreload is False, "autoreload muss aus sein"
    zeilen()
    pc("PING"); yield 0.2
    pong = [l for l in zeilen() if l.startswith("PONG")][-1].split("\t")
    assert pong[4] == "1", pong
    assert pong[7] == ("1" if FALL == "app" else "0"), pong
    assert pong[8] == fnv(SETTINGS), (pong[8], fnv(SETTINGS))

    # STATS
    pc("STATS"); yield 0.2
    st = [l for l in zeilen() if l.startswith("STATS")][-1].split("\t")
    assert len(st) == 5 and all(x.isdigit() for x in st[1:]), st

    # Fader-Bremse: schnelle Bewegung -> Abstand >= 20 ms, letzter Wert kommt an
    zeilen()
    mitschnitt.clear(); mitschreiben[0] = True
    for k in range(40):
        setf(0, 0.2 + k * 0.015)
        yield 0.005
    yield 0.2
    mitschreiben[0] = False
    zeiten = list(mitschnitt)
    abstaende = [b[0] - a[0] for a, b in zip(zeiten, zeiten[1:])]
    assert len(zeiten) > 3 and min(abstaende) >= 0.019, abstaende
    assert zeiten[-1][1] == sim.G["fader"][0].wert, (zeiten[-1], sim.G["fader"][0].wert)
    ergebnis["fader"] = len(zeiten)

    if FALL == "app":
        pc("DRIVE"); yield 0.2
        assert "DRIVE\t1" in zeilen(), "Laufwerk ist schon offen"
        ergebnis["warten"] = True
        yield 700                             # 10 Minuten ohne Update -> Neustart (Laufwerk wieder zu)
        raise AssertionError("kein Neustart nach 10 Minuten")
    else:
        pc("DRIVE"); yield 2.0                # (das time.sleep vor dem Reset lässt die Uhr weiterlaufen)
        raise AssertionError("DRIVE hat nicht neu gestartet")


class Scen:
    def __init__(self): self.g = steps(); self.wait_until = 0
    def tick(self):
        if mitschreiben[0]:
            for l in zeilen():
                if l.startswith("F\t1\t"):
                    mitschnitt.append((CLOCK[0], int(l.split("\t")[2])))
        if CLOCK[0] >= self.wait_until: self.wait_until = CLOCK[0] + next(self.g)


try:
    sim.run("../../firmware/code.py", Scen())
    raise AssertionError("kein Neustart")
except sim.Reset:
    pass
assert sim.mc.nvm[1] == (0 if FALL == "app" else 0xD1), sim.mc.nvm[1]
print("ok", FALL, ergebnis)
