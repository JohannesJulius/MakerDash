import os, sys, types, time as _rt
from PIL import Image, ImageFont, ImageDraw

# Mit "pip install adafruit-blinka-displayio" laufen displayio, Schriften und Labels mit den echten
# Adafruit-Bibliotheken aus firmware/lib – die Bilder entsprechen dann pixelgenau dem Display.
# Ohne Blinka (oder mit SIM_FAKE=1) gibt es eine vereinfachte Nachbildung (Textpositionen ungenau).
_FWDIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "firmware")
REAL = os.environ.get("SIM_FAKE") is None
if REAL:
    try:
        sys.path.insert(0, os.path.join(_FWDIR, "lib"))
        import displayio as _rdio, vectorio as _rvio, terminalio as _rterm
        from adafruit_bitmap_font import bitmap_font as _rbf
        import adafruit_display_text as _radt
        from adafruit_display_text import bitmap_label as _rbl, label as _rlab
    except ImportError:
        REAL = False

# ---------- virtuelle Zeit & Szenario ----------
CLOCK = [0.0]
SCENARIO = None
class Stop(Exception): pass

tm = types.ModuleType("time")
tm.monotonic = lambda: CLOCK[0]
def _sleep(s):
    CLOCK[0] += max(s, 0.005)
    SCENARIO.tick()
tm.sleep = _sleep
import time as _echte_zeit                     # neuere Blinka-Versionen brauchen weitere Funktionen
for _n in ("time", "time_ns", "monotonic_ns", "perf_counter", "localtime", "struct_time"):
    if not hasattr(tm, _n) and hasattr(_echte_zeit, _n):
        setattr(tm, _n, getattr(_echte_zeit, _n))
sys.modules["time"] = tm

# ---------- board / busio ----------
board = types.ModuleType("board")
for n in ["GP%d" % i for i in range(29)]: setattr(board, n, n)
sys.modules["board"] = board
# Welches Display "angeschlossen" ist: SIM_DISPLAY=rund (rundes TFT) oder oled (Standard)
SIM_DISPLAY = os.environ.get("SIM_DISPLAY", "oled")
class _I2C:
    def __init__(self, scl, sda, frequency=100000):
        if SIM_DISPLAY != "oled":
            raise RuntimeError("No pull up found on SDA or SCL; check your wiring")
    def try_lock(self): return True
    def unlock(self): pass
    def scan(self): return [0x3C]
    def deinit(self): pass
busio = types.ModuleType("busio"); busio.I2C = _I2C
busio.SPI = lambda clock, MOSI=None, MISO=None: ("spi", clock, MOSI)
sys.modules["busio"] = busio
sys.path.insert(0, _FWDIR)
# Dateien, die die Firmware vom CIRCUITPY-Laufwerk liest, aus firmware/ liefern
import builtins as _bi
_open = _bi.open
# Dateien auf CIRCUITPY: SIM_FILES[<Pfad>] = Inhalt (str/bytes) simuliert z. B. boot_out.txt, settings.toml
SIM_FILES = {}
def _fw_open(p, *a, **k):
    if isinstance(p, str) and p in SIM_FILES:
        import io
        inhalt = SIM_FILES[p]
        modus = a[0] if a else k.get("mode", "r")
        if "b" in modus:
            return io.BytesIO(inhalt.encode() if isinstance(inhalt, str) else inhalt)
        return io.StringIO(inhalt if isinstance(inhalt, str) else inhalt.decode())
    if isinstance(p, str) and p in ("/ring.bin",):
        p = os.path.join(_FWDIR, p.lstrip("/"))
    return _open(p, *a, **k)
_bi.open = _fw_open

# ---------- analog ----------
ADC = {}
analogio = types.ModuleType("analogio")
class AnalogIn:
    def __init__(self, pin): self.pin = pin; ADC.setdefault(pin, 30000)
    @property
    def value(self): return ADC[self.pin]
analogio.AnalogIn = AnalogIn; sys.modules["analogio"] = analogio

# ---------- rotaryio / keypad ----------
ENC = {"pos": 0}
rotaryio = types.ModuleType("rotaryio")
class IncrementalEncoder:
    def __init__(self, a, b, divisor=4): pass
    @property
    def position(self): return ENC["pos"]
rotaryio.IncrementalEncoder = IncrementalEncoder; sys.modules["rotaryio"] = rotaryio
KEYQ = []
keypad = types.ModuleType("keypad")
class _Ev:
    def __init__(self, p): self.pressed = p; self.released = not p
class _Events:
    def get(self): return KEYQ.pop(0) if KEYQ else None
class Keys:
    def __init__(self, pins, value_when_pressed, pull): self.events = _Events()
keypad.Keys = Keys; sys.modules["keypad"] = keypad

# ---------- usb_cdc ----------
class Ser:
    def __init__(self): self.rx = b""; self.tx = []; self.connected = True; self.timeout = None; self.write_timeout = None
    @property
    def in_waiting(self): return len(self.rx)
    def read(self, n): d, self.rx = self.rx[:n], self.rx[n:]; return d
    def write(self, b): self.tx.append(b.decode()); return len(b)
usb_cdc = types.ModuleType("usb_cdc"); usb_cdc.data = Ser(); sys.modules["usb_cdc"] = usb_cdc

# ---------- Fonts ----------
class BDF:
    def __init__(self, path):
        self.g = {}; cur = None; L = open(path).read().split("\n"); i = 0
        for l in L:
            if l.startswith("FONT_ASCENT"): self.ascent = int(l.split()[1])
            if l.startswith("FONT_DESCENT"): self.descent = int(l.split()[1])
        while i < len(L):
            l = L[i]
            if l.startswith("ENCODING"): cur = {"c": int(l.split()[1])}
            elif l.startswith("DWIDTH"): cur["adv"] = int(l.split()[1])
            elif l.startswith("BBX"): cur["bbx"] = list(map(int, l.split()[1:]))
            elif l == "BITMAP":
                rows = []; i += 1
                while L[i] != "ENDCHAR": rows.append(int(L[i], 16)); i += 1
                cur["rows"] = rows; self.g[cur["c"]] = cur
            i += 1
    def width(self, s): return sum(self.g[ord(c)]["adv"] for c in s if ord(c) in self.g)
    def load_glyphs(self, s): pass
    def draw(self, img, x, base, s, col):
        for ch in s:
            c = self.g.get(ord(ch))
            if not c: continue
            w, h, xo, yo = c["bbx"]; nb = (w + 7) // 8
            for r, v in enumerate(c["rows"]):
                for k in range(w):
                    if v >> (nb * 8 - 1 - k) & 1:
                        px, py = x + xo + k, base - yo - h + 1 + r
                        if 0 <= px < 128 and 0 <= py < 64: img.putpixel((px, py), col)
            x += c["adv"]
class TermFont:  # Näherung der 6x12-Terminalschrift
    ascent, descent = 9, 3
    pil = ImageFont.load_default()
    def width(self, s): return 6 * len(s)
    def draw(self, img, x, base, s, col):
        d = ImageDraw.Draw(img)
        for i, ch in enumerate(s): d.text((x + 6 * i, base - 9), ch, fill=col, font=self.pil)
terminalio = types.ModuleType("terminalio"); terminalio.FONT = TermFont(); sys.modules["terminalio"] = terminalio
abf = types.ModuleType("adafruit_bitmap_font"); bfm = types.ModuleType("adafruit_bitmap_font.bitmap_font")
import os.path as _p
_FW = _p.join(_p.dirname(_p.abspath(__file__)), "..", "..", "firmware")
bfm.load_font = lambda p: BDF(_p.join(_FW, p.lstrip("/"))); abf.bitmap_font = bfm
sys.modules["adafruit_bitmap_font"] = abf; sys.modules["adafruit_bitmap_font.bitmap_font"] = bfm

# ---------- displayio ----------
dio = types.ModuleType("displayio")
class Group(list):
    hidden = False
    x = 0
    y = 0
dio.Group = Group
class Bitmap:
    def __init__(self, w, h, n): self.w, self.h = w, h; self.d = {}
    def __setitem__(self, k, v): self.d[k] = v
    def __getitem__(self, k): return self.d.get(k, 0)
class Palette(list):
    def __init__(self, n): super().__init__([0] * n); self.transp = set()
    def make_transparent(self, i): self.transp.add(i)
class TileGrid:
    def __init__(self, bmp, pixel_shader, x=0, y=0): self.bmp, self.pal, self.x, self.y = bmp, pixel_shader, x, y; self.hidden = False
dio.Bitmap, dio.Palette, dio.TileGrid = Bitmap, Palette, TileGrid
dio.release_displays = lambda: None
sys.modules["displayio"] = dio
i2cdb = types.ModuleType("i2cdisplaybus"); i2cdb.I2CDisplayBus = lambda i2c, device_address: None; sys.modules["i2cdisplaybus"] = i2cdb
DISPLAY = {}
ssd = types.ModuleType("adafruit_displayio_ssd1306")
class SSD1306:
    def __init__(self, bus, width, height): self.root_group = None; self.brightness = 1.0; self.awake = True; DISPLAY["d"] = self
    def sleep(self): self.awake = False
    def wake(self): self.awake = True
ssd.SSD1306 = SSD1306; sys.modules["adafruit_displayio_ssd1306"] = ssd
# rundes TFT: fourwire + GC9A01A nachgebildet, gezeichnet wird mit render_rund()
fw = types.ModuleType("fourwire"); fw.FourWire = lambda spi, command=None, chip_select=None, reset=None, baudrate=0: ("fourwire", command, chip_select, reset, baudrate)
sys.modules["fourwire"] = fw
gcm = types.ModuleType("adafruit_gc9a01a")
class GC9A01A:
    def __init__(self, bus, width=240, height=240, rotation=0, backlight_pin=None):
        self.root_group = None; self.brightness = 1.0; self.awake = True; self.bus = bus; self.auto_refresh = True
        self.rotation, self.backlight_pin = rotation, backlight_pin; DISPLAY["d"] = self
gcm.GC9A01A = GC9A01A; sys.modules["adafruit_gc9a01a"] = gcm

# ---------- vectorio / supervisor / microcontroller / os ----------
vio = types.ModuleType("vectorio")
class Rectangle:
    def __init__(self, pixel_shader, width, height, x=0, y=0): self.pal, self.width, self.height, self.x, self.y = pixel_shader, width, height, x, y; self.hidden = False
vio.Rectangle = Rectangle; sys.modules["vectorio"] = vio
sup = types.ModuleType("supervisor"); sup.runtime = types.SimpleNamespace(autoreload=True); sys.modules["supervisor"] = sup
mc = types.ModuleType("microcontroller")
class Reset(Exception): pass
def _reset(): raise Reset()
mc.reset = _reset; sys.modules["microcontroller"] = mc
mc.nvm = bytearray(16)         # wie microcontroller.nvm (Merker für boot.py)
mc.nvm[0] = 0xB2               # "Neustart für neue boot.py schon versucht" – sonst startet die Sim gleich neu
import os as _os
ENV = {}
_real_getenv = _os.getenv
_os.getenv = lambda k, d=None: ENV.get(k, d) if k.startswith("DASH_") else _real_getenv(k, d)

# ---------- Label ----------
adt = types.ModuleType("adafruit_display_text"); lab = types.ModuleType("adafruit_display_text.label")
class Label:
    def __init__(self, font, text="", x=0, y=0, scale=1, color=0xFFFFFF, anchor_point=None, anchored_position=None):
        self.font, self.text, self.color, self.hidden = font, text, color, False
        self.anchor_point, self.anchored_position = anchor_point or (0, 0.5), anchored_position or (x, y)
    @property
    def bounding_box(self):
        return (0, 0, self.font.width(self.text), self.font.ascent + self.font.descent)
lab.Label = Label; adt.label = lab; adt.bitmap_label = lab
sys.modules["adafruit_display_text"] = adt; sys.modules["adafruit_display_text.label"] = lab
sys.modules["adafruit_display_text.bitmap_label"] = lab

if REAL:
    _rfonts = {}
    def _load_font(p):
        if p not in _rfonts:
            _rfonts[p] = _rbf.load_font(os.path.join(_FWDIR, p.lstrip("/")))
        return _rfonts[p]
    _rbfm = types.ModuleType("adafruit_bitmap_font.bitmap_font"); _rbfm.load_font = _load_font
    _rabf = types.ModuleType("adafruit_bitmap_font"); _rabf.bitmap_font = _rbfm
    if not hasattr(_rdio, "release_displays"):
        _rdio.release_displays = lambda: None
    sys.modules.update({"displayio": _rdio, "vectorio": _rvio, "terminalio": _rterm,
                        "adafruit_bitmap_font": _rabf, "adafruit_bitmap_font.bitmap_font": _rbfm,
                        "adafruit_display_text": _radt, "adafruit_display_text.label": _rlab,
                        "adafruit_display_text.bitmap_label": _rbl})

def _render_real(img):
    def walk(g, ox, oy):
        if g.hidden: return
        ox += g.x; oy += g.y
        for e in g:
            if isinstance(e, _rdio.Group): walk(e, ox, oy); continue
            if e.hidden: continue
            if isinstance(e, _rdio.TileGrid):
                b, pal = e.bitmap, e.pixel_shader
                for yy in range(b.height):
                    for xx in range(b.width):
                        v = b[xx, yy]
                        if pal.is_transparent(v): continue
                        X, Y = ox + e.x + xx, oy + e.y + yy
                        if 0 <= X < 128 and 0 <= Y < 64: img.putpixel((X, Y), 255 if pal[v] else 0)
            elif isinstance(e, _rvio.Rectangle):
                for yy in range(e.height):
                    for xx in range(e.width):
                        X, Y = ox + e.x + xx, oy + e.y + yy
                        if 0 <= X < 128 and 0 <= Y < 64: img.putpixel((X, Y), 255 if e.pixel_shader[0] else 0)
    walk(DISPLAY["d"].root_group, 0, 0)

def render_rund(scale=2):
    """Rundes TFT in Farbe (nur mit den echten Bibliotheken)."""
    W = 240
    img = Image.new("RGB", (W, W), (0, 0, 0))
    pix = img.load()
    def rgb(c): return ((c >> 16) & 255, (c >> 8) & 255, c & 255)
    def walk(g, ox, oy):
        if g.hidden: return
        ox += g.x; oy += g.y
        for e in g:
            if isinstance(e, _rdio.Group): walk(e, ox, oy); continue
            if e.hidden: continue
            if isinstance(e, _rdio.TileGrid):
                b, pal = e.bitmap, e.pixel_shader
                for yy in range(b.height):
                    Y = oy + e.y + yy
                    if not 0 <= Y < W: continue
                    for xx in range(b.width):
                        v = b[xx, yy]
                        if pal.is_transparent(v): continue
                        X = ox + e.x + xx
                        if 0 <= X < W and (v or len(pal) > 2): pix[X, Y] = rgb(pal[v])
            else:
                col = rgb(e.pixel_shader[0]); d = ImageDraw.Draw(img)
                X, Y = ox + e.x, oy + e.y
                if isinstance(e, _rvio.Rectangle):
                    d.rectangle([X, Y, X + e.width - 1, Y + e.height - 1], fill=col)
                elif isinstance(e, _rvio.Circle):
                    r = e.radius; d.ellipse([X - r, Y - r, X + r, Y + r], fill=col)
                elif isinstance(e, _rvio.Polygon):
                    d.polygon([(X + px, Y + py) for px, py in e.points], fill=col)
    if "d" not in DISPLAY or DISPLAY["d"].root_group is None:
        raise SystemExit("Kein Bild – Display nicht gestartet: %s" % G.get("ANZEIGE_FEHLER"))
    walk(DISPLAY["d"].root_group, 0, 0)
    d = DISPLAY["d"]
    if d.brightness < 0.99:
        img = img.point(lambda p: int(p * max(0.15, d.brightness)))
    # außerhalb des runden Displays: Gehäuse
    maske = Image.new("L", (W, W), 0); ImageDraw.Draw(maske).ellipse([0, 0, W - 1, W - 1], fill=255)
    bg = Image.new("RGB", (W, W), (32, 34, 38)); bg.paste(img, (0, 0), maske)
    return bg.resize((W * scale, W * scale), Image.NEAREST)

def render(scale=4):
    img = Image.new("L", (128, 64), 0)
    def walk(g, ox=0, oy=0):
        if getattr(g, "hidden", False): return
        ox += getattr(g, "x", 0); oy += getattr(g, "y", 0)
        for e in g:
            if isinstance(e, list): walk(e, ox, oy); continue
            if e.hidden: continue
            if isinstance(e, TileGrid):
                for yy in range(e.bmp.h):
                    for xx in range(e.bmp.w):
                        v = e.bmp[xx, yy]
                        if v in e.pal.transp: continue
                        X, Y = ox+e.x+xx, oy+e.y+yy
                        if e.pal[v] and 0 <= X < 128 and 0 <= Y < 64: img.putpixel((X, Y), 255)
            elif isinstance(e, Rectangle):
                for yy in range(e.height):
                    for xx in range(e.width):
                        X, Y = ox+e.x+xx, oy+e.y+yy
                        if 0 <= X < 128 and 0 <= Y < 64: img.putpixel((X, Y), 255 if e.pal[0] else 0)
            elif isinstance(e, Label) and e.text:
                w = e.font.width(e.text); h = e.font.ascent + e.font.descent
                ax, ay = e.anchor_point; px, py = e.anchored_position
                x0 = int(round(ox + px - ax * w)); top = int(round(oy + py - ay * h))
                e.font.draw(img, x0, top + e.font.ascent - 1, e.text, 255 if e.color else 0)
    if REAL: _render_real(img)
    else: walk(DISPLAY["d"].root_group)
    d = DISPLAY["d"]
    if not d.awake: img = Image.new("L", (128, 64), 0)
    elif d.brightness < 0.5: img = img.point(lambda p: p * 0.45)
    return img.resize((128 * scale, 64 * scale), Image.NEAREST)

G = {}

def run(code_path, scenario):
    global SCENARIO
    SCENARIO = scenario
    src = open(code_path).read()
    G.clear(); G["__name__"] = "__main__"
    try:
        exec(compile(src, code_path, "exec"), G)
    except Stop:
        pass
    if G.get("ANZEIGE_FEHLER"):
        raise SystemExit("Display ließ sich nicht starten: " + G["ANZEIGE_FEHLER"])
