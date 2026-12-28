from playwright.sync_api import sync_playwright
import json,os
os.umask(0o077)
with sync_playwright() as w:
    b = w.chromium.launch(channel="chrome")
    p = b.new_page()
    p.goto("https://rstream.io/tools/turn-server",wait_until="domcontentloaded")
    p.wait_for_timeout(2500)
    p.get_by_role("button", name="Generate",exact=True).click()
    p.wait_for_timeout(6000)
    if not p.get_by_role("button",name="Download",exact=True).is_enabled():
        raise SystemExit("TURN generation unavailable")
    with p.expect_download(timeout=20000) as download:
        p.get_by_role("button",name="Download",exact=True).click(timeout=15000)
    download.value.save_as("/tmp/ice.json")
    b.close()
try:
    data = json.load(open("/tmp/ice.json"))
    if isinstance(data,dict):
        data = data.get("iceServers",[data])
    assert any(x.get("username") and x.get("credential") and x.get("urls") for x in data)
except Exception:
    raise SystemExit("Unrecognized temporary ICE configuration")
