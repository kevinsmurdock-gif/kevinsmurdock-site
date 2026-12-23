#!/usr/bin/env python3
"""Deploy-config gate for kevinsmurdock.com (runs in the Netlify build after validate_site.py).

Checks: the build command runs both gates; the IndexNow plugin is wired and the
retired sitemap-ping plugin is gone; build tooling (/scripts/*, /netlify/*) is
never served; the IndexNow key file is valid; og:image declares its real size;
the IndexNow plugin behaves (scripts/indexnow_test.js); and fonts are
self-hosted (no Google Fonts origin, every face present, ranged and cached);
every response carries the baseline security headers and an enforced
Content-Security-Policy derived from the pages' inline blocks (--print-csp); and /404.html exists,
noindex, links home and loads nothing third-party; and the raster icons
(favicon.ico 16/32/48, apple-touch-icon.png 180x180) exist and both pages link them; every bare
link on a navy surface has a colour rule at 4.5:1 and the footer link rows are 44 px tap targets.

    python3 scripts/check_deploy.py              # the gate
    python3 scripts/check_deploy.py --self-test  # proves each rule can fail
"""
from __future__ import annotations

import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def rules(toml: str, index: str, key: str, png: bytes, plugin_src: str, page404: str | None = None,
          icons: tuple[bytes, bytes] | None = None) -> list[str]:
    errs: list[str] = []
    if page404 is None:
        page404 = (ROOT / "404.html").read_text() if (ROOT / "404.html").is_file() else ""
    if icons is None:
        icons = tuple((ROOT / n).read_bytes() if (ROOT / n).is_file() else b"" for n in ICON_FILES)
    # Scan the config, not its explanatory comments.
    toml = "\n".join(l for l in toml.splitlines() if not l.lstrip().startswith("#"))
    m = re.search(r'^\s*command\s*=\s*"([^"]*)"', toml, re.M)
    cmd = m.group(1) if m else ""
    if "scripts/validate_site.py" not in cmd or "scripts/check_deploy.py" not in cmd:
        errs.append("netlify.toml build command must run validate_site.py and check_deploy.py")
    if 'package = "/netlify/plugins/indexnow"' not in toml:
        errs.append("IndexNow plugin is not wired in netlify.toml")
    exported = re.search(r"module\.exports\s*=\s*\{(.*)\};\s*$", plugin_src, re.S)
    keys = re.findall(r"^\s{2}(?:async\s+)?([A-Za-z_]\w*)\s*[(:,]", exported.group(1), re.M) if exported else []
    bad = [k for k in keys if not re.fullmatch(r"on[A-Z]\w*", k)]
    if not exported or not keys or bad:
        errs.append(f"IndexNow plugin may export only Netlify event handlers (onX); found {keys or 'none'}")
    if "netlify-plugin-submit-sitemap" in toml:
        errs.append("retired netlify-plugin-submit-sitemap is back (its Google/Bing ping endpoints are gone)")
    blocks = re.findall(r"\[\[redirects\]\](.*?)(?=\n\[|\Z)", toml, re.S)
    for prefix in ("/scripts/*", "/netlify/*"):
        ok = any(f'from = "{prefix}"' in b and "status = 404" in b and "force = true" in b for b in blocks)
        if not ok:
            errs.append(f"{prefix} must be a forced 404 (build tooling is not part of the site)")
    if not re.fullmatch(r"[A-Za-z0-9-]{8,128}", key.strip()):
        errs.append("indexnow-key.txt is not a valid IndexNow key")
    if len(png) < 24 or png[:8] != b"\x89PNG\r\n\x1a\n":
        errs.append("og-image.png is not a PNG")
    else:
        w, h = struct.unpack(">II", png[16:24])
        for prop, val in (("og:image:width", w), ("og:image:height", h)):
            if f'<meta property="{prop}" content="{val}">' not in index:
                errs.append(f"index.html must declare {prop} = {val} (the real image size)")
        if '<meta property="og:image:type" content="image/png">' not in index:
            errs.append("index.html must declare og:image:type image/png")
    errs += font_rules(toml, index)
    errs += header_rules(toml)
    errs += csp_rules(toml, index, page404)
    errs += not_found_rules(page404, sitemap=(ROOT / "sitemap.xml").read_text())
    errs += icon_rules(index, page404, *icons)
    errs += link_rules(index)
    return errs


# Links people can read and tap (2026-12-09). Two links in the navy "public visits" cards
# had no colour rule, so they rendered in the browser's default blue (#0000ee) on navy:
# 1.85:1, effectively invisible (axe color-contrast, Chromium 390 + 1440). So every bare
# <a> (no class) inside a dark surface (a .class / #id whose CSS background is a navy
# token) needs a "<surface> a" rule whose colour token reaches 4.5:1 on that surface. And
# the footer link rows are 44 px tall to the finger (they were 20 px at 390).
_HTML_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
TAP_LISTS = (".page-links a", ".official-links a")


def _lum(hexv: str) -> float:
    h = hexv.lstrip("#")
    def lin(c: int) -> float:
        c = c / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def _ratio(a: str, b: str) -> float:
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def link_rules(index: str) -> list[str]:
    errs: list[str] = []
    css = "\n".join(_inline_blocks(index, "style"))
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    tokens = dict(re.findall(r"(--[\w-]+)\s*:\s*(#[0-9a-fA-F]{6})\s*;", css))
    # Top-level rules only (not inside @media print etc.): drop at-rule blocks first.
    flat = re.sub(r"@media[^{]*\{(?:[^{}]*\{[^{}]*\})*\s*\}", "", css)
    rules_ = [([x.strip() for x in sel.split(",")], body) for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", flat)]
    dark: dict[str, str] = {}
    for sels, body in rules_:
        m = re.search(r"background\s*:\s*var\((--navy[\w-]*)\)", body)
        if m and m.group(1) in tokens:
            for sel in sels:
                if re.fullmatch(r"[.#][\w-]+", sel):
                    dark[sel] = tokens[m.group(1)]
    if not dark:
        errs.append("link rule: found no dark (navy) surfaces in the page CSS")
    def color_for(name: str) -> str | None:
        col = None
        for sels, body in rules_:
            if f"{name} a" in sels:
                m = re.search(r"(?<![\w-])color\s*:\s*var\((--[\w-]+)\)", body)
                if m:
                    col = m.group(1)
        return col

    # Each bare <a> takes its colour from the nearest ancestor with an "<ancestor> a" rule;
    # it is judged against the nearest navy surface around it. No rule before that surface
    # = the browser's default blue on navy.
    stack: list[tuple[str, list[str]]] = []
    found: dict[str, str] = {}
    body_html = re.sub(r"<(script|style)\b.*?</\1>", "", index, flags=re.S | re.I)
    body_html = re.sub(r"<!--.*?-->", "", body_html, flags=re.S)
    for m in re.finditer(r"<(/?)([a-zA-Z][\w-]*)([^>]*)>", body_html):
        close, tag, attrs = m.group(1), m.group(2).lower(), m.group(3)
        if close:
            while stack:
                t, _ = stack.pop()
                if t == tag:
                    break
            continue
        names: list[str] = []
        c = re.search(r'\bclass="([^"]*)"', attrs)
        if c:
            names += ["." + x for x in c.group(1).split()]
        i = re.search(r'\bid="([^"]*)"', attrs)
        if i:
            names.append("#" + i.group(1))
        if tag == "a" and not c:
            col = None
            for _, ns in reversed(stack):
                col = col or next((color_for(n) for n in ns if color_for(n)), None)
                surf = next((n for n in ns if n in dark), None)
                if surf:
                    key = f"{surf}|{col}"
                    if key not in found:
                        found[key] = ""
                        if col is None:
                            errs.append(f"links inside {surf} (a navy surface) have no colour rule "
                                        f"({surf} a {{ color: var(--…) }}); they fall back to browser blue on navy")
                        elif col not in tokens:
                            errs.append(f"link colour {col} inside {surf} is not a defined colour token")
                        elif _ratio(tokens[col], dark[surf]) < 4.5:
                            errs.append(f"link colour {col} is {_ratio(tokens[col], dark[surf]):.2f}:1 on {surf}, need 4.5")
                    break
        if tag not in _HTML_VOID and not attrs.rstrip().endswith("/"):
            stack.append((tag, names))
    for sel in TAP_LISTS:
        ok = False
        for sels, body in rules_:
            m = re.search(r"min-height\s*:\s*(\d+)px", body)
            if sel in sels and m and int(m.group(1)) >= 44 and re.search(r"display\s*:\s*inline-flex", body):
                ok = True
        if not ok:
            errs.append(f"{sel} must be a 44 px tap target (display: inline-flex; min-height: 44px)")
    return errs


# Raster icons beside favicon.svg: browsers without SVG favicons (older Safari, Edge
# legacy, some crawlers) ask for /favicon.ico, and iOS asks for /apple-touch-icon.png
# when the page is saved to a home screen or shared. Both are drawn from favicon.svg.
ICON_FILES = ("favicon.ico", "apple-touch-icon.png")
ICON_LINKS = ('<link rel="icon" href="/favicon.ico" sizes="16x16 32x32 48x48">',
              '<link rel="icon" href="/favicon.svg" type="image/svg+xml">',
              '<link rel="apple-touch-icon" href="/apple-touch-icon.png">')


def icon_rules(index: str, page404: str, ico: bytes, touch: bytes) -> list[str]:
    errs: list[str] = []
    if len(ico) < 6 or ico[:4] != b"\x00\x00\x01\x00":
        errs.append("favicon.ico is missing or not an icon file")
    else:
        count = struct.unpack("<H", ico[4:6])[0]
        sizes = {(ico[6 + 16 * i] or 256) for i in range(count) if len(ico) >= 6 + 16 * (i + 1)}
        if not {16, 32, 48} <= sizes:
            errs.append(f"favicon.ico must hold 16, 32 and 48 px images (has {sorted(sizes)})")
    if len(touch) < 24 or touch[:8] != b"\x89PNG\r\n\x1a\n":
        errs.append("apple-touch-icon.png is missing or not a PNG")
    elif struct.unpack(">II", touch[16:24]) != (180, 180):
        errs.append(f"apple-touch-icon.png must be 180x180 (is {struct.unpack('>II', touch[16:24])})")
    if not (ROOT / "favicon.svg").is_file():
        errs.append("favicon.svg is missing")
    pages = [("index.html", index), ("404.html", page404)]
    for rel in ("about/index.html", "faq/index.html"):
        path = ROOT / rel
        if path.is_file():
            pages.append((rel, path.read_text(encoding="utf-8")))
    for name, page in pages:
        for tag in ICON_LINKS:
            if page.count(tag) != 1:
                errs.append(f"{name} must link {tag} exactly once")
    return errs


# Sent on every response by the "/*" headers block.
SECURITY_HEADERS = {
    "X-Content-Type-Options": lambda v: v == "nosniff",
    "Referrer-Policy": lambda v: v == "strict-origin-when-cross-origin",
    "X-Frame-Options": lambda v: v in ("SAMEORIGIN", "DENY"),
    "Permissions-Policy": lambda v: all(f"{f}=()" in v for f in ("camera", "microphone", "geolocation")),
}


def header_rules(toml: str) -> list[str]:
    errs: list[str] = []
    m = re.search(r'\[\[headers\]\]\s*for\s*=\s*"/\*"\s*\[headers\.values\](.*?)(?=\n\s*\[|\Z)', toml, re.S)
    if not m:
        return ['netlify.toml must send security headers on "/*"']
    vals = dict(re.findall(r'^\s*([A-Za-z-]+)\s*=\s*"([^"]*)"', m.group(1), re.M))
    for name, ok in SECURITY_HEADERS.items():
        if name not in vals or not ok(vals[name]):
            errs.append(f'"/*" header {name} missing or wrong (got {vals.get(name)!r})')
    return errs


# Content-Security-Policy (2026-12-07). The page's own inline <script>/<style> blocks run
# only by sha256 hash (never 'unsafe-inline'); the one outside script origin is the Google
# Ads tag (AW-18090292877), with the hosts Google documents for it; fonts stay self-hosted;
# the contact form may post only to Formspree. Derived from index.html, 404.html,
# about/index.html and faq/index.html:
# `python3 scripts/check_deploy.py --print-csp` prints the exact line for netlify.toml.
GOOGLE_TAG_SCRIPT = ("https://www.googletagmanager.com", "https://www.googleadservices.com",
                     "https://www.google.com", "https://googleads.g.doubleclick.net",
                     "https://pagead2.googlesyndication.com")
GOOGLE_TAG_CONNECT = ("https://www.googletagmanager.com", "https://*.google-analytics.com",
                      "https://*.analytics.google.com", "https://www.google.com",
                      "https://googleads.g.doubleclick.net", "https://pagead2.googlesyndication.com",
                      "https://www.googleadservices.com")
GOOGLE_TAG_FRAME = ("https://td.doubleclick.net", "https://bid.g.doubleclick.net",
                    "https://www.googletagmanager.com")
FORM_TARGETS = ("https://formspree.io",)


def _inline_blocks(page: str, tag: str) -> list[str]:
    """Bodies of inline <script>/<style> blocks that the browser executes / applies.
    JSON-LD and other data blocks are not run, so CSP does not apply to them."""
    out = []
    for attrs, body in re.findall(rf"<{tag}\b([^>]*)>(.*?)</{tag}>", page, re.S | re.I):
        if tag == "script":
            if re.search(r"\bsrc\s*=", attrs):
                continue
            t = re.search(r'type\s*=\s*"([^"]*)"', attrs)
            if t and t.group(1).strip().lower() not in ("", "text/javascript", "module"):
                continue
        out.append(body)
    return out


def _hash(body: str) -> str:
    import base64
    import hashlib
    return "'sha256-" + base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode() + "'"


def _published_pages(index: str, page404: str) -> list[tuple[str, str]]:
    pages = [("index.html", index), ("404.html", page404)]
    for rel in ("about/index.html", "faq/index.html"):
        path = ROOT / rel
        if path.is_file():
            pages.append((rel, path.read_text(encoding="utf-8")))
    return pages


def expected_csp(index: str, page404: str) -> str:
    scripts, styles = [], []
    for _name, page in _published_pages(index, page404):
        for b in _inline_blocks(page, "script"):
            h = _hash(b)
            if h not in scripts:
                scripts.append(h)
        for b in _inline_blocks(page, "style"):
            h = _hash(b)
            if h not in styles:
                styles.append(h)
    return "; ".join([
        "default-src 'none'",
        "script-src " + " ".join(scripts + list(GOOGLE_TAG_SCRIPT)),
        "style-src " + " ".join(styles),
        "font-src 'self'",
        "img-src 'self' data: https:",
        "connect-src 'self' " + " ".join(GOOGLE_TAG_CONNECT),
        "frame-src " + " ".join(GOOGLE_TAG_FRAME),
        "manifest-src 'self'",
        "form-action 'self' " + " ".join(FORM_TARGETS),
        "base-uri 'none'",
        "frame-ancestors 'self'",
    ])


def csp_rules(toml: str, index: str, page404: str) -> list[str]:
    errs: list[str] = []
    m = re.search(r'\[\[headers\]\]\s*for\s*=\s*"/\*"\s*\[headers\.values\](.*?)(?=\n\s*\[|\Z)', toml, re.S)
    vals = dict(re.findall(r'^\s*([A-Za-z-]+)\s*=\s*"([^"]*)"', m.group(1), re.M)) if m else {}
    if "Content-Security-Policy-Report-Only" in vals:
        errs.append('"/*" CSP must be enforced, not Report-Only')
    got = vals.get("Content-Security-Policy")
    if not got:
        return errs + ['"/*" header Content-Security-Policy missing (run --print-csp)']
    low = got.lower()
    if "unsafe-inline" in low or "unsafe-eval" in low:
        errs.append("CSP allows unsafe-inline / unsafe-eval")
    for d in got.split(";"):
        parts = d.split()
        if parts and parts[0] in ("script-src", "style-src", "default-src", "form-action", "frame-src", "connect-src") \
                and any(x in ("*", "https:", "http:") for x in parts[1:]):
            errs.append(f"CSP {parts[0]} has a wildcard source")
    want = expected_csp(index, page404)
    if got != want:
        errs.append("CSP does not match the pages' inline blocks (an edited block or a stale hash): "
                    "run python3 scripts/check_deploy.py --print-csp and paste it into netlify.toml")
    for name, page in _published_pages(index, page404):
        if re.search(r'\sstyle\s*=\s*"', page):
            errs.append(f"{name} has a style=\"\" attribute (blocked by the CSP: use a class)")
        if re.search(r"\son[a-z]+\s*=", page, re.I):
            errs.append(f"{name} has an on*= handler (blocked by the CSP)")
        if re.search(r'href\s*=\s*"\s*javascript:', page, re.I):
            errs.append(f"{name} has a javascript: link (blocked by the CSP)")
        if re.search(r'href\s*=\s*"/css/site\.css"', page):
            errs.append(f"{name} loads /css/site.css (blocked by the hashed style-src CSP)")
        if re.search(r"fonts\.(googleapis|gstatic)\.com", page):
            errs.append(f"{name} loads Google Fonts (fonts are self-hosted in /fonts/)")
        for src in re.findall(r'<script\b[^>]*\bsrc\s*=\s*"([^"]*)"', page, re.I):
            if src.startswith(("http:", "https:", "//")) and not src.startswith("https://www.googletagmanager.com/gtag/js?id="):
                errs.append(f"{name} loads a third-party script {src} (only the Google tag is allowed)")
        for action in re.findall(r'<form\b[^>]*\baction\s*=\s*"([^"]*)"', page, re.I):
            if action.startswith(("http:", "https:", "//")) and not any(action.startswith(t + "/") for t in FORM_TARGETS):
                errs.append(f"{name} form posts to {action}, outside the CSP form-action")
    return errs


def not_found_rules(page: str, sitemap: str) -> list[str]:
    """Netlify serves /404.html for any unknown path (and the /scripts/*, /netlify/* rules)."""
    if not page:
        return ["404.html is missing (unknown paths and /scripts/* would show Netlify's generic page)"]
    errs: list[str] = []
    if not re.search(r'<meta name="robots" content="noindex[^"]*">', page):
        errs.append("404.html must be noindex")
    if not re.search(r'<a [^>]*href="/"', page):
        errs.append("404.html must link home")
    if "Kevin S. Murdock" not in page.replace("<span>", "").replace("</span>", ""):
        errs.append("404.html must carry the site name")
    if re.search(r"<link[^>]*rel=\"canonical\"", page):
        errs.append("404.html must not declare a canonical")
    if re.search(r"fonts\.(googleapis|gstatic)\.com|googletagmanager", page):
        errs.append("404.html loads a third-party origin (fonts are self-hosted; no tag on an error page)")
    for u in re.findall(r"url\((/fonts/[^)]+)\)", page):
        if not (ROOT / u.lstrip("/")).is_file():
            errs.append(f"404.html font {u} does not exist")
    if "404" in sitemap:
        errs.append("sitemap.xml lists the 404 page")
    return errs


# The families and weights the old Google Fonts link loaded; the look must not change.
FONT_FACES = {("Libre Baskerville", "normal", "400"), ("Libre Baskerville", "normal", "700"),
              ("Libre Baskerville", "italic", "400"), ("Barlow", "normal", "400"),
              ("Barlow", "normal", "500"), ("Barlow", "normal", "600"), ("Barlow", "normal", "700")}


def font_rules(toml: str, index: str) -> list[str]:
    errs: list[str] = []
    if re.search(r"fonts\.(googleapis|gstatic)\.com", index):
        errs.append("index.html loads Google Fonts again (fonts are self-hosted in /fonts/)")
    faces = re.findall(r"@font-face\s*\{([^}]*)\}", index)
    got = set()
    for f in faces:
        fam = re.search(r"font-family:\s*'([^']+)'", f)
        style = re.search(r"font-style:\s*(\w+)", f)
        weight = re.search(r"font-weight:\s*(\d+)", f)
        if not (fam and style and weight):
            errs.append("an @font-face lacks family, style or weight")
            continue
        got.add((fam.group(1), style.group(1), weight.group(1)))
        label = f"{fam.group(1)} {style.group(1)} {weight.group(1)}"
        if "font-display: swap" not in f:
            errs.append(f"{label}: font-display must be swap (never hide text while a font loads)")
        if not re.search(r"unicode-range:\s*U\+", f):
            errs.append(f"{label}: no unicode-range (each subset would claim every character)")
    if got != FONT_FACES:
        errs.append(f"self-hosted faces differ from the Google link's: missing {sorted(FONT_FACES - got)}, extra {sorted(got - FONT_FACES)}")
    urls = re.findall(r"url\((/fonts/[^)]+)\)", index) + re.findall(r'<link rel="preload" href="(/fonts/[^"]+)"', index)
    for u in urls:
        f = ROOT / u.lstrip("/")
        if not re.fullmatch(r"/fonts/[a-z0-9-]+\.woff2", u) or not f.is_file() or f.read_bytes()[:4] != b"wOF2":
            errs.append(f"{u} is not a woff2 file in /fonts/")
    for fam in ("libre-baskerville", "barlow"):
        if not (ROOT / "fonts" / f"OFL-{fam}.txt").is_file():
            errs.append(f"fonts/OFL-{fam}.txt (the font licence) is missing")
    hdr = re.search(r'\[\[headers\]\]\s*for\s*=\s*"/fonts/\*"\s*\[headers\.values\]\s*Cache-Control\s*=\s*"([^"]*)"', toml)
    if not hdr or "immutable" not in hdr.group(1) or "max-age=31536000" not in hdr.group(1):
        errs.append("netlify.toml must cache /fonts/* for a year, immutable")
    return errs


def plugin_test(plugin: Path | None = None) -> list[str]:
    cmd = ["node", str(ROOT / "scripts/indexnow_test.js")] + ([str(plugin)] if plugin else [])
    r = subprocess.run(cmd, capture_output=True, text=True)
    return [] if r.returncode == 0 else [f"IndexNow plugin test failed: {(r.stderr or r.stdout).strip()}"]


def current() -> tuple[str, str, str, bytes, str]:
    return ((ROOT / "netlify.toml").read_text(), (ROOT / "index.html").read_text(),
            (ROOT / "indexnow-key.txt").read_text(), (ROOT / "og-image.png").read_bytes(),
            (ROOT / "netlify/plugins/indexnow/index.js").read_text())


def self_test() -> int:
    toml, index, key, png, plug = current()
    p404 = (ROOT / "404.html").read_text()
    base = rules(toml, index, key, png, plug)
    if base:
        print("self-test needs a clean tree first:", *base, sep="\n  ")
        return 1
    mutants = {
        "build command without the gate": (toml.replace(' && python3 scripts/check_deploy.py', ''), index, key, png, plug),
        "IndexNow plugin unwired": (toml.replace('package = "/netlify/plugins/indexnow"', 'package = "x"'), index, key, png, plug),
        "retired plugin back": (toml + '\n[[plugins]]\n  package = "netlify-plugin-submit-sitemap"\n', index, key, png, plug),
        "/scripts/* served": (toml.replace('from = "/scripts/*"', 'from = "/scriptz/*"'), index, key, png, plug),
        "/netlify/* not forced": (toml.replace('force = true\n\n[[redirects]]\n  from = "/netlify/*"\n  to = "/404"\n  status = 404\n  force = true',
                                               'force = true\n\n[[redirects]]\n  from = "/netlify/*"\n  to = "/404"\n  status = 404\n  force = false'), index, key, png, plug),
        "bad key": (toml, index, "not a key!", png, plug),
        "wrong og width": (toml, index.replace('og:image:width" content="1200"', 'og:image:width" content="1201"'), key, png, plug),
        "plugin exports a helper": (toml, index, key, png, plug.replace("  async onSuccess", "  buildPayload,\n  async onSuccess")),
        "og type missing": (toml, index.replace('<meta property="og:image:type" content="image/png">', ''), key, png, plug),
        "Google Fonts back": (toml, index.replace('<link rel="preconnect" href="https://www.googletagmanager.com">',
            '<link rel="preconnect" href="https://www.googletagmanager.com">\n<link href="https://fonts.googleapis.com/css2?family=Barlow" rel="stylesheet">'), key, png, plug),
        "a face without unicode-range": (toml, re.sub(r"unicode-range:[^;]*;", "", index, count=1), key, png, plug),
        "a weight dropped": (toml, re.sub(r"@font-face\s*\{[^}]*font-weight: 600;[^}]*\}", "", index), key, png, plug),
        "font file missing": (toml, index.replace("barlow-latin-400-normal.woff2", "barlow-latin-450-normal.woff2"), key, png, plug),
        "fonts not cached": (toml.replace("immutable", ""), index, key, png, plug),
        "font swap removed": (toml, index.replace("font-display: swap;", "font-display: block;", 1), key, png, plug),
        "security headers block gone": (toml.replace('for = "/*"', 'for = "/x/*"'), index, key, png, plug),
        "nosniff dropped": (toml.replace('X-Content-Type-Options = "nosniff"', ''), index, key, png, plug),
        "framing allowed": (toml.replace('X-Frame-Options = "SAMEORIGIN"', 'X-Frame-Options = "ALLOWALL"'), index, key, png, plug),
        "geolocation allowed": (toml.replace("geolocation=(), ", ""), index, key, png, plug),
        "CSP missing": (re.sub(r'\n\s*Content-Security-Policy = "[^"]*"', '', toml), index, key, png, plug),
        "CSP report-only": (toml.replace("Content-Security-Policy =", "Content-Security-Policy-Report-Only ="), index, key, png, plug),
        "CSP unsafe-inline": (toml.replace("style-src ", "style-src 'unsafe-inline' "), index, key, png, plug),
        "CSP script wildcard": (toml.replace("script-src ", "script-src * "), index, key, png, plug),
        "CSP form-action to anywhere": (toml.replace("form-action 'self' https://formspree.io", "form-action https:"), index, key, png, plug),
        "CSP frame-ancestors loosened": (toml.replace("frame-ancestors 'self'", "frame-ancestors *"), index, key, png, plug),
        "inline script edited (stale hash)": (toml, index.replace("toggle.checked = false;", "toggle.checked = !1;", 1), key, png, plug),
        "new inline script without hash": (toml, index.replace("</body>", "<script>alert(1)</script>\n</body>"), key, png, plug),
        "inline style edited (stale hash)": (toml, index, key, png, plug, p404.replace("</style>", "a{color:red}</style>", 1)),
        "style attribute": (toml, index.replace("<main", '<main style="color:red"', 1), key, png, plug),
        "onclick handler": (toml, index.replace("<main", '<main onclick="x()"', 1), key, png, plug),
        "javascript: link": (toml, index.replace("</body>", '<a href="javascript:void(0)">x</a>\n</body>'), key, png, plug),
        "third-party script": (toml, index.replace("</body>", '<script src="https://cdn.example.com/x.js"></script>\n</body>'), key, png, plug),
        "form posts elsewhere": (toml, index.replace("https://formspree.io/f/xgorwrnb", "https://example.com/f"), key, png, plug),
        "404 page missing": (toml, index, key, png, plug, ""),
        "404 indexable": (toml, index, key, png, plug, p404.replace('<meta name="robots" content="noindex">', '')),
        "404 no link home": (toml, index, key, png, plug, p404.replace('href="/"', 'href="/x"')),
        "404 loads Google Fonts": (toml, index, key, png, plug, p404.replace("</head>", '<link href="https://fonts.googleapis.com/css2?family=Barlow" rel="stylesheet">\n</head>')),
        "404 font file missing": (toml, index, key, png, plug, p404.replace("barlow-latin-400-normal", "barlow-latin-450-normal")),
        "404 has a canonical": (toml, index, key, png, plug, p404.replace("</head>", '<link rel="canonical" href="https://kevinsmurdock.com/404">\n</head>')),
    }
    ico, touch = ((ROOT / n).read_bytes() for n in ICON_FILES)
    icon_mutants = {
        "favicon.ico missing": (b"", touch),
        "favicon.ico without 48 px": (ico[:4] + struct.pack("<H", 2) + ico[6:], touch),
        "apple-touch-icon missing": (ico, b""),
        "apple-touch-icon wrong size": (ico, touch[:16] + struct.pack(">II", 152, 152) + touch[24:]),
    }
    for name, pair in icon_mutants.items():
        mutants[name] = (toml, index, key, png, plug, None, pair)
    mutants["index without apple-touch-icon link"] = (toml, index.replace(ICON_LINKS[2], ""), key, png, plug)
    mutants["index without .ico link"] = (toml, index.replace(ICON_LINKS[0], ""), key, png, plug)
    mutants["404 without icon links"] = (toml, index, key, png, plug, p404.replace(ICON_LINKS[0], "").replace(ICON_LINKS[2], ""))
    dc = "  .dark-card a { color: var(--gold-on-navy); text-underline-offset: 0.15em; }\n"
    tap = "display: inline-flex; align-items: center; min-height: 44px; "
    mutants["dark-card links back to browser blue"] = (toml, index.replace(dc, ""), key, png, plug)
    mutants["dark-card links dark on navy"] = (toml, index.replace(dc, dc.replace("--gold-on-navy", "--gold-text")), key, png, plug)
    mutants["dark-card link colour not a token"] = (toml, index.replace(dc, dc.replace("--gold-on-navy", "--nope")), key, png, plug)
    mutants["new bare link on a navy surface"] = (toml, index.replace('<p class="intro">Two visits',
        '<p class="intro"><a href="#bio">x</a> Two visits', 1), key, png, plug)
    mutants["footer links back to 20 px"] = (toml, index.replace(tap, ""), key, png, plug)
    mutants["footer links 40 px"] = (toml, index.replace("min-height: 44px; text-underline", "min-height: 40px; text-underline"), key, png, plug)
    red = 0
    for name, args in mutants.items():
        got = rules(*args)
        print(("RED   " if got else "GREEN ") + name)
        red += bool(got)
    with tempfile.TemporaryDirectory() as d:
        broken = Path(d) / "index.js"
        src = (ROOT / "netlify/plugins/indexnow/index.js").read_text()
        broken.write_text(src.replace('process.env.CONTEXT !== "production"', 'false'))
        got = plugin_test(broken)
        print(("RED   " if got else "GREEN ") + "plugin pings deploy previews")
        red += bool(got)
    total = len(mutants) + 1
    print(f"self-test: {red}/{total} mutations red")
    return 0 if red == total else 1


def main() -> int:
    if "--self-test" in sys.argv:
        return self_test()
    if "--print-csp" in sys.argv:
        print(f'    Content-Security-Policy = "{expected_csp((ROOT / "index.html").read_text(), (ROOT / "404.html").read_text())}"')
        return 0
    errs = rules(*current()) + plugin_test()
    if errs:
        print("DEPLOY CONFIG GATE FAILED", *errs, sep="\n  ")
        return 1
    print("PASSED deploy config gate (build command, IndexNow, tooling 404s, key, og:image size, self-hosted fonts, security headers, CSP, 404 page, icons)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
