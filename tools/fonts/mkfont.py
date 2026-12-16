"""Erzeugt die BDF-Schriften für das runde Display aus Barlow (SIL Open Font License).
Aufruf: python3 tools/fonts/mkfont.py <Barlow-Medium.ttf> <Barlow-SemiBold.ttf>
Ergebnis: firmware/fonts/rund_*.bdf (1 Bit, ohne Kantenglättung – so zeigt sie displayio an)."""
import os
import sys
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TEXT = "".join(chr(c) for c in range(32, 127)) + "äöüÄÖÜß°"
ZAHL = " 0123456789%-."
medium, semibold = sys.argv[1], sys.argv[2]
FONTS = [  # Name, Datei, Pixelgröße, Zeichen, eng
    ("rund_klein", medium, 18, TEXT, False),
    ("rund_menue", medium, 24, TEXT, False),
    ("rund_gross", semibold, 34, TEXT, False),
    # eng: Ober-/Unterlänge nur so groß wie die Zeichen selbst. bitmap_label macht seinen Kasten so
    # hoch wie die Schrift – mit eng ist das Bild der großen Prozentzahl ~40 % kleiner und muss bei
    # jedem Faderschritt entsprechend weniger übertragen werden.
    ("rund_zahl", semibold, 64, ZAHL, True),
]


UMLAUT = {"ä": "a", "ö": "o", "ü": "u", "Ä": "A", "Ö": "O", "Ü": "U"}


def punkte_trennen(img, f, basis, x0, y0):
    """In kleinen Größen verschmelzen die beiden Umlaut-Punkte zu einem Strich ("ũ").
    Alles über dem Grundbuchstaben wird durch zwei getrennte Punkte ersetzt."""
    w, h = img.size
    b = Image.new("1", (w, h), 0)
    db = ImageDraw.Draw(b)
    db.fontmode = "1"
    db.text((-x0, -y0), basis, font=f, fill=1)
    oben = min((y for y in range(h) for x in range(w) if b.getpixel((x, y))), default=h)
    spalten = [x for x in range(w) for y in range(oben) if img.getpixel((x, y))]
    if not spalten:
        return
    zeilen = [y for y in range(oben) for x in range(w) if img.getpixel((x, y))]
    links, rechts, y1, y2 = min(spalten), max(spalten), min(zeilen), max(zeilen)
    zusammen = all(any(img.getpixel((x, y)) for y in range(y1, y2 + 1)) for x in range(links, rechts + 1))
    if not zusammen:
        return                                  # Punkte sind schon getrennt
    d = max(2, (rechts - links + 1) // 3)       # Punktgröße
    dh = max(1, min(d, oben - 1))               # Höhe, mit einem Pixel Abstand zum Buchstaben
    for y in range(oben):
        for x in range(w):
            img.putpixel((x, y), 0)
    for x in list(range(links, links + d)) + list(range(rechts - d + 1, rechts + 1)):
        for y in range(oben - 1 - dh, oben - 1):
            img.putpixel((x, y), 1)


def bdf(name, path, size, chars, eng=False):
    f = ImageFont.truetype(path, size)
    ascent, descent = f.getmetrics()
    glyphs = []
    for ch in chars:
        adv = round(f.getlength(ch))
        x0, y0, x1, y1 = f.getbbox(ch)
        w, h = max(1, x1 - x0), max(1, y1 - y0)
        img = Image.new("1", (w, h), 0)
        d = ImageDraw.Draw(img)
        d.fontmode = "1"
        d.text((-x0, -y0), ch, font=f, fill=1)
        if ch in UMLAUT:
            punkte_trennen(img, f, UMLAUT[ch], x0, y0)
        rows = []
        nb = (w + 7) // 8
        for y in range(h):
            v = 0
            for x in range(w):
                if img.getpixel((x, y)):
                    v |= 1 << (nb * 8 - 1 - x)
            rows.append("%0*X" % (nb * 2, v))
        if ch == " ":
            w, h, x0, rows = 1, 1, 0, ["00"]
            y1 = ascent
        glyphs.append((ord(ch), adv, w, h, x0, ascent - y1, rows))
    if eng:
        ascent = max(g[5] + g[3] for g in glyphs)
        descent = max(0, -min(g[5] for g in glyphs))
    out = ["STARTFONT 2.1", "FONT -MakerDash-%s-%d" % (name, size), "SIZE %d 75 75" % size,
           "FONTBOUNDINGBOX %d %d 0 %d" % (max(g[1] for g in glyphs), ascent + descent, -descent),
           "STARTPROPERTIES 3", "FONT_ASCENT %d" % ascent, "FONT_DESCENT %d" % descent,
           'COPYRIGHT "Barlow, SIL Open Font License 1.1"', "ENDPROPERTIES", "CHARS %d" % len(glyphs)]
    for code, adv, w, h, xo, yo, rows in glyphs:
        out += ["STARTCHAR U+%04X" % code, "ENCODING %d" % code, "SWIDTH %d 0" % (adv * 1000 // size),
                "DWIDTH %d 0" % adv, "BBX %d %d %d %d" % (w, h, xo, yo), "BITMAP"] + rows + ["ENDCHAR"]
    out.append("ENDFONT")
    p = os.path.join(ROOT, "firmware", "fonts", name + ".bdf")
    open(p, "w").write("\n".join(out) + "\n")
    print(p, len(glyphs), "Zeichen,", os.path.getsize(p) // 1024, "KB, Ascent", ascent)


for n, p, s, c, e in FONTS:
    bdf(n, p, s, c, e)
