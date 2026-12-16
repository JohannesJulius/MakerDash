import asyncio, sys
from playwright.async_api import async_playwright
URL = "file://" + __import__("os").path.abspath("../../ui/index.html") + ""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/opt/pw-browsers/chromium" if __import__("os").path.exists("/opt/pw-browsers/chromium") else None)
        pg = await b.new_page(viewport={"width": 1180, "height": 780}, device_scale_factor=1)
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("console", lambda m: errors.append("console:" + m.text) if m.type == "error" else None)
        await pg.goto(URL); await pg.wait_for_timeout(600)
        for p_ in ["overview", "apps", "devices", "mix", "bluetooth", "device", "updates", "settings"]:
            await pg.evaluate(f"window.__app.go('{p_}')"); await pg.wait_for_timeout(400)
            await pg.screenshot(path=f"{p_}.png")
        # Einrichtung: Zustand "BOOTSEL gefunden"
        await pg.evaluate("""()=>{const d=JSON.parse(JSON.stringify(window.__demo)); d.config.setupDone=false; d.conn.connected=false; d.drives.circuitpy=""; d.drives.bootsel="F:\\\\"; d.drives.board="RP2350"; window.__app.state(d); }""")
        await pg.evaluate("openWizard(1)"); await pg.wait_for_timeout(400); await pg.screenshot(path="wiz1.png")
        await pg.evaluate("""()=>{const d=JSON.parse(JSON.stringify(window.__demo)); d.config.setupDone=false; d.conn.connected=false; d.drives.circuitpy=""; d.setup={state:"download",progress:42,message:""}; window.__app.state(d); }""")
        await pg.wait_for_timeout(300); await pg.screenshot(path="wiz2.png")
        await pg.evaluate("wizStep=2;renderWizard()"); await pg.evaluate("window.__app.state(window.__demo)"); await pg.wait_for_timeout(500); await pg.screenshot(path="wiz3.png")
        await pg.evaluate("wizStep=0;renderWizard()"); await pg.wait_for_timeout(300); await pg.screenshot(path="wiz0.png")
        # Mikro-Mix ohne virtuelles Kabel (Einrichtung) und Bluetooth ohne Geräte
        await pg.evaluate("closeWizard()")
        await pg.evaluate("""()=>{const d=JSON.parse(JSON.stringify(window.__demo)); d.mix.cable=false; d.mix.enabled=false; d.mix.status={state:"off"}; d.bluetooth.devices=[]; window.__app.state(d); window.__app.go('mix')}""")
        await pg.wait_for_timeout(300); await pg.screenshot(path="mix_setup.png")
        await pg.evaluate("window.__app.go('bluetooth')"); await pg.wait_for_timeout(300); await pg.screenshot(path="bluetooth_empty.png")
        await pg.evaluate("window.__app.state(window.__demo)")
        # Panel mit rundem Display: Übersicht und Verdrahtung
        await pg.evaluate("""()=>{const d=JSON.parse(JSON.stringify(window.__demo)); d.conn.display="rund"; d.config.hardware.display="rund"; window.__app.state(d); window.__app.go('overview')}""")
        await pg.wait_for_timeout(300); await pg.screenshot(path="rund_overview.png")
        await pg.evaluate("window.__app.go('device')"); await pg.wait_for_timeout(300); await pg.screenshot(path="rund_device.png", full_page=True)
        await pg.evaluate("""()=>{const d=JSON.parse(JSON.stringify(window.__demo)); d.conn.display="keins"; d.conn.dispErr="rund: SCK in use"; window.__app.state(d); window.__app.go('overview')}""")
        await pg.wait_for_timeout(300); await pg.screenshot(path="rund_fehler.png")
        await pg.evaluate("window.__app.state(window.__demo)")
        # Software-Modus: kein Dashboard angeschlossen – Regler in der App und am Gerätebild
        msgs = []
        pg.on("console", lambda m: msgs.append(m.text) if "setFader" in m.text else None)
        await pg.evaluate("""()=>{const d=JSON.parse(JSON.stringify(window.__demo)); d.conn.connected=false; d.firmware.state="unknown"; d.drives={bootsel:false,circuitpy:false}; d.faders=[640,333,-1]; d.f3Key="vlc.exe"; window.__soft=true; window.__app.state(d); window.__app.levels(d.faders); window.__app.go('overview')}""")
        await pg.wait_for_timeout(300)
        await pg.fill("#fr0", "300")
        box = await pg.locator("#devArt svg").bounding_box()
        # Fader 2 am Bild von unten nach oben ziehen
        x = box["x"] + box["width"] * (141.8 + 2) / 288
        await pg.mouse.move(x, box["y"] + box["height"] * 330 / 511); await pg.mouse.down()
        await pg.mouse.move(x, box["y"] + box["height"] * 230 / 511, steps=8); await pg.mouse.up()
        await pg.wait_for_timeout(300)
        disabled = await pg.locator("#fr2").is_disabled()
        print("soft:", len(msgs) > 2, "fader3 gesperrt:", disabled, msgs[:1], msgs[-1:])
        await pg.screenshot(path="software.png")
        await pg.evaluate("window.__soft=false; window.__app.state(window.__demo); window.__app.levels(window.__demo.faders)")
        await pg.evaluate("closeWizard(); toast('ok','Dashboard aktualisiert auf Version 2.3.0'); toast('error','Das Laufwerk CIRCUITPY wurde nicht gefunden.')"); await pg.wait_for_timeout(500)
        await pg.evaluate("""()=>{const d=JSON.parse(JSON.stringify(window.__demo)); d.firmware={state:"updating",progress:55,message:"Dateien werden übertragen …",bundled:"2.3.0"}; window.__app.state(d); window.__app.go('device')}""")
        await pg.wait_for_timeout(400); await pg.screenshot(path="fwupd.png")
        print("errors:", errors)
        await b.close()
asyncio.run(main())
