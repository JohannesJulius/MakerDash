"""Erzeugt firmware/ring.bin: 240×240 Bytes für die drei Fader-Bögen auf dem runden Display.
Jedes Pixel enthält 0 (Hintergrund) oder 1 + Ring*80 + Schritt – die Firmware färbt die Bögen
dann nur über die Palette ein. So kostet eine Fader-Bewegung keine Pixel-Rechnerei auf dem Pico.
Die Maße müssen zu RINGE / SCHRITTE / START_GRAD / BOGEN_GRAD in firmware/anzeige_rund.py passen."""
import math
import os

GROESSE = 240
RINGE = ((106, 114), (95, 103), (84, 92))   # innen, außen – Fader 1 außen, Fader 3 innen
SCHRITTE = 80
START_GRAD, BOGEN_GRAD = -135.0, 270.0      # im Uhrzeigersinn ab 12 Uhr: von 7:30 über oben bis 4:30


def main():
    c = (GROESSE - 1) / 2
    out = bytearray(GROESSE * GROESSE)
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
                    out[y * GROESSE + x] = 1 + k * SCHRITTE + s
    ziel = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "firmware", "ring.bin")
    open(ziel, "wb").write(out)
    print(ziel, len(out), "Bytes")


main()
