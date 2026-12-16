# MakerDash – Text-Hilfen für beide Displays
#
# bitmap_label zeichnet ein Bitmap pro Text statt einer Kachel pro Buchstabe – deutlich schneller.
# Bei BDF-Schriften hält es aber die Schrifthöhe für die Oberlänge und zentriert auf einen vom Text
# abhängigen Kasten: Texte rutschten 6–9 Pixel nach unten. Mit Anker oben (y = 0) liegt die Schrift
# dagegen immer gleich; die Tabelle KORREKTUR rechnet darauf um, sodass y die Mitte der Großbuchstaben
# (bei Anker y = 0,5) bzw. ihre Oberkante (y = 0) meint – wie bei label.Label.

from adafruit_display_text import bitmap_label

# Werte je Schrift: (Höhe der Großbuchstaben, Abstand Ankerpunkt -> Oberkante Großbuchstaben)
KORREKTUR = {}
_anker_y = {}


def korrektur(font, versalhoehe, abstand):
    KORREKTUR[id(font)] = (versalhoehe, abstand)


def _y_korrigiert(font, ay, y):
    k = KORREKTUR.get(id(font))
    if k is None:
        return y
    return y - int(ay * k[0]) - k[1]


def text(font, t, anker, pos, farbe=0xFFFFFF):
    ax, ay = anker
    bdf = id(font) in KORREKTUR
    lbl = bitmap_label.Label(font, text=t, color=farbe, anchor_point=(ax, 0) if bdf else anker,
                             anchored_position=(pos[0], _y_korrigiert(font, ay, pos[1])))
    _anker_y[id(lbl)] = (ay, pos[1])
    return lbl


def platzieren(lbl, x, y):
    """Wie anchored_position = (x, y), aber mit der Korrektur für BDF-Schriften."""
    ay = _anker_y[id(lbl)][0]
    _anker_y[id(lbl)] = (ay, y)
    lbl.anchored_position = (x, _y_korrigiert(lbl.font, ay, y))


def schrift_setzen(lbl, font, t):
    """Schrift und Text ändern; die Höhe wird für die neue Schrift neu berechnet."""
    if lbl.font is not font:
        # erst leeren: die neue Schrift kennt evtl. nicht alle Zeichen des alten Texts (Ziffern-Schrift)
        if lbl.text:
            lbl.text = ""
        lbl.font = font
        ay, y = _anker_y[id(lbl)]
        lbl.anchored_position = (lbl.anchored_position[0], _y_korrigiert(font, ay, y))
    if lbl.text != t:
        lbl.text = t


def breite(font, t):
    b = 0
    for c in t:
        g = font.get_glyph(ord(c))
        b += g.shift_x if g else 7
    return b


_gekuerzt = {}


def kuerzen(font, t, platz):
    """Kürzt t mit "." am Ende, bis es in platz Pixel passt."""
    schluessel = (id(font), t, platz)
    if schluessel in _gekuerzt:
        return _gekuerzt[schluessel]
    kurz = t
    while len(kurz) > 3 and breite(font, kurz) > platz:
        kurz = kurz[:-1]
    if kurz != t:
        kurz = kurz[:-1].rstrip() + "."
    if len(_gekuerzt) > 60:
        _gekuerzt.clear()
    _gekuerzt[schluessel] = kurz
    return kurz
