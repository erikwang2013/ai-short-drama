#!/usr/bin/env python3
# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
# -*- coding: utf-8 -*-
"""Browser interaction and accessibility smoke checks for the static site (site/).

Requires Python Playwright with a Chromium browser available (optional dev tool;
not needed for the static site itself). Run from the repository root:

    python3 deploy/site/tools/check_ui.py
    PLAYWRIGHT_CHROMIUM_EXECUTABLE=/path/to/chrome python3 deploy/site/tools/check_ui.py
    python3 deploy/site/tools/check_ui.py --require-browser   # fail if browser is missing
"""
from __future__ import annotations

import argparse
import functools
import http.server
import os
import sys
import threading
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parents[2] / "site"
AXE_CORE = TOOLS / "axe.min.js"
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


def _axe_violations(page: object, *, reveal: bool = True) -> list[dict[str, object]] | None:
    if not AXE_CORE.exists():
        return None
    if reveal:
        _reveal_all(page)
    if page.evaluate("() => typeof window.axe === 'undefined'"):  # type: ignore[attr-defined]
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


def _check_axe_state(page: object, checks: Checks, label: str) -> None:
    violations = _axe_violations(page, reveal=False)
    if violations:
        summary = "; ".join(
            f"{v['id']} ({v['impact']}): {v['nodes']}" for v in violations[:3]
        )
        checks.err(f"{label}: axe WCAG violations: {summary}")
    elif violations is not None:
        checks.ok(f"{label}: axe WCAG A/AA clean")


def _open_and_check_search(page: object, checks: Checks, lang: str) -> None:
    trigger = page.locator("[data-open-search]").first  # type: ignore[attr-defined]
    assert trigger.is_visible(), "search trigger not visible"  # type: ignore[attr-defined]
    trigger.click()
    modal = page.locator("#search-modal")  # type: ignore[attr-defined]
    if not modal.is_visible():  # type: ignore[attr-defined]
        checks.err(f"{lang}: search modal did not open")
        return
    checks.ok(f"{lang}: search modal opens from trigger")
    if page.evaluate("() => document.querySelector('main')?.inert === true"):  # type: ignore[attr-defined]
        checks.ok(f"{lang}: search modal marks background inert")
    else:
        checks.err(f"{lang}: search modal does not mark background inert")
    _check_axe_state(page, checks, f"{lang}: search modal open")
    query = "一键安装" if lang == "zh" else "one-click"
    page.locator("#search-input").fill(query)  # type: ignore[attr-defined]
    page.wait_for_timeout(120)  # type: ignore[attr-defined]
    count = page.locator("#search-results .search-result").count()  # type: ignore[attr-defined]
    if count < 1:
        checks.err(f"{lang}: search query {query!r} returned no results")
    else:
        checks.ok(f"{lang}: search query {query!r} returns {count} results")
    _check_axe_state(page, checks, f"{lang}: search results state")
    page.locator("#search-input").fill("zzzz-no-result-zzzz")  # type: ignore[attr-defined]
    page.wait_for_timeout(120)  # type: ignore[attr-defined]
    empty_count = page.locator("#search-results .search-result").count()  # type: ignore[attr-defined]
    if empty_count == 0:
        checks.ok(f"{lang}: search no-results state renders empty message")
    else:
        checks.err(f"{lang}: search no-results state still returned {empty_count} results")
    if page.locator("#search-input").get_attribute("aria-activedescendant") is None:  # type: ignore[attr-defined]
        checks.ok(f"{lang}: search no-results clears aria-activedescendant")
    else:
        checks.err(f"{lang}: search no-results leaves stale aria-activedescendant")
    _check_axe_state(page, checks, f"{lang}: search no-results state")
    page.keyboard.press("Escape")  # type: ignore[attr-defined]
    page.wait_for_timeout(80)  # type: ignore[attr-defined]
    if modal.is_visible():  # type: ignore[attr-defined]
        checks.err(f"{lang}: Escape did not close search modal")
    else:
        checks.ok(f"{lang}: Escape closes search modal")
    if trigger.evaluate("(el) => el === document.activeElement"):  # type: ignore[attr-defined]
        checks.ok(f"{lang}: search modal returns focus to trigger")
    else:
        checks.err(f"{lang}: search modal does not return focus to trigger")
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
    qr_srcs = page.evaluate(  # type: ignore[attr-defined]
        "() => Array.from(document.querySelectorAll('#donate-modal .donate-item img')).map(i => i.getAttribute('src') || '')"
    )
    has_qr = (len(qr_srcs) == 2 and all(s.startswith(("assets/img/", "../assets/img/")) and "donate-" in s and s.endswith(".png") for s in qr_srcs))
    if has_qr and "示意二维码" not in body_text and "placeholder" not in body_text.lower():
        checks.ok(f"{lang}: donate modal shows real QR codes")
    else:
        checks.err(f"{lang}: donate modal missing real QR codes or still shows placeholder")
    _check_axe_state(page, checks, f"{lang}: donate modal open")
    for _ in range(4):
        page.keyboard.press("Tab")  # type: ignore[attr-defined]
    inside = page.evaluate(  # type: ignore[attr-defined]
        "() => !!document.querySelector('#donate-modal:not([hidden])')?.contains(document.activeElement)"
    )
    if inside:
        checks.ok(f"{lang}: donate modal traps keyboard focus")
    else:
        checks.err(f"{lang}: donate modal does not trap focus")
    page.keyboard.press("Shift+Tab")  # type: ignore[attr-defined]
    if page.evaluate("() => !!document.querySelector('#donate-modal:not([hidden])')?.contains(document.activeElement)"):  # type: ignore[attr-defined]
        checks.ok(f"{lang}: donate modal traps Shift+Tab focus")
    else:
        checks.err(f"{lang}: donate modal does not trap Shift+Tab focus")
    page.keyboard.press("Escape")  # type: ignore[attr-defined]
    page.wait_for_timeout(80)  # type: ignore[attr-defined]
    if not modal.is_visible():  # type: ignore[attr-defined]
        checks.ok(f"{lang}: Escape closes donate modal")
    else:
        checks.err(f"{lang}: Escape did not close donate modal")
    if donate_btn.evaluate("(el) => el === document.activeElement"):  # type: ignore[attr-defined]
        checks.ok(f"{lang}: donate modal returns focus to trigger")
    else:
        checks.err(f"{lang}: donate modal does not return focus to trigger")


def _check_lightbox(page: object, checks: Checks, lang: str) -> None:
    page.goto(page.url.rsplit("/", 1)[0] + "/about.html")  # type: ignore[attr-defined]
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
    _check_axe_state(page, checks, f"{lang}: lightbox open")
    page.keyboard.press("Escape")  # type: ignore[attr-defined]
    page.wait_for_timeout(100)  # type: ignore[attr-defined]
    if page.locator("#lightbox.is-open").count() == 0:  # type: ignore[attr-defined]
        checks.ok(f"{lang}: Escape closes lightbox")
    else:
        checks.err(f"{lang}: Escape did not close lightbox")
    if page.evaluate("() => (document.activeElement?.className || '').includes('diagram__frame')"):  # type: ignore[attr-defined]
        checks.ok(f"{lang}: lightbox returns focus to diagram frame")
    else:
        checks.err(f"{lang}: lightbox does not return focus to diagram frame")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Browser UI and accessibility checks for site/")
    parser.add_argument(
        "--require-browser",
        action="store_true",
        help="fail instead of skipping when Playwright or Chromium is unavailable",
    )
    args = parser.parse_args(argv)
    require_browser = args.require_browser or os.environ.get("REQUIRE_BROWSER") == "1"
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        message = "Python Playwright is not installed; install playwright and a Chromium browser."
        if require_browser:
            print(f"FAIL: {message}")
            return 1
        print(f"SKIP: {message}")
        return 0
    checks = Checks()
    if not AXE_CORE.exists():
        checks.err("axe.min.js not found; cannot run WCAG audit")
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
                    message = f"Chromium is not available ({exc}); run `playwright install chromium`."
                    if require_browser:
                        checks.err(message)
                    else:
                        print(f"SKIP: {message}")
                    return 1 if require_browser else 0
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

            page.goto(base + "index.html", wait_until="domcontentloaded")
            page.wait_for_timeout(120)
            _open_and_check_search(page, checks, "zh")
            _check_modal_focus(page, checks, "zh")
            _check_lightbox(page, checks, "zh")
            page.goto(base + "en/index.html", wait_until="domcontentloaded")
            page.wait_for_timeout(120)
            _open_and_check_search(page, checks, "en")
            _check_modal_focus(page, checks, "en")
            _check_lightbox(page, checks, "en")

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
            mp.wait_for_timeout(120)
            mobile_violations = _axe_violations(mp)
            if mobile_violations:
                summary = "; ".join(
                    f"{v['id']} ({v['impact']}): {v['nodes']}" for v in mobile_violations[:3]
                )
                checks.err(f"mobile index.html: axe WCAG violations: {summary}")
            elif mobile_violations is not None:
                checks.ok("mobile index.html: axe WCAG A/AA clean")
            toggle = mp.locator(".nav-toggle").first  # type: ignore[attr-defined]
            toggle.click()
            mp.wait_for_timeout(80)
            if toggle.get_attribute("aria-expanded") == "true" and mp.locator(".nav-links").first.is_visible():  # type: ignore[attr-defined]
                checks.ok("mobile navigation toggle opens the menu")
            else:
                checks.err("mobile navigation toggle did not open the menu")
            if toggle.get_attribute("aria-label") in ("关闭菜单", "Close menu"):
                checks.ok("mobile navigation label updates to close")
            else:
                checks.err("mobile navigation label does not update when open")
            _check_axe_state(mp, checks, "mobile navigation open")
            mp.keyboard.press("Escape")  # type: ignore[attr-defined]
            mp.wait_for_timeout(80)
            if (
                toggle.get_attribute("aria-expanded") == "false"
                and not mp.locator(".nav-links").first.is_visible()  # type: ignore[attr-defined]
                and toggle.get_attribute("aria-label") in ("打开菜单", "Open menu")
            ):
                checks.ok("Escape closes mobile navigation and restores label")
            else:
                checks.err("Escape does not close mobile navigation or restore label")
            if toggle.evaluate("(el) => el === document.activeElement"):  # type: ignore[attr-defined]
                checks.ok("mobile navigation returns focus to toggle")
            else:
                checks.err("mobile navigation does not return focus to toggle")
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
