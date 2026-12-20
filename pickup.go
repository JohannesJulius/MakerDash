package main

import "time"

// Abholen (Soft-Takeover): Wird die Lautstärke eines Fader-Ziels am PC verstellt (Lautstärketasten,
// Windows-Mixer, App-Oberfläche), passt die Fader-Stellung nicht mehr. Damit die Lautstärke beim
// nächsten Anfassen nicht springt, sperrt das Dashboard den Fader, bis er die neue Lautstärke
// erreicht oder überfährt (Zeile LOCK\t<n>\t<0-1000>, ab Firmware 2.8).

const (
	pickupChange = 10                      // ab dieser Änderung (1 %) gilt die Lautstärke als verstellt
	pickupFang   = 15                      // so nah an der Fader-Stellung braucht es keine Sperre
	pickupQuiet  = 1500 * time.Millisecond // so lange nach eigenem Stellen zählt nichts als "fremd"
)

type pickupState struct {
	target string
	last   int // zuletzt gesehene Lautstärke (0–1000), -1 = unbekannt
}

// pickupStep verarbeitet eine neue Messung der Lautstärke für einen Fader. Rückgabe: Abholpunkt,
// den das Dashboard bekommen soll, oder -1.
//
//	target   – aktuelles Ziel des Faders ("focus" wechselt mit dem Fenster und wird ausgelassen)
//	level    – jetzige Lautstärke des Ziels als Fader-Wert (-1 = unbekannt)
//	fader    – Stellung des Faders laut Dashboard (-1 = unbekannt/gesperrt)
//	sinceSet – Zeit seit der App zuletzt selbst über diesen Fader gestellt hat
func pickupStep(st *pickupState, target string, level, fader int, sinceSet time.Duration) int {
	if target != st.target {
		st.target, st.last = target, level
		return -1
	}
	if target == "" || target == "focus" || level < 0 {
		st.last = level
		return -1
	}
	if st.last < 0 {
		st.last = level
		return -1
	}
	changed := absInt(level-st.last) >= pickupChange
	st.last = level
	if !changed || sinceSet < pickupQuiet || fader < 0 {
		return -1
	}
	if absInt(fader-level) <= pickupFang {
		return -1
	}
	return level
}

func absInt(v int) int {
	if v < 0 {
		return -v
	}
	return v
}
