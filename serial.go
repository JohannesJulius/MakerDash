//go:build windows

package main

import (
	"fmt"
	"log"
	"strconv"
	"strings"
	"sync"
	"time"

	"go.bug.st/serial/enumerator"
)

// USB-Hersteller-IDs: Raspberry Pi (Pico) und Adafruit (CircuitPython)
var picoVIDs = map[string]bool{"2E8A": true, "239A": true}

// Remote beschreibt die Firmware am anderen Ende (aus der PONG-Antwort).
type Remote struct {
	Proto   int
	Version string
	BootOK  bool
	Display string // ab Firmware 2.6: "oled", "rund" oder "keins"; "" = ältere Firmware (immer OLED)
	DispErr string // warum das Display nicht startete
	// ab Firmware 2.9: Laufwerk CIRCUITPY sichtbar (1) oder ausgeblendet (0); -1 = ältere Firmware (immer sichtbar)
	Drive      int
	SettingsID string // FNV-1a von settings.toml auf dem Pico ("" = unbekannt)
}

// DriveHidden: Firmware blendet das Laufwerk aus und öffnet es nur auf Anfrage (Befehl DRIVE).
func (r Remote) DriveHidden() bool { return r.Drive == 0 }

func parsePong(s string) (Remote, bool) {
	f := strings.Split(s, "\t")
	if len(f) < 2 || f[0] != "PONG" || f[1] != "DASH" {
		return Remote{}, false
	}
	r := Remote{Proto: 1, Version: "1.0.0", BootOK: true, Drive: -1}
	if len(f) > 2 {
		if p, err := strconv.Atoi(f[2]); err == nil {
			r.Proto = p
		}
	}
	if len(f) > 3 {
		r.Version = f[3]
	}
	if len(f) > 4 {
		r.BootOK = f[4] == "1"
	}
	if len(f) > 5 {
		r.Display = f[5]
	}
	if len(f) > 6 {
		r.DispErr = f[6]
	}
	if len(f) > 8 {
		if f[7] == "0" {
			r.Drive = 0
		} else {
			r.Drive = 1
		}
		if f[8] != "-" {
			r.SettingsID = f[8]
		}
	}
	return r, true
}

type Link struct {
	mu        sync.Mutex
	port      *comPort
	portName  string
	remote    Remote
	onLine    func(string)
	onConnect func(Remote)
	onStatus  func(connected bool, port string)
	logged    map[string]bool
	kick      chan struct{}
}

func NewLinkDeferred() *Link { return &Link{logged: map[string]bool{}, kick: make(chan struct{}, 1)} }

// Kick: Geräte wurden an- oder abgesteckt (WM_DEVICECHANGE) – sofort wieder nach dem Dashboard suchen.
func (l *Link) Kick() {
	select {
	case l.kick <- struct{}{}:
	default:
	}
}

func (l *Link) Start(onLine func(string), onConnect func(Remote), onStatus func(bool, string)) {
	l.onLine, l.onConnect, l.onStatus = onLine, onConnect, onStatus
	go l.run()
}

func (l *Link) Connected() (bool, string, Remote) {
	l.mu.Lock()
	defer l.mu.Unlock()
	return l.port != nil, l.portName, l.remote
}

func (l *Link) Send(line string) {
	l.mu.Lock()
	p := l.port
	l.mu.Unlock()
	if p == nil {
		return
	}
	stop := diag.Time("serial.write")
	_, err := p.Write([]byte(line + "\n"))
	stop()
	diag.CountTx()
	if err != nil {
		log.Println("Senden:", err)
		diag.Addf("Senden fehlgeschlagen: %v", err)
		p.Close()
	}
}

func candidatePorts() []string {
	var manual string
	withConfig(func(c *Config) { manual = strings.TrimSpace(c.Port) }, false)
	if manual != "" {
		return []string{manual}
	}
	list, err := enumerator.GetDetailedPortsList()
	if err != nil {
		return nil
	}
	var res []string
	// Datenschnittstelle hat meist die höhere COM-Nummer -> rückwärts probieren
	for i := len(list) - 1; i >= 0; i-- {
		p := list[i]
		if p.IsUSB && picoVIDs[strings.ToUpper(p.VID)] {
			res = append(res, p.Name)
		}
	}
	return res
}

// run sucht das Dashboard nur, solange keins verbunden ist – mit wachsender Pause (1,5 s bis 15 s),
// damit ein fehlendes Dashboard nicht alle paar Sekunden eine Geräte-Aufzählung auslöst. An- und
// Abstecken (WM_DEVICECHANGE) setzt die Pause zurück.
func (l *Link) run() {
	wait := backoff{min: 1500 * time.Millisecond, max: 15 * time.Second}
	for {
		stop := diag.Time("serial.suche")
		ports := candidatePorts()
		stop()
		for _, name := range ports {
			c, rem, err := handshake(name)
			if err != nil {
				if !l.logged[name] {
					log.Printf("%s: %v", name, err)
					l.logged[name] = true
				}
				diag.Addf("%s: %v", name, err)
				continue
			}
			wait.Reset()
			diag.Addf("USB verbunden: %s (Firmware %s, Laufwerk %d)", name, rem.Version, rem.Drive)
			l.logged = map[string]bool{}
			l.mu.Lock()
			l.port = c.port
			l.portName = name
			l.remote = rem
			l.mu.Unlock()
			log.Printf("Verbunden: %s (Firmware %s, Protokoll %d, boot %v, Display %q %s)", name, rem.Version, rem.Proto, rem.BootOK, rem.Display, rem.DispErr)
			l.onStatus(true, name)
			l.onConnect(rem)
			l.serve(c)
			l.mu.Lock()
			l.port = nil
			l.portName = ""
			l.mu.Unlock()
			c.port.Close()
			log.Println("Getrennt:", name)
			diag.Addf("USB getrennt: %s", name)
			l.onStatus(false, "")
			wait.Reset()
			break
		}
		l.mu.Lock()
		connected := l.port != nil
		l.mu.Unlock()
		if connected {
			continue
		}
		select {
		case <-time.After(wait.Next()):
		case <-l.kick:
			wait.Reset()
			time.Sleep(700 * time.Millisecond) // Windows braucht kurz, bis der COM-Port bereit ist
		}
	}
}

// conn liest in einem eigenen Goroutine Zeilen vom Port.
type conn struct {
	port  *comPort
	lines chan string
}

func newConn(p *comPort) *conn {
	c := &conn{port: p, lines: make(chan string, 256)}
	go func() {
		defer close(c.lines)
		defer p.release()
		buf := make([]byte, 1024)
		var line []byte
		lastData := time.Now()
		for !p.isClosed() {
			n, err := p.Read(buf)
			if err != nil {
				return
			}
			if n == 0 {
				// kurz nach Daten schnell nachsehen (Fader bewegt sich), sonst gemächlicher
				if time.Since(lastData) < 2*time.Second {
					time.Sleep(8 * time.Millisecond)
				} else {
					time.Sleep(20 * time.Millisecond)
				}
				continue
			}
			lastData = time.Now()
			for _, b := range buf[:n] {
				if b == '\n' {
					s := strings.TrimRight(string(line), "\r")
					line = line[:0]
					if s != "" {
						c.lines <- s
					}
				} else if len(line) < 8192 {
					line = append(line, b)
				}
			}
		}
	}()
	return c
}

func handshake(name string) (*conn, Remote, error) {
	p, err := openCOM(name)
	if err != nil {
		return nil, Remote{}, err
	}
	c := newConn(p)
	if _, err := p.Write([]byte("\nPING\n")); err != nil {
		p.Close()
		return nil, Remote{}, err
	}
	timeout := time.After(1500 * time.Millisecond)
	var got []string
	for {
		select {
		case s, ok := <-c.lines:
			if !ok {
				p.Close()
				return nil, Remote{}, fmt.Errorf("Port geschlossen (empfangen: %q)", got)
			}
			if r, ok := parsePong(s); ok {
				return c, r, nil
			}
			if len(got) < 5 {
				got = append(got, s)
			}
		case <-timeout:
			p.Close()
			return nil, Remote{}, fmt.Errorf("keine Antwort vom Dashboard (empfangen: %q)", got)
		}
	}
}

func (l *Link) serve(c *conn) {
	ping := time.NewTicker(3 * time.Second)
	defer ping.Stop()
	lastRx := time.Now()
	for {
		select {
		case s, ok := <-c.lines:
			if !ok {
				return
			}
			lastRx = time.Now()
			diag.CountRx()
			if r, ok := parsePong(s); ok {
				// Firmware wurde ohne USB-Neuverbindung neu gestartet (z. B. nach einem Update)
				l.mu.Lock()
				changed := r != l.remote
				l.remote = r
				l.mu.Unlock()
				if changed {
					log.Printf("Firmware gewechselt: %s (Protokoll %d, boot %v)", r.Version, r.Proto, r.BootOK)
					l.onConnect(r)
				}
				continue
			}
			if strings.HasPrefix(s, "STATS\t") {
				if f := strings.Split(s, "\t"); len(f) >= 5 {
					diag.Addf("Dashboard (letzte 3 s): längste Schleife %s ms, Schleifen über 20 ms %s, gesendet %s, empfangen %s",
						f[1], f[2], f[3], f[4])
				}
				continue
			}
			l.onLine(s)
		case <-ping.C:
			if time.Since(lastRx) > 10*time.Second {
				log.Println("Keine Antwort mehr vom Dashboard")
				return
			}
			msg := "PING\n"
			if diag.Enabled() {
				msg += "STATS\n" // Firmware ab 2.9 antwortet mit Schleifenzeiten
			}
			if _, err := c.port.Write([]byte(msg)); err != nil {
				return
			}
		}
	}
}
