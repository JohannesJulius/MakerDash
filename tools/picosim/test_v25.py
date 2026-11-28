"""Firmware 2.5: Bluetooth-Menü mit allen gekoppelten Geräten (Zustand 3/4 = nur über Windows)."""
import sim
from sim import CLOCK, ENC, KEYQ, _Ev, Stop, render
ser = sim.usb_cdc.data
shots = []
def pc(line): ser.rx += (line + "\n").encode()
def press(): KEYQ.append(_Ev(True)); KEYQ.append(_Ev(False))
def turn(n): ENC["pos"] += n
def shot(t): shots.append((t, render()))
def sent(): return [l for l in "".join(ser.tx).split("\n") if l and not l.startswith(("F\t", "PONG"))]
def steps():
    yield 2.5
    pc("PING"); pc("APPS\tSpotify"); pc("OUTS\t0\tLautsprecher"); pc("INS\t0\tUSB-Mikrofon"); pc("F3\tSpotify\t0")
    pc("LABELS\tSystem\tMikrofon\tSpotify"); pc("CFG\tbrightness\t100\tsaver\t0\toverlay\t1")
    pc("MIXS\t1\t-1\tSpotify")
    pc("BT\tWH-1000XM4\t1\t80\tMX Master 3S\t4\t55\tJBL Flip 6\t0\t-1\tGalaxy S24\t3\t-1\tKeychron K2\t3\t-1")
    yield 0.3
    press(); yield 0.1; turn(5); yield 0.1; press(); yield 0.1; shot("1 alle Geräte, Maus mit Akku")
    turn(4); yield 0.1; shot("2 nach unten: Handy, Tastatur")
    turn(-1); yield 0.1; press(); yield 0.2; shot("3 Handy: am PC")
    assert sent()[-1] == "BTCON\tGalaxy S24\t1", sent()
    yield 2.0
    press(); yield 0.1; turn(5); yield 0.1; press(); yield 0.1; turn(1); yield 0.1; press(); yield 0.1
    assert sent()[-1] == "BTCON\tMX Master 3S\t0", sent()
    yield 2.0
    press(); yield 0.1; turn(5); yield 0.1; press(); yield 0.1; turn(2); yield 0.1; press(); yield 0.1; shot("4 JBL verbinden -> ...")
    assert sent()[-1] == "BTCON\tJBL Flip 6\t1", sent()
    raise Stop
class Scen:
    def __init__(self): self.g = steps(); self.wait_until = 0
    def tick(self):
        if CLOCK[0] >= self.wait_until: self.wait_until = CLOCK[0] + next(self.g)
sim.run("../../firmware/code.py", Scen())
from PIL import Image, ImageDraw
W, H = 532, 286
sheet = Image.new("L", (2 * W, 2 * H), 90); d = ImageDraw.Draw(sheet)
for i, (t, im) in enumerate(shots):
    x, y = (i % 2) * W, (i // 2) * H; d.text((x + 4, y + 6), t, fill=255); sheet.paste(im, (x + 10, y + 24))
sheet.save("sheet_v25.png"); print("ok", len(shots), sent()[-4:])
