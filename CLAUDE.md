# MakerDash – Projektkontext für Claude

DIY-Mischpult „MakerDash“ (bis 2.0.x „Pico Dashboard“) von Johannes: Raspberry Pi Pico 2 (CircuitPython 10) mit 3 Fadern, Drehgeber mit Taster
und 0,96"-OLED (SSD1306) steuert Windows-Lautstärken. Sprache mit dem Nutzer: **Deutsch**.

## Aufbau
- `*.go` – Windows-App (Go, ohne cgo, Cross-Compile von Linux): Tray, eigenes Win32-Fenster mit
  WebView2 (`github.com/jchv/go-webview2/pkg/edge`), Core-Audio über eigene COM-Aufrufe (`com.go`),
  serielle Verbindung (`comport.go`, Polling statt Overlapped-I/O), Firmware-Verwaltung (`firmware.go`),
  Updater über GitHub Releases (`updater.go`).
- `ui/index.html` – komplette Oberfläche (dunkles Design), Brücke: `window.__app.state/levels/toast/go`,
  Befehle per `chrome.webview.postMessage(JSON)`, Verarbeitung in `bridge.go`.
- `firmware/` – Pico-Firmware für OLED oder rundes TFT (wird per `go:embed` in die App eingebettet und von ihr aufs CIRCUITPY-
  Laufwerk geschrieben). `FW_VERSION` in `firmware/code.py` erhöhen, wenn sich die Firmware ändert.
  Pins/Anzeige kommen aus `settings.toml`, das die App schreibt.
- Protokoll Pico <-> PC: Kommentar oben in `core.go`.
- `installer/setup.nsi` – NSIS-Installer (`/S /UPDATE` = stilles Update durch die App).
- Mikro-Mix: `wasapi.go` (Aufnahme/Wiedergabe, Process Loopback über `ActivateAudioInterfaceAsync`
  mit eigenem COM-Objekt), `mixer.go` (Thread, 5-ms-Takt), `jitter.go` (Puffer mit Taktausgleich,
  ohne Build-Tag – läuft auch mit `go test` unter Linux), `mix.go` (Kabel-/Mikrofonwahl, Menüs,
  Absturz-Schutz `guard-*`). Ziel ist VB-CABLE („CABLE Input“); Erkennung über den Gerätenamen.
- Bluetooth: `bluetooth.go` + `btmerge.go` – Liste über `bluetoothapis.dll` und Geräteknoten (auch LE), Verbinden/Trennen über
  `IKsControl` + `KSPROPSETID_BtAudio` (wie ToothTray), Akku über `cfgmgr32` (DEVPKEY am BTHENUM-Knoten).
- Symbole: `python3 tools/mkicon.py`, danach `rsrc -arch amd64 -manifest app.manifest -ico icon.ico
  -o rsrc_windows_amd64.syso` (github.com/akavel/rsrc).

## Release
Version in `VERSION` erhöhen, optional `release-notes/vX.Y.Z.md`, auf `main` pushen →
`.github/workflows/release.yml` baut App + Installer + `SHA256SUMS.txt` und legt das Release an.
Die installierten Apps finden es selbst (auch über Rechtsklick aufs Tray-Symbol installierbar).
**Johannes' Wunsch (17.11.2026): Änderungen immer direkt veröffentlichen** – nach erfolgreichen Tests
Version erhöhen, PR anlegen, nach grünem Build selbst mergen und das Release abwarten. Nicht vorher
nachfragen, ob veröffentlicht werden soll; danach kurz sagen, was ungetestet ist.

## Bauen & Testen (Linux)
```bash
GOOS=windows GOARCH=amd64 go build -ldflags "-H windowsgui -X main.AppVersion=0.0.0-dev" -o dist/MakerDash.exe .
GOOS=windows go test -c -o dist/apptest.exe . && env -u TMPDIR wine dist/apptest.exe -test.v   # Tests unter Wine
cd tools/uitest && python3 shots.py        # UI-Screenshots mit Playwright (Demo-Daten ohne Bridge)
cd tools/uitest && python3 drag.py         # Fader am Gerätebild ziehen, misst Abstand Maus/Kappe
cd tools/picosim && python3 test_v2.py     # Firmware in simulierter CircuitPython-Umgebung, rendert OLED
python3 tools/picosim/test_labels.py       # Textpositionen mit echten Adafruit-Bibliotheken (Blinka)
cd tools/picosim && python3 test_v23.py    # Menüs „Mikro-Mix“ und „Bluetooth“ (Firmware 2.3)
cd tools/picosim && python3 test_v24.py    # Mikro-Boost-Anzeige (SCALE, Firmware 2.4)
cd tools/picosim && python3 test_v25.py    # Bluetooth-Menü mit allen Geräten (Firmware 2.5)
cd tools/picosim && python3 test_rund.py   # rundes 1,28"-Display (Farbe, echte Bibliotheken)
cd tools/picosim && python3 bench_rund.py  # rundes Display: übertragene Pixel je Bild beim Fader-Schieben
cd tools/picosim && python3 test_abholen.py # Fader 3 abholen nach Neubelegen (OLED + rund)
cd tools/picosim && python3 test_laufwerk.py # ausgeblendetes Laufwerk, DRIVE, STATS, Fader-Bremse
cd tools/picosim && python3 test_boot.py   # boot.py mit nachgebildeten CircuitPython-Modulen
tools/picosim/e2e_laufwerk.sh              # DRIVE -> settings.toml -> REBOOT mit der echten .exe (E2E_UPDATE=1: Firmware-Update)
tools/mixtest/run.sh 20                    # Mixer unter Wine + PulseAudio: Sinus -> Test-Mikrofon -> Kabel, wertet Aussetzer aus
tools/picosim/e2e_mix.sh                   # simulierte Firmware bedient Mix-Menü + Fader-3-Wahl der echten .exe unter Wine
```
In diesem Container braucht Go `GOPROXY=direct GOSUMDB=off`; vor `apt-get install wine nsis socat xvfb
pulseaudio sox` erst `apt-get update`. Unter Wine heißt das Programm `wine` (kein `wine64`).
Wine kann WebView2, Audio-Sitzungen und das Umschalten des Standardgeräts (IPolicyConfig) NICHT
nachbilden – das muss auf echtem Windows geprüft werden. `tools/picosim/e2e_fw.py` verbindet die
simulierte Firmware über ein pty (socat) mit der echten .exe unter Wine.

## Stand (01.01.2027)
- 2.0.0: Fenster blieb auf echtem Windows schwarz (WebView2 in verstecktes Fenster eingebettet).
- 2.0.1: Fenster wird vor dem Einbetten angezeigt, `Show()` + `Resize()` danach, Log-Diagnose,
  Ausweichweg über Datei. **Auf echtem Windows bestätigt: App läuft (30.09.2026).**
- Firmware 2.0.0 läuft bereits auf Johannes' Dashboard (automatisch von der App installiert).
- 2.1.0: Umbenennung in MakerDash (`legacy.go` übernimmt %APPDATA%-Ordner und Autostart, der
  Installer entfernt die alte Installation; Release enthält zusätzlich `PicoDashboard-Setup.exe`,
  damit 2.0.x-Apps das Update finden). Firmware 2.1.0: wanderndes Logo als Bildschirmschoner,
  schnelleres Menü (Glyphen vorladen, `bitmap_label`, I2C 400 kHz). Geräte-Grafik in der App nach
  Johannes' Frontplatten-Zeichnung (hochkant). Update von 2.0.1 auf 2.1.0 hat bei Johannes geklappt.
- 2.1.1: `bitmap_label` (adafruit_display_text 5.0.5) setzt BDF-Texte 6–9 px zu tief (nimmt die
  Schrifthöhe als Oberlänge, zentriert auf textabhängigen Kasten). Firmware nutzt Anker y = 0 plus
  Tabelle `KORREKTUR`; Schriftwechsel/Verschieben nur über `schrift_setzen`/`platzieren`.
  Prüfung mit echten Bibliotheken: `python3 tools/picosim/test_labels.py`
  (braucht `pip install adafruit-blinka-displayio`; `sim.py` bildet diesen Fehler NICHT ab).
- 2.2.0: Gruppen (`Config.Groups`, Ziel `group:<id>`), alle Fader frei belegbar, Ziel `focus`
  (Vordergrundfenster), Stummschalten per langem Druck (Pico sendet `MUTE`, PC meldet
  `MUTE\t0/1\t<name>`, Ziel `Config.MuteTarget`). Logik in `targets.go`, Tests in
  `targets_test.go`. Kurzer Druck wirkt jetzt beim Loslassen. **Nicht auf echter Hardware geprüft.**
- 2.3.0 (16.11.2026): Mikro-Mix (Programm-Ton + Mikrofon auf VB-CABLE; `Config.Mix`, Fader-Ziel
  `mix`, Pico-Menü „Mikro-Mix“: PC sendet `MIXS`, Pico `SETMIX`), Bluetooth-Audiogeräte verbinden/
  trennen + Akku (PC sendet `BT`, Pico `BTCON`), Oberfläche neu gestaltet (Graphit, Bahnschrift,
  Bernstein nur für Pegel; neue Seiten „Mikro-Mix“ und „Bluetooth“), neues Symbol, `--selftest`.
  `pushToPico` schickt jetzt jede Zeile nur noch bei Änderung. Unter Wine geprüft: Mixer
  (Mikrofon -> Kabel, ohne Aussetzer), Menüs, Protokoll. **Auf echtem Windows NICHT geprüft:
  Programm-Aufnahme (Process Loopback), alles zu Bluetooth, VB-CABLE-Erkennung.** Wine kann beides
  nicht nachbilden. Bei Problemen zuerst `MakerDash.exe --selftest` -> `%APPDATA%\MakerDash\selftest.txt`.
- 2.4.0 (17.11.2026): Mikro-Boost – Fader-Ziel `boost` regelt `Config.Mix.MicVol` von 0 bis
  `Mix.BoostMax` (100–400 %, Standard 200; `gainOf`: bis 100 % quadratisch, darüber linear).
  Weicher Begrenzer in `clip16` (ab 75 % Vollaussteuerung). PC sendet `SCALE\t<max1>\t<max2>\t<max3>`,
  Firmware 2.4.0 zeigt damit die Prozent und eine 100-%-Markierung. Zuweisen von `boost` schaltet
  den Mikro-Mix ein. Mixer-Test mit Boost: `BOOST=300 tools/mixtest/run.sh 15`.
- 2.5.0 (17.11.2026): Software-Modus (`softmode.go`): ohne Dashboard füllt `softPump` alle 400 ms
  `faderValues` aus den echten Windows-Lautstärken (`Audio.Levels()`, gelesen in `refresh`), die
  Oberfläche zeigt Regler statt Pegel (Befehl `setFader {n, v}`, auch Ziehen am Gerätebild).
  `foregroundApp()` überspringt MakerDash selbst. Hinweis beim Abziehen nur, wenn kein
  Firmware-Update läuft (`FirmwareManager.Busy`). Unter Wine nur ohne WebView2 prüfbar.
- 2.5.1 (17.11.2026): Ziehen am Gerätebild im Software-Modus repariert – die App meldet gesendete
  Werte verzögert zurück (`levels`) und das Gerätebild wurde bei jedem `state` neu gezeichnet. Jetzt:
  `mergeLevels` behält eigene Werte 1,2 s, kein Neuzeichnen von `#devArt` während `drag`,
  Greif-Abstand zur Kappenmitte. Test: `python3 tools/uitest/drag.py` (bildet das Echo nach).
- 2.6.0 (28.11.2026): Bluetooth zeigt alle gekoppelten Geräte. Zusammenführung in `btmerge.go`
  (ohne Build-Tag, Tests `btmerge_test.go`): BluetoothFindFirstDevice + Geräteknoten `BTHENUM\DEV_*`
  und `BTHLE\DEV_*` (Name DEVPKEY_NAME, verbunden {83DA6326-…},15) + Audio-Endpunkte; LE-Knoten mit
  gleichem Container werden mit dem klassischen Gerät zusammengefasst. Nur Audiogeräte sind
  schaltbar (`CanSwitch`); `knownKS` merkt sich Treiber-Schnittstellen, `inspect` cached nur sichere
  Ergebnisse. Zeile `BT`: Zustand 3/4 = nur über Windows (PC öffnet `ms-settings:bluetooth`).
  Firmware 2.5.0 (`test_v25.py`). **Wine 9.0 im neuen Container stürzt bei jedem Aufruf ab
  („free(): invalid pointer“, auch mit Vorversion) – Wine-Tests liefen für 2.6.0 nicht.**
  BLE-Knoten und Verbunden-Eigenschaft sind auf echtem Windows ungeprüft.
- 2.7.0 (16.12.2026): Firmware 2.6.0 mit zwei Displays. `code.py` enthält nur noch Logik; Anzeige in
  `anzeige_oled.py` (unverändert, pixelgleich geprüft), `anzeige_rund.py` (GC9A01A 240×240 über
  `fourwire`, Bögen = `ring.bin` aus `tools/mkring.py`, eingefärbt nur per Palette; Schriften
  `fonts/rund_*.bdf` aus Barlow via `tools/fonts/mkfont.py`, KORREKTUR-Werte dort gemessen) und
  `anzeige_keins.py` (Display startet nicht -> ohne Anzeige weiter). Gemeinsam: `schrift.py`
  (Text-Helfer, `schrift_setzen` leert vor Schriftwechsel), `einstellungen.py`. Erkennung:
  `DASH_DISPLAY` auto -> I²C-Scan nach 0x3C (ohne Pull-ups schlägt `busio.I2C` fehl) sonst rund.
  PONG hat jetzt `\t<display>\t<fehler>`. App: `Hardware.Display/Tft*` (BL "-" = keiner,
  SPI-Paare in `spiSCK/spiMOSI`), Gerätebild rund. Johannes baut ein neues Panel mit rundem Display
  (Anordnung noch offen – für das Gerätebild eine Skizze erbitten); das alte OLED-Panel bekommt ein
  Freund. Test: `cd tools/picosim && python3 test_rund.py`; `SIM_DISPLAY=rund` auch für e2e_mix.sh.
  **Rundes Display nicht auf echter Hardware geprüft** (Geschwindigkeit, Speicher, Farben/Inversion).
- 2.7.1 (16.12.2026): `//go:embed all:firmware` – ohne `all:` fehlten alle Dateien mit `_` am Anfang
  (`adafruit_display_text/__init__.py` -> „no module named …LabelBase“ auf neuem Pico; Johannes'
  alter Pico hatte die Datei noch). `__pycache__` wird übersprungen, Test `TestFirmwareEnthaeltInit`.
  Firmware 2.6.1 (nur Versionssprung, damit neu aufgespielt wird).
- 2.7.2 (16.12.2026): Rundes Display war beim Fader-Bewegen träge (Menü flüssig) – Palette-Färbung
  ließ jedes Bild den ganzen Bildschirm übertragen. Jetzt `ring.bin` = Pixellisten je Schritt
  (`tools/mkring.py`), `_ring_faerben` färbt nur Pixel zwischen altem und neuem Schritt um; Palette
  (= ganzer Bildschirm) ändert sich nur bei hell/gedämpft. Texte nur bei Änderung setzen,
  `@_gesammelt` (auto_refresh aus während einer Funktion). `rund_zahl.bdf` eng zugeschnitten
  (`eng` in mkfont.py, KORREKTUR (47,1)), Bilder pixelgleich. Messung: `python3 tools/picosim/bench_rund.py`
  (Pixel je Bild beim Fader-Schieben: vorher Mittel 77 399, jetzt 13 754). Firmware 2.6.2.
  Johannes' erstes rundes Display hat einen Riss (wird getauscht); Display startet auf echter Hardware.
- 2.8.0 (18.12.2026): Fader 3 „abholen“ (Pickup wie Tempo-Fader am DJ-Controller, Johannes' Wunsch).
  `setFader3App` schickt immer `f3LockLine()` = `F3\t<name>\t1\t<Abholpunkt>` (`softValue` der jetzigen
  Lautstärke, -1 = unbekannt). Firmware 2.7.0: `sperren(ziel)`, `abgeholt()` (frei bei |w-z| <= FANG
  oder Seitenwechsel; Ziel None/<= UNTEN_SCHWELLE = alte Regel ganz runter), `abhol_anzeige()` ->
  `ui.abholen(ziel, prozent, hoch)`; rund: Punkt `abhol_punkt` auf Ring 3 + „hoch/runter auf X %“,
  OLED: Marken `ov_ziel` + „Regler hoch: X %“. Test: `python3 tools/picosim/test_abholen.py` (beide
  Displays); e2e_mix prüft die F3-Zeile der echten .exe. Unter Wine gibt es keine Audio-Sitzungen ->
  Abholpunkt dort immer -1; echter Abholpunkt nur auf Windows prüfbar.
  `sim.py` reicht fehlende `time`-Funktionen (time_ns …) für neuere Blinka-Versionen durch.
- 2.9.0 (20.12.2026): Abholen für alle Fader, wenn die Lautstärke am PC verstellt wurde (Johannes:
  „das selbe für die Systemlautstärke“). App: `pickup.go` (`pickupStep`, ohne Build-Tag, Test
  `pickup_test.go`) erkennt Änderungen >= 1 % ohne eigenes Stellen in den letzten 1,5 s
  (`pickupTouched` im F-Handler), `pickupWatch` in `softPump` (400 ms, nur mit Dashboard) schickt
  `LOCK\t<n>\t<ziel>`; Ziel `focus` ausgenommen. Firmware 2.8.0: Sperre je Fader (`sperre`,
  `sperr_ziel`, `sperr_seite` als Listen; `sperren(i, ziel)`, `freigeben(i)`, `abgeholt(i)`,
  `abholpunkt_setzen`), `ui.abholen(k, …)`, `ui.fader_werte(…, gesperrt-Liste)`; rund: `abhol_punkte`
  je Ring. Test `test_abholen.py` (Teil 5 = LOCK). Unter Wine lässt sich die Systemlautstärke nicht
  von außen verstellen (Endpunkt-Lautstärke nicht an PulseAudio gekoppelt) -> nur auf Windows prüfbar.
- 2.10.0 (01.01.2027): FPS-Einbrüche in Spielen, solange das Dashboard steckt – auch bei geschlossener
  App. HID/MIDI waren schon aus; übrig blieb das Laufwerk CIRCUITPY (Windows fragt Wechsellaufwerke ab,
  CP antwortet nur zwischen Schleifen; Windows schrieb „System Volume Information“ -> Autoreload).
  **Ursache nicht bewiesen**, nur wahrscheinlichste. boot.py „DASHBOOT 3“: `storage.disable_usb_drive()`
  außer NVM[1]==0xD1 (Befehl DRIVE, einmalig) oder Drehgeber-Taster beim Einstecken; druckt
  `LAUFWERK APP/TASTE/FEHLER`. Firmware 2.9.0: autoreload immer aus, PONG Feld 8 = Laufwerk 0/1,
  Feld 9 = FNV-1a von settings.toml, Befehle DRIVE/STATS, Fader max. 50/s (`fader_melden`), Laufwerk
  im APP-Modus nach 10 min ohne Update -> Reset. App: `ensureDrive` (DRIVE, auf Laufwerk + Link
  warten, danach REBOOT), `writeSettings` vergleicht Kennung (auto nur einmal je Stand, gegen
  Neustart-Schleifen), `watchDrives` nur ohne Dashboard (2 s/10 s), `Link.run` mit `backoff`
  1,5–15 s + `Kick` bei WM_DEVICECHANGE (Nachrichtenfenster), Leser 8/20 ms, Audio: `refreshLevels`
  alle 1,5 s, volle Aufzählung alle 6 s (30 s ohne appWatch), `foregroundApp` cached PID, Bluetooth
  20 s/5 s, `uiPump` schläft ohne Fenster. `Config.Background` (NoBluetooth/NoAppWatch/NoPickup/
  NoSoftMode/NoDriveWatch) + `Config.Debug`; `diag.go` (Ringpuffer 5000, `diag.Time` > 5 ms,
  Nachrichten/s, STATS vom Pico), „Diagnose speichern“ -> diagnose.txt. Tests: `diag_test.go`,
  `tools/picosim/test_laufwerk.py`, `test_boot.py`, `tools/picosim/e2e_laufwerk.sh` (+ `E2E_UPDATE=1`;
  Wine merkt sich Laufwerke beim Programmstart -> P: ist die ganze Zeit da).
- Wine im Container: stürzt mit gesetztem `TMPDIR` ab („free(): invalid pointer“) – `unset TMPDIR`
  bzw. `env -u TMPDIR wine …` (in den Testskripten eingebaut).
- `tools/picosim/sim.py` nutzt die echten Adafruit-Bibliotheken, wenn Blinka installiert ist
  (`pip install adafruit-blinka-displayio`) – dann sind die Bilder pixelgenau; `SIM_FAKE=1` erzwingt
  die alte Nachbildung. Wine ist per `apt-get install wine64` installierbar.
- Repository heißt jetzt `JohannesJulius/MakerDash` (alte Adresse wird weitergeleitet).
- Noch ungetestet auf echter Hardware: Programmliste (Audio-Sitzungen), Standardgerät umschalten,
  Einrichtung eines neuen Pico im BOOTSEL-Modus.
- Log beim Nutzer: `%APPDATA%\MakerDash\log.txt`; Diagnose-Start: `MakerDash.exe --open --debug`.
