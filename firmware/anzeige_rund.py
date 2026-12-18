# MakerDash – Anzeige auf dem runden 1,28"-TFT (GC9A01A, 240×240, SPI)
#
# Gleiche Schnittstelle wie anzeige_oled.py. Aufbau des Startbilds:
#   - drei Bögen am Rand zeigen die Fader (außen Fader 1, innen Fader 3), Lücke unten
#   - in der Mitte das Programm auf Fader 3 und darunter das Ausgabegerät
#   - unten in der Lücke Marken für "stumm" und "MIX"
# Bewegt man einen Fader, leuchtet sein Bogen auf und die Mitte zeigt Name und Prozent.
# Die Bögen kommen aus ring.bin (Pixelliste je Fader-Schritt, tools/mkring.py). Bewegt sich ein
# Fader, werden nur die Pixel zwischen altem und neuem Schritt umgefärbt – displayio überträgt dann
# nur dieses Stück. Die Palette (und damit der ganze Bildschirm) ändert sich nur, wenn die Bögen
# hell/gedämpft wechseln (Einblendung an/aus).

import array
import math
import time
import busio
import displayio
import fourwire
import vectorio
from adafruit_bitmap_font import bitmap_font
from adafruit_gc9a01a import GC9A01A
from einstellungen import cfg_int, cfg_pin
from schrift import korrektur, text, platzieren, schrift_setzen, kuerzen, breite

ART = "rund"

# ---------- Display ----------
displayio.release_displays()
_bl = cfg_pin("DASH_TFT_BL", "GP21")
_spi = busio.SPI(clock=cfg_pin("DASH_TFT_SCK", "GP18"), MOSI=cfg_pin("DASH_TFT_MOSI", "GP19"))
_bus = fourwire.FourWire(_spi, command=cfg_pin("DASH_TFT_DC", "GP16"), chip_select=cfg_pin("DASH_TFT_CS", "GP17"),
                         reset=cfg_pin("DASH_TFT_RST", "GP20"), baudrate=cfg_int("DASH_TFT_HZ", 40000000))
_kw = {"width": 240, "height": 240, "rotation": cfg_int("DASH_TFT_ROTATION", 0) % 360}
if _bl is not None:
    _kw["backlight_pin"] = _bl
display = GC9A01A(_bus, **_kw)

# ---------- Farben (wie in der App: Graphit, Elfenbein, Bernstein nur für Pegel) ----------
SCHWARZ = 0x000000
TEXT = 0xECEBE6
GEDAEMPFT = 0x9A9890
DUNKEL = 0x6F6E69
SPUR = 0x2A2C31
SPUR_DUNKEL = 0x1C1D21
BERNSTEIN = 0xE8A23A
BERNSTEIN_HELL = 0xFFC766
BERNSTEIN_DUNKEL = 0x5C4320
GESPERRT = 0x55585F
ROT = 0xE2685D
FLAECHE = 0x2E3036

FONT_KLEIN = bitmap_font.load_font("/fonts/rund_klein.bdf")
FONT_MENUE = bitmap_font.load_font("/fonts/rund_menue.bdf")
FONT_GROSS = bitmap_font.load_font("/fonts/rund_gross.bdf")
FONT_ZAHL = bitmap_font.load_font("/fonts/rund_zahl.bdf")
# gemessen mit den echten Bibliotheken (tools/picosim/test_rund.py prüft das)
korrektur(FONT_KLEIN, 12, 10)
korrektur(FONT_MENUE, 18, 11)
korrektur(FONT_GROSS, 24, 17)
korrektur(FONT_ZAHL, 47, 1)
ZEICHEN = "".join(chr(c) for c in range(32, 127)) + "äöüÄÖÜß°"

M = 120                                     # Mitte
RINGE = ((106, 114), (95, 103), (84, 92))   # muss zu tools/mkring.py passen
SCHRITTE = 80
START_GRAD, BOGEN_GRAD = -135.0, 270.0


def _pal(farbe):
    p = displayio.Palette(1)
    p[0] = farbe
    return p


def _punkt(grad, r):
    w = math.radians(grad)
    return M + r * math.sin(w), M - r * math.cos(w)


def rechteck(farbe, w, h, x, y):
    return vectorio.Rectangle(pixel_shader=_pal(farbe), width=w, height=h, x=x, y=y)


class Pille:
    """Abgerundetes Feld mit Text (Marken "MIX", "stumm", Menü-Auswahl)."""

    def __init__(self, farbe, textfarbe, font, h):
        self.h = h
        p = _pal(farbe)
        self.g = displayio.Group()
        self.rect = vectorio.Rectangle(pixel_shader=p, width=1, height=h, x=0, y=0)
        self.l = vectorio.Circle(pixel_shader=p, radius=h // 2, x=0, y=h // 2)
        self.r = vectorio.Circle(pixel_shader=p, radius=h // 2, x=0, y=h // 2)
        self.lbl = text(font, "", (0.5, 0.5), (0, h // 2), farbe=textfarbe)
        for e in (self.rect, self.l, self.r, self.lbl):
            self.g.append(e)
        self.breite = 0

    def setzen(self, t, mitte_x, y):
        """Text setzen und waagrecht um mitte_x zentrieren (y = Oberkante)."""
        if self.lbl.text != t:
            self.lbl.text = t
        w = breite(self.lbl.font, t) + 2
        self.breite = w + self.h
        x0 = int(mitte_x - w / 2)
        self.rect.x, self.rect.width = x0, max(1, w)
        self.l.x, self.r.x = x0, x0 + w
        platzieren(self.lbl, int(mitte_x), self.h // 2)
        self.g.y = y


# ---------- Ringe ----------
# Farbnummern: 0 Hintergrund, 1..3 leerer Teil von Ring 0..2, 4..6 gefüllter Teil
ring_bmp = displayio.Bitmap(240, 240, 7)
ring_pal = displayio.Palette(7)
ring_pal[0] = SCHWARZ


def _ring_laden():
    n = 3 * SCHRITTE + 1
    starts = array.array("H", range(n))
    with open("/ring.bin", "rb") as f:
        f.readinto(starts)
        pixel = array.array("H", range(starts[n - 1]))
        f.readinto(pixel)
    for k in range(3):
        for j in range(starts[k * SCHRITTE], starts[(k + 1) * SCHRITTE]):
            ring_bmp[pixel[j]] = 1 + k
    return starts, pixel


_starts, _pixel = _ring_laden()
ring_tg = displayio.TileGrid(ring_bmp, pixel_shader=ring_pal)
_farben = [None] * 7
_stufen = [0, 0, 0]
_stand = {"werte": [0, 0, 0], "skala": [100, 100, 100], "gesperrt": False, "fokus": None}
_abholen = [None, 0, False]       # Abholpunkt für Fader 3 (None = ganz runter), Prozent, nach oben?


def _farbe(i, f):
    if _farben[i] != f:
        _farben[i] = f
        ring_pal[i] = f


def _ring_faerben(k, stufe, voll, leer):
    _farbe(1 + k, leer)
    _farbe(4 + k, voll)
    alt = _stufen[k]
    if stufe == alt:
        return
    basis = k * SCHRITTE
    if stufe > alt:
        a, b, wert = _starts[basis + alt], _starts[basis + stufe], 4 + k
    else:
        a, b, wert = _starts[basis + stufe], _starts[basis + alt], 1 + k
    bmp, px = ring_bmp, _pixel
    for j in range(a, b):
        bmp[px[j]] = wert
    _stufen[k] = stufe


def _ringe_zeichnen():
    werte, skala, gesperrt, fokus = _stand["werte"], _stand["skala"], _stand["gesperrt"], _stand["fokus"]
    for k in range(3):
        stufe = (max(0, min(1000, werte[k])) * SCHRITTE + 500) // 1000
        voll, leer = BERNSTEIN, SPUR
        if k == 2 and gesperrt:
            voll = GESPERRT
        if fokus is not None:
            if fokus == k:
                voll = GESPERRT if (k == 2 and gesperrt) else BERNSTEIN_HELL
            else:
                voll, leer = BERNSTEIN_DUNKEL, SPUR_DUNKEL
        _ring_faerben(k, stufe, voll, leer)
        # Punkt bei 100 %, wenn der Fader weiter reicht (Mikro-Boost)
        p = boost_punkte[k]
        if k == 2 and gesperrt and _abholen[0] is not None:
            p.hidden = True                         # dort sitzt jetzt der Abholpunkt
        elif skala[k] > 100:
            x, y = _punkt(START_GRAD + BOGEN_GRAD * 100 / skala[k], (RINGE[k][0] + RINGE[k][1]) / 2)
            if (p.x, p.y) != (int(x), int(y)):
                p.x, p.y = int(x), int(y)
            if p.hidden:
                p.hidden = False
        elif not p.hidden:
            p.hidden = True
    ziel = _abholen[0]
    if gesperrt and ziel is not None:
        x, y = _punkt(START_GRAD + BOGEN_GRAD * ziel / 1000, (RINGE[2][0] + RINGE[2][1]) / 2)
        if (abhol_punkt.x, abhol_punkt.y) != (int(x), int(y)):
            abhol_punkt.x, abhol_punkt.y = int(x), int(y)
        if abhol_punkt.hidden:
            abhol_punkt.hidden = False
    elif not abhol_punkt.hidden:
        abhol_punkt.hidden = True


# ---------- Startbild (dient auch als Einblendung) ----------
haupt = displayio.Group()
haupt.append(ring_tg)
boost_punkte = []
for k in range(3):
    c = vectorio.Circle(pixel_shader=_pal(TEXT), radius=3, x=0, y=0)
    c.hidden = True
    boost_punkte.append(c)
    haupt.append(c)
# Abholpunkt auf dem Bogen von Fader 3, solange er gesperrt ist (heller Punkt mit dunklem Rand)
abhol_punkt = displayio.Group()
abhol_punkt.append(vectorio.Circle(pixel_shader=_pal(SCHWARZ), radius=7, x=0, y=0))
abhol_punkt.append(vectorio.Circle(pixel_shader=_pal(BERNSTEIN_HELL), radius=5, x=0, y=0))
abhol_punkt.hidden = True
haupt.append(abhol_punkt)

mitte_start = displayio.Group()
lbl_titel = text(FONT_KLEIN, "Fader 3", (0.5, 0.5), (M, 66), farbe=GEDAEMPFT)
lbl_name = text(FONT_GROSS, "", (0.5, 0.5), (M, 101), farbe=TEXT)
aus_g = displayio.Group()
# Lautsprecher-Symbol aus zwei Formen
aus_g.append(rechteck(GEDAEMPFT, 4, 6, 0, -3))
aus_g.append(vectorio.Polygon(pixel_shader=_pal(GEDAEMPFT), points=[(3, -3), (9, -8), (9, 8), (3, 3)], x=0, y=0))
lbl_ausgabe = text(FONT_KLEIN, "", (0, 0.5), (15, 0), farbe=GEDAEMPFT)
aus_g.append(lbl_ausgabe)
aus_g.y = 138
lbl_hinweis = text(FONT_KLEIN, "", (0.5, 0.5), (M, 138), farbe=BERNSTEIN)
for e in (lbl_titel, lbl_name, aus_g, lbl_hinweis):
    mitte_start.append(e)
haupt.append(mitte_start)

marken = displayio.Group()
pille_stumm = Pille(ROT, SCHWARZ, FONT_KLEIN, 22)
pille_mix = Pille(BERNSTEIN, SCHWARZ, FONT_KLEIN, 22)
marken.append(pille_stumm.g)
marken.append(pille_mix.g)
haupt.append(marken)

mitte_overlay = displayio.Group()
ov_name = text(FONT_MENUE, "", (0.5, 0.5), (M, 74), farbe=GEDAEMPFT)
ov_wert = text(FONT_ZAHL, "", (0.5, 0.5), (M, 118), farbe=TEXT)
ov_unter = text(FONT_KLEIN, "", (0.5, 0.5), (M, 160), farbe=GEDAEMPFT)
for e in (ov_name, ov_wert, ov_unter):
    mitte_overlay.append(e)
mitte_overlay.hidden = True
haupt.append(mitte_overlay)

# ---------- Menü: Auswahl bleibt in der Mitte, die Liste läuft durch ----------
ZEILEN = 5
ZEILE_Y = (48, 84, 120, 156, 192)
# nutzbare Breite je Zeile (Kreis-Sehne minus Rand)
ZEILE_BREITE = (132, 180, 196, 180, 132)
menue = displayio.Group()
menue_titel = text(FONT_KLEIN, "", (0.5, 0.5), (M, 22), farbe=DUNKEL)
menue.append(menue_titel)
auswahl = displayio.Group()
auswahl.append(rechteck(FLAECHE, 192, 38, 24, 101))
auswahl.append(vectorio.Circle(pixel_shader=_pal(FLAECHE), radius=19, x=24, y=120))
auswahl.append(vectorio.Circle(pixel_shader=_pal(FLAECHE), radius=19, x=216, y=120))
menue.append(auswahl)
zeilen = []
for i in range(ZEILEN):
    haupt_lbl = text(FONT_MENUE, "", (0, 0.5), (M, ZEILE_Y[i]), farbe=TEXT)
    wert_lbl = text(FONT_KLEIN, "", (0, 0.5), (M, ZEILE_Y[i]), farbe=GEDAEMPFT)
    menue.append(haupt_lbl)
    menue.append(wert_lbl)
    zeilen.append((haupt_lbl, wert_lbl))

# ---------- Update ----------
update_bild = displayio.Group()
upd_titel = text(FONT_MENUE, "Update", (0.5, 0.5), (M, 92), farbe=TEXT)
upd_text = text(FONT_KLEIN, "Wird installiert ...", (0.5, 0.5), (M, 124), farbe=GEDAEMPFT)
upd_spur = rechteck(SPUR, 150, 6, 45, 148)
upd_fuell = rechteck(BERNSTEIN, 1, 6, 45, 148)
for e in (upd_titel, upd_text, upd_spur, upd_fuell):
    update_bild.append(e)

# ---------- Bildschirmschoner: gedämpftes Logo, das langsam um die Mitte kreist ----------
schoner = displayio.Group()
logo = displayio.Group()
sch_knoepfe = []
for i in range(3):
    logo.append(rechteck(DUNKEL, 2, 20, 1 + i * 8, 0))
    k = rechteck(DUNKEL, 8, 4, i * 8 - 2, 8)
    logo.append(k)
    sch_knoepfe.append(k)
logo.append(text(FONT_MENUE, "MakerDash", (0, 0.5), (30, 10), farbe=DUNKEL))
LOGO_W = 30 + 112
schoner.append(logo)
sch_zeit = 0.0

GRUPPEN = {"menue": menue, "update": update_bild, "schoner": schoner}


def helligkeit_setzen(wert):
    try:
        display.brightness = max(0.02, min(1.0, wert))
    except Exception:
        pass                                    # ohne Hintergrundlicht-Pin: immer volle Helligkeit


def zeigen(ansicht):
    if ansicht in ("start", "overlay"):
        overlay = ansicht == "overlay"
        mitte_overlay.hidden = not overlay
        mitte_start.hidden = overlay
        marken.hidden = overlay
        if not overlay:
            _stand["fokus"] = None
            _ringe_zeichnen()
        display.root_group = haupt
    else:
        display.root_group = GRUPPEN[ansicht]


def schoner_schritt(t):
    global sch_zeit
    if t - sch_zeit < 0.05:
        return
    sch_zeit = t
    logo.x = int(M - LOGO_W / 2 + 34 * math.sin(t * 0.13))
    logo.y = int(M - 10 + 40 * math.sin(t * 0.21 + 1.0))
    for i, k in enumerate(sch_knoepfe):
        k.y = int(8 + 7 * math.sin(t * 1.6 + i * 2.1))


def start_animation(version):
    """Beim Einschalten: die drei Bögen laufen auf, in der Mitte erscheint das Logo."""
    for e in (mitte_start, marken):
        e.hidden = True
    mitte_overlay.hidden = False
    schrift_setzen(ov_name, FONT_MENUE, "")
    schrift_setzen(ov_wert, FONT_GROSS, "MakerDash")
    ov_wert.color = TEXT
    ov_unter.text = "v" + version
    ov_unter.hidden = True
    _stand["fokus"] = None
    display.root_group = haupt
    ziele = (250, 700, 450)
    t0 = time.monotonic()
    while True:
        t = time.monotonic() - t0
        if t > 1.6:
            break
        werte = []
        for i in range(3):
            p = max(0.0, min(1.0, (t - i * 0.12) / 0.8))
            p = 1 - (1 - p) ** 3                    # sanft abbremsen
            werte.append(int(p * ziele[i]))
        _stand["werte"] = werte
        _ringe_zeichnen()
        ov_unter.hidden = t < 1.0
        time.sleep(0.02)
    ov_unter.hidden = False
    return time.monotonic()


def schriften_vorladen():
    for f in (FONT_KLEIN, FONT_MENUE, FONT_GROSS):
        try:
            f.load_glyphs(ZEICHEN)
        except Exception:
            pass
    try:
        FONT_ZAHL.load_glyphs("0123456789%-. ")
    except Exception:
        pass


def menue_reset():
    pass


def menue_zeichnen(liste, cursor, titel=""):
    """liste: (Text, Rechts, Wert, Aktiv) – Aktiv=True wird bernsteinfarben."""
    if menue_titel.text != titel:
        menue_titel.text = titel
    for r in range(ZEILEN):
        idx = cursor + r - 2
        lbl, wlbl = zeilen[r]
        if not 0 <= idx < len(liste):
            if lbl.text:
                lbl.text = ""
            if wlbl.text:
                wlbl.text = ""
            continue
        t, rechts, wert, aktiv = liste[idx]
        rechts = rechts if isinstance(rechts, str) else ""
        abstand = abs(r - 2)
        if aktiv:
            farbe = BERNSTEIN if abstand < 2 else BERNSTEIN_DUNKEL
        elif abstand == 0:
            farbe = GEDAEMPFT if t.startswith("(") else TEXT
        else:
            farbe = GEDAEMPFT if abstand == 1 else DUNKEL
        wb = breite(FONT_KLEIN, rechts) + 8 if rechts else 0
        t = kuerzen(FONT_MENUE, t, ZEILE_BREITE[r] - wb)
        b = breite(FONT_MENUE, t) + wb
        x0 = int(M - b / 2)
        if lbl.text != t:
            lbl.text = t
        if lbl.color != farbe:
            lbl.color = farbe
        platzieren(lbl, x0, ZEILE_Y[r])
        if wlbl.text != rechts:
            wlbl.text = rechts
        if rechts:
            platzieren(wlbl, x0 + b - wb + 8, ZEILE_Y[r] + 1)
            wlbl.color = GEDAEMPFT if abstand < 2 else DUNKEL


def _gross(lbl, t, max_breite):
    """Großer Text; wird er zu breit, eine Stufe kleiner, dann gekürzt."""
    if breite(FONT_GROSS, t) <= max_breite:
        schrift_setzen(lbl, FONT_GROSS, t)
    else:
        schrift_setzen(lbl, FONT_MENUE, kuerzen(FONT_MENUE, t, max_breite))


def start_zeichnen(f3, pc_da, mute_an, mute_name, ausgabe, mix_an, gesperrt):
    _gross(lbl_name, f3, 150)
    if pc_da:
        lbl_titel.text, lbl_titel.color = "Fader 3", GEDAEMPFT
    else:
        lbl_titel.text, lbl_titel.color = "kein PC", ROT
    t = kuerzen(FONT_KLEIN, ausgabe, 130)
    if lbl_ausgabe.text != t:
        lbl_ausgabe.text = t
    aus_g.x = int(M - (15 + breite(FONT_KLEIN, t)) / 2)
    # Marken unten in der Lücke der Bögen
    # Platz innerhalb des innersten Bogens: rund 128 Pixel breit
    stumm = pc_da and mute_an
    mix = pc_da and mix_an and not gesperrt
    if mix:
        pille_mix.setzen("MIX", M, 0)
    if stumm:
        platz = 128 - pille_stumm.h - ((pille_mix.breite + 6) if mix else 0)
        m = mute_name + " aus"
        if breite(FONT_KLEIN, m) > platz:
            m = "stumm"
        pille_stumm.setzen(m, M, 0)
    if stumm and mix:
        gesamt = pille_stumm.breite + 6 + pille_mix.breite
        links = M - gesamt / 2
        pille_stumm.setzen(pille_stumm.lbl.text, links + pille_stumm.breite / 2, 0)
        pille_mix.setzen("MIX", links + pille_stumm.breite + 6 + pille_mix.breite / 2, 0)
    pille_stumm.g.hidden = not stumm
    pille_mix.g.hidden = not mix
    marken.y = 160


def abholen(ziel, prozent, hoch):
    neu = [ziel, prozent, hoch]
    if neu != _abholen:
        _abholen[:] = neu
        if display.root_group is haupt:
            _ringe_zeichnen()


def _sperr_text(vorne):
    ziel, prozent, hoch = _abholen
    if ziel is None:
        return vorne + " ganz runter"
    t = "%s auf %d %%" % ("hoch" if hoch else "runter", prozent)
    return t if vorne == "Fader 3" else vorne + " " + t     # auf dem Startbild steht "Fader 3" schon darüber


def start_hinweis(gesperrt, an):
    if gesperrt:
        soll = _sperr_text("Fader 3") if an else ""
        if lbl_hinweis.text != soll:
            lbl_hinweis.text = soll
        aus_g.hidden = True
        if not pille_mix.g.hidden:
            pille_mix.g.hidden = True
        return False
    if lbl_hinweis.text or aus_g.hidden:
        lbl_hinweis.text = ""
        aus_g.hidden = False
        return True
    return False


def _text(lbl, t, farbe=None):
    """Nur setzen, was sich ändert – jedes Setzen zeichnet das Label neu."""
    if lbl.text != t:
        lbl.text = t
    if farbe is not None and lbl.color != farbe:
        lbl.color = farbe


def _gesammelt(fn):
    """Alle Änderungen einer Funktion in einem Bild übertragen statt Stück für Stück."""
    def f(*a):
        an = display.auto_refresh
        display.auto_refresh = False
        try:
            return fn(*a)
        finally:
            display.auto_refresh = an
    return f


@_gesammelt
def fader_werte(werte, skala, gesperrt):
    _stand["werte"], _stand["skala"], _stand["gesperrt"] = list(werte), list(skala), gesperrt
    if display.root_group is haupt:
        _ringe_zeichnen()


@_gesammelt
def overlay_fader(i, name, wert, skala, gesperrt):
    _stand["fokus"] = i
    _ringe_zeichnen()
    _text(ov_name, kuerzen(FONT_MENUE, name, 150))
    if gesperrt:
        schrift_setzen(ov_wert, FONT_GROSS, "Fader 3")
        _text(ov_wert, ov_wert.text, GEDAEMPFT)
        _text(ov_unter, _sperr_text("erst"), BERNSTEIN)
    else:
        schrift_setzen(ov_wert, FONT_ZAHL, "%d%%" % ((wert * skala + 500) // 1000))
        _text(ov_wert, ov_wert.text, TEXT)
        _text(ov_unter, "bis %d %%" % skala if skala > 100 else "", GEDAEMPFT)
    if ov_unter.hidden:
        ov_unter.hidden = False


@_gesammelt
def overlay_text(name, wert):
    _stand["fokus"] = -1
    _ringe_zeichnen()
    _text(ov_name, kuerzen(FONT_MENUE, name, 150))
    _gross(ov_wert, wert, 156)
    _text(ov_wert, ov_wert.text, TEXT)
    _text(ov_unter, "")


def update_fortschritt(prozent):
    upd_fuell.width = max(1, min(150, prozent * 150 // 100))


def update_text(t):
    upd_text.text = t
