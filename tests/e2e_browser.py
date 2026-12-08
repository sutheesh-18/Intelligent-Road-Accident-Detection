"""Browser end-to-end test (Playwright + Chromium). Requires a running backend that serves the built frontend.

  BASE_URL=http://127.0.0.1:8000 python tests/e2e_browser.py [screenshot_dir]
"""
import os
import sys
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("BASE_URL", "http://127.0.0.1:8000")
SHOTS = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots")
SHOTS.mkdir(parents=True, exist_ok=True)
VIDEO = str(Path(__file__).parent / "data" / "car-detection.mp4")
PAGES = [("/", "Dashboard"), ("/live", "Live Monitoring"), ("/upload", "Video Upload"), ("/analysis", "Video Analysis"), ("/vehicles", "Vehicle Detection"),
         ("/detection", "Accident Detection"), ("/severity", "Severity Analysis"), ("/history", "Accident History"), ("/alerts", "Alert Management"),
         ("/reports", "Reports"), ("/settings", "Settings")]
problems, checks = [], []


def ok(name):
    checks.append(name); print("PASS", name)


def new_page(ctx):
    p = ctx.new_page()
    p.on("console", lambda m: problems.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)
    p.on("pageerror", lambda e: problems.append(f"pageerror: {e}"))
    p.on("response", lambda r: problems.append(f"HTTP {r.status} {r.url}") if r.status >= 400 and "/api/auth/login" not in r.url else None)
    return p


def login(p, user, pw):
    p.goto(BASE + "/login")
    p.get_by_label("Username or e-mail").fill(user)
    p.get_by_label("Password").fill(pw)
    p.get_by_role("button", name="Sign in").click()


with sync_playwright() as pw:
    browser = pw.chromium.launch()
    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    p = new_page(ctx)

    # --- login failure then success
    login(p, "admin", "wrong-password")
    expect(p.get_by_role("alert")).to_contain_text("Incorrect username or password"); ok("login rejects bad password")
    p.get_by_label("Password").fill("Admin@12345"); p.get_by_role("button", name="Sign in").click()
    expect(p.get_by_role("heading", name="Dashboard")).to_be_visible(); ok("admin login -> dashboard")
    p.wait_for_load_state("networkidle"); p.screenshot(path=str(SHOTS / "dashboard_dark.png"))

    # --- upload a real video through the UI, analyse, wait
    p.goto(BASE + "/upload")
    p.set_input_files("#vid", VIDEO)
    expect(p.get_by_text("car-detection.mp4").first).to_be_visible(timeout=60000); ok("video upload via UI")
    p.get_by_role("button", name="Analyze").first.click()
    expect(p.get_by_role("heading", name="Video Analysis")).to_be_visible()
    expect(p.get_by_text("completed").first).to_be_visible(timeout=240000); ok("analysis job completes (UI polling)")
    p.wait_for_load_state("networkidle"); p.screenshot(path=str(SHOTS / "analysis.png"), full_page=True)

    # --- every page renders without console/HTTP errors
    for path, title in PAGES:
        p.goto(BASE + path); expect(p.get_by_role("heading", name=title, exact=True).first).to_be_visible()
        p.wait_for_load_state("networkidle"); p.wait_for_timeout(400)
        p.screenshot(path=str(SHOTS / f"{title.replace(' ', '_').lower()}.png"), full_page=True)
    ok("all 11 list pages render")

    # --- review flow on the fixture accident
    p.goto(BASE + "/history"); p.get_by_text("ACC-").first.click()
    expect(p.get_by_role("button", name="Verify accident")).to_be_visible()
    p.wait_for_load_state("networkidle"); p.wait_for_timeout(800)
    vid_ok = p.evaluate("() => { const v = document.querySelector('video'); return v ? v.readyState >= 1 && v.videoWidth > 0 : false }")
    assert vid_ok, "evidence clip is not playable in the browser (H.264)"; ok("evidence clip plays in Chromium")
    p.screenshot(path=str(SHOTS / "accident_details.png"), full_page=True)
    p.get_by_placeholder("e.g. confirmed on CCTV").fill("checked on camera")
    p.get_by_role("button", name="Verify accident").click()
    expect(p.get_by_text("verified", exact=True).first).to_be_visible(); ok("admin verifies accident")
    p.goto(BASE + "/alerts"); p.get_by_role("tab", name="Verified").click(); expect(p.get_by_text("ALT-").first).to_be_visible(); ok("alert status follows verification")

    # --- theme toggle
    p.get_by_label("Toggle light/dark theme").click()
    assert "dark" not in p.evaluate("document.documentElement.className"); ok("light theme toggle")
    p.goto(BASE + "/"); p.wait_for_load_state("networkidle"); p.screenshot(path=str(SHOTS / "dashboard_light.png"))

    # --- operator cannot verify
    p.get_by_role("button", name="Logout").click(); expect(p.get_by_role("heading", name="Sign in")).to_be_visible(); ok("logout")
    login(p, "operator", "Operator@12345"); expect(p.get_by_role("heading", name="Dashboard")).to_be_visible()
    p.goto(BASE + "/history"); p.get_by_text("ACC-").first.click()
    expect(p.get_by_text("Only administrators can verify or reject.")).to_be_visible(); ok("operator has no verify controls")

    # --- mobile viewport
    m = browser.new_context(viewport={"width": 390, "height": 800}); mp = new_page(m); login(mp, "admin", "Admin@12345")
    expect(mp.get_by_role("heading", name="Dashboard")).to_be_visible(); mp.get_by_label("Open menu").click(); mp.wait_for_timeout(400)
    mp.screenshot(path=str(SHOTS / "mobile_menu.png"))
    overflow = mp.evaluate("document.documentElement.scrollWidth > window.innerWidth + 2"); assert not overflow, "horizontal overflow on mobile dashboard"; ok("mobile layout has no horizontal overflow")
    browser.close()

print(f"\n{len(checks)} checks passed")
real = [x for x in problems if not x.startswith("console.error: Failed to load resource") or "401" not in x]   # 401 = the deliberate bad-password login
real = [x for x in real if "favicon" not in x and "fonts.g" not in x and "ERR_NAME_NOT_RESOLVED" not in x and "ERR_INTERNET_DISCONNECTED" not in x]
print("console/HTTP problems:", real or "none")
sys.exit(1 if real else 0)
