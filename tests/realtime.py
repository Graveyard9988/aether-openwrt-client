from playwright.sync_api import sync_playwright
import json,os
os.umask(0o077)
with sync_playwright() as w:
    b = w.chromium.launch(channel="chrome")
    p = b.new_page()
    p.goto("https://rstream.io/tools/turn-server",wait_until="domcontentloaded")
    p.get_by_role("button", name="Generate",exact=True).click()
    with p.expect_download(timeout=20000) as download:
        p.get_by_role("button",name="Download",exact=True).click(timeout=15000)
    download.value.save_as("/tmp/ice.json")
    b.close()
raw=open("/tmp/ice.json").read()
print("file length",len(raw))
data=json.loads(raw)
def shape(obj):
    if isinstance(obj,list):return [shape(item) for item in obj[:5]]
    if isinstance(obj,dict):return {k:shape(v) for k,v in obj.items() if k in ('username','credential','urls','url','iceServers','servers','password','turn','stun')}
    return type(obj).__name__
print(shape(data))
