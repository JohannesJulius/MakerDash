package main

// Bluetooth-Geräteliste zusammenführen – reines Go ohne Windows-Aufrufe, damit es überall testbar ist.
//
// Windows kennt gekoppelte Geräte an mehreren Stellen, und keine allein ist vollständig:
//   - BluetoothFindFirstDevice: nur klassische Geräte (kein Bluetooth LE)
//   - Geräteknoten BTHENUM\DEV_<Adresse> (klassisch) und BTHLE\DEV_<Adresse> (LE): Name,
//     Container-ID, "verbunden"; die Dienst-Knoten BTHENUM\{Dienst}_…<Adresse>… tragen den Akkustand
//   - Audio-Endpunkte: nur Audiogeräte, nur diese lassen sich von MakerDash verbinden/trennen
// Die Windows-Einstellungen zeigen die Vereinigung – genau die baut btMerge.

import (
	"sort"
	"strings"
)

// BTDevice ist ein gekoppeltes Bluetooth-Gerät.
type BTDevice struct {
	ID        string `json:"id"` // Adresse, 12 Hex-Zeichen
	Name      string `json:"name"`
	Kind      string `json:"kind"` // "audio", "input", "phone", "computer", "wearable", "other"
	LE        bool   `json:"le,omitempty"`
	Connected bool   `json:"connected"`
	Battery   int    `json:"battery"`        // 0..100, -1 = unbekannt
	CanSwitch bool   `json:"canSwitch"`      // MakerDash kann verbinden/trennen (nur Audiogeräte)
	Busy      string `json:"busy,omitempty"` // "connect" / "disconnect", solange ein Befehl läuft
}

// btClassic: ein Eintrag aus BluetoothFindFirstDevice.
type btClassic struct {
	MAC       string
	Name      string
	Class     uint32 // Class of Device
	Connected bool
}

// btNodeInfo: ein Bluetooth-Geräteknoten.
type btNodeInfo struct {
	ID        string // Instanz-ID, Großbuchstaben
	Name      string
	Container string // Container-ID als Text, "" = unbekannt
	Battery   int    // -1 = keiner
	Connected int    // -1 = unbekannt, 0, 1
}

// btAudioGroup: die Audio-Endpunkte eines Geräts (gleiche Container-ID).
type btAudioGroup struct {
	Container string
	Active    bool     // mindestens ein Endpunkt ist aktiv = Audio verbunden
	KS        []string // Treiber-Schnittstellen für Verbinden/Trennen
	Names     []string
}

// btNodeMAC liest die Adresse aus einer Geräte-Instanz-ID ("BTHLE\DEV_D4F1A2B3C4D5\…").
// kind: "classic" (BTHENUM\DEV_), "le" (BTHLE\DEV_) oder "" (andere Knoten, z. B. Dienste).
func btNodeMAC(id string) (mac, kind string) {
	id = strings.ToUpper(id)
	switch {
	case strings.HasPrefix(id, `BTHENUM\DEV_`):
		kind = "classic"
	case strings.HasPrefix(id, `BTHLE\DEV_`):
		kind = "le"
	default:
		return "", ""
	}
	rest := id[strings.Index(id, "DEV_")+4:]
	if len(rest) < 12 || !isHex(rest[:12]) {
		return "", ""
	}
	return rest[:12], kind
}

func isHex(s string) bool {
	for _, c := range s {
		if !(c >= '0' && c <= '9' || c >= 'A' && c <= 'F') {
			return false
		}
	}
	return true
}

// btKindOf ordnet die Geräteklasse (Class of Device, Hauptklasse in Bit 8–12) einer Gruppe zu.
func btKindOf(class uint32) string {
	switch (class >> 8) & 0x1F {
	case 0x01:
		return "computer"
	case 0x02:
		return "phone"
	case 0x04:
		return "audio"
	case 0x05:
		return "input"
	case 0x07:
		return "wearable"
	}
	return "other"
}

// btMerge baut die Liste wie in den Windows-Einstellungen. known: zuletzt gesehene
// Treiber-Schnittstellen je Adresse – damit bleibt ein Audiogerät schaltbar, auch wenn seine
// Endpunkte gerade nicht auffindbar sind ("halb erreichbar"). Rückgabe: Geräte und die
// Schnittstellen je Adresse.
func btMerge(classic []btClassic, nodes []btNodeInfo, groups []btAudioGroup, known map[string][]string) ([]BTDevice, map[string][]string) {
	type entry struct {
		dev       BTDevice
		container string
		connected bool
		class     uint32
	}
	byMAC := map[string]*entry{}
	var order []string
	add := func(mac string) *entry {
		if e := byMAC[mac]; e != nil {
			return e
		}
		e := &entry{dev: BTDevice{ID: mac, Battery: -1}}
		byMAC[mac] = e
		order = append(order, mac)
		return e
	}

	for _, c := range classic {
		if c.MAC == "" {
			continue
		}
		e := add(c.MAC)
		e.dev.Name = strings.TrimSpace(c.Name)
		e.class = c.Class
		e.connected = e.connected || c.Connected
	}
	// klassische Geräteknoten: Name (falls BluetoothFindFirstDevice ihn nicht kennt), Container, Status
	for _, n := range nodes {
		mac, kind := btNodeMAC(n.ID)
		if kind != "classic" {
			continue
		}
		e := add(mac)
		if e.dev.Name == "" {
			e.dev.Name = strings.TrimSpace(n.Name)
		}
		if n.Container != "" {
			e.container = n.Container
		}
		e.connected = e.connected || n.Connected == 1
	}
	// LE-Geräte: gehören sie zu einem klassischen Gerät (gleicher Container, z. B. Kopfhörer mit
	// beiden Verfahren), werden sie zusammengefasst – sonst sind sie ein eigenes Gerät.
	byCont := func(cont string) *entry {
		if cont == "" {
			return nil
		}
		for _, mac := range order {
			if byMAC[mac].container == cont {
				return byMAC[mac]
			}
		}
		return nil
	}
	for _, n := range nodes {
		mac, kind := btNodeMAC(n.ID)
		if kind != "le" {
			continue
		}
		e := byCont(n.Container)
		if e == nil {
			e = add(mac)
			e.dev.LE = true
			e.container = n.Container
			if e.dev.Name == "" {
				e.dev.Name = strings.TrimSpace(n.Name)
			}
		}
		e.connected = e.connected || n.Connected == 1
		if n.Battery >= 0 {
			e.dev.Battery = n.Battery
		}
	}
	// Akkustand und Container aus allen übrigen Knoten, die die Adresse enthalten
	for _, n := range nodes {
		if _, kind := btNodeMAC(n.ID); kind != "" {
			if n.Battery < 0 {
				continue
			}
		}
		for _, mac := range order {
			e := byMAC[mac]
			if !strings.Contains(n.ID, mac) {
				continue
			}
			if n.Battery >= 0 {
				e.dev.Battery = n.Battery
			}
			if e.container == "" && n.Container != "" {
				e.container = n.Container
			}
		}
	}

	targets := map[string][]string{}
	used := map[int]bool{}
	var out []BTDevice
	for _, mac := range order {
		e := byMAC[mac]
		d := e.dev
		if d.Name == "" {
			d.Name = "Bluetooth-Gerät " + mac[len(mac)-4:]
		}
		// Audio-Endpunkte: über den Container, sonst über die Adresse im Treiberpfad, sonst den Namen
		gi := -1
		for i, g := range groups {
			if !used[i] && e.container != "" && g.Container == e.container {
				gi = i
			}
		}
		if gi < 0 {
			for i, g := range groups {
				for _, ks := range g.KS {
					if !used[i] && macInPath(ks, mac) {
						gi = i
					}
				}
			}
		}
		if gi < 0 {
			for i, g := range groups {
				for _, nm := range g.Names {
					if !used[i] && g.Container == "" && strings.Contains(strings.ToLower(nm), strings.ToLower(d.Name)) {
						gi = i
					}
				}
			}
		}
		if e.class != 0 {
			d.Kind = btKindOf(e.class)
		} else {
			d.Kind = "other"
		}
		d.Connected = e.connected
		switch {
		case gi >= 0:
			used[gi] = true
			g := groups[gi]
			d.Kind, d.CanSwitch = "audio", true
			d.Connected = d.Connected || g.Active
			targets[mac] = g.KS
		case len(known[mac]) > 0:
			// Endpunkte gerade weg: mit den zuletzt bekannten Schnittstellen trotzdem schaltbar
			d.Kind, d.CanSwitch = "audio", true
			targets[mac] = known[mac]
		}
		if !d.Connected {
			d.Battery = -1 // ein gespeicherter Wert wäre veraltet
		}
		out = append(out, d)
	}
	sortBT(out)
	return out, targets
}

// sortBT: verbundene zuerst, dann Audiogeräte, dann alphabetisch.
func sortBT(list []BTDevice) {
	sort.SliceStable(list, func(i, j int) bool {
		a, b := list[i], list[j]
		if a.Connected != b.Connected {
			return a.Connected
		}
		if (a.Kind == "audio") != (b.Kind == "audio") {
			return a.Kind == "audio"
		}
		return strings.ToLower(a.Name) < strings.ToLower(b.Name)
	})
}

// btMenuState: Zustand für das Dashboard-Menü (Zeile BT):
// 0 getrennt, 1 verbunden, 2 beschäftigt – schaltbar; 3 getrennt, 4 verbunden – nur über Windows.
func btMenuState(d BTDevice) int {
	switch {
	case d.Busy != "":
		return 2
	case !d.CanSwitch && d.Connected:
		return 4
	case !d.CanSwitch:
		return 3
	case d.Connected:
		return 1
	}
	return 0
}
