"""Rundes 1,28"-Display (GC9A01A): Startbild, Einblendungen, Menüs, Update und Schoner.
Läuft mit den echten Adafruit-Bibliotheken (pip install adafruit-blinka-displayio)."""
import os
os.environ["SIM_DISPLAY"] = "rund"
import sim
from sim import CLOCK, ENC, KEYQ, _Ev, Stop
assert sim.REAL, "test_rund braucht adafruit-blinka-displayio"
ser = sim.usb_cdc.data
shots = []
def pc(line): ser.rx += (line + "\n").encode()
def press(): KEYQ.append(_Ev(True)); KEYQ.append(_Ev(False))
def turn(n): ENC["pos"] += n
def shot(t): shots.append((t, sim.render_rund()))
def sent(): return [l for l in "".join(ser.tx).split("\n") if l and not l.startswith("F\t")]
PINS = ("GP28", "GP27", "GP26")
def setf(i, v): sim.ADC[PINS[i]] = int(400 + v * (65535 - 800))

def steps():
    setf(0, 0.62); setf(1, 0.35); setf(2, 0.5)
    yield 0.9; shot("1 Start-Animation")
    yield 2.0
    pc("PING")
    pc("APPS\tMusik\tSpotify\tDiscord\tGoogle Chrome\tAktives Fenster")
    pc("OUTS\t1\tLautsprecher\tKopfhörer (WH-1000XM4)")
    pc("INS\t0\tUSB-Mikrofon"); pc("F3\tSpotify\t0"); pc("LABELS\tSystem\tMikro-Boost\tSpotify")
    pc("SCALE\t100\t300\t100"); pc("CFG\tbrightness\t100\tsaver\t20\toverlay\t1")
    pc("MIXS\t1\t1\tMusik\tSpotify\tDiscord"); pc("MUTE\t0\tMikrofon")
    pc("BT\tWH-1000XM4\t1\t80\tMX Master 3S\t4\t12\tJBL Flip 6\t0\t-1\tGalaxy S24\t3\t-1")
    yield 0.5; shot("2 Startbild (MIX aktiv)")
    pong = [l for l in sent() if l.startswith("PONG")][-1]
    assert pong.split("\t")[5] == "rund" and pong.split("\t")[6] == "", pong
    pc("MUTE\t1\tMikrofon"); yield 0.3; shot("3 Einblendung stumm")
    yield 2.0; shot("4 Startbild: stumm + MIX")
    setf(1, 0.5); yield 0.4; shot("5 Fader 2 bewegt (Boost 150 %)")
    setf(0, 0.9); yield 0.4; shot("6 Fader 1 bewegt")
    yield 2.0
    press(); yield 0.1; turn(3); yield 0.2; shot("7 Hauptmenü: Mikro-Mix")
    turn(1); yield 0.1; press(); yield 0.2; shot("8 Bluetooth-Liste")
    turn(1); yield 0.2; shot("9 Bluetooth: Maus mit Akku")
    turn(-9); yield 0.1; press(); yield 0.1; turn(-4); yield 0.1; press(); yield 0.2; shot("10 Fader-3-Liste")
    turn(1); yield 0.1; press(); yield 0.3
    assert sent()[-1] == "SETAPP\tDiscord", sent()[-3:]
    shot("11 Fader 3 gesperrt: Hinweis")
    setf(2, 0.6); yield 0.4; shot("12 Fader 3 bewegt, noch gesperrt")
    setf(2, 0.0); yield 0.4; yield 2.0; shot("13 Fader 3 frei, Startbild")
    pc("UPDATING"); pc("PROGRESS\t40"); yield 0.2; shot("14 Update 40 %")
    pc("UPDATE_ABORT"); yield 0.2
    pc("F3\tSehr langer Programmname\t0"); pc("OUTS\t0\tLautsprecher (Realtek High Definition Audio)")
    yield 0.3; shot("15 lange Namen")
    yield 25; shot("16 Bildschirmschoner")
    ser.connected = False; yield 0.1; turn(1); yield 0.5; shot("17 kein PC")
    raise Stop

class Scen:
    def __init__(self): self.g = steps(); self.wait_until = 0
    def tick(self):
        if CLOCK[0] >= self.wait_until: self.wait_until = CLOCK[0] + next(self.g)

sim.run("../../firmware/code.py", Scen())
assert sim.G["ui"].ART == "rund", sim.G["ui"].ART
d = sim.DISPLAY["d"]
assert d.backlight_pin == "GP21" and d.rotation == 0 and d.bus[1:] == ("GP16", "GP17", "GP20", 40000000), (d.bus, d.backlight_pin)
from PIL import Image, ImageDraw
W = shots[0][1].width; cols = 4; rows = (len(shots) + cols - 1) // cols
sheet = Image.new("RGB", (cols * (W + 16), rows * (W + 34)), (60, 60, 64)); dr = ImageDraw.Draw(sheet)
for i, (t, im) in enumerate(shots):
    x, y = (i % cols) * (W + 16), (i // cols) * (W + 34)
    dr.text((x + 8, y + 8), t, fill=(255, 255, 255)); sheet.paste(im, (x + 8, y + 26))
sheet.save("sheet_rund.png"); print("ok", len(shots), "Bilder")
