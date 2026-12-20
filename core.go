//go:build windows

package main

// Kernlogik: Protokoll mit dem Pico, Menülisten, Fader -> Lautstärke.
//
//   PC -> Pico:  PING | SYNC | APPS\t<name>... | OUTS\t<idx>\t<name>... | INS\t<idx>\t<name>...
//                F3\t<name>[\t<sperren 0/1>[\t<Abholpunkt 0-1000 oder -1>]] (Abholpunkt ab App 2.8) |
//                LOCK\t<1-3>\t<Abholpunkt 0-1000> (ab App 2.9: Lautstärke am PC verstellt, Fader abholen) |
//                LABELS\t<f1>\t<f2>\t<f3> | CFG\t<k>\t<v>...
//                MUTE\t<0/1>\t<name> (ab Firmware 2.2)
//                SCALE\t<max1>\t<max2>\t<max3> (Prozent bei Fader ganz oben, z. B. 300 für Mikro-Boost; ab Firmware 2.4)
//                MIXS\t<bereit 0/1>\t<aktiv oder -1>\t<name>... (ab Firmware 2.3)
//                BT\t<name>\t<Zustand>\t<Akku oder -1>... (ab Firmware 2.3; Zustand 0 getrennt, 1 verbunden,
//                   2 beschäftigt, ab App 2.6 auch 3 getrennt / 4 verbunden = nur über Windows schaltbar)
//                UPDATING | PROGRESS\t<0-100> | UPDATE_ABORT | REBOOT
//   Pico -> PC:  PONG\tDASH\t<proto>\t<version>\t<boot ok>[\t<display oled/rund/keins>\t<Fehler>] | F\t<1-3>\t<0-1000>
//                SETAPP\t<name> | SETOUT\t<name> | SETIN\t<name> | MUTE (langer Druck, ab Firmware 2.2)
//                SETMIX\t<name> (leer = kein Programm) | BTCON\t<name>\t<1 verbinden/0 trennen> (ab Firmware 2.3)
//
//   APPS enthält für das Menü "Fader 3" zuerst die Gruppen, dann die Programme, zuletzt "Aktives Fenster".

import (
	"fmt"
	"strconv"
	"strings"
	"sync"
)

type menuItem struct {
	Name string // Anzeige auf dem OLED
	Key  string // exe-Schlüssel bzw. Geräte-ID
}

var (
	audio *Audio
	link  *Link

	menuMu   sync.Mutex
	lastApps []menuItem
	lastOuts []menuItem
	lastIns  []menuItem
	lastSent = map[string]string{} // Befehl -> zuletzt gesendete Zeile

	faderMu     sync.Mutex
	faderValues = [3]int{-1, -1, -1}
)

// Zeichen, die die Schrift auf dem Pico kann
var translit = map[rune]string{
	'á': "a", 'à': "a", 'â': "a", 'ã': "a", 'å': "a", 'é': "e", 'è': "e", 'ê': "e", 'ë': "e",
	'í': "i", 'ì': "i", 'î': "i", 'ï': "i", 'ó': "o", 'ò': "o", 'ô': "o", 'õ': "o", 'ø': "o",
	'ú': "u", 'ù': "u", 'û': "u", 'ç': "c", 'ñ': "n", 'Á': "A", 'À': "A", 'É': "E", 'È': "E",
	'Í': "I", 'Ó': "O", 'Ú': "U", 'Ç': "C", 'Ñ': "N", '–': "-", '—': "-", '®': "", '™': "",
}

func sanitize(s string) string {
	var b strings.Builder
	for _, r := range s {
		switch {
		case r >= 32 && r < 127:
			b.WriteRune(r)
		case strings.ContainsRune("äöüÄÖÜß°", r):
			b.WriteRune(r)
		default:
			if t, ok := translit[r]; ok {
				b.WriteString(t)
			}
		}
	}
	out := strings.TrimSpace(b.String())
	if out == "" {
		out = "?"
	}
	if r := []rune(out); len(r) > 24 {
		out = string(r[:24])
	}
	return out
}

func uniqueName(name string, used map[string]bool) string {
	n := name
	for i := 2; used[n]; i++ {
		n = fmt.Sprintf("%s %d", name, i)
	}
	used[n] = true
	return n
}

func deviceDisplayName(d DevInfo, all []DevInfo, c *Config) string {
	if ic := c.Devices[d.ID]; ic != nil && ic.Alias != "" {
		return ic.Alias
	}
	return deviceBaseName(d, all)
}

// deviceBaseName: Kurzname ("Lautsprecher"), bei Doppelungen der volle Name.
func deviceBaseName(d DevInfo, all []DevInfo) string {
	if d.Short == "" {
		return d.Friendly
	}
	for _, o := range all {
		if o.ID != d.ID && o.Short == d.Short {
			return d.Friendly
		}
	}
	return d.Short
}

func appDisplayName(a AppInfo, c *Config) string {
	if ic := c.Apps[a.Key]; ic != nil && ic.Alias != "" {
		return ic.Alias
	}
	return a.Name
}

type menus struct {
	apps   []menuItem
	outs   []menuItem
	curOut int
	ins    []menuItem
	curIn  int
	f3     string
	mix    []menuItem
	curMix int
}

func deviceMenu(devs []DevInfo, def string, c *Config) (items []menuItem, cur int) {
	used := map[string]bool{}
	cur = -1
	for _, d := range devs {
		if ic := c.Devices[d.ID]; ic != nil && ic.Hidden && d.ID != def {
			continue
		}
		if d.ID == def {
			cur = len(items)
		}
		items = append(items, menuItem{uniqueName(sanitize(deviceDisplayName(d, devs, c)), used), d.ID})
	}
	return
}

func buildMenus(st AudioState, c *Config) (m menus) {
	used := map[string]bool{}
	for _, g := range c.Groups {
		m.apps = append(m.apps, menuItem{uniqueName(sanitize(g.Name), used), "group:" + g.ID})
	}
	for _, a := range st.Apps {
		if ic := c.Apps[a.Key]; ic != nil && ic.Hidden {
			continue
		}
		m.apps = append(m.apps, menuItem{uniqueName(sanitize(appDisplayName(a, c)), used), a.Key})
	}
	m.apps = append(m.apps, menuItem{uniqueName(focusLabel, used), "focus"})
	m.outs, m.curOut = deviceMenu(st.Outputs, st.DefaultOut, c)
	m.ins, m.curIn = deviceMenu(st.Inputs, st.DefaultIn, c)
	m.f3 = targetLabel(st, c, fader3Target(c))
	for _, a := range m.apps {
		if a.Key == c.Fader3App {
			m.f3 = a.Name // gleicher Name wie im Menü (auch bei Dubletten)
		}
	}
	m.mix, m.curMix = mixMenu(m.apps, st, c)
	return
}

func rememberSeen(st AudioState) {
	withConfig(func(c *Config) {
		for _, a := range st.Apps {
			if ic := c.Apps[a.Key]; ic == nil {
				c.Apps[a.Key] = &ItemCfg{Name: a.Name}
			} else {
				ic.Name = a.Name
			}
		}
		mark := func(devs []DevInfo, kind string) {
			for _, d := range devs {
				if ic := c.Devices[d.ID]; ic == nil {
					c.Devices[d.ID] = &ItemCfg{Name: d.Friendly, Kind: kind}
				} else {
					ic.Name = d.Friendly
					ic.Kind = kind
				}
			}
		}
		mark(st.Outputs, "out")
		mark(st.Inputs, "in")
	}, true)
}

func listLine(cmd string, cur int, items []menuItem) string {
	var b strings.Builder
	b.WriteString(cmd)
	if cur != -2 {
		b.WriteString("\t" + strconv.Itoa(cur))
	}
	for _, it := range items {
		b.WriteString("\t" + it.Name)
	}
	return b.String()
}

// pushToPico schickt Listen und Beschriftungen (nur bei Änderung oder force).
func pushToPico(force bool) {
	st := audio.State()
	var m menus
	var f1, f2, mute, mix, scale string
	withConfig(func(c *Config) {
		scale = fmt.Sprintf("SCALE\t%d\t%d\t%d", faderScale(c, 1), faderScale(c, 2), faderScale(c, 3))
		m = buildMenus(st, c)
		f1, f2 = targetLabel(st, c, c.Fader1), targetLabel(st, c, c.Fader2)
		mute = muteLine(st, c)
		mix = mixLine(m.mix, m.curMix, st, c)
	}, false)
	btItems, btLine := btMenu()
	lines := []string{
		listLine("APPS", -2, m.apps),
		listLine("OUTS", m.curOut, m.outs),
		listLine("INS", m.curIn, m.ins),
		"F3\t" + m.f3,
		"LABELS\t" + f1 + "\t" + f2 + "\t" + m.f3,
		mute,
		mix,
		btLine,
		scale,
	}
	// Jede Zeile nur schicken, wenn sie sich geändert hat – sonst würde z. B. ein neuer
	// Akkustand das Programm-Menü am Dashboard neu aufbauen.
	var send []string
	menuMu.Lock()
	lastApps, lastOuts, lastIns, lastMix, lastBT = m.apps, m.outs, m.ins, m.mix, btItems
	for _, l := range lines {
		cmd, _, _ := strings.Cut(l, "\t")
		if force || lastSent[cmd] != l {
			lastSent[cmd] = l
			send = append(send, l)
		}
	}
	menuMu.Unlock()
	for _, l := range send {
		link.Send(l)
	}
}

func sendDisplayCfg() {
	var d Display
	withConfig(func(c *Config) { d = c.Display }, false)
	ov := 0
	if d.Overlay {
		ov = 1
	}
	link.Send(fmt.Sprintf("CFG\tbrightness\t%d\tsaver\t%d\toverlay\t%d", d.Brightness, d.Saver, ov))
}

// setFader3App wird von der Oberfläche oder vom Dashboard-Menü aufgerufen.
func setFader3App(key string, fromUI bool) {
	withConfig(func(c *Config) {
		c.Fader3App = key
		boostAssigned(c, key)
	}, true)
	updateMix()
	// Das Dashboard sperrt Fader 3, bis er die aktuelle Lautstärke des neuen Ziels "abgeholt" hat
	// (wie Pickup beim Tempo-Fader am DJ-Controller) – bis dahin gilt die alte Stellung nicht.
	faderMu.Lock()
	faderValues[2] = -1
	faderMu.Unlock()
	link.Send(f3LockLine())
	pushToPico(false)
	markDirty()
}

// f3LockLine sperrt Fader 3 am Dashboard und nennt den Abholpunkt: die jetzige Lautstärke des
// neuen Ziels als Fader-Stellung (-1 = unbekannt, z. B. Programm läuft nicht -> ganz runter).
// Ältere Firmware ignoriert das letzte Feld und wartet wie bisher auf "ganz unten".
func f3LockLine() string {
	st := audio.State()
	lv := audio.Levels()
	var name string
	ziel := -1
	withConfig(func(c *Config) {
		name = buildMenus(st, c).f3
		ziel = softValue(c, 3, lv)
	}, false)
	return fmt.Sprintf("F3\t%s\t1\t%d", name, ziel)
}

func lookup(list []menuItem, name string) string {
	menuMu.Lock()
	defer menuMu.Unlock()
	for _, it := range list {
		if it.Name == name {
			return it.Key
		}
	}
	return ""
}

func handleLine(line string) {
	f := strings.Split(line, "\t")
	switch f[0] {
	case "F":
		if len(f) < 3 {
			return
		}
		n, err1 := strconv.Atoi(f[1])
		v, err2 := strconv.Atoi(f[2])
		if err1 != nil || err2 != nil || n < 1 || n > 3 {
			return
		}
		faderMu.Lock()
		faderValues[n-1] = v
		faderMu.Unlock()
		pickupTouched(n)
		levelsDirty()
		setTargetVolume(n, v)
	case "SETAPP":
		if len(f) > 1 {
			if key := lookup(lastApps, f[1]); key != "" {
				setFader3App(key, false)
			}
		}
	case "MUTE":
		toggleMute()
	case "SETOUT":
		if len(f) > 1 {
			if id := lookup(lastOuts, f[1]); id != "" {
				audio.SetDefaultDevice(id)
			}
		}
	case "SETMIX":
		name := ""
		if len(f) > 1 {
			name = f[1]
		}
		if name == "" {
			setMixSource("")
		} else if key := lookup(lastMix, name); key != "" {
			setMixSource(key)
		}
	case "BTCON":
		if len(f) > 2 && bt != nil {
			if id := lookup(lastBT, f[1]); id != "" {
				if bt.CanSwitch(id) {
					bt.SetConnected(id, f[2] == "1")
				} else {
					// Mäuse, Handys usw. lassen sich nur über Windows verbinden
					openBluetoothSettings()
					toast("info", f[1]+": In den Windows-Einstellungen verbinden oder trennen.")
				}
			}
		}
	case "SETIN":
		if len(f) > 1 {
			if id := lookup(lastIns, f[1]); id != "" {
				audio.SetDefaultDevice(id)
			}
		}
	}
}

func onConnect(r Remote) {
	faderMu.Lock()
	faderValues = [3]int{-1, -1, -1}
	faderMu.Unlock()
	pushToPico(true)
	if r.Proto >= 2 {
		sendDisplayCfg()
	}
	link.Send("SYNC")
	firmware.OnConnect(r)
	markDirty()
}

func onStatus(connected bool, port string) {
	if connected {
		setTrayTip("MakerDash – verbunden (" + port + ")")
	} else {
		setTrayTip("MakerDash – Software-Modus (kein Dashboard)")
		firmware.OnDisconnect()
	}
	softStatus(connected)
	markDirty()
}
