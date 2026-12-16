"""Erzeugt firmware/ring.bin für die drei Fader-Bögen auf dem runden Display: für jeden der
3 × 80 Schritte die Liste seiner Pixel. Aufbau (alles uint16, little endian):
  241 Startpositionen (Eintrag i = Ring*80 + Schritt, der letzte = Gesamtzahl), danach die Pixel
  als y*240 + x, nach Schritt sortiert.
Bewegt sich ein Fader, färbt die Firmware nur die Pixel zwischen altem und neuem Schritt um. Dadurch
überträgt displayio nur dieses kleine Stück statt des ganzen Bildschirms (wie bei einer Änderung der
Palette).
Die Maße müssen zu RINGE / SCHRITTE / START_GRAD / BOGEN_GRAD in firmware/anzeige_rund.py passen."""
import math
import os
import struct

GROESSE = 240
RINGE = ((106, 114), (95, 103), (84, 92))   # innen, außen – Fader 1 außen, Fader 3 innen
SCHRITTE = 80
START_GRAD, BOGEN_GRAD = -135.0, 270.0      # im Uhrzeigersinn ab 12 Uhr: von 7:30 über oben bis 4:30


def main():
    c = (GROESSE - 1) / 2
    schritte = [[] for _ in range(len(RINGE) * SCHRITTE)]
    for y in range(GROESSE):
        for x in range(GROESSE):
            dx, dy = x - c, y - c
            r = math.hypot(dx, dy)
            winkel = math.degrees(math.atan2(dx, -dy))       # 0 = oben, positiv = im Uhrzeigersinn
            anteil = (winkel - START_GRAD) / BOGEN_GRAD
            if not 0 <= anteil <= 1:
                continue
            for k, (ri, ra) in enumerate(RINGE):
                if ri <= r <= ra:
                    s = min(SCHRITTE - 1, int(anteil * SCHRITTE))
                    schritte[k * SCHRITTE + s].append(y * GROESSE + x)
    starts, pixel = [], []
    for liste in schritte:
        starts.append(len(pixel))
        pixel += liste
    starts.append(len(pixel))
    out = struct.pack("<%dH" % len(starts), *starts) + struct.pack("<%dH" % len(pixel), *pixel)
    ziel = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "firmware", "ring.bin")
    open(ziel, "wb").write(out)
    print(ziel, len(out), "Bytes")


main()
