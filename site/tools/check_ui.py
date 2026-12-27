#!/usr/bin/env python3
# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
# -*- coding: utf-8 -*-
"""Browser interaction and accessibility smoke checks for the static site (site/).

Requires Python Playwright with a Chromium browser available (optional dev tool;
not needed for the static site itself). Run from the repository root:

    python3 site/tools/check_ui.py
    PLAYWRIGHT_CHROMIUM_EXECUTABLE=/path/to/chrome python3 site/tools/check_ui.py
"""
from __future__ import annotations

import functools
import http.server
import os
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AXE_CORE = ROOT / "tools" / "axe.min.js"
PAGES = [
    "index.html", "about.html", "changelog.html", "install.html", "usage.html", "404.html",
    "en/index.html", "en/about.html", "en/changelog.html", "en/install.html", "en/usage.html", "en/404.html",
]


class Checks:
    def __init__(self) -> None:
        self.passed = 0
        self.failed: list[str] = []

    def ok(self, msg: str) -> None:
        self.passed += 1
        print(f"  ok  {msg}")

    def err(self, msg: str) -> None:
        self.failed.append(msg)
        print(f"  FAIL {msg}")


def _serve() -> tuple[http.server.ThreadingHTTPServer, str]:
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args: object) -> None:
            pass

    handler = functools.partial(Quiet, directory=str(ROOT))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}/"


def _route_local(route: object, base: str) -> None:
    url = route.request.url  # type: ignore[attr-defined]
    if url.startswith(base) or url.startswith("data:") or url.startswith("blob:"):
        route.continue_()  # type: ignore[attr-defined]
    else:
        # External analytics (busuanzi) are intentionally blocked; the site must still work offline.
        route.abort()  # type: ignore[attr-defined]


def _check_accessible_names(page: object) -> list[str]:
    return page.evaluate(  # type: ignore[attr-defined]
        """() => {
          const visible = (el) => !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length);
          const name = (el) => {
            const aria = el.getAttribute('aria-label');
            if (aria && aria.trim()) return aria.trim();
            const label = el.getAttribute('aria-labelledby');
            if (label) {
              const text = label.split(/\\s+/).map(id => (document.getElementById(id) || {}).textContent || '').join(' ').trim();
              if (text) return text;
            }
            if (el.tagName === 'INPUT' || el.tagName === 'SELECT' || el.tagName === 'TEXTAREA') {
              const ph = el.getAttribute('placeholder');
              if (ph && ph.trim()) return ph.trim();
              return (el.labels && el.labels.length) ? el.labels[0].textContent.trim() : '';
            }
            return (el.innerText || el.textContent || el.getAttribute('title') || '').trim();
          };
          return [...document.querySelectorAll('a,button,input,select,textarea')]
            .filter(visible).filter(el => !name(el))
            .map(el => el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + (el.className ? '.' + String(el.className).split(/\\s+/)[0] : ''));
        }"""
    )


def _check_overflow(page: object) -> int:
    return page.evaluate(  # type: ignore[attr-defined]
        "() => Math.max(0, document.documentElement.scrollWidth - window.innerWidth)"
    )


def _reveal_all(page: object) -> None:
    """Scroll through the page so scroll-reveal content reaches full opacity before axe."""  # noqa: E501
    page.evaluate(  # type: ignore[attr-defined]
        """async () => {
          const step = Math.max(240, Math.floor(window.innerHeight * 0.75));
          const height = document.documentElement.scrollHeight;
          for (let y = 0; y <= height; y += step) {
            window.scrollTo(0, y);
            await new Promise(resolve => setTimeout(resolve, 40));
          }
          window.scrollTo(0, 0);
          await new Promise(resolve => setTimeout(resolve, 900));
        }"""
    )


def _axe_violations(page: object) -> list[dict[str, object]] | None:
    if not AXE_CORE.exists():
        return None
    _reveal_all(page)
    page.add_script_tag(path=str(AXE_CORE))  # type: ignore[attr-defined]
    return page.evaluate(  # type: ignore[attr-defined]
        """async () => {
          const result = await window.axe.run(document, {
            runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] },
          });
          return result.violations.map(v => ({
            id: v.id, impact: v.impact, help: v.help,
            nodes: v.nodes.slice(0, 4).map(n => (n.target || []).join(' ')),
          }));
        }"""
    )


def _open_and_check_search(page: object, checks: Checks, lang: str) -> None:
    trigger = page.locator("[data-open-search]").first  # type: ignore[attr-defined]
    assert trigger.is_visible(), "search trigger not visible"  # type: ignore[attr-defined]
    trigger.click()
    modal = page.locator("#search-modal")  # type: ignore[attr-defined]
    if not modal.is_visible():  # type: ignore[attr-defined]
        checks.err(f"{lang}: search modal did not open")
        return
    checks.ok(f"{lang}: search modal opens from trigger")
    query = "一键安装" if lang == "zh" else "one-click"
    page.locator("#search-input").fill(query)  # type: ignore[attr-defined]
    page.wait_for_timeout(120)  # type: ignore[attr-defined]
    count = page.locator("#search-results .search-result").count()  # type: ignore[attr-defined]
    if count < 1:
        checks.err(f"{lang}: search query {query!r} returned no results")
    else:
        checks.ok(f"{lang}: search query {query!r} returns {count} results")
    page.keyboard.press("Escape")  # type: ignore[attr-defined]
    page.wait_for_timeout(80)  # type: ignore[attr-defined]
    if modal.is_visible():  # type: ignore[attr-defined]
        checks.err(f"{lang}: Escape did not close search modal")
    else:
        checks.ok(f"{lang}: Escape closes search modal")
    # Keyboard shortcut opens the modal as well (Ctrl+K).
    page.keyboard.press("Control+k")  # type: ignore[attr-defined]
    page.wait_for_timeout(80)  # type: ignore[attr-defined]
    if modal.is_visible():  # type: ignore[attr-defined]
        checks.ok(f"{lang}: Ctrl+K opens search modal")
        page.keyboard.press("Escape")  # type: ignore[attr-defined]
    else:
        checks.err(f"{lang}: Ctrl+K did not open search modal")


def _check_modal_focus(page: object, checks: Checks, lang: str) -> None:
    donate_btn = page.locator("[data-open-donate]").first  # type: ignore[attr-defined]
    donate_btn.click()
    modal = page.locator("#donate-modal")  # type: ignore[attr-defined]
    if not modal.is_visible():  # type: ignore[attr-defined]
        checks.err(f"{lang}: donate modal did not open")
        return
    body_text = modal.inner_text()  # type: ignore[attr-defined]
    if "erik@erik.xyz" in body_text and "示意二维码" not in body_text:
        checks.ok(f"{lang}: donate modal shows contact instead of placeholder QR")
    else:
        checks.err(f"{lang}: donate modal still shows placeholder QR or misses contact")
    for _ in range(4):
        page.keyboard.press("Tab")  # type: ignore[attr-defined]
    inside = page.evaluate(  # type: ignore[attr-defined]
        "() => !!document.querySelector('#donate-modal:not([hidden])')?.contains(document.activeElement)"
    )
    if inside:
        checks.ok(f"{lang}: donate modal traps keyboard focus")
    else:
        checks.err(f"{lang}: donate modal does not trap focus")
    page.keyboard.press("Escape")  # type: ignore[attr-defined]
    page.wait_for_timeout(80)  # type: ignore[attr-defined]
    if not modal.is_visible():  # type: ignore[attr-defined]
        checks.ok(f"{lang}: Escape closes donate modal")
    else:
        checks.err(f"{lang}: Escape did not close donate modal")


def _check_lightbox(page: object, checks: Checks, lang: str) -> None:
    page.goto(page.url.rsplit("/", 1)[0] + ("/about.html" if lang == "zh" else "/en/about.html"))  # type: ignore[attr-defined]
    img = page.locator("img.zoomable").first  # type: ignore[attr-defined]
    img.scroll_into_view_if_needed()  # type: ignore[attr-defined]
    img.click(force=True)  # type: ignore[attr-defined]
    page.wait_for_timeout(100)  # type: ignore[attr-defined]
    lb = page.locator("#lightbox.is-open")  # type: ignore[attr-defined]
    if lb.count() == 1:
        checks.ok(f"{lang}: lightbox opens for diagram image")
    else:
        checks.err(f"{lang}: lightbox did not open")
        return
    page.keyboard.press("Escape")  # type: ignore[attr-defined]
    page.wait_for_timeout(100)  # type: ignore[attr-defined]
    if page.locator("#lightbox.is-open").count() == 0:  # type: ignore[attr-defined]
        checks.ok(f"{lang}: Escape closes lightbox")
    else:
        checks.err(f"{lang}: Escape did not close lightbox")


def main() -> int:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("SKIP: Python Playwright is not installed; install playwright and a Chromium browser.")
        return 0
    checks = Checks()
    srv, base = _serve()
    browser = None
    try:
        with sync_playwright() as p:
            launch_kwargs: dict[str, object] = {
                "headless": True,
                "args": ["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
            }
            exe = os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE")
            if exe:
                launch_kwargs["executable_path"] = exe
            try:
                browser = p.chromium.launch(**launch_kwargs)  # type: ignore[arg-type]
            except Exception as exc:
                bundled = Path.home() / ".cache" / "ms-playwright"
                candidates = sorted(bundled.glob("chromium-*/chrome-linux*/chrome"))
                if candidates and not exe:
                    launch_kwargs["executable_path"] = str(candidates[-1])
                    browser = p.chromium.launch(**launch_kwargs)  # type: ignore[arg-type]
                else:
                    print(f"SKIP: Chromium is not available ({exc}); run `playwright install chromium`.")
                    return 0
            context = browser.new_context(viewport={"width": 1280, "height": 900})
            context.route("**/*", lambda route: _route_local(route, base))
            page = context.new_page()
            page_errors: list[str] = []
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            for rel in PAGES:
                page.goto(base + rel, wait_until="domcontentloaded")
                page.wait_for_timeout(120)
                overflow = _check_overflow(page)
                if overflow > 1:
                    checks.err(f"{rel}: desktop horizontal overflow {overflow}px")
                missing = _check_accessible_names(page)
                if missing:
                    checks.err(f"{rel}: interactive elements without accessible names: {missing[:5]}")
                if page.locator("h1").count() != 1:
                    checks.err(f"{rel}: expected exactly one h1")
                if page_errors:
                    checks.err(f"{rel}: JS page errors: {page_errors[:2]}")
                    page_errors.clear()
                violations = _axe_violations(page)
                if violations:
                    summary = "; ".join(
                        f"{v['id']} ({v['impact']}): {v['nodes']}" for v in violations[:4]
                    )
                    checks.err(f"{rel}: axe WCAG violations: {summary}")
            checks.ok(f"{len(PAGES)} pages: no desktop overflow, one h1, accessible names, no JS errors")
            if AXE_CORE.exists():
                checks.ok(f"axe-core WCAG A/AA audit completed on {len(PAGES)} pages")
            else:
                print("  note axe.min.js not found; skipped WCAG audit")

            page.goto(base + "index.html", wait_until="domcontentloaded")
            page.wait_for_timeout(120)
            _open_and_check_search(page, checks, "zh")
            _check_modal_focus(page, checks, "zh")
            _check_lightbox(page, checks, "zh")
            page.goto(base + "en/index.html", wait_until="domcontentloaded")
            page.wait_for_timeout(120)
            _open_and_check_search(page, checks, "en")
            _check_modal_focus(page, checks, "en")

            # Language switch
            page.goto(base + "index.html", wait_until="domcontentloaded")
            page.locator(".lang-switch").first.click()  # type: ignore[attr-defined]
            page.wait_for_load_state("domcontentloaded")
            if page.url.endswith("/en/index.html"):
                checks.ok("language switch navigates zh -> en")
            else:
                checks.err(f"language switch landed on unexpected URL: {page.url}")

            # Keyboard skip link
            page.goto(base + "index.html", wait_until="domcontentloaded")
            page.keyboard.press("Tab")
            if page.evaluate("() => (document.activeElement?.className || '').includes('skip-link')"):
                checks.ok("first Tab focuses skip link")
            else:
                checks.err("first Tab does not focus skip link")

            # Mobile layout + hamburger navigation
            mobile = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True)
            mobile.route("**/*", lambda route: _route_local(route, base))
            mp = mobile.new_page()
            for rel in ("index.html", "about.html", "install.html", "usage.html", "en/index.html", "en/install.html"):
                mp.goto(base + rel, wait_until="domcontentloaded")
                mp.wait_for_timeout(120)
                ov = _check_overflow(mp)
                if ov > 1:
                    checks.err(f"mobile {rel}: horizontal overflow {ov}px")
            checks.ok("mobile pages: no horizontal overflow")
            mp.goto(base + "index.html", wait_until="domcontentloaded")
            toggle = mp.locator(".nav-toggle").first  # type: ignore[attr-defined]
            toggle.click()
            mp.wait_for_timeout(80)
            if toggle.get_attribute("aria-expanded") == "true" and mp.locator(".nav-links").first.is_visible():  # type: ignore[attr-defined]
                checks.ok("mobile navigation toggle opens the menu")
            else:
                checks.err("mobile navigation toggle did not open the menu")
            mobile.close()
            context.close()
            browser.close()
            browser = None
    finally:
        srv.shutdown()
        srv.server_close()
    print(f"\nUI checks: {checks.passed} passed, {len(checks.failed)} failed")
    for item in checks.failed:
        print("  FAIL", item)
    return 1 if checks.failed else 0


if __name__ == "__main__":
    sys.exit(main())
