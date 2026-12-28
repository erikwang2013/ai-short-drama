#!/usr/bin/env python3
# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
# -*- coding: utf-8 -*-
"""Static site self-check for the AI 短剧生产系统 website (site/).

Stdlib only. Verifies pages, relative links/anchors, localized assets, meta/SEO tags,
busuanzi snippet, language switches, search index, sitemap/robots and SVG constraints.

Usage:
    python3 site/tools/check_site.py          # static checks
    python3 site/tools/check_site.py --http   # also serve the site and fetch every page
"""
import argparse
import functools
import json
import re
import struct
import sys
import threading
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE_URL = "https://package.erik.xyz/ai-short-drama/"
ERIK_URL = "https://erik.xyz"
GITHUB_URL = "https://github.com/erikwang2013/ai-short-drama"
LICENSE_URL = "https://github.com/erikwang2013/ai-short-drama/blob/main/LICENSE"
FILM_SOURCE_URL = "https://github.com/erikwang2013/ai-short-drama/tree/dev/docs/media/cinetic"
MAX_HTML = 80 * 1024
MAX_SVG = 30 * 1024

PAGE_FILES = ["index.html", "about.html", "changelog.html", "install.html", "usage.html", "404.html"]
ALL_PAGES = PAGE_FILES + ["en/" + p for p in PAGE_FILES]
NAV_HREFS = ["index.html", "about.html", "changelog.html", "install.html", "usage.html"]
SVG_DIAGRAMS = ["pipeline", "architecture", "modes", "consistency", "model-gateway", "security"]
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
SKIP_HREF = ("#", "mailto:", "tel:", "javascript:", "data:")

BUSUANZI = ('<div class="footer-info" id="busuanzi"><script async src="https://busuanzi.ibruce.info/busuanzi/2.3/busuanzi.pure.mini.js"></script> '
            '<span id="busuanzi_container_page_pv"><span data-i18n="post.readA">{a}</span> '
            '<b id="busuanzi_value_page_pv">0</b> <span data-i18n="post.readB">{b}</span></span></div>')


class Page(HTMLParser):
    """Collects tags, ids, links, images and metadata from one HTML page."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.ids = {}
        self.dup_ids = []
        self.title = ""
        self._in_title = False
        self.html_lang = None
        self.metas = {}
        self.links = []
        self.refs = []          # (kind, tag, attr, value, ancestors)
        self.anchors = []       # (attrs, ancestors)
        self.imgs = []          # (attrs, ancestors)
        self.jsonld = []
        self._ld = False
        self._ld_buf = []
        self.h1 = 0
        self.inline_scripts = []
        self.data_i18n = []
        self.body_attrs = {}

    def handle_starttag(self, tag, attrs):
        self._open(tag, dict(attrs), False)

    def handle_startendtag(self, tag, attrs):
        self._open(tag, dict(attrs), True)

    def _open(self, tag, d, selfclose):
        anc = list(self.stack)
        if tag == "html":
            self.html_lang = d.get("lang")
        if tag == "body":
            self.body_attrs = d
        if tag == "title":
            self._in_title = True
        if tag == "h1":
            self.h1 += 1
        if "data-i18n" in d:
            self.data_i18n.append(d["data-i18n"])
        if "id" in d:
            if d["id"] in self.ids:
                self.dup_ids.append(d["id"])
            self.ids[d["id"]] = tag
        if tag == "meta":
            key = d.get("name") or d.get("property")
            if key:
                self.metas[key] = d.get("content", "")
        if tag == "link":
            self.links.append(d)
        if tag == "script":
            if d.get("type") == "application/ld+json":
                self._ld = True
                self._ld_buf = []
        if tag == "img":
            self.imgs.append((d, anc))
        if tag == "a":
            self.anchors.append((d, anc))
            if "href" in d:
                self.refs.append(("a", tag, "href", d["href"], anc))
        if tag == "link" and "href" in d:
            rel = (d.get("rel") or "").lower()
            if rel not in ("canonical", "alternate", "icon"):
                self.refs.append(("link", tag, "href", d["href"], anc))
        if tag in ("script", "img", "source") and "src" in d:
            self.refs.append(("src", tag, "src", d["src"], anc))
        if tag == "video" and "poster" in d:
            self.refs.append(("poster", tag, "poster", d["poster"], anc))
        if tag in VOID or selfclose:
            return
        self.stack.append((tag, d))

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag == "script" and self._ld:
            self.jsonld.append("".join(self._ld_buf))
            self._ld = False
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._ld:
            self._ld_buf.append(data)


class Result:
    def __init__(self):
        self.errors = []
        self.warnings = []
        self.checked = 0
        self.notes = []

    def err(self, where, msg):
        self.errors.append(f"{where}: {msg}")

    def warn(self, where, msg):
        self.warnings.append(f"{where}: {msg}")

    def ok(self, msg):
        self.checked += 1
        self.notes.append(msg)


_cache = {}


def parse(rel):
    if rel in _cache:
        return _cache[rel]
    p = ROOT / rel
    pg = Page()
    pg.feed(p.read_text(encoding="utf-8"))
    pg.close()
    _cache[rel] = pg
    return pg


def lang_of(rel):
    return "en" if rel.startswith("en/") else "zh"


def base_dir_of(rel):
    """Directory against which relative URLs in this page resolve (404 pages rely on <base>)."""
    if rel == "404.html":
        return ROOT
    if rel == "en/404.html":
        return ROOT / "en"
    return (ROOT / rel).parent


def page_prefix(rel):
    return "../" if rel.startswith("en/") else ""


def urls_for(fname):
    """(zh_url, en_url, x_default) for index/about/changelog/install/usage/404."""
    if fname == "index.html":
        zh, en = SITE_URL, SITE_URL + "en/"
    elif fname == "404.html":
        zh, en = SITE_URL + "404.html", SITE_URL + "en/404.html"
    else:
        zh, en = SITE_URL + fname, SITE_URL + "en/" + fname
    return zh, en, zh


def is_external(v):
    return v.startswith("http://") or v.startswith("https://") or v.startswith("//")


def check_refs(rel, pg, res):
    """Resolve every local href/src relative to the page and verify the target + fragment."""
    bdir = base_dir_of(rel)
    for kind, tag, attr, val, anc in pg.refs:
        v = (val or "").strip()
        if not v or v.startswith(SKIP_HREF):
            continue
        if v.startswith("//"):
            if tag == "script" and "busuanzi.ibruce.info" in v:
                continue
            res.err(rel, f"protocol-relative {tag}[{attr}] not allowed: {v}")
            continue
        if is_external(v):
            if tag == "script" and v.startswith("https://busuanzi.ibruce.info/"):
                continue
            if tag == "a":
                if v.rstrip("/") not in (ERIK_URL, GITHUB_URL, LICENSE_URL, FILM_SOURCE_URL):
                    res.err(rel, f"unexpected external link: {v}")
            else:
                res.err(rel, f"external hotlink in <{tag} {attr}>: {v}")
            continue
        if v.startswith("/"):
            res.err(rel, f"root-absolute local URL in <{tag} {attr}>: {v}")
            continue
        path, _, frag = v.partition("#")
        path = urllib.parse.unquote(path)
        if not path:
            target_rel = rel
        else:
            resolved = (bdir / path).resolve()
            try:
                target_rel = resolved.relative_to(ROOT.resolve()).as_posix()
            except ValueError:
                res.err(rel, f"<{tag} {attr}> escapes site root: {v}")
                continue
            if path.endswith("/"):
                resolved = resolved / "index.html"
                target_rel = target_rel.rstrip("/") + "/index.html"
            if not resolved.exists():
                res.err(rel, f"broken <{tag} {attr}>: {v} -> {target_rel}")
                continue
        t = ROOT / target_rel
        if frag and t.suffix == ".html":
            if frag not in parse(target_rel).ids:
                res.err(rel, f"missing anchor #{frag} in {target_rel} (from <{tag} {attr}=\"{v}\">)")
    res.ok(f"{rel}: local href/src + anchors resolved")


def check_head(rel, pg, res):
    lang = lang_of(rel)
    fname = rel.split("/")[-1]
    prefix = page_prefix(rel)
    zh_url, en_url, xdef = urls_for(fname)
    canon = zh_url if lang == "zh" else en_url
    expect = {
        "description": None,
        "keywords": None,
        "author": "艾瑞可 erik",
        "theme-color": "#0a0910",
        "viewport": None,
        "og:type": "website",
        "og:url": canon,
        "og:image": SITE_URL + f"assets/img/og-{lang}.png",
        "og:image:width": "1200",
        "og:image:height": "630",
        "og:title": None,
        "og:description": None,
        "twitter:card": "summary_large_image",
        "twitter:image": SITE_URL + f"assets/img/og-{lang}.png",
        "twitter:title": None,
        "twitter:description": None,
    }
    for k, want in expect.items():
        got = pg.metas.get(k)
        if not got:
            res.err(rel, f"missing <meta {k}>")
        elif want is not None and got != want:
            res.err(rel, f"meta {k}: got {got!r}, want {want!r}")
    if pg.metas.get("og:description") != pg.metas.get("description"):
        res.err(rel, "og:description differs from description")
    if pg.metas.get("twitter:description") != pg.metas.get("description"):
        res.err(rel, "twitter:description differs from description")
    if "viewport" in pg.metas and "width=device-width" not in pg.metas["viewport"]:
        res.err(rel, "viewport meta should include width=device-width")
    if pg.html_lang != ("zh-CN" if lang == "zh" else "en"):
        res.err(rel, f"<html lang> is {pg.html_lang!r}")

    # canonical + alternates
    links = pg.links
    canon_l = [l.get("href") for l in links if (l.get("rel") or "").lower() == "canonical"]
    if canon_l != [canon]:
        res.err(rel, f"canonical: got {canon_l}, want [{canon!r}]")
    alts = {}
    for l in links:
        if (l.get("rel") or "").lower() == "alternate" and l.get("hreflang"):
            alts[l["hreflang"]] = l.get("href")
    want_alts = {"zh-CN": zh_url, "en": en_url, "x-default": xdef}
    if alts != want_alts:
        res.err(rel, f"hreflang alternates: got {alts}, want {want_alts}")
    icons = [l.get("href") for l in links if (l.get("rel") or "").lower() == "icon"]
    if prefix + "favicon.svg" not in icons:
        res.err(rel, f"favicon link missing (expected {prefix}favicon.svg)")
    css = [l.get("href") for l in links if (l.get("rel") or "").lower() == "stylesheet"]
    if prefix + "assets/css/main.css" not in css:
        res.err(rel, "stylesheet link missing")
    if rel.split("/")[-1] == "404.html":
        if pg.metas.get("robots") != "noindex, follow":
            res.err(rel, "404 page must carry <meta name=\"robots\" content=\"noindex, follow\">")
    elif "robots" in pg.metas and "noindex" in pg.metas["robots"]:
        res.err(rel, "normal page must not be noindex")

    # title / h1
    if not pg.title.strip():
        res.err(rel, "empty <title>")
    if pg.h1 != 1:
        res.err(rel, f"expected exactly one <h1>, found {pg.h1}")
    if pg.metas.get("description") and pg.metas.get("keywords"):
        pass
    if pg.dup_ids:
        res.err(rel, f"duplicate id attributes: {sorted(set(pg.dup_ids))}")

    # aria-labelledby targets
    raw = (ROOT / rel).read_text(encoding="utf-8")
    for m in re.finditer(r'aria-labelledby="([^"]+)"', raw):
        for ref in m.group(1).split():
            if ref not in pg.ids:
                res.err(rel, f"aria-labelledby references missing id #{ref}")

    # body attrs
    want_page = {"index.html": "home", "about.html": "about", "changelog.html": "changelog",
                 "install.html": "install", "usage.html": "usage", "404.html": "notfound"}[fname]
    if pg.body_attrs.get("data-page") != want_page:
        res.err(rel, f"body data-page={pg.body_attrs.get('data-page')!r}, want {want_page!r}")
    if pg.body_attrs.get("data-asset-prefix") != prefix:
        res.err(rel, f"body data-asset-prefix={pg.body_attrs.get('data-asset-prefix')!r}, want {prefix!r}")
    res.ok(f"{rel}: head/meta/canonical/hreflang/structure")


def check_images(rel, pg, res):
    lang = lang_of(rel)
    for d, anc in pg.imgs:
        src = d.get("src", "")
        if "alt" not in d:
            res.err(rel, f"<img> without alt: {src}")
            continue
        alt = d["alt"]
        anc_ids = {a.get("id") for _, a in anc}
        anc_classes = " ".join(a.get("class", "") for _, a in anc)
        hidden = d.get("aria-hidden") == "true" or any(a.get("aria-hidden") == "true" for _, a in anc)
        if alt.strip() == "" and not hidden and "to-top" not in anc_ids:
            res.err(rel, f"empty alt on non-decorative <img>: {src}")
        if not d.get("width") or not d.get("height"):
            res.err(rel, f"<img> missing width/height: {src}")
        in_main = any(t == "main" for t, _ in anc)
        hero_ok = ("hero" in anc_classes.split()) or ("notfound" in anc_classes.split())
        if in_main and not hero_ok and d.get("loading") != "lazy":
            res.err(rel, f"<img> in main content should be loading=\"lazy\": {src}")
        m = re.search(r"assets/img/(zh|en)/", src)
        if m and m.group(1) != lang:
            res.err(rel, f"{lang} page references {m.group(1)} image: {src}")
        if not (src.startswith("assets/img/") or src.startswith("../assets/img/")):
            res.err(rel, f"<img> not a local site image: {src}")
        if "pet/" not in src and "/pet/" not in src and f"/{lang}/" not in src:
            res.err(rel, f"<img> not in the {lang} image set: {src}")
    res.ok(f"{rel}: {len(pg.imgs)} images (alt/size/lazy/locale)")


def check_chrome(rel, pg, res):
    lang = lang_of(rel)
    raw = (ROOT / rel).read_text(encoding="utf-8")
    fname = rel.split("/")[-1]
    r = RES_BUS.format(a=("阅读" if lang == "zh" else "Read"), b=("次 👀" if lang == "zh" else "views 👀"))
    if r not in raw:
        res.err(rel, "busuanzi snippet missing or altered")
    # language switch
    switch = re.search(r'<a class="icon-btn lang-switch" href="([^"]+)"', raw)
    want_switch = ("../" if lang == "en" else "en/") + fname
    if not switch or switch.group(1) != want_switch:
        res.err(rel, f"lang switch href: got {switch.group(1) if switch else None!r}, want {want_switch!r}")
    # nav
    for href in NAV_HREFS:
        if f'href="{href}"' not in raw:
            res.err(rel, f"nav link missing: {href}")
    if fname != "404.html":
        if raw.count(f'href="{fname}" aria-current="page"') != 1:
            res.err(rel, f"missing aria-current=\"page\" on nav link {fname}")
    # erik links (nav + footer)
    erik_anchors = [(d, anc) for d, anc in pg.anchors if d.get("href", "").rstrip("/") == ERIK_URL]
    if len(erik_anchors) < 2:
        res.err(rel, f"expected >= 2 links to {ERIK_URL} (nav + footer), found {len(erik_anchors)}")
    for d, _ in erik_anchors:
        if d.get("target") != "_blank" or "noopener" not in (d.get("rel") or ""):
            res.err(rel, f"erik link must use target=_blank rel=noopener: {d}")
    # github repo links (nav + footer)
    gh_anchors = [(d, anc) for d, anc in pg.anchors if d.get("href", "").rstrip("/") == GITHUB_URL]
    if len(gh_anchors) < 2:
        res.err(rel, f"expected >= 2 links to {GITHUB_URL} (nav + footer), found {len(gh_anchors)}")
    for d, _ in gh_anchors:
        if d.get("target") != "_blank" or "noopener" not in (d.get("rel") or ""):
            res.err(rel, f"github link must use target=_blank rel=noopener: {d}")
    # apache-2.0 license link (footer; required on every page)
    lic_anchors = [(d, anc) for d, anc in pg.anchors if d.get("href", "").rstrip("/") == LICENSE_URL]
    if len(lic_anchors) < 1:
        res.err(rel, f"expected >= 1 link to {LICENSE_URL} (footer), found 0")
    for d, _ in lic_anchors:
        if d.get("target") != "_blank" or "noopener" not in (d.get("rel") or ""):
            res.err(rel, f"license link must use target=_blank rel=noopener: {d}")
    # modals, search, donate, to-top, scripts
    for need in ('id="search-modal"', 'id="donate-modal"', 'id="to-top"', "data-open-search", "data-open-donate", 'nav-toggle', 'class="skip-link"', 'data-i18n="post.readA"', 'data-i18n="post.readB"'):
        if need not in raw:
            res.err(rel, f"missing required element/attribute: {need}")
    if not re.search(r'<button class="to-top" id="to-top"[^>]*>\s*<img[^>]*pet-run\.svg[^>]*>\s*</button>', raw, re.S):
        res.err(rel, "back-to-top must be a pet-run.svg-only button")
    srcs = [v for k, t, a, v, _ in pg.refs if t == "script" and a == "src"]
    prefix = page_prefix(rel)
    for need in (prefix + "assets/js/search-data.js", prefix + "assets/js/main.js"):
        if need not in srcs:
            res.err(rel, f"script missing: {need}")
    if fname == "index.html":
        for need in (prefix + "assets/vendor/three.min.js", prefix + "assets/js/hero3d.js"):
            if need not in srcs:
                res.err(rel, f"home script missing: {need}")
    else:
        if any("three.min.js" in s or "hero3d.js" in s for s in srcs):
            res.err(rel, "three.js should only load on the home page")
    res.ok(f"{rel}: chrome (busuanzi/lang switch/nav/erik/modals/to-top/scripts)")


RES_BUS = BUSUANZI


def check_home_extra(rel, pg, res):
    raw = (ROOT / rel).read_text(encoding="utf-8")
    if not re.search(r'<section class="hero" id="top"[^>]*>\s*<canvas id="hero-canvas" aria-hidden="true"></canvas>\s*<img class="hero-pet"[^>]*pet-wave\.svg', raw, re.S):
        res.err(rel, "hero section must directly contain #hero-canvas and the corner pet (img.hero-pet)")
    prefix = page_prefix(rel)
    vm = re.search(r'<video\b([^>]*)>(.*?)</video>', raw, re.S)
    if not vm:
        res.err(rel, "launch film <video> missing")
    else:
        vattrs, vbody = vm.group(1), vm.group(2)
        for need in ("controls", 'preload="none"', "playsinline",
                     f'poster="{prefix}assets/media/cinetic-poster.png"', 'width="1280"', 'height="720"'):
            if need not in vattrs:
                res.err(rel, f"launch film video missing {need}")
        if "autoplay" in vattrs:
            res.err(rel, "launch film video must not autoplay")
        if not re.search(r'<source\b[^>]*src="' + re.escape(prefix) + r'assets/media/cinetic-launch\.mp4"[^>]*type="video/mp4"', vbody):
            res.err(rel, "launch film <source> must point at assets/media/cinetic-launch.mp4 (video/mp4)")
    film_anchors = [(d, anc) for d, anc in pg.anchors if d.get("href", "").rstrip("/") == FILM_SOURCE_URL]
    if len(film_anchors) < 1:
        res.err(rel, f"expected >= 1 link to {FILM_SOURCE_URL}, found 0")
    for d, _ in film_anchors:
        if d.get("target") != "_blank" or "noopener" not in (d.get("rel") or ""):
            res.err(rel, f"launch film source link must use target=_blank rel=noopener: {d}")
    if not pg.jsonld:
        res.err(rel, "home page missing JSON-LD")
    for txt in pg.jsonld:
        try:
            data = json.loads(txt)
        except Exception as e:
            res.err(rel, f"JSON-LD does not parse: {e}")
            continue
        types = [x.get("@type") for x in data.get("@graph", [])]
        if "WebSite" not in types or "SoftwareApplication" not in types:
            res.err(rel, f"JSON-LD @graph must include WebSite and SoftwareApplication, got {types}")
        graph = {x.get("@type"): x for x in data.get("@graph", [])}
        soft = graph.get("SoftwareApplication", {})
        if soft.get("softwareVersion") != "1.3.6" or soft.get("author", {}).get("url") != ERIK_URL:
            res.err(rel, "JSON-LD SoftwareApplication metadata mismatch")
    res.ok(f"{rel}: hero markup + JSON-LD (WebSite, SoftwareApplication)")


def check_404_extra(rel, pg, res):
    raw = (ROOT / rel).read_text(encoding="utf-8")
    if "document.write('<base href=\"' + base + '\">')" not in raw:
        res.err(rel, "404 page missing base-resolution script")
    want_m = "/ai-short-drama/en/" if rel.startswith("en/") else "/ai-short-drama/"
    if f"m = '{want_m}'" not in raw:
        res.err(rel, f"404 base script should look for {want_m!r}")
    if "fallback" and "base = './'" not in raw:
        res.err(rel, "404 base script should fall back to './'")
    if "pet-sleep.svg" not in raw:
        res.err(rel, "404 page should show the sleepy pet")
    res.ok(f"{rel}: base-resolution script + sleepy pet")


def check_search_data(res):
    p = ROOT / "assets/js/search-data.js"
    if not p.exists():
        res.err("search-data.js", "missing")
        return
    txt = p.read_text(encoding="utf-8")
    m = re.search(r"window\.SITE_SEARCH\s*=\s*(\{.*\})\s*;?\s*$", txt, re.S)
    if not m:
        res.err("search-data.js", "cannot find window.SITE_SEARCH = {...}")
        return
    try:
        data = json.loads(m.group(1))
    except Exception as e:
        res.err("search-data.js", f"JSON parse error: {e}")
        return
    for lang in ("zh", "en"):
        entries = data.get(lang)
        if not isinstance(entries, list):
            res.err("search-data.js", f"missing list for {lang!r}")
            continue
        if not (20 <= len(entries) <= 60):
            res.err("search-data.js", f"{lang}: {len(entries)} entries, expected 20-60")
        for i, e in enumerate(entries):
            tag = f"search-data.js[{lang}][{i}]"
            for k in ("title", "url", "section", "text", "keywords"):
                if k not in e or (isinstance(e[k], str) and not e[k].strip()):
                    res.err(tag, f"missing/empty field {k!r}")
            u = e.get("url", "")
            if is_external(u) or u.startswith("/"):
                res.err(tag, f"url must be relative: {u}")
                continue
            if lang == "en" and not u.startswith("en/"):
                res.err(tag, f"en entry url should start with en/: {u}")
            if lang == "zh" and u.startswith("en/"):
                res.err(tag, f"zh entry url should not start with en/: {u}")
            page, _, frag = u.partition("#")
            if not (ROOT / page).exists():
                res.err(tag, f"target page missing: {page}")
                continue
            if frag and page.endswith(".html") and frag not in parse(page).ids:
                res.err(tag, f"anchor #{frag} missing in {page}")
        res.ok(f"search-data.js: {lang} {len(entries)} entries with valid targets/anchors")


def check_static(res):
    for rel in ("README.md", "README.project.md", "robots.txt", "sitemap.xml", "favicon.svg",
                "assets/css/main.css", "assets/js/main.js", "assets/js/hero3d.js", "assets/js/search-data.js",
                "assets/vendor/three.min.js", "assets/img/og-zh.svg", "assets/img/og-en.svg", "assets/img/og-zh.png", "assets/img/og-en.png"):
        if not (ROOT / rel).exists():
            res.err(rel, "required file missing")
    # README.project.md matches repo README.md
    repo_readme = ROOT.parent / "README.md"
    if repo_readme.exists() and (ROOT / "README.project.md").exists():
        if repo_readme.read_bytes() != (ROOT / "README.project.md").read_bytes():
            res.err("README.project.md", "differs from repository README.md — re-copy it")
        else:
            res.ok("README.project.md mirrors repository README.md")
    three = ROOT / "assets/vendor/three.min.js"
    if three.exists() and three.stat().st_size < 100 * 1024:
        res.err("three.min.js", "vendor file looks truncated")
    # tools dir
    if not (ROOT / "tools/check_site.py").exists():
        res.err("tools/check_site.py", "missing")

    # launch film media (poster + mp4 copied from docs/media/cinetic/out/)
    mp4 = ROOT / "assets/media/cinetic-launch.mp4"
    poster = ROOT / "assets/media/cinetic-poster.png"
    if not mp4.exists():
        res.err("assets/media/cinetic-launch.mp4", "required media file missing")
    else:
        sz = mp4.stat().st_size
        if not (1_000_000 <= sz <= 20_000_000):
            res.err("assets/media/cinetic-launch.mp4", f"unexpected size {sz} bytes")
        with mp4.open("rb") as fh:
            if b"ftyp" not in fh.read(12):
                res.err("assets/media/cinetic-launch.mp4", "not an ISO-BMFF/MP4 file")
    if not poster.exists():
        res.err("assets/media/cinetic-poster.png", "required poster missing")
    else:
        sz = poster.stat().st_size
        if not (50_000 <= sz <= 2_000_000):
            res.err("assets/media/cinetic-poster.png", f"unexpected size {sz} bytes")
        with poster.open("rb") as fh:
            if fh.read(8) != b"\x89PNG\r\n\x1a\n":
                res.err("assets/media/cinetic-poster.png", "not a PNG file")
    if mp4.exists() and poster.exists():
        res.ok("media: cinetic-launch.mp4 + cinetic-poster.png present")

    # robots
    robots = (ROOT / "robots.txt").read_text(encoding="utf-8") if (ROOT / "robots.txt").exists() else ""
    if f"Sitemap: {SITE_URL}sitemap.xml" not in robots:
        res.err("robots.txt", f"missing 'Sitemap: {SITE_URL}sitemap.xml'")
    if "User-agent: *" not in robots or "Allow: /" not in robots:
        res.err("robots.txt", "missing User-agent/Allow rules")

    # sitemap
    sp = ROOT / "sitemap.xml"
    if sp.exists():
        try:
            tree = ET.parse(sp)
        except Exception as e:
            res.err("sitemap.xml", f"XML parse error: {e}")
            tree = None
        if tree is not None:
            ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9", "x": "http://www.w3.org/1999/xhtml"}
            locs = {}
            for u in tree.getroot().findall("s:url", ns):
                loc = u.findtext("s:loc", default="", namespaces=ns)
                alt = {}
                for l in u.findall("x:link", ns):
                    alt[l.get("hreflang")] = l.get("href")
                locs[loc] = alt
            want = {}
            for f in NAV_HREFS:
                zh, en, xd = urls_for(f)
                want[zh] = {"zh-CN": zh, "en": en, "x-default": xd}
                want[en] = {"zh-CN": zh, "en": en, "x-default": xd}
            if set(locs) != set(want):
                res.err("sitemap.xml", f"URL set mismatch: extra={sorted(set(locs) - set(want))}, missing={sorted(set(want) - set(locs))}")
            for loc, alt in locs.items():
                if loc in want and alt != want[loc]:
                    res.err("sitemap.xml", f"alternates for {loc}: got {alt}, want {want[loc]}")
            if any("404" in l for l in locs):
                res.err("sitemap.xml", "404 pages must not be listed")
            res.ok(f"sitemap.xml: {len(locs)} URLs with xhtml:link alternates")

    # SVGs: size + title/desc; localized sets mirror each other
    zh_dir, en_dir = ROOT / "assets/img/zh", ROOT / "assets/img/en"
    if not zh_dir.is_dir() or not en_dir.is_dir():
        res.err("assets/img", "zh/ or en/ image directory missing")
    else:
        znames = {p.name for p in zh_dir.glob("*.svg")}
        enames = {p.name for p in en_dir.glob("*.svg")}
        if znames != enames:
            res.err("assets/img", f"zh/en image sets differ: {sorted(znames ^ enames)}")
        for need in SVG_DIAGRAMS + ["donate-wechat", "donate-alipay"]:
            for d, lab in ((zh_dir, "zh"), (en_dir, "en")):
                if f"{need}.svg" not in {p.name for p in d.glob("*.svg")}:
                    res.err(f"assets/img/{lab}", f"missing {need}.svg")
    svgs = list((ROOT / "assets/img").rglob("*.svg"))
    for svg in svgs:
        sz = svg.stat().st_size
        if sz >= MAX_SVG:
            res.err(str(svg.relative_to(ROOT)), f"{sz} bytes ≥ 30KB")
        t = svg.read_text(encoding="utf-8", errors="replace")
        if "<title" not in t or "<desc" not in t:
            res.err(str(svg.relative_to(ROOT)), "SVG missing <title>/<desc>")
    if svgs:
        res.ok(f"{len(svgs)} SVGs: all < 30KB with <title>/<desc>")
    if (ROOT / "favicon.svg").exists() and (ROOT / "favicon.svg").stat().st_size >= MAX_SVG:
        res.err("favicon.svg", "too large")
    for f in ("og-zh.svg", "og-en.svg"):
        if (ROOT / "assets/img" / f).exists():
            t = (ROOT / "assets/img" / f).read_text(encoding="utf-8", errors="replace")
            if 'viewBox="0 0 1200 630"' not in t:
                res.err(f"assets/img/{f}", "OG image should be 1200x630")
    for f in ("og-zh.png", "og-en.png"):
        fp = ROOT / "assets/img" / f
        if fp.exists():
            data = fp.read_bytes()[:24]
            if data[:8] != b"\x89PNG\r\n\x1a\n" or struct.unpack(">II", data[16:24]) != (1200, 630):
                res.err(f"assets/img/{f}", "OG PNG image should be 1200x630")


def run_static():
    res = Result()
    # 1. required pages exist and are non-trivial
    for rel in ALL_PAGES:
        p = ROOT / rel
        if not p.exists():
            res.err(rel, "required page missing")
        elif p.stat().st_size < 3000:
            res.err(rel, f"suspiciously small ({p.stat().st_size} bytes)")
    # 2. per-page checks
    titles, descs = {}, {}
    sizes = []
    for rel in ALL_PAGES:
        if not (ROOT / rel).exists():
            continue
        pg = parse(rel)
        raw_bytes = (ROOT / rel).stat().st_size
        sizes.append((rel, raw_bytes))
        if raw_bytes >= MAX_HTML:
            res.err(rel, f"HTML file is {raw_bytes} bytes (>= 80KB)")
        t = pg.title.strip()
        if t in titles:
            res.err(rel, f"duplicate <title> with {titles[t]}: {t!r}")
        titles[t] = rel
        d = pg.metas.get("description", "")
        if d in descs:
            res.err(rel, f"duplicate meta description with {descs[d]}")
        descs[d] = rel
        check_refs(rel, pg, res)
        check_head(rel, pg, res)
        check_images(rel, pg, res)
        check_chrome(rel, pg, res)
        if rel in ("index.html", "en/index.html"):
            check_home_extra(rel, pg, res)
        if rel.endswith("404.html"):
            check_404_extra(rel, pg, res)
        if rel in ("usage.html", "en/usage.html"):
            raw = (ROOT / rel).read_text(encoding="utf-8")
            want = "../README.project.md" if rel.startswith("en/") else "README.project.md"
            if f'href="{want}"' not in raw:
                res.err(rel, f"usage page must link {want}")
            for phrase in ("/api/v1", "/api/v2", "X-API-Version", "/healthz", "/readyz"):
                if phrase not in raw:
                    res.err(rel, f"API versioning callout missing phrase {phrase!r}")
        # basic HTML sanity: parser reached </html>
        raw = (ROOT / rel).read_text(encoding="utf-8")
        if not raw.rstrip().endswith("</html>"):
            res.err(rel, "does not end with </html>")
    # 3. search index
    check_search_data(res)
    # 4. static files, robots, sitemap, SVGs
    check_static(res)
    return res, sizes


def run_http(sizes, res):
    """Serve site/ locally and fetch every page + key asset (200 + byte size)."""
    import http.server

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    handler = functools.partial(Quiet, directory=str(ROOT))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    base = f"http://127.0.0.1:{port}/"
    try:
        targets = [(rel, (ROOT / rel).stat().st_size) for rel in ALL_PAGES] + [
            ("", (ROOT / "index.html").stat().st_size),
            ("en/", (ROOT / "en/index.html").stat().st_size),
            ("robots.txt", (ROOT / "robots.txt").stat().st_size),
            ("sitemap.xml", (ROOT / "sitemap.xml").stat().st_size),
            ("assets/css/main.css", (ROOT / "assets/css/main.css").stat().st_size),
            ("assets/js/main.js", (ROOT / "assets/js/main.js").stat().st_size),
            ("assets/js/hero3d.js", (ROOT / "assets/js/hero3d.js").stat().st_size),
            ("assets/js/search-data.js", (ROOT / "assets/js/search-data.js").stat().st_size),
            ("assets/vendor/three.min.js", (ROOT / "assets/vendor/three.min.js").stat().st_size),
            ("assets/img/og-zh.png", (ROOT / "assets/img/og-zh.png").stat().st_size),
            ("assets/img/og-en.png", (ROOT / "assets/img/og-en.png").stat().st_size),
            ("assets/img/zh/pipeline.svg", (ROOT / "assets/img/zh/pipeline.svg").stat().st_size),
            ("assets/img/en/pipeline.svg", (ROOT / "assets/img/en/pipeline.svg").stat().st_size),
            ("assets/media/cinetic-poster.png", (ROOT / "assets/media/cinetic-poster.png").stat().st_size),
            ("assets/media/cinetic-launch.mp4", (ROOT / "assets/media/cinetic-launch.mp4").stat().st_size),
            ("README.project.md", (ROOT / "README.project.md").stat().st_size),
        ]
        for rel, size in targets:
            label = rel or "(root)"
            try:
                with urllib.request.urlopen(base + rel, timeout=10) as r:
                    body = r.read()
                    if r.status != 200:
                        res.err(f"http {label}", f"status {r.status}")
                    elif rel and len(body) != size:
                        res.err(f"http {label}", f"size {len(body)} != file {size}")
            except Exception as e:
                res.err(f"http {label}", f"request failed: {e}")
        res.ok(f"http: {len(targets)} URLs served with 200 and matching byte size")
    finally:
        srv.shutdown()
        srv.server_close()


def main():
    ap = argparse.ArgumentParser(description="Check the static site under site/.")
    ap.add_argument("--http", action="store_true", help="also serve locally and fetch pages/assets")
    args = ap.parse_args()

    res, sizes = run_static()
    if args.http:
        run_http(sizes, res)

    print("== Byte sizes ==")
    for rel, n in sizes:
        print(f"  {n:7d}  {rel}")
    for f in ("assets/css/main.css", "assets/js/main.js", "assets/js/hero3d.js", "assets/js/search-data.js",
              "assets/vendor/three.min.js", "sitemap.xml", "robots.txt", "README.project.md", "README.md"):
        p = ROOT / f
        if p.exists():
            print(f"  {p.stat().st_size:7d}  {f}")

    print("\n== Checks ==")
    for n in res.notes:
        print("  ok  " + n)
    if res.warnings:
        print("\n== Warnings ==")
        for w in res.warnings:
            print("  warn  " + w)
    if res.errors:
        print(f"\n== FAILED: {len(res.errors)} error(s) ==")
        for e in res.errors:
            print("  FAIL  " + e)
        return 1
    print(f"\nOK: {res.checked} check groups passed, 0 errors, {len(res.warnings)} warnings.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
