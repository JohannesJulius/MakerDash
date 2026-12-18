# MakerDash – ohne Display (keins angeschlossen oder es ließ sich nicht starten).
# Fader und Drehgeber funktionieren trotzdem; die App zeigt, warum das Display fehlt.

ART = "keins"


def _nichts(*args, **kwargs):
    return False


helligkeit_setzen = zeigen = schoner_schritt = schriften_vorladen = menue_reset = _nichts
menue_zeichnen = start_zeichnen = start_hinweis = fader_werte = _nichts
overlay_fader = overlay_text = update_fortschritt = update_text = abholen = _nichts


def start_animation(version):
    import time
    return time.monotonic()
