"""Ende-zu-Ende: ausgeblendetes Laufwerk (Firmware 2.9) <-> echte MakerDash.exe unter Wine.
settings.toml auf dem "Pico" passt nicht zur App -> die App fordert das Laufwerk an (DRIVE), der Pico
startet neu und zeigt es, die App schreibt settings.toml und schickt REBOOT, danach ist das Laufwerk
wieder zu und die Kennung stimmt. Aufruf über tools/picosim/e2e_laufwerk.sh."""
import os, sys, time as realtime, builtins
import sim

PTY, CODE, FSROOT, LOG, LINK = sys.argv[1:6]      # LINK = Wine-Laufwerk (dosdevices/p:), das erscheint
_open = builtins.open
def myopen(p, *a, **k):
    if isinstance(p, str) and p.startswith("/") and not p.startswith(("/home", "/tmp", "/dev", "/usr", "/root", "/proc")):
        return _open(os.path.join(FSROOT, p.lstrip("/")), *a, **k)
    return _open(p, *a, **k)
builtins.open = myopen
fd = os.open(PTY, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
log = _open(LOG, "w", buffering=1)
RX = []
class PtySer:
    connected = True; timeout = 0; write_timeout = 0
    def __init__(self): self.buf = b""
    def _pump(self):
        try:
            while True:
                d = os.read(fd, 4096)
                if not d: break
                self.buf += d
        except BlockingIOError: pass
    @property
    def in_waiting(self): self._pump(); return len(self.buf)
    def read(self, n):
        d, self.buf = self.buf[:n], self.buf[n:]
        for l in d.decode(errors="replace").splitlines():
            if l and l != "PING": log.write("PC  > %r\n" % l); RX.append(l)
        return d
    def write(self, b):
        s = b.decode().strip("\r\n")
        if s.startswith("PONG"): log.write("PICO> %r\n" % s)
        os.write(fd, b); return len(b)
sim.usb_cdc.data = PtySer()
sim.tm.monotonic = realtime.monotonic
sim.tm.sleep = lambda s: sim.SCENARIO.tick()

def laufwerk(sichtbar):
    with _open(os.path.join(FSROOT, "boot_out.txt"), "w") as f:
        f.write("Adafruit CircuitPython 10.3.1\nboot.py output:\nDASHBOOT 3 %s\n" % ("LAUFWERK APP" if sichtbar else ""))
    # Wine merkt sich Laufwerke beim Start des Programms – das Laufwerk P: ist deshalb die ganze Zeit
    # da; geprüft wird das Protokoll (DRIVE -> Neustart -> schreiben -> REBOOT -> Kennung stimmt).
    log.write("--- Pico startet, Laufwerk %s\n" % ("sichtbar" if sichtbar else "ausgeblendet"))

class Scen:
    def __init__(self, dauer): self.ende = realtime.monotonic() + dauer
    def tick(self):
        realtime.sleep(0.004)
        if realtime.monotonic() > self.ende:
            raise sim.Stop

def starten(sichtbar, dauer):
    laufwerk(sichtbar)
    try:
        sim.run(CODE, Scen(dauer))
        return False
    except sim.Reset:
        log.write("--- Reset\n")
        return True

UPDATE = os.environ.get("E2E_UPDATE") == "1"
code_pfad = os.path.join(FSROOT, "code.py")
if UPDATE:
    # veraltete Firmware auf dem "Pico": die App spielt die neue über das angeforderte Laufwerk auf
    src = _open(code_pfad).read()
    _open(code_pfad, "w").write(src.replace('FW_VERSION = "', 'FW_VERSION = "0.', 1))
else:
    with _open(os.path.join(FSROOT, "settings.toml"), "w") as f:
        f.write("# veraltet\n")
alt = _open(os.path.join(FSROOT, "settings.toml")).read() if not UPDATE else ""
CODE = code_pfad

# 1) Pico mit ausgeblendetem Laufwerk: App muss DRIVE schicken (-> Reset)
assert starten(False, 40), "App hat das Laufwerk nicht angefordert"
assert sim.mc.nvm[1] == 0xD1 and "DRIVE" in RX, RX[-5:]
sim.mc.nvm[1] = 0                                # boot.py löscht den Merker
# 2) Neustart mit sichtbarem Laufwerk: App schreibt und schickt REBOOT (-> Reset)
assert starten(True, 60), "App hat nach dem Schreiben nicht neu gestartet"
assert RX[-1] == "REBOOT", RX[-5:]
if UPDATE:
    assert "UPDATING" in RX, RX[-10:]
    assert 'FW_VERSION = "0.' not in _open(code_pfad).read(), "code.py wurde nicht ersetzt"
else:
    neu = _open(os.path.join(FSROOT, "settings.toml")).read()
    assert neu != alt and "DASH_" in neu, neu
# 3) Wieder zu: Kennung stimmt, die App darf das Laufwerk nicht noch einmal anfordern
n = len(RX)
assert not starten(False, 15), "unerwarteter Neustart (Schleife?)"
assert "DRIVE" not in RX[n:], RX[n:]
log.write("OK\n")
print("E2E Laufwerk OK", "(Update)" if UPDATE else "(settings.toml)")
