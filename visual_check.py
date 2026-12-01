import subprocess, time, sys, os
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.abspath(__file__))
PORT = 8912

proc = subprocess.Popen(
    [sys.executable, "-m", "http.server", str(PORT)],
    cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
)
time.sleep(1.5)

pages_to_check = [
    "/", "/care/", "/care/behavior/", "/breeding/", "/strains/kamfa/",
    "/hybrid-cichlids/", "/feng-shui/", "/tools/tank-calculator/", "/glossary/",
    "/vi/", "/es/", "/zh-hant/",
]

try:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for viewport_name, viewport in [("desktop", {"width": 1440, "height": 900}), ("mobile", {"width": 390, "height": 844})]:
            ctx = browser.new_context(viewport=viewport, device_scale_factor=1)
            page = ctx.new_page()
            console_errors = []
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda exc: console_errors.append(f"pageerror: {exc}"))
            for path in pages_to_check:
                console_errors.clear()
                url = f"http://localhost:{PORT}{path}"
                try:
                    resp = page.goto(url, wait_until="load", timeout=15000)
                    status = resp.status if resp else None
                    # check horizontal overflow
                    overflow = page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth + 2")
                    real_errors = [e for e in console_errors if "net::ERR" not in e and "Failed to load resource" not in e]
                    print(f"[{viewport_name}] {path}: status={status} overflow={overflow} errors={real_errors}")
                except Exception as e:
                    print(f"[{viewport_name}] {path}: EXCEPTION {e}")
            ctx.close()
        browser.close()
finally:
    proc.terminate()
    proc.wait(timeout=5)
