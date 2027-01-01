package main

import (
	"strings"
	"testing"
	"time"
)

func TestDiagRing(t *testing.T) {
	d := &diagLog{}
	d.Addf("aus – darf nicht erscheinen")
	d.SetEnabled(true)
	for i := 0; i < diagMax+10; i++ {
		d.Addf("eintrag %d", i)
	}
	out := d.Dump("Kopf")
	if strings.Contains(out, "darf nicht") {
		t.Fatal("Eintrag trotz ausgeschalteter Diagnose")
	}
	if strings.Contains(out, "eintrag 9\n") || !strings.Contains(out, "eintrag 10\n") || !strings.Contains(out, "eintrag 5009\n") {
		t.Fatal("Ringpuffer behält nicht die neuesten Einträge")
	}
	if strings.Index(out, "eintrag 10\n") > strings.Index(out, "eintrag 5009\n") {
		t.Fatal("Reihenfolge falsch")
	}
}

func TestDiagSlow(t *testing.T) {
	d := &diagLog{}
	d.SetEnabled(true)
	d.Time("schnell")()
	stop := d.Time("langsam")
	time.Sleep(8 * time.Millisecond)
	stop()
	d.CountRx()
	d.CountRx()
	d.CountTx()
	d.Tick()
	out := d.Dump("Kopf")
	if strings.Contains(out, "schnell") || !strings.Contains(out, "langsam: langsam") {
		t.Fatal(out)
	}
	if !strings.Contains(out, "vom Dashboard 2, zum Dashboard 1") {
		t.Fatal(out)
	}
}

func TestBackoff(t *testing.T) {
	b := backoff{min: time.Second, max: 8 * time.Second}
	var got []time.Duration
	for i := 0; i < 6; i++ {
		got = append(got, b.Next())
	}
	want := []time.Duration{1, 2, 4, 8, 8, 8}
	for i := range want {
		if got[i] != want[i]*time.Second {
			t.Fatal(got)
		}
	}
	b.Reset()
	if b.Next() != time.Second {
		t.Fatal("Reset")
	}
}

func TestFnv1aWieFirmware(t *testing.T) {
	// gleicher Text wie in tools/picosim/test_laufwerk.py
	if got := fnv1a([]byte("DASH_DISPLAY = \"oled\"\nDASH_FADER1 = \"GP28\"\n")); got != fnvPython {
		t.Fatal(got)
	}
}

const fnvPython = "0dd93c9b" // mit Python berechnet
