#!/bin/bash
# Ende-zu-Ende-Test: Firmware 2.9 mit ausgeblendetem Laufwerk <-> MakerDash.exe unter Wine.
# E2E_UPDATE=1: statt settings.toml wird eine veraltete Firmware automatisch aktualisiert.
# Das "Laufwerk" ist ein Ordner mit .windows-label = CIRCUITPY, der als Wine-Laufwerk P: erscheint.
set -e
unset TMPDIR
cd "$(dirname "$0")/../.."
ROOT=$PWD
export WINEDEBUG=-all XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-/tmp/makerdash-xdg}
mkdir -p "$XDG_RUNTIME_DIR" dist && chmod 700 "$XDG_RUNTIME_DIR"
WORK=$(mktemp -d)
GOOS=windows GOARCH=amd64 go build -ldflags "-H windowsgui -X main.AppVersion=0.0.0-dev" -o dist/MakerDash.exe .
. tools/mixtest/pulse.sh
wineserver -k 2>/dev/null || true
USER=${USER:-$(whoami)}
APPDATA_DIR="$HOME/.wine/drive_c/users/$USER/AppData/Roaming/MakerDash"
mkdir -p "$APPDATA_DIR"; rm -f "$APPDATA_DIR/log.txt" "$APPDATA_DIR"/guard-*
cat > "$APPDATA_DIR/config.json" <<JSON
{"version":2,"fader1":"master","fader2":"mic","fader3App":"","port":"COM7","setupDone":true,"noAutoUpdateCheck":true,"noAutoFirmware":$( [ "$E2E_UPDATE" = 1 ] && echo false || echo true ),
 "apps":{},"devices":{},"mix":{"appVol":70,"micVol":100}}
JSON
CP="$WORK/circuitpy"; mkdir -p "$CP"; cp -r firmware/* "$CP"/; echo CIRCUITPY > "$CP/.windows-label"
LINK="$HOME/.wine/dosdevices/p:"; ln -sfn "$CP" "$LINK"
socat -d -d pty,raw,echo=0,link="$WORK/pc" pty,raw,echo=0,link="$WORK/pico" 2>"$WORK/socat.log" &
SOCAT=$!
sleep 1
ln -sf "$WORK/pc" "$HOME/.wine/dosdevices/com7"
xvfb-run -a wine dist/MakerDash.exe >/dev/null 2>&1 &
cd tools/picosim
RC=0
timeout 180 python3 e2e_laufwerk.py "$WORK/pico" "$ROOT/firmware/code.py" "$CP" "$WORK/e2e.log" "$LINK" || RC=$?
wineserver -k 2>/dev/null || true
kill $SOCAT 2>/dev/null || true
rm -f "$LINK"
echo "--- Protokoll"; cat "$WORK/e2e.log"
echo "--- log.txt"; grep -v "^$" "$APPDATA_DIR/log.txt" | tail -15
exit $RC
