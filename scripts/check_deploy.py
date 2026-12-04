#!/usr/bin/env python3
"""Deploy-config gate for kevinsmurdock.com (runs in the Netlify build after validate_site.py).

Checks: the build command runs both gates; the IndexNow plugin is wired and the
retired sitemap-ping plugin is gone; build tooling (/scripts/*, /netlify/*) is
never served; the IndexNow key file is valid; og:image declares its real size;
the IndexNow plugin behaves (scripts/indexnow_test.js); and fonts are
self-hosted (no Google Fonts origin, every face present, ranged and cached).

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


def rules(toml: str, index: str, key: str, png: bytes, plugin_src: str) -> list[str]:
    errs: list[str] = []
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
    }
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
    errs = rules(*current()) + plugin_test()
    if errs:
        print("DEPLOY CONFIG GATE FAILED", *errs, sep="\n  ")
        return 1
    print("PASSED deploy config gate (build command, IndexNow, tooling 404s, key, og:image size, self-hosted fonts)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
