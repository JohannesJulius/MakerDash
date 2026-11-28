package main

import "testing"

func TestBTNodeMAC(t *testing.T) {
	cases := map[string][2]string{
		`BTHENUM\Dev_38184C1D2F2A\7&2a7b5a2&0&BluetoothDevice_38184C1D2F2A`:    {"38184C1D2F2A", "classic"},
		`BTHLE\DEV_D4F1A2B3C4D5\8&1234&0&D4F1A2B3C4D5`:                         {"D4F1A2B3C4D5", "le"},
		`BTHENUM\{0000111E-0000-1000-8000-00805F9B34FB}_VID&0001_38184C1D2F2A`: {"", ""},
		`BTHLE\DEV_XYZ`: {"", ""},
	}
	for id, want := range cases {
		if mac, kind := btNodeMAC(id); mac != want[0] || kind != want[1] {
			t.Errorf("%s: %q %q", id, mac, kind)
		}
	}
}

func TestBTMerge(t *testing.T) {
	classic := []btClassic{
		{MAC: "38184C1D2F2A", Name: "WH-1000XM4", Class: 0x240404, Connected: false},
		{MAC: "001122334455", Name: "Galaxy S24", Class: 0x5A020C},
		{MAC: "AABBCCDDEEFF", Name: "JBL Flip 6", Class: 0x240414}, // Audio, Endpunkte gerade weg
		{MAC: "0A0B0C0D0E0F", Name: "Pixel Buds", Class: 0x000000}, // Klasse unbekannt, aber Audio-Endpunkte
	}
	nodes := []btNodeInfo{
		{ID: `BTHENUM\DEV_38184C1D2F2A\X`, Name: "WH-1000XM4", Container: "c-sony", Battery: -1, Connected: -1},
		{ID: `BTHENUM\{0000111E-0000-1000-8000-00805F9B34FB}_VID&0001_38184C1D2F2A`, Container: "c-sony", Battery: 80, Connected: -1},
		// LE-Teil der Sony-Kopfhörer: gleicher Container -> kein eigener Eintrag
		{ID: `BTHLE\DEV_38184C1D2F2B\X`, Name: "LE_WH-1000XM4", Container: "c-sony", Battery: -1, Connected: 1},
		// reines LE-Gerät, das BluetoothFindFirstDevice nicht kennt
		{ID: `BTHLE\DEV_C0FFEE123456\X`, Name: "MX Master 3S", Container: "c-mx", Battery: 55, Connected: 1},
		{ID: `BTHLE\DEV_C0FFEE654321\X`, Name: "Keychron K2", Container: "c-kb", Battery: 90, Connected: 0},
		// klassisches Gerät nur als Knoten (z. B. halb erreichbar)
		{ID: `BTHENUM\DEV_112233445566\X`, Name: "Marshall Stanmore III", Container: "c-marshall", Battery: -1, Connected: 0},
		{ID: `BTHENUM\DEV_0A0B0C0D0E0F\X`, Name: "Pixel Buds", Container: "c-buds", Battery: -1, Connected: -1},
	}
	groups := []btAudioGroup{
		{Container: "c-sony", Active: true, KS: []string{`{2}.\\?\bthenum#x_38184c1d2f2a#snk`}, Names: []string{"Kopfhörer (WH-1000XM4)"}},
		{Container: "c-buds", Active: false, KS: []string{`{2}.\\?\bthenum#y#snk`}, Names: []string{"Kopfhörer (Pixel Buds)"}},
	}
	known := map[string][]string{"AABBCCDDEEFF": {`{2}.\\?\bthenum#jbl#snk`}}
	devs, targets := btMerge(classic, nodes, groups, known)

	by := map[string]BTDevice{}
	for _, d := range devs {
		by[d.Name] = d
	}
	if len(devs) != 7 {
		t.Fatalf("erwartet 7 Geräte, bekommen %d: %+v", len(devs), devs)
	}
	sony := by["WH-1000XM4"]
	if !sony.Connected || !sony.CanSwitch || sony.Kind != "audio" || sony.Battery != 80 || len(targets[sony.ID]) != 1 {
		t.Errorf("Sony: %+v", sony)
	}
	if _, dup := by["LE_WH-1000XM4"]; dup {
		t.Error("LE-Teil der Sony-Kopfhörer doppelt")
	}
	if p := by["Galaxy S24"]; p.Kind != "phone" || p.CanSwitch || p.Connected {
		t.Errorf("Handy: %+v", p)
	}
	if j := by["JBL Flip 6"]; !j.CanSwitch || j.Connected || targets[j.ID][0] != `{2}.\\?\bthenum#jbl#snk` {
		t.Errorf("JBL (halb erreichbar): %+v", j)
	}
	if b := by["Pixel Buds"]; b.Kind != "audio" || !b.CanSwitch || b.Connected {
		t.Errorf("Pixel Buds: %+v", b)
	}
	if m := by["MX Master 3S"]; !m.LE || !m.Connected || m.Battery != 55 || m.CanSwitch || m.ID != "C0FFEE123456" {
		t.Errorf("Maus: %+v", m)
	}
	if k := by["Keychron K2"]; k.Connected || k.Battery != -1 {
		t.Errorf("Tastatur (getrennt, Akku veraltet): %+v", k)
	}
	if m := by["Marshall Stanmore III"]; m.Kind != "other" || m.CanSwitch {
		t.Errorf("Marshall: %+v", m)
	}
	// Reihenfolge: verbundene zuerst (Audio vor anderen), dann Audio, dann alphabetisch
	if devs[0].Name != "WH-1000XM4" || devs[1].Name != "MX Master 3S" || devs[2].Name != "JBL Flip 6" {
		t.Errorf("Reihenfolge: %s, %s, %s", devs[0].Name, devs[1].Name, devs[2].Name)
	}
	// Menü-Zustände
	if btMenuState(sony) != 1 || btMenuState(by["JBL Flip 6"]) != 0 || btMenuState(by["MX Master 3S"]) != 4 || btMenuState(by["Galaxy S24"]) != 3 {
		t.Error("btMenuState")
	}
	sony.Busy = "disconnect"
	if btMenuState(sony) != 2 {
		t.Error("btMenuState beschäftigt")
	}
}

func TestBTMergeNameless(t *testing.T) {
	devs, _ := btMerge([]btClassic{{MAC: "001A7DDA7113"}}, nil, nil, nil)
	if len(devs) != 1 || devs[0].Name != "Bluetooth-Gerät 7113" {
		t.Fatalf("%+v", devs)
	}
}
