# MakerDash – Anzeige auf dem 0,96"-OLED (SSD1306, 128×64, I²C)
#
# Gleiche Schnittstelle wie anzeige_rund.py; code.py entscheidet, welches Modul geladen wird.

import math
import time
import busio
import displayio
import i2cdisplaybus
import terminalio
import vectorio
import adafruit_displayio_ssd1306
from adafruit_bitmap_font import bitmap_font
from einstellungen import cfg_int, cfg_pin
from schrift import korrektur, text, platzieren, schrift_setzen, kuerzen

ART = "oled"

displayio.release_displays()
i2c = busio.I2C(cfg_pin("DASH_SCL", "GP5"), cfg_pin("DASH_SDA", "GP4"),
                frequency=cfg_int("DASH_I2C_FREQ", 400000))    # SSD1306 schafft 400 kHz (Fast Mode)
bus = i2cdisplaybus.I2CDisplayBus(i2c, device_address=0x3C)
display = adafruit_displayio_ssd1306.SSD1306(bus, width=128, height=64)

WEISS = 0xFFFFFF
SCHWARZ = 0x000000
FONT_MENU = bitmap_font.load_font("/fonts/menu.bdf")
FONT_GROSS = bitmap_font.load_font("/fonts/big.bdf")
korrektur(FONT_MENU, 9, 8)
korrektur(FONT_GROSS, 13, 9)
# BDF-Schriften laden Zeichen sonst erst bei Bedarf – jedes neue Zeichen durchsucht dann die
# ganze Datei. Das machte das Menü träge; deshalb nach der Start-Animation alles vorladen.
ZEICHEN = "".join(chr(c) for c in range(32, 127)) + "äöüÄÖÜß°"

PAL_WEISS = displayio.Palette(1)
PAL_WEISS[0] = WEISS
PAL_SCHWARZ = displayio.Palette(1)
PAL_SCHWARZ[0] = SCHWARZ


def helligkeit_setzen(wert):
    try:
        display.brightness = max(0.02, min(1.0, wert))
    except Exception:
        pass


def rechteck(w, h, x, y):
    return vectorio.Rectangle(pixel_shader=PAL_WEISS, width=w, height=h, x=x, y=y)


def icon(muster, x, y):
    bmp = displayio.Bitmap(len(muster[0]), len(muster), 2)
    for yy, zeile in enumerate(muster):
        for xx, c in enumerate(zeile):
            bmp[xx, yy] = 1 if c == "1" else 0
    pal = displayio.Palette(2)
    pal[0] = SCHWARZ
    pal[1] = WEISS
    pal.make_transparent(0)
    return displayio.TileGrid(bmp, pixel_shader=pal, x=x, y=y)


ICON_LAUTSPRECHER = ("000001000", "000011000", "011111010", "011111001",
                     "011111001", "011111010", "000011000", "000001000")

# --- Startbild ---
start = displayio.Group()
lbl_titel = text(terminalio.FONT, "Fader 3", (0, 0), (0, 0))
lbl_pc = text(terminalio.FONT, "", (1, 0), (127, 0))
# Stumm-Anzeige oben rechts: schwarze Schrift auf weißem Feld
mute_bg = rechteck(1, 11, 0, 0)
mute_bg.hidden = True
lbl_mute = text(terminalio.FONT, "", (1, 0), (125, 0), farbe=SCHWARZ)
lbl_name = text(FONT_GROSS, "", (0, 0.5), (0, 27))
ico_ausgabe = icon(ICON_LAUTSPRECHER, 0, 51)
lbl_ausgabe = text(FONT_MENU, "", (0, 0.5), (12, 55))
lbl_hinweis = text(terminalio.FONT, "", (0.5, 0.5), (64, 55))
# Marke "MIX" unten rechts, solange ein Programm mit ins Mikrofon läuft (deckt lange Gerätenamen ab)
mix_marke = displayio.Group()
mix_marke.append(vectorio.Rectangle(pixel_shader=PAL_SCHWARZ, width=28, height=16, x=100, y=47))
mix_marke.append(rechteck(24, 11, 104, 50))
mix_marke.append(text(terminalio.FONT, "MIX", (0.5, 0), (116, 50), farbe=SCHWARZ))
mix_marke.hidden = True
for teil in (lbl_titel, lbl_pc, mute_bg, lbl_mute, lbl_name, rechteck(128, 1, 0, 44),
             ico_ausgabe, lbl_ausgabe, mix_marke, lbl_hinweis):
    start.append(teil)

# --- Menü (4 Zeilen, markierte Zeile invertiert) ---
ZEILEN = 4
ZEILENHOEHE = 16
menue = displayio.Group()
balken = rechteck(128, ZEILENHOEHE, 0, 0)
menue.append(balken)
menue_labels = []
menue_pfeile = []
for i in range(ZEILEN):
    mitte = i * ZEILENHOEHE + ZEILENHOEHE // 2
    l = text(FONT_MENU, "", (0, 0.5), (3, mitte))
    p = text(FONT_MENU, "", (1, 0.5), (126, mitte))
    menue.append(l)
    menue.append(p)
    menue_labels.append(l)
    menue_pfeile.append(p)
scroll = 0

# --- Lautstärke-Anzeige ---
overlay = displayio.Group()
ov_name = text(FONT_MENU, "", (0.5, 0.5), (64, 8))
ov_wert = text(FONT_GROSS, "", (0.5, 0.5), (64, 30))
ov_rahmen = displayio.Group()
for r in (rechteck(120, 1, 4, 48), rechteck(120, 1, 4, 57), rechteck(1, 10, 4, 48),
          rechteck(1, 10, 123, 48)):
    ov_rahmen.append(r)
ov_fuell = rechteck(1, 6, 6, 50)
# Markierung bei 100 %, wenn ein Fader mehr als 100 % regelt (Mikro-Boost): kleine Kerben über und unter dem Balken
ov_marke = displayio.Group()
ov_marke.append(rechteck(1, 3, 0, 45))
ov_marke.append(rechteck(1, 3, 0, 58))
ov_marke.hidden = True
# Abholpunkt, solange Fader 3 gesperrt ist: kleine Klötzchen über und unter dem Balken
ov_ziel = displayio.Group()
ov_ziel.append(rechteck(3, 3, -1, 43))
ov_ziel.append(rechteck(3, 3, -1, 59))
ov_ziel.hidden = True
for teil in (ov_name, ov_wert, ov_rahmen, ov_fuell, ov_marke, ov_ziel):
    overlay.append(teil)

# --- Update-Bildschirm ---
update_bild = displayio.Group()
upd_titel = text(FONT_MENU, "Update", (0.5, 0.5), (64, 12))
upd_text = text(terminalio.FONT, "Wird installiert ...", (0.5, 0.5), (64, 30))
upd_fuell = rechteck(1, 6, 6, 50)
for teil in (upd_titel, upd_text, rechteck(120, 1, 4, 48), rechteck(120, 1, 4, 57),
             rechteck(1, 10, 4, 48), rechteck(1, 10, 123, 48), upd_fuell):
    update_bild.append(teil)


# --- Bildschirmschoner: MakerDash-Logo wandert langsam über das Display ---
schoner = displayio.Group()
sch_knoepfe = []
for i in range(3):
    schoner.append(rechteck(1, 15, 2 + i * 6, 1))
    k = rechteck(5, 3, i * 6, 7)
    schoner.append(k)
    sch_knoepfe.append(k)
schoner.append(text(FONT_MENU, "MakerDash", (0, 0.5), (19, 8)))
SCH_W, SCH_H = 19 + 73, 17
sch_x, sch_y = 10.0, 20.0
sch_dx, sch_dy = 9.0, 5.0             # Pixel pro Sekunde
sch_zeit = 0.0

GRUPPEN = {"start": start, "menue": menue, "overlay": overlay, "update": update_bild, "schoner": schoner}


def zeigen(ansicht):
    display.root_group = GRUPPEN[ansicht]


def schoner_schritt(t):
    """Bewegt das Logo (ca. 20 Bilder/s) und lässt die Mini-Fader wippen."""
    global sch_x, sch_y, sch_dx, sch_dy, sch_zeit
    dt = t - sch_zeit
    if dt < 0.05:
        return
    sch_zeit = t
    dt = min(dt, 0.2)
    sch_x += sch_dx * dt
    sch_y += sch_dy * dt
    if sch_x < 0 or sch_x > 128 - SCH_W:
        sch_dx = -sch_dx
        sch_x = max(0.0, min(128.0 - SCH_W, sch_x))
    if sch_y < 0 or sch_y > 64 - SCH_H:
        sch_dy = -sch_dy
        sch_y = max(0.0, min(64.0 - SCH_H, sch_y))
    schoner.x = int(sch_x)
    schoner.y = int(sch_y)
    for i, k in enumerate(sch_knoepfe):
        k.y = int(7 + 6 * math.sin(t * 1.6 + i * 2.1))


def start_animation(version):
    """Kurzes Logo beim Einschalten: drei Fader schieben sich in Position."""
    g = displayio.Group()
    spuren_x = (12, 24, 36)
    knoepfe = []
    for x in spuren_x:
        g.append(rechteck(1, 48, x, 8))
        k = rechteck(9, 5, x - 4, 51)
        g.append(k)
        knoepfe.append(k)
    t_gross = text(FONT_GROSS, "Maker", (0, 0.5), (128, 20))
    t_klein = text(FONT_GROSS, "Dash", (0, 0.5), (128, 42))
    t_ver = text(terminalio.FONT, "v" + version, (1, 1), (127, 64))
    t_ver.hidden = True
    for t in (t_gross, t_klein, t_ver):
        g.append(t)
    display.root_group = g
    ziele = (0.25, 0.7, 0.45)
    t0 = time.monotonic()
    dauer = 1.6
    while True:
        t = time.monotonic() - t0
        if t > dauer:
            break
        for i, k in enumerate(knoepfe):
            p = max(0.0, min(1.0, (t - i * 0.12) / 0.7))
            p = 1 - (1 - p) ** 3                      # sanft abbremsen
            k.y = int(51 - p * ziele[i] * 43)
        p = max(0.0, min(1.0, (t - 0.35) / 0.6))
        p = 1 - (1 - p) ** 3
        x = int(128 - p * (128 - 50))
        platzieren(t_gross, x, 20)
        p2 = max(0.0, min(1.0, (t - 0.5) / 0.6))
        p2 = 1 - (1 - p2) ** 3
        platzieren(t_klein, int(128 - p2 * (128 - 50)), 42)
        t_ver.hidden = t < 1.0
        time.sleep(0.015)
    return time.monotonic()


def schriften_vorladen():
    for f in (FONT_MENU, FONT_GROSS):
        try:
            f.load_glyphs(ZEICHEN)
        except Exception:
            pass


def menue_reset():
    global scroll
    scroll = 0


def menue_zeichnen(liste, cursor, titel=""):
    """liste: (Text, Rechts, Wert, Aktiv). Rechts: True = ">", sonst Text am rechten Rand.
    Aktiv: True/False setzt "* "/"  " davor, None lässt den Text, wie er ist."""
    global scroll
    if cursor < scroll:
        scroll = cursor
    elif cursor >= scroll + ZEILEN:
        scroll = cursor - ZEILEN + 1
    scroll = max(0, min(scroll, max(0, len(liste) - ZEILEN)))
    for zeile in range(ZEILEN):
        idx = scroll + zeile
        t, pfeil, _, aktiv = liste[idx] if idx < len(liste) else ("", False, None, None)
        if aktiv is not None:
            t = ("* " if aktiv else "  ") + t
        farbe = SCHWARZ if idx == cursor else WEISS
        p = ">" if pfeil is True else (pfeil or "")
        if p and pfeil is not True:
            t = kuerzen(FONT_MENU, t, 126 - 3 - _breite(p) - 5)
        # nur Geändertes anfassen – jede Änderung kostet Rechenzeit und Übertragung
        lbl, pf = menue_labels[zeile], menue_pfeile[zeile]
        if lbl.text != t:
            lbl.text = t
        if lbl.color != farbe:
            lbl.color = farbe
        if pf.text != p:
            pf.text = p
        if pf.color != farbe:
            pf.color = farbe
    y = (cursor - scroll) * ZEILENHOEHE
    if balken.y != y:
        balken.y = y


def _breite(t):
    from schrift import breite
    return breite(FONT_MENU, t)


def gross_setzen(lbl, t):
    schrift_setzen(lbl, FONT_GROSS, t)
    if lbl.bounding_box[2] > 124:
        schrift_setzen(lbl, FONT_MENU, t)


def start_zeichnen(f3, pc_da, mute_an, mute_name, ausgabe, mix_an, gesperrt):
    if lbl_name.text != f3:
        gross_setzen(lbl_name, f3)
    lbl_pc.text = "" if pc_da else "kein PC"
    m = ""
    if pc_da and mute_an:
        m = mute_name + " aus"
        if len(m) > 13:
            m = "STUMM"
    if lbl_mute.text != m:
        lbl_mute.text = m
        if m:
            w = lbl_mute.bounding_box[2]
            mute_bg.x = 125 - w - 2
            mute_bg.width = w + 4
    mute_bg.hidden = not m
    if lbl_ausgabe.text != ausgabe:
        lbl_ausgabe.text = ausgabe
    mix_marke.hidden = not (pc_da and mix_an) or gesperrt


# je Fader: Abholpunkt (None = ganz runter), Prozent, nach oben?
_abholen = [[None, 0, False], [None, 0, False], [None, 0, False]]


def abholen(k, ziel, prozent, hoch):
    _abholen[k] = [ziel, prozent, hoch]


def _sperr_text(lang, k=2):
    ziel, prozent, hoch = _abholen[k]
    if ziel is None:
        return "Regler ganz runter!" if lang else "ganz runter!"
    r = "hoch" if hoch else "runter"
    return ("Regler %s: %d %%" % (r, prozent)) if lang else ("%s: %d %%" % (r, prozent))


def start_hinweis(gesperrt, an):
    """Blinkender Hinweis statt der Ausgabezeile, solange Fader 3 gesperrt ist.
    Gibt True zurück, wenn das Startbild danach neu gezeichnet werden muss."""
    if gesperrt:
        soll = _sperr_text(True) if an else ""
        if lbl_hinweis.text != soll:
            lbl_hinweis.text = soll
        ico_ausgabe.hidden = True
        lbl_ausgabe.hidden = True
        mix_marke.hidden = True
        return False
    if lbl_hinweis.text or ico_ausgabe.hidden:
        lbl_hinweis.text = ""
        ico_ausgabe.hidden = False
        lbl_ausgabe.hidden = False
        return True
    return False


def fader_werte(werte, skala, gesperrt):
    """Das OLED zeigt Fader-Stellungen nur in der Einblendung."""


def overlay_fader(i, name, wert, skala, gesperrt):
    ov_name.text = name
    if gesperrt:
        schrift_setzen(ov_wert, FONT_MENU, _sperr_text(False, i))
    else:
        schrift_setzen(ov_wert, FONT_GROSS, "%d %%" % ((wert * skala + 500) // 1000))
    ov_fuell.width = max(1, wert * 116 // 1000)
    if skala > 100:
        ov_marke.x = 6 + 116 * 100 // skala
        ov_marke.hidden = False
    else:
        ov_marke.hidden = True
    ziel = _abholen[i][0]
    if gesperrt and ziel is not None:
        ov_ziel.x = 6 + 116 * ziel // 1000
        ov_ziel.hidden = False
    else:
        ov_ziel.hidden = True
    ov_rahmen.hidden = False
    ov_fuell.hidden = False


def overlay_text(name, wert):
    """Einblendung ohne Balken, z. B. "Mikrofon / stumm"."""
    ov_name.text = name
    gross_setzen(ov_wert, wert)
    ov_rahmen.hidden = True
    ov_fuell.hidden = True
    ov_marke.hidden = True
    ov_ziel.hidden = True


def update_fortschritt(prozent):
    upd_fuell.width = max(1, min(116, prozent * 116 // 100))


def update_text(t):
    upd_text.text = t
