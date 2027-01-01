# MakerDash – Firmware für Raspberry Pi Pico 2 (CircuitPython 9/10)
#
# Diese Datei wird von der App "MakerDash" installiert und aktualisiert.
# Einstellungen (Pins usw.) stehen in settings.toml und werden in der App geändert.
# Die Anzeige steckt in anzeige_oled.py (0,96"-OLED) bzw. anzeige_rund.py (1,28"-Rund-TFT);
# welches Display angeschlossen ist, erkennt die Firmware beim Start selbst.

FW_VERSION = "2.9.0"
PROTO = 2
BOOT_MARKER = "DASHBOOT 3"

import math
import time
import board
import busio
import rotaryio
import keypad
import usb_cdc
import supervisor
import microcontroller
from analogio import AnalogIn
from einstellungen import cfg_str, cfg_int, cfg_pin


# ======================= Einstellungen (settings.toml) =======================

PIN_FADER = (cfg_pin("DASH_FADER1", "GP28"),
             cfg_pin("DASH_FADER2", "GP27"),
             cfg_pin("DASH_FADER3", "GP26"))
FADER_INVERT = cfg_str("DASH_FADER_INVERT", "000")
PIN_ENC_A = cfg_pin("DASH_ENC_A", "GP10")
PIN_ENC_B = cfg_pin("DASH_ENC_B", "GP11")
PIN_ENC_SW = cfg_pin("DASH_ENC_SW", "GP12")
ENC_DIVISOR = cfg_int("DASH_ENC_DIVISOR", 4)
ENC_REVERSE = cfg_int("DASH_ENC_REVERSE", 0)
DISPLAY_ART = cfg_str("DASH_DISPLAY", "auto")      # auto, oled, rund
ANIMATION = cfg_int("DASH_ANIMATION", 1)

# Laufzeit-Einstellungen (werden von der App per CFG aktualisiert)
helligkeit = cfg_int("DASH_BRIGHTNESS", 100) / 100
schoner_sek = cfg_int("DASH_SAVER", 300)          # 0 = aus
overlay_an = cfg_int("DASH_OVERLAY", 1)

UNTEN_SCHWELLE = 15         # Fader 3 gilt als "unten" bei Wert <= 15 (von 1000)
FANG = 15                   # so nah am Abholpunkt gilt ein Fader als "abgeholt"
BLINK_SEKUNDEN = 0.4
MENU_TIMEOUT = 15
PC_TIMEOUT = 8
OVERLAY_SEK = 1.5
LANG_SEK = 0.7             # so lange gedrückt halten = Stummschalten
AKTIV_SCHWELLE = 15         # so viel muss sich ein Fader bewegen, um als Bedienung zu zählen

# ======================= Hardware =======================

ser = usb_cdc.data
if ser is not None:
    ser.timeout = 0
    ser.write_timeout = 0.05


# Diagnose (Befehl STATS): langsamste Schleife [s], Schleifen > 20 ms, gesendete / empfangene Zeilen
statistik = [0.0, 0, 0, 0]


def senden(zeile):
    if ser is None or not ser.connected:
        return                          # App nicht offen: nichts über USB schicken
    try:
        ser.write((zeile + "\n").encode("utf-8"))
        statistik[2] += 1
    except Exception:
        pass


def boot_text():
    try:
        with open("/boot_out.txt") as f:
            return f.read()
    except OSError:
        return ""


_boot = boot_text()
BOOT_OK = BOOT_MARKER in _boot
# Ist das Laufwerk CIRCUITPY gerade für Windows sichtbar? (boot.py blendet es sonst aus)
#   "APP" = für ein Update angefordert, "TASTE" = beim Einstecken gedrückt, "FEHLER"/"ALT" = sichtbar
if not BOOT_OK:
    LAUFWERK = "ALT"
elif "LAUFWERK APP" in _boot:
    LAUFWERK = "APP"
elif "LAUFWERK TASTE" in _boot:
    LAUFWERK = "TASTE"
elif "LAUFWERK FEHLER" in _boot:
    LAUFWERK = "FEHLER"
else:
    LAUFWERK = ""
del _boot

# Kein automatischer Neustart, wenn sich Dateien ändern (Windows legt auf Wechsellaufwerken gern
# eigene Dateien an, z. B. "System Volume Information") – nach einem Update startet die App neu.
try:
    supervisor.runtime.autoreload = False
except Exception:
    pass


def settings_kennung():
    """FNV-1a (32 Bit) über settings.toml – die App vergleicht damit, ohne das Laufwerk zu öffnen."""
    h = 0x811C9DC5
    try:
        with open("/settings.toml", "rb") as f:
            daten = f.read()
    except OSError:
        return "-"
    for b in daten:
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return "%08x" % h


SETTINGS_KENNUNG = settings_kennung()


def boot_pruefen():
    """Nach einem Update ist die neue boot.py erst nach einem Reset aktiv.
    Einmal selbst neu starten; ein Merker im NVM verhindert eine Endlosschleife."""
    try:
        nvm = microcontroller.nvm
    except AttributeError:
        return
    if BOOT_OK:
        if nvm[0] != 0:
            nvm[0] = 0
        return
    try:
        with open("/boot.py") as f:
            neue_boot = BOOT_MARKER in f.read()
    except OSError:
        neue_boot = False
    if neue_boot and nvm[0] != 0xB2:
        nvm[0] = 0xB2
        time.sleep(0.5)
        microcontroller.reset()


boot_pruefen()


class Fader:
    """Liest einen Fader geglättet aus und liefert Werte 0–1000."""

    def __init__(self, pin, invert):
        self.adc = AnalogIn(pin)
        self.invert = invert
        self.gefiltert = self._roh()
        self.wert = self._skaliert(self.gefiltert)
        self.aktiv_wert = self.wert

    def _roh(self):
        s = 0
        for _ in range(8):
            s += self.adc.value
        return s / 8

    def _skaliert(self, roh):
        x = (roh - 400) / (65535 - 800)
        x = max(0.0, min(1.0, x))
        if self.invert:
            x = 1.0 - x
        return int(x * 1000 + 0.5)

    def lesen(self):
        """Neuer Wert bei Änderung, sonst None."""
        self.gefiltert += (self._roh() - self.gefiltert) * 0.3
        neu = self._skaliert(self.gefiltert)
        if abs(neu - self.wert) >= 4 or (neu != self.wert and neu in (0, 1000)):
            self.wert = neu
            return neu
        return None

    def bewegt(self):
        """True, wenn der Fader deutlich bewegt wurde (für Anzeige/Schoner)."""
        if abs(self.wert - self.aktiv_wert) >= AKTIV_SCHWELLE or (
                self.wert != self.aktiv_wert and self.wert in (0, 1000)):
            self.aktiv_wert = self.wert
            return True
        return False


fader = [Fader(PIN_FADER[i], FADER_INVERT[i:i + 1] == "1") for i in range(3)]

if ENC_REVERSE:
    PIN_ENC_A, PIN_ENC_B = PIN_ENC_B, PIN_ENC_A
encoder = rotaryio.IncrementalEncoder(PIN_ENC_A, PIN_ENC_B, divisor=ENC_DIVISOR)
letzte_pos = encoder.position
taster = keypad.Keys((PIN_ENC_SW,), value_when_pressed=False, pull=True)

# ======================= Display =======================


def oled_gefunden():
    """Hängt ein OLED am I²C-Bus? Ohne Modul fehlen die Pull-ups – dann schlägt schon das Öffnen fehl."""
    try:
        i2c = busio.I2C(cfg_pin("DASH_SCL", "GP5"), cfg_pin("DASH_SDA", "GP4"))
    except Exception:
        return False
    gefunden = False
    try:
        for _ in range(20):
            if i2c.try_lock():
                gefunden = any(a in (0x3C, 0x3D) for a in i2c.scan())
                i2c.unlock()
                break
            time.sleep(0.01)
    except Exception:
        pass
    i2c.deinit()
    return gefunden


def anzeige_laden():
    art = DISPLAY_ART
    if art not in ("oled", "rund", "keins"):
        art = "oled" if oled_gefunden() else "rund"
    try:
        if art == "oled":
            import anzeige_oled as modul
        elif art == "rund":
            import anzeige_rund as modul
        else:
            import anzeige_keins as modul
        return modul, ""
    except Exception as e:                       # falsch verdrahtet o. Ä.: ohne Display weiterlaufen
        import anzeige_keins as modul
        return modul, "%s: %s" % (art, e)


ui, ANZEIGE_FEHLER = anzeige_laden()
ui.helligkeit_setzen(helligkeit)

if ANIMATION:
    ende = ui.start_animation(FW_VERSION)
    ui.schriften_vorladen()                    # läuft, während das Logo noch steht
    rest = 0.5 - (time.monotonic() - ende)
    if rest > 0:
        time.sleep(rest)
else:
    ui.schriften_vorladen()

# ======================= Zustand =======================
apps = []
ausgaben = []
ausgabe_idx = -1
mikros = []
mikro_idx = -1
f3_name = "-"
namen = ["Fader 1", "Fader 2", "Fader 3"]
skala = [100, 100, 100]      # Prozent bei Fader ganz oben (Mikro-Boost: z. B. 300)
# Abholen (wie Pickup am DJ-Controller): Ein Fader wird gesperrt, wenn seine Lautstärke nicht mehr
# zu ihm passt – Fader 3 nach dem Neubelegen, alle Fader, wenn die Lautstärke am PC anders verstellt
# wurde (Tastatur, Windows). Der PC nennt die jetzige Lautstärke als Abholpunkt; frei wird der
# Fader, wenn er den Punkt erreicht oder überfährt. None = Punkt unbekannt -> ganz runter.
sperre = [False, False, False]
sperr_ziel = [None, None, None]
sperr_seite = [0, 0, 0]     # auf welcher Seite des Punkts der Fader beim Sperren stand
letzte_rx = -100.0
mix_bereit = False          # virtuelles Kabel am PC vorhanden
mix_quellen = []            # Programme, die mit ins Mikrofon können
mix_idx = -1                # aktive Quelle, -1 = keine
bt_geraete = []             # [Name, Zustand (0 getrennt, 1 verbunden, 2 beschäftigt), Akku oder -1]
modus = "START"         # START, HAUPT, PROG, AUSGABE, MIKRO, MIX, BT
ansicht = ""            # was das Display gerade zeigt: start, menue, overlay, update, schoner
cursor = 0
jetzt = time.monotonic()
letzte_eingabe = jetzt
letzte_aktivitaet = jetzt
overlay_bis = 0.0
schlaeft = False
gedimmt = False
update_laeuft = False
rx_puffer = b""
mute_an = False
mute_name = ""
mute_bekannt = False        # erst nach der ersten Meldung vom PC Änderungen einblenden
taste_seit = None           # Zeitpunkt, seit dem der Taster gedrückt ist
taste_lang = False


def pc_da():
    return ser is not None and ser.connected and time.monotonic() - letzte_rx < PC_TIMEOUT


HAUPT_MENUE = ("PROG", "AUSGABE", "MIKRO", "MIX", "BT")     # Reihenfolge der Untermenüs
TITEL = {"HAUPT": "Menü", "PROG": "Fader 3", "AUSGABE": "Ausgabe", "MIKRO": "Mikrofon",
         "MIX": "Mikro-Mix", "BT": "Bluetooth"}


def eintraege(m=None):
    """Liste aus (Text, Rechts, Wert, Aktiv). Rechts: True = Untermenü, sonst Text für den
    rechten Rand. Aktiv: True/False = gewählt bzw. nicht, None = keine Auswahl-Zeile."""
    modus_ = m or modus
    if modus_ == "HAUPT":
        return [("Zurück", False, None, None), ("Fader 3", True, None, None),
                ("Ausgabe", True, None, None), ("Mikrofon", True, None, None),
                ("Mikro-Mix", True, None, None), ("Bluetooth", True, None, None)]
    liste = [("Zurück", False, None, None)]
    if not pc_da():
        return liste + [("(kein PC)", False, None, None)]
    if modus_ == "PROG":
        if not apps:
            liste.append(("(kein Ton aktiv)", False, None, None))
        for n in apps:
            liste.append((n, False, n, n == f3_name))
    elif modus_ == "AUSGABE":
        for i, n in enumerate(ausgaben):
            liste.append((n, False, n, i == ausgabe_idx))
    elif modus_ == "MIKRO":
        if not mikros:
            liste.append(("(kein Mikrofon)", False, None, None))
        for i, n in enumerate(mikros):
            liste.append((n, False, n, i == mikro_idx))
    elif modus_ == "MIX":
        if not mix_bereit:
            return liste + [("(Kabel fehlt)", False, None, None), ("(siehe App)", False, None, None)]
        liste.append(("Aus", False, "", mix_idx < 0))
        for i, n in enumerate(mix_quellen):
            liste.append((n, False, n, i == mix_idx))
    elif modus_ == "BT":
        if not bt_geraete:
            liste.append(("(keine Geräte)", False, None, None))
        # Zustand: 0 getrennt, 1 verbunden, 2 beschäftigt; 3/4 = getrennt/verbunden, nur über Windows schaltbar
        for n, zustand, akku in bt_geraete:
            verbunden = zustand in (1, 4)
            if zustand == 2:
                rechts = "..."
            elif verbunden and akku >= 0:
                rechts = "%d%%" % akku
            else:
                rechts = ""
            liste.append((n, rechts, n, verbunden))
    return liste


def menue_zeichnen():
    global cursor
    liste = eintraege()
    cursor = max(0, min(cursor, len(liste) - 1))
    ui.menue_zeichnen(liste, cursor, TITEL.get(modus, ""))


def start_zeichnen():
    aus = ausgaben[ausgabe_idx] if 0 <= ausgabe_idx < len(ausgaben) else "-"
    ui.start_zeichnen(f3_name, pc_da(), mute_an, mute_name, aus, mix_bereit and mix_idx >= 0, sperre[2])


def ansicht_setzen(neu):
    global ansicht
    ansicht = neu
    ui.zeigen(neu)


def fader_werte():
    ui.fader_werte([f.wert for f in fader], skala, list(sperre))


def bild_zeigen():
    """Zeigt das zum Zustand passende Bild."""
    if schlaeft and not update_laeuft:
        ansicht_setzen("schoner")
    elif update_laeuft:
        ansicht_setzen("update")
    elif time.monotonic() < overlay_bis:
        ansicht_setzen("overlay")
    elif modus == "START":
        fader_werte()
        start_zeichnen()
        ansicht_setzen("start")
    else:
        menue_zeichnen()
        ansicht_setzen("menue")


def gehe_zu(neuer_modus, neuer_cursor=0):
    global modus, cursor, overlay_bis
    modus = neuer_modus
    cursor = neuer_cursor
    ui.menue_reset()
    overlay_bis = 0
    bild_zeigen()


def cursor_auf(ziel_modus, name, standard=1):
    for i, (_, _, wert, _) in enumerate(eintraege(ziel_modus)):
        if wert is not None and wert == name:
            return i
    return standard


def sperren(i, ziel=None):
    sperre[i], sperr_ziel[i], sperr_seite[i] = True, ziel, 0
    abhol_anzeige(i)


def freigeben(i):
    sperre[i] = False
    fader_senden(i, fader[i].wert)
    if ansicht == "overlay":
        overlay_zeigen(i)
    elif ansicht == "start":
        fader_werte()


def abholpunkt(i):
    return sperr_ziel[i] if sperr_ziel[i] is not None else 0


def abgeholt(i):
    """True, wenn Fader i den Abholpunkt erreicht oder überfahren hat."""
    w, z = fader[i].wert, abholpunkt(i)
    if z <= UNTEN_SCHWELLE:
        return w <= UNTEN_SCHWELLE
    if abs(w - z) <= FANG:
        return True
    seite = 1 if w > z else -1
    if sperr_seite[i] == 0:
        sperr_seite[i] = seite
    return seite != sperr_seite[i]


def abhol_anzeige(i):
    """Ziel und Richtung für die Hinweise am Display (zeichnet nur bei Änderung neu)."""
    if not sperre[i]:
        return
    z = abholpunkt(i)
    if z <= UNTEN_SCHWELLE:
        ui.abholen(i, None, 0, False)
    else:
        ui.abholen(i, z, (z * skala[i] + 500) // 1000, fader[i].wert < z)


def abholpunkt_setzen(i, z):
    """Zeile vom PC: Abholpunkt für Fader i (0–1000, sonst unbekannt)."""
    sperren(i, z if 0 <= z <= 1000 else None)
    if abgeholt(i):                     # steht schon am richtigen Punkt: gleich frei
        freigeben(i)


def overlay_zeigen(i):
    global overlay_bis
    if not overlay_an or update_laeuft:
        return
    fader_werte()
    ui.overlay_fader(i, namen[i], fader[i].wert, skala[i], sperre[i])
    overlay_bis = time.monotonic() + OVERLAY_SEK
    if ansicht != "overlay":
        ansicht_setzen("overlay")


def overlay_text(name, wert):
    """Einblendung ohne Balken, z. B. "Mikrofon / stumm"."""
    global overlay_bis
    if not overlay_an or update_laeuft:
        return
    fader_werte()
    ui.overlay_text(name, wert)
    overlay_bis = time.monotonic() + OVERLAY_SEK
    if ansicht != "overlay":
        ansicht_setzen("overlay")


def aufwachen():
    """Bildschirmschoner beenden. Gibt True zurück, wenn der Bildschirm aus war."""
    global schlaeft, gedimmt, letzte_aktivitaet
    letzte_aktivitaet = time.monotonic()
    war_aus = schlaeft
    if schlaeft:
        schlaeft = False
        bild_zeigen()
    if gedimmt:
        ui.helligkeit_setzen(helligkeit)
        gedimmt = False
    return war_aus


def taster_gedrueckt():
    global f3_name, ausgabe_idx, mikro_idx, mix_idx
    if modus == "START":
        gehe_zu("HAUPT", 1)
        return
    if modus == "HAUPT":
        if cursor == 0:
            gehe_zu("START")
        elif cursor == 1:
            gehe_zu("PROG", cursor_auf("PROG", f3_name))
        elif cursor == 2:
            aktiv = ausgaben[ausgabe_idx] if 0 <= ausgabe_idx < len(ausgaben) else None
            gehe_zu("AUSGABE", cursor_auf("AUSGABE", aktiv))
        elif cursor == 3:
            aktiv = mikros[mikro_idx] if 0 <= mikro_idx < len(mikros) else None
            gehe_zu("MIKRO", cursor_auf("MIKRO", aktiv))
        elif cursor == 4:
            aktiv = mix_quellen[mix_idx] if 0 <= mix_idx < len(mix_quellen) else ""
            gehe_zu("MIX", cursor_auf("MIX", aktiv))
        else:
            gehe_zu("BT", 1)
        return
    _, _, wert, _ = eintraege()[cursor]
    if cursor == 0:
        gehe_zu("HAUPT", HAUPT_MENUE.index(modus) + 1)
    elif wert is None:
        pass
    elif modus == "PROG":
        if wert != f3_name:
            f3_name = wert
            namen[2] = wert
            sperren(2)                        # Abholpunkt schickt der PC gleich hinterher
        senden("SETAPP\t" + wert)
        gehe_zu("START")
    elif modus == "AUSGABE":
        if wert in ausgaben:
            ausgabe_idx = ausgaben.index(wert)
        senden("SETOUT\t" + wert)
        gehe_zu("START")
    elif modus == "MIKRO":
        if wert in mikros:
            mikro_idx = mikros.index(wert)
        senden("SETIN\t" + wert)
        gehe_zu("START")
    elif modus == "MIX":
        mix_idx = mix_quellen.index(wert) if wert in mix_quellen else -1
        senden("SETMIX\t" + wert)
        gehe_zu("START")
        overlay_text("Mikro-Mix", wert or "aus")
    elif modus == "BT":
        for g in bt_geraete:
            if g[0] == wert and g[1] != 2:
                verbinden = g[1] in (0, 3)
                senden("BTCON\t%s\t%d" % (wert, 1 if verbinden else 0))
                if g[1] >= 3:
                    # Maus, Handy …: der PC öffnet dafür die Bluetooth-Einstellungen
                    gehe_zu("START")
                    overlay_text(wert, "am PC")
                else:
                    g[1] = 2                   # bis der PC den neuen Zustand meldet
                    menue_zeichnen()
                break


FADER_ABSTAND = 0.02         # höchstens 50 Fader-Werte pro Sekunde und Fader an den PC
fader_gesendet = [0.0, 0.0, 0.0]
fader_offen = [None, None, None]


def fader_senden(i, wert):
    fader_gesendet[i] = time.monotonic()
    fader_offen[i] = None
    senden("F\t%d\t%d" % (i + 1, wert))


def fader_melden(i, wert):
    """Wie fader_senden, aber gebremst: zu schnelle Werte warten kurz, der letzte geht immer raus."""
    if time.monotonic() - fader_gesendet[i] >= FADER_ABSTAND:
        fader_senden(i, wert)
    else:
        fader_offen[i] = wert


def cfg_anwenden(teile):
    global helligkeit, schoner_sek, overlay_an
    for k in range(0, len(teile) - 1, 2):
        schluessel, wert = teile[k], teile[k + 1]
        try:
            if schluessel == "brightness":
                helligkeit = int(wert) / 100
                if not gedimmt:
                    ui.helligkeit_setzen(helligkeit)
            elif schluessel == "saver":
                schoner_sek = int(wert)
            elif schluessel == "overlay":
                overlay_an = int(wert)
        except ValueError:
            pass


def zeile_verarbeiten(zeile):
    global apps, ausgaben, ausgabe_idx, mikros, mikro_idx, f3_name, letzte_rx
    global namen, skala, update_laeuft, mute_an, mute_name, mute_bekannt
    global mix_bereit, mix_quellen, mix_idx, bt_geraete
    letzte_rx = time.monotonic()
    statistik[3] += 1
    teile = zeile.split("\t")
    befehl = teile[0]
    if befehl == "PING":
        # ab Firmware 2.6 zusätzlich: Display (oled, rund, keins) und ggf. der Fehler beim Starten,
        # ab 2.9: Laufwerk sichtbar (1) / ausgeblendet (0) und die Kennung von settings.toml
        senden("PONG\tDASH\t%d\t%s\t%d\t%s\t%s\t%d\t%s" % (
            PROTO, FW_VERSION, 1 if BOOT_OK else 0, ui.ART, ANZEIGE_FEHLER.replace("\t", " ")[:120],
            1 if LAUFWERK else 0, SETTINGS_KENNUNG))
        return
    if befehl == "STATS":
        # ab 2.9: Diagnose für die App – langsamste Schleife, Schleifen über 20 ms, gesendete Zeilen
        senden("STATS\t%d\t%d\t%d\t%d" % (int(statistik[0] * 1000), statistik[1], statistik[2],
                                              statistik[3]))
        statistik[0] = 0.0
        statistik[1] = statistik[2] = statistik[3] = 0
        return
    if befehl == "DRIVE":
        # ab 2.9: Laufwerk für die App sichtbar machen (Update, Einstellungen) – gilt bis zum nächsten Start
        if LAUFWERK:
            senden("DRIVE\t1")
            return
        ui.update_text("Laufwerk ...")
        try:
            microcontroller.nvm[1] = 0xD1
        except Exception:
            senden("DRIVE\t0")
            return
        time.sleep(0.2)
        microcontroller.reset()
    if befehl == "SYNC":
        for i in range(3):
            if sperre[i]:
                continue
            fader_senden(i, fader[i].wert)
        return
    if befehl == "APPS":
        apps = teile[1:]
    elif befehl in ("OUTS", "INS"):
        try:
            idx = int(teile[1])
        except (IndexError, ValueError):
            idx = -1
        if befehl == "OUTS":
            ausgabe_idx, ausgaben = idx, teile[2:]
        else:
            mikro_idx, mikros = idx, teile[2:]
    elif befehl == "MIXS" and len(teile) >= 3:
        try:
            mix_bereit, mix_idx = teile[1] == "1", int(teile[2])
        except ValueError:
            mix_bereit, mix_idx = False, -1
        mix_quellen = teile[3:]
    elif befehl == "BT":
        neu = []
        for k in range(1, len(teile) - 2, 3):
            try:
                neu.append([teile[k], int(teile[k + 1]), int(teile[k + 2])])
            except ValueError:
                pass
        bt_geraete = neu
    elif befehl == "LOCK" and len(teile) > 2:
        # ab App 2.9: Lautstärke wurde am PC verstellt -> Fader i erst wieder abholen
        try:
            i, z = int(teile[1]) - 1, int(teile[2])
        except ValueError:
            return
        if 0 <= i < 3 and 0 <= z <= 1000:
            if abs(fader[i].wert - z) > FANG:
                sperren(i, z)
                fader_werte()
            elif sperre[i]:
                freigeben(i)
        return
    elif befehl == "F3" and len(teile) > 1:
        if len(teile) > 2 and teile[2] == "1":
            if teile[1] != f3_name:
                sperren(2)
            if sperre[2] and len(teile) > 3:
                try:
                    abholpunkt_setzen(2, int(teile[3]))
                except ValueError:
                    abholpunkt_setzen(2, -1)
            fader_werte()
        f3_name = teile[1]
        if len(namen) == 3:
            namen[2] = f3_name
    elif befehl == "MUTE" and len(teile) > 2:
        neu = teile[1] == "1"
        umgeschaltet = mute_bekannt and neu != mute_an
        mute_an, mute_name, mute_bekannt = neu, teile[2], True
        if umgeschaltet and not schlaeft:
            overlay_text(mute_name, "stumm" if neu else "an")
            return
    elif befehl == "LABELS" and len(teile) >= 4:
        namen = teile[1:4]
        return
    elif befehl == "SCALE" and len(teile) >= 4:
        try:
            skala = [max(100, min(400, int(x))) for x in teile[1:4]]
        except ValueError:
            skala = [100, 100, 100]
        return
    elif befehl == "CFG":
        cfg_anwenden(teile[1:])
        return
    elif befehl == "UPDATING":
        update_laeuft = True
        aufwachen()
        ui.update_fortschritt(0)
        bild_zeigen()
        return
    elif befehl == "PROGRESS" and len(teile) > 1:
        try:
            ui.update_fortschritt(int(teile[1]))
        except ValueError:
            pass
        return
    elif befehl == "UPDATE_ABORT":
        update_laeuft = False
        bild_zeigen()
        return
    elif befehl == "REBOOT":
        ui.update_text("Neustart ...")
        time.sleep(0.3)
        microcontroller.reset()
    else:
        return
    if update_laeuft:
        return
    if ansicht == "start":
        start_zeichnen()
    elif ansicht == "menue":
        menue_zeichnen()


def empfangen():
    global rx_puffer
    if ser is None:
        return
    n = ser.in_waiting
    if not n:
        return
    rx_puffer += ser.read(n)
    while b"\n" in rx_puffer:
        roh, rx_puffer = rx_puffer.split(b"\n", 1)
        try:
            zeile = roh.decode("utf-8").strip()
        except UnicodeError:
            continue
        if zeile:
            zeile_verarbeiten(zeile)
    if len(rx_puffer) > 8192:
        rx_puffer = b""


gehe_zu("START")
war_pc_da = False

laufwerk_seit = time.monotonic()

# ======================= Hauptschleife =======================
while True:
    jetzt = time.monotonic()
    empfangen()

    # Fader
    for i in range(3):
        v = fader[i].lesen()
        if fader[i].bewegt():
            aufwachen()
            overlay_zeigen(i)
        if sperre[i]:
            if abgeholt(i):
                freigeben(i)
            else:
                abhol_anzeige(i)              # Richtung (hoch/runter) kann sich umdrehen
            continue
        if v is not None:
            fader_melden(i, v)
            if ansicht == "start":
                fader_werte()
        elif fader_offen[i] is not None and jetzt - fader_gesendet[i] >= FADER_ABSTAND:
            fader_senden(i, fader_offen[i])

    # Encoder drehen
    pos = encoder.position
    if pos != letzte_pos:
        schritte = pos - letzte_pos
        letzte_pos = pos
        letzte_eingabe = jetzt
        if not aufwachen() and not update_laeuft:
            if overlay_bis:
                overlay_bis = 0
                bild_zeigen()
            elif modus != "START":
                neu = max(0, min(len(eintraege()) - 1, cursor + schritte))
                if neu != cursor:
                    cursor = neu
                    menue_zeichnen()

    # Taster: kurz = auswählen (beim Loslassen), lang = stummschalten
    ereignis = taster.events.get()
    if ereignis:
        letzte_eingabe = jetzt
        if ereignis.pressed:
            if aufwachen() or update_laeuft:
                taste_seit = None              # Druck hat nur aufgeweckt
            else:
                taste_seit = jetzt
                taste_lang = False
        elif taste_seit is not None:
            if not taste_lang:
                if overlay_bis:
                    overlay_bis = 0
                taster_gedrueckt()
            taste_seit = None
    if taste_seit is not None and not taste_lang and jetzt - taste_seit >= LANG_SEK:
        taste_lang = True
        letzte_aktivitaet = jetzt
        senden("MUTE")

    # Lautstärke-Anzeige ausblenden
    if overlay_bis and jetzt >= overlay_bis:
        overlay_bis = 0
        bild_zeigen()

    # Menü-Timeout
    if modus != "START" and jetzt - letzte_eingabe > MENU_TIMEOUT:
        gehe_zu("START")

    # Verbindungsanzeige
    da = pc_da()
    if da != war_pc_da:
        war_pc_da = da
        if not update_laeuft and not overlay_bis:
            bild_zeigen()

    # Hinweis blinken lassen (ersetzt die Ausgabezeile)
    if ansicht == "start":
        if ui.start_hinweis(sperre[2], int(jetzt / BLINK_SEKUNDEN) % 2 == 0):
            fader_werte()
            start_zeichnen()

    # Bildschirmschoner: gedimmtes, wanderndes Logo (schont das OLED, sieht aber nicht "aus" aus)
    if schoner_sek > 0 and not update_laeuft:
        if schlaeft:
            ui.schoner_schritt(jetzt)
        elif jetzt - letzte_aktivitaet > schoner_sek:
            schlaeft = True
            overlay_bis = 0
            ui.helligkeit_setzen(max(0.02, helligkeit * 0.4))
            gedimmt = True
            ui.schoner_schritt(jetzt)
            bild_zeigen()
    elif schlaeft and not update_laeuft:
        aufwachen()                            # Schoner wurde in der App ausgeschaltet

    # Für ein Update geöffnetes Laufwerk nicht ewig offen lassen (App abgestürzt o. Ä.)
    if LAUFWERK == "APP":
        if update_laeuft:
            laufwerk_seit = jetzt
        elif jetzt - laufwerk_seit > 600:
            microcontroller.reset()

    dauer = time.monotonic() - jetzt
    if dauer > statistik[0]:
        statistik[0] = dauer
    if dauer > 0.02:
        statistik[1] += 1
    time.sleep(0.005)
