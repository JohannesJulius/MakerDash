package main

// Diagnose-Modus (aus, bis er in der App oder mit --debug eingeschaltet wird): merkt sich im Speicher
// USB-Verbindungen, Nachrichten pro Sekunde und alle Arbeitsschritte über 5 ms. Geschrieben wird erst,
// wenn man „Diagnose speichern“ drückt – das Aufzeichnen selbst verursacht keine Plattenzugriffe.

import (
	"fmt"
	"sort"
	"strings"
	"sync"
	"sync/atomic"
	"time"
)

const (
	diagMax  = 5000                 // so viele Einträge behält der Ringpuffer
	diagSlow = 5 * time.Millisecond // ab hier gilt ein Arbeitsschritt als langsam
)

type diagEntry struct {
	t    time.Time
	text string
}

type diagLog struct {
	on      atomic.Bool
	mu      sync.Mutex
	buf     []diagEntry
	next    int
	full    bool
	rx, tx  atomic.Int64 // Zeilen in der laufenden Sekunde
	slowMax map[string]time.Duration
	slowCnt map[string]int
}

var diag = &diagLog{}

func (d *diagLog) Enabled() bool { return d.on.Load() }

func (d *diagLog) SetEnabled(on bool) {
	if d.on.Swap(on) == on {
		return
	}
	if on {
		d.Addf("Diagnose eingeschaltet")
	}
}

// Addf hängt einen Eintrag an (nur im Speicher).
func (d *diagLog) Addf(format string, args ...any) {
	if !d.on.Load() {
		return
	}
	e := diagEntry{time.Now(), fmt.Sprintf(format, args...)}
	d.mu.Lock()
	if d.buf == nil {
		d.buf = make([]diagEntry, diagMax)
	}
	d.buf[d.next] = e
	d.next = (d.next + 1) % diagMax
	if d.next == 0 {
		d.full = true
	}
	d.mu.Unlock()
}

func (d *diagLog) CountRx() {
	if d.on.Load() {
		d.rx.Add(1)
	}
}

func (d *diagLog) CountTx() {
	if d.on.Load() {
		d.tx.Add(1)
	}
}

// Time misst einen Arbeitsschritt; langsame (> 5 ms) werden eingetragen und gezählt.
//
//	defer diag.Time("audio.refresh")()
func (d *diagLog) Time(name string) func() {
	if !d.on.Load() {
		return func() {}
	}
	start := time.Now()
	return func() {
		dur := time.Since(start)
		if dur < diagSlow {
			return
		}
		d.mu.Lock()
		if d.slowMax == nil {
			d.slowMax, d.slowCnt = map[string]time.Duration{}, map[string]int{}
		}
		d.slowCnt[name]++
		if dur > d.slowMax[name] {
			d.slowMax[name] = dur
		}
		d.mu.Unlock()
		d.Addf("langsam: %s %.1f ms", name, float64(dur.Microseconds())/1000)
	}
}

// Tick schreibt einmal pro Sekunde die Nachrichtenzahl (nur wenn es welche gab).
func (d *diagLog) Tick() {
	if !d.on.Load() {
		return
	}
	rx, tx := d.rx.Swap(0), d.tx.Swap(0)
	if rx > 0 || tx > 0 {
		d.Addf("Nachrichten/s: vom Dashboard %d, zum Dashboard %d", rx, tx)
	}
}

// Dump liefert den Inhalt als Text (älteste Einträge zuerst) mit einer Zusammenfassung vorneweg.
func (d *diagLog) Dump(header string) string {
	d.mu.Lock()
	var entries []diagEntry
	if d.full {
		entries = append(entries, d.buf[d.next:]...)
	}
	if d.buf != nil {
		entries = append(entries, d.buf[:d.next]...)
	}
	names := make([]string, 0, len(d.slowCnt))
	for n := range d.slowCnt {
		names = append(names, n)
	}
	sort.Slice(names, func(i, j int) bool { return d.slowCnt[names[i]] > d.slowCnt[names[j]] })
	var b strings.Builder
	b.WriteString(header)
	b.WriteString("\nLangsame Arbeitsschritte (> 5 ms): Anzahl, längster\n")
	if len(names) == 0 {
		b.WriteString("  keine\n")
	}
	for _, n := range names {
		fmt.Fprintf(&b, "  %-28s %5d  %.1f ms\n", n, d.slowCnt[n], float64(d.slowMax[n].Microseconds())/1000)
	}
	d.mu.Unlock()
	b.WriteString("\nVerlauf:\n")
	for _, e := range entries {
		b.WriteString(e.t.Format("15:04:05.000"))
		b.WriteString("  ")
		b.WriteString(e.text)
		b.WriteByte('\n')
	}
	return b.String()
}

// backoff liefert Wartezeiten, die sich bis zu einem Höchstwert verdoppeln (Suche nach dem Dashboard).
type backoff struct {
	min, max, cur time.Duration
}

func (b *backoff) Next() time.Duration {
	if b.cur < b.min {
		b.cur = b.min
	} else {
		b.cur *= 2
		if b.cur > b.max {
			b.cur = b.max
		}
	}
	return b.cur
}

func (b *backoff) Reset() { b.cur = 0 }

// fnv1a berechnet die Kennung von settings.toml genau wie die Firmware (PONG-Feld 9).
func fnv1a(data []byte) string {
	h := uint32(0x811C9DC5)
	for _, c := range data {
		h ^= uint32(c)
		h *= 0x01000193
	}
	return fmt.Sprintf("%08x", h)
}
