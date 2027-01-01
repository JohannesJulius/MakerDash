# MakerDash – boot.py
# Wird von der App verwaltet. Läuft nur beim Einstecken bzw. nach einem Reset.

import supervisor
import usb_cdc
import usb_midi
import usb_hid

# Unter diesem Namen erscheint das Gerät in Windows
try:
    supervisor.set_usb_identification(manufacturer="DIY", product="MakerDash")
except Exception:
    pass

# Zweite serielle Schnittstelle für die App, MIDI/Tastatur werden nicht gebraucht
usb_cdc.enable(console=True, data=True)
usb_midi.disable()
usb_hid.disable()

# Das Laufwerk CIRCUITPY ist im Alltag ausgeblendet: Windows fragt Wechsellaufwerke ständig ab, und
# der Pico antwortet darauf nur zwischen zwei Schleifendurchläufen. Sichtbar wird es nur
#  - für ein Update/Einstellungen der App (Befehl DRIVE setzt einen Merker im NVM, gilt einmal) oder
#  - wenn beim Einstecken der Drehgeber-Taster gedrückt ist (von Hand Dateien ansehen).
# Im abgesicherten Modus läuft boot.py nicht – dann ist das Laufwerk ebenfalls sichtbar.
laufwerk = ""
try:
    import microcontroller
    if microcontroller.nvm[1] == 0xD1:
        microcontroller.nvm[1] = 0
        laufwerk = "APP"
except Exception:
    pass
if not laufwerk:
    try:
        import time
        import digitalio
        from einstellungen import cfg_pin
        pin = cfg_pin("DASH_ENC_SW", "GP12")
        if pin is not None:
            t = digitalio.DigitalInOut(pin)
            t.switch_to_input(pull=digitalio.Pull.UP)
            time.sleep(0.02)
            if not t.value:
                laufwerk = "TASTE"
            t.deinit()
    except Exception:
        laufwerk = "FEHLER"            # lieber sichtbar lassen, als sich auszusperren
if not laufwerk:
    try:
        import storage
        storage.disable_usb_drive()
    except Exception:
        laufwerk = "FEHLER"

# Markierung, an der die Firmware erkennt, dass diese boot.py aktiv ist
print("DASHBOOT 3", ("LAUFWERK " + laufwerk) if laufwerk else "")
