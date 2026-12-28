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
        import re
        s=p.locator("body").inner_text().lower()
        print("diagnostics",[w for w in ["captcha","turnstile","rate limit","try again","blocked","denied","error","failed","verify","slow down","too many","forbidden","generation unavailable","generate your turn","invalid","network","download","generating"] if w in s])
        print("human check",p.locator("iframe").count())
        raise SystemExit("No download")
