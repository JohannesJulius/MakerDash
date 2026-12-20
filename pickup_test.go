package main

import (
	"testing"
	"time"
)

func TestPickupStep(t *testing.T) {
	lang := 10 * time.Second
	var st pickupState
	if z := pickupStep(&st, "master", 300, 300, lang); z != -1 {
		t.Fatal("erste Messung darf nicht sperren", z)
	}
	if z := pickupStep(&st, "master", 300, 300, lang); z != -1 {
		t.Fatal("unverändert", z)
	}
	// Lautstärketasten: 30 % -> 60 %, Fader steht bei 30 %
	if z := pickupStep(&st, "master", 600, 300, lang); z != 600 {
		t.Fatal("am PC verstellt: Abholpunkt 600 erwartet", z)
	}
	// nochmal verstellt (Fader weiter gesperrt/unbekannt) -> neuer Punkt, sofern Fader bekannt
	if z := pickupStep(&st, "master", 450, 300, lang); z != 450 {
		t.Fatal("zweite Änderung", z)
	}
	// eigene Bewegung des Faders: Lautstärke folgt dem Fader -> keine Sperre
	if z := pickupStep(&st, "master", 500, 500, 100*time.Millisecond); z != -1 {
		t.Fatal("eigene Bewegung darf nicht sperren", z)
	}
	// am PC verstellt, aber genau dorthin, wo der Fader steht
	if z := pickupStep(&st, "master", 510, 505, lang); z != -1 {
		t.Fatal("Fader passt schon", z)
	}
	// Ziel gewechselt: nur merken
	if z := pickupStep(&st, "app:spotify.exe", 100, 505, lang); z != -1 {
		t.Fatal("Zielwechsel", z)
	}
	// Ziel "Aktives Fenster" wechselt ständig: nie sperren
	st = pickupState{}
	pickupStep(&st, "focus", 200, 200, lang)
	if z := pickupStep(&st, "focus", 900, 200, lang); z != -1 {
		t.Fatal("focus darf nicht sperren", z)
	}
	// Lautstärke unbekannt (Programm beendet) und wieder da: erst merken
	st = pickupState{}
	pickupStep(&st, "app:x.exe", 300, 300, lang)
	pickupStep(&st, "app:x.exe", -1, 300, lang)
	if z := pickupStep(&st, "app:x.exe", 800, 300, lang); z != -1 {
		t.Fatal("nach unbekannt erst merken", z)
	}
}
