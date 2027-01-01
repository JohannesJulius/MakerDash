"""boot.py (DASHBOOT 3): Laufwerk ausblenden, außer nach DRIVE (NVM-Merker, einmalig) oder mit
gedrücktem Drehgeber-Taster beim Einstecken. Aufruf: cd tools/picosim && python3 test_boot.py"""
import contextlib
import io
import os
import sys
import types

FW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "firmware")


def lauf(nvm1=0, taste=False, storage_fehler=False):
    nvm = bytearray(16)
    nvm[1] = nvm1
    rec = {"disable_usb_drive": 0, "hid": None, "midi": None, "cdc": None}
    m = {}
    m["supervisor"] = types.SimpleNamespace(set_usb_identification=lambda **k: None)
    m["usb_cdc"] = types.SimpleNamespace(enable=lambda **k: rec.__setitem__("cdc", k))
    m["usb_midi"] = types.SimpleNamespace(disable=lambda: rec.__setitem__("midi", False))
    m["usb_hid"] = types.SimpleNamespace(disable=lambda: rec.__setitem__("hid", False))
    m["microcontroller"] = types.SimpleNamespace(nvm=nvm)

    def disable():
        if storage_fehler:
            raise RuntimeError("geht nicht")
        rec["disable_usb_drive"] += 1
    m["storage"] = types.SimpleNamespace(disable_usb_drive=disable)

    class DIO:
        def __init__(self, pin): self.pin = pin; self.value = not taste
        def switch_to_input(self, pull=None): rec["pull"] = pull
        def deinit(self): pass
    m["digitalio"] = types.SimpleNamespace(DigitalInOut=DIO, Pull=types.SimpleNamespace(UP="up"))
    m["board"] = types.SimpleNamespace(GP12="GP12")
    alt = {k: sys.modules.get(k) for k in list(m) + ["einstellungen"]}
    sys.modules.update(m)
    sys.modules.pop("einstellungen", None)
    sys.path.insert(0, FW)
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            exec(compile(open(os.path.join(FW, "boot.py")).read(), "boot.py", "exec"), {"__name__": "__main__"})
    finally:
        sys.path.remove(FW)
        for k, v in alt.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
    return out.getvalue().strip(), rec, nvm


text, rec, nvm = lauf()
assert text == "DASHBOOT 3", text
assert rec["disable_usb_drive"] == 1 and rec["hid"] is False and rec["midi"] is False
assert rec["cdc"] == {"console": True, "data": True}

text, rec, nvm = lauf(nvm1=0xD1)
assert text == "DASHBOOT 3 LAUFWERK APP", text
assert rec["disable_usb_drive"] == 0 and nvm[1] == 0, "Merker gilt nur einmal"

text, rec, nvm = lauf(taste=True)
assert text == "DASHBOOT 3 LAUFWERK TASTE", text
assert rec["disable_usb_drive"] == 0

text, rec, nvm = lauf(storage_fehler=True)
assert text == "DASHBOOT 3 LAUFWERK FEHLER", text
print("ok test_boot")
