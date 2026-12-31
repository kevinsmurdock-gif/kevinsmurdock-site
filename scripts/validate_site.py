#!/usr/bin/env python3
"""Local gate for the kevinsmurdock.com homepage refresh.

Run from the repository root:

    python3 scripts/validate_site.py
"""

from __future__ import annotations

import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "index.html"
SITEMAP = ROOT / "sitemap.xml"
ROBOTS = ROOT / "robots.txt"
OG = ROOT / "og-image.png"

ATTORNEY = (
    "Kevin agreed to this resolution solely to avoid the significant cost, "
    "time, and uncertainty of a lengthy trial. The Consent Judgment does not "
    "include any finding or admission of wrongdoing on Kevin's part. Kevin has "
    "consistently maintained that he did nothing improper and remains proud of "
    "the services his medical laboratory provided for residents throughout "
    "Greenville County and beyond."
)

REQUIRED_SNIPPETS = [
    ATTORNEY,
    "Attorney Statement",
    "The Citadel Class of 1992",
    "Premier Medical Laboratory Services",
    "first private commercial testing facility in South Carolina",
    "The Citadel Today",
    "WIS-TV",
    "Diversified Medical Healthcare",
    "founded in 2011",
    "$51 million",
    "185 new jobs",
    "315 Tanner Price Way",
    "6000 Pelham Road",
    "expected to be completed by 2025",
    "toured Premier Medical Laboratories",
    "senior staff of Sen. Tim Scott",
    "From leading research and innovation to generously donating PPE",
    "Our mission is to positively impact patient lives",
    "100,000 tests per day",
    "98% of results",
    "Vessel Medical announced donations of N95 masks",
    "CPT Medical, Vessel Medical, and OnGen",
    "The Post and Courier",
    "SCBIO Foundation",
    "There has been media coverage about legal matters.",
    "https://formspree.io/f/xgorwrnb",
    "https://www.googletagmanager.com/gtag/js?id=AW-18090292877",
    "gtag('config', 'AW-18090292877');",
    "https://www.linkedin.com/in/kevin-murdock-7a64a229/",
    "https://www.crunchbase.com/person/kevin-murdock-aa5f",
    "https://firstinandpunished.com",
    "https://firstinbook.com",
    "id=\"video\"",
    "Updated November 10, 2026",
    "What is Kevin Murdock known for in Greenville, SC?",
    "What did Premier Medical Laboratory Services do during COVID-19?",
    "https://www.wyff4.com/article/upstate-commercial-lab-becomes-first-in-sc-to-test-for-covid-19-testing/31917255",
    "https://governor.sc.gov/news/2022-02/diversified-medical-healthcare-expanding-operations-greenville-county",
    "https://scbiz.com/greenville-lab-validated-for-covid-19-tests/",
    "announced an expansion in Greenville County",
    "https://www.postandcourier.com/greenville/business/greenville-medical-firm-adds-185-jobs-invests-51m-in-expansion/article_5feb28e8-93e0-11ec-9080-2bc7f038245e.html",
    "https://scbiz.com/diversified-medical-healthcare-to-invest-51-million-add-185-jobs/",
    "https://www.wyff4.com/article/greenville-county-lab-among-largest-in-country-testing-for-covid-19-variants-strains/36178979",
    "https://scbiz.com/coping-with-covid-cpt-medical/",
    "https://scbiz.com/greenville-companies-partner-to-patch-a-hole-in-covid-19-supply-chain/",
    "https://www.prnewswire.com/news-releases/first-commercial-laboratory-in-south-carolina-validated-for-covid-19-testing-301028937.html",
    "PRNewswire (company press release)",
    "https://www.genomeweb.com/pcr/premier-medical-laboratory-services-exclusively-offer-patia-type-2-diabetes-risk-test-us",
    "exclusive U.S. provider of the PATIA DiabetesPredict test",
    "The company reported more than",
    "https://www.prnewswire.com/news-releases/one-year-since-fda-validation-of-south-carolinas-first-covid-19-testing-laboratory-301254210.html",
    "https://www.prnewswire.com/news-releases/senator-tim-scotts-senior-staff-visits-scs-first-covid-19-testing-lab-at-one-year-mark-301265250.html",
    "https://scbiz.com/greenville-lab-honored-for-nations-highest-covid-19-testing-capacity/",
    "https://www.prnewswire.com/news-releases/us-senator-lindsey-graham-speaks-on-the-importance-of-variant-tracking-amid-increasing-spread-of-the-delta-variant-301315031.html",
    "https://www.postandcourier.com/greenville/politics/graham-calls-for-hearings-on-covid-questions-surrounding-wuhan-lab-during-greenville-visit/article_6a07b858-c7be-11eb-88dc-b74da1ccd884.html",
    "held a press availability there",
    "Kevin Murdock, CEO, appeared with him",
    "https://greenvillejournal.com/branded-content/sen-tim-scotts-staff-visits-greenville-sc-medical-lab/",
    "sponsored/branded content",
    "introduced them to the company",
]

FORBIDDEN = [
    "RepOS",
    "Precision DX",
    "TruView",
    "youtu.be",
    "youtube.com",
    "img.youtube.com",
    "story.mp4",
    "noindex",
    "no spin",
    "Plain facts",
    # Retired GA4 property: its gtag loader answers 404 on every page view (Kevin PR SEO,
    # 2026-12-03). The new GA4 id (K57) goes in beside the AW config when Kevin sends it.
    "G-H3GVQ6M8LM",
]

ROBOTS_EXPECTED = "User-agent: *\nAllow: /\n\nSitemap: https://kevinsmurdock.com/sitemap.xml\n"

DESCRIPTION = (
    "Kevin S. Murdock, Citadel Class of 1992, founded Premier Medical "
    "Laboratory Services, SC's first private commercial COVID-19 testing lab."
)

LLMS = ROOT / "llms.txt"

SOURCE_URLS = [
    "https://today.citadel.edu/upstate-commercial-lab-becomes-first-in-sc-to-test-for-covid-19/",
    "https://www.wyff4.com/article/upstate-commercial-lab-becomes-first-in-sc-to-test-for-covid-19-testing/31917255",
    "https://www.wistv.com/2020/04/16/sc-lab-providing-free-covid-testing-all-first-responders/",
    "https://governor.sc.gov/news/2022-02/diversified-medical-healthcare-expanding-operations-greenville-county",
    "https://scbiz.com/greenville-lab-validated-for-covid-19-tests/",
    "https://www.postandcourier.com/greenville/business/greenville-medical-firm-adds-185-jobs-invests-51m-in-expansion/article_5feb28e8-93e0-11ec-9080-2bc7f038245e.html",
    "https://scbiz.com/diversified-medical-healthcare-to-invest-51-million-add-185-jobs/",
    "https://www.wyff4.com/article/greenville-county-lab-among-largest-in-country-testing-for-covid-19-variants-strains/36178979",
    "https://scbiz.com/coping-with-covid-cpt-medical/",
    "https://scbiz.com/greenville-companies-partner-to-patch-a-hole-in-covid-19-supply-chain/",
    "https://www.prnewswire.com/news-releases/first-commercial-laboratory-in-south-carolina-validated-for-covid-19-testing-301028937.html",
    "https://www.genomeweb.com/pcr/premier-medical-laboratory-services-exclusively-offer-patia-type-2-diabetes-risk-test-us",
    "https://www.prnewswire.com/news-releases/one-year-since-fda-validation-of-south-carolinas-first-covid-19-testing-laboratory-301254210.html",
    "https://www.prnewswire.com/news-releases/senator-tim-scotts-senior-staff-visits-scs-first-covid-19-testing-lab-at-one-year-mark-301265250.html",
    "https://scbiz.com/greenville-lab-honored-for-nations-highest-covid-19-testing-capacity/",
    "https://www.prnewswire.com/news-releases/us-senator-lindsey-graham-speaks-on-the-importance-of-variant-tracking-amid-increasing-spread-of-the-delta-variant-301315031.html",
    "https://www.postandcourier.com/greenville/politics/graham-calls-for-hearings-on-covid-questions-surrounding-wuhan-lab-during-greenville-visit/article_6a07b858-c7be-11eb-88dc-b74da1ccd884.html",
    "https://greenvillejournal.com/branded-content/sen-tim-scotts-staff-visits-greenville-sc-medical-lab/",
]

FAQ_REQUIRED = [
    "Who is Kevin S. Murdock?",
    "What is Kevin Murdock known for in Greenville, SC?",
    "What did Premier Medical Laboratory Services do during COVID-19?",
]

ABOUT = ROOT / "about" / "index.html"
FAQ = ROOT / "faq" / "index.html"
PRESS = ROOT / "press" / "index.html"

# New /about/ and /faq/ pages stay on the Dec 20, 2026 Option A facts only.
SUBPAGE_FORBIDDEN = [
    "Premier Medical Laboratory Services",
    "COVID",
    "COVID-19",
    "COVID testing",
    "FDA",
    "Diversified Medical Healthcare",
    "DMH",
    "CPT Medical",
    "Vessel Medical",
    "OnGen",
    "Consent Judgment",
    "attorney",
    "Attorney",
    "indictment",
    "lawsuit",
    "bankruptcy",
    "/press/",
    "/css/site.css",
    "fonts.googleapis.com",
    "fonts.gstatic.com",
]

ABOUT_REQUIRED = [
    "Kevin S. Murdock",
    "Kevin Murdock",
    "Kevin Scott Murdock",
    "healthcare entrepreneur",
    "Greenville, South Carolina",
    "The Citadel",
    "Class of 1992",
    "Kevin S. Murdock of Greenville, South Carolina (The Citadel, Class of 1992) is not the Miami-based Kevin Murdock associated with Growth &amp; Exit Partners, Stanford, or McKinsey.",
    "https://kevinsmurdock.com/",
    "https://www.googletagmanager.com/gtag/js?id=AW-18090292877",
    "gtag('config', 'AW-18090292877');",
]

FAQ_PAGE_REQUIRED = [
    "Who is Kevin S. Murdock?",
    "Where is Kevin S. Murdock based?",
    "Where did Kevin S. Murdock study?",
    "Is this the same person as the Miami-based Kevin Murdock?",
    "What is the official website for Kevin S. Murdock?",
    "How can I contact Kevin S. Murdock?",
    "Kevin S. Murdock of Greenville, South Carolina (The Citadel, Class of 1992) is not the Miami-based Kevin Murdock associated with Growth &amp; Exit Partners, Stanford, or McKinsey.",
    "https://kevinsmurdock.com/",
    "https://www.googletagmanager.com/gtag/js?id=AW-18090292877",
    "gtag('config', 'AW-18090292877');",
]

CLEAN_PERSON_DESCRIPTION = (
    "Kevin S. Murdock is a healthcare entrepreneur based in Greenville, "
    "South Carolina, and a member of The Citadel, Class of 1992."
)


def lin(channel: float) -> float:
    c = channel / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def contrast(a: str, b: str) -> float:
    def lum(h: str) -> float:
        h = h.lstrip("#")
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)

    lighter, darker = sorted((lum(a), lum(b)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


class Parser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: list[str] = []
        self.hrefs: list[str] = []
        self.metas: list[tuple[str, str, str]] = []
        self.links: list[tuple[str, str]] = []
        self.title_parts: list[str] = []
        self.in_title = False
        self.scripts: list[tuple[str, str]] = []
        self.in_json = False
        self.json_parts: list[str] = []
        self.headings: list[tuple[int, str]] = []
        self.heading_level = 0
        self.heading_parts: list[str] = []
        self.hidden_depth = 0
        self.tag_stack: list[tuple[str, bool]] = []
        self.has_main = False
        self.has_header = False
        self.has_footer = False
        self.has_nav = False
        self.labels: set[str] = set()
        self.control_ids: set[str] = set()
        self.images: list[tuple[str, str | None]] = []
        self.skip = False
        self.h1_count = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        ad = {k: (v or "") for k, v in attrs}
        hidden = "hidden" in ad or self.hidden_depth > 0
        self.tag_stack.append((tag, "hidden" in ad))
        if "hidden" in ad:
            self.hidden_depth += 1
        if tag == "main":
            self.has_main = True
        elif tag == "header":
            self.has_header = True
        elif tag == "footer":
            self.has_footer = True
        elif tag == "nav":
            self.has_nav = True
        if "id" in ad:
            self.ids.append(ad["id"])
        if tag == "a" and "href" in ad:
            self.hrefs.append(ad["href"])
            if ad["href"] == "#main" and "skip" in ad.get("class", ""):
                self.skip = True
        if tag == "meta":
            self.metas.append((ad.get("name", ""), ad.get("property", ""), ad.get("content", "")))
        if tag == "link":
            self.links.append((ad.get("rel", ""), ad.get("href", "")))
        if tag == "title":
            self.in_title = True
        if tag == "script" and ad.get("type") == "application/ld+json":
            self.in_json = True
            self.json_parts = []
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"} and not hidden:
            self.heading_level = int(tag[1])
            self.heading_parts = []
            if tag == "h1":
                self.h1_count += 1
        if tag == "label" and "for" in ad:
            self.labels.add(ad["for"])
        if tag in {"input", "textarea", "select"} and "id" in ad:
            self.control_ids.add(ad["id"])
        if tag == "img":
            self.images.append((ad.get("src", ""), ad.get("alt")))

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self.in_title = False
        if tag == "script" and self.in_json:
            self.scripts.append(("application/ld+json", "".join(self.json_parts)))
            self.in_json = False
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"} and self.heading_level:
            self.headings.append((self.heading_level, "".join(self.heading_parts).strip()))
            self.heading_level = 0
        if self.tag_stack:
            opened, started_hidden = self.tag_stack.pop()
            if started_hidden and self.hidden_depth:
                self.hidden_depth -= 1
            if opened != tag and self.tag_stack:
                # Parser can see implied closures; keep the hidden counter honest.
                pass

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_parts.append(data)
        if self.in_json:
            self.json_parts.append(data)
        if self.heading_level:
            self.heading_parts.append(data)


def meta(parser: Parser, *, name: str = "", prop: str = "") -> str:
    for n, p, content in parser.metas:
        if name and n == name:
            return content
        if prop and p == prop:
            return content
    return ""


# Google reads schema.org dateModified as an ISO 8601 date-time and flags a bare
# date ("2026-11-10") as an invalid datetime in Search Console (Kevin PR SEO,
# 2026-12-17). Each page states noon Eastern of its real edit day, with the zone,
# and the day must equal that page's sitemap <lastmod>.
DATETIME_ZONED = re.compile(r"^(\d{4}-\d{2}-\d{2})T\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2})$")


def check_date_modified(value, day: str, label: str, check) -> None:
    m = DATETIME_ZONED.match(value) if isinstance(value, str) else None
    check(m is not None, f"{label} schema dateModified {value!r} is not a full date-time with a time zone")
    check(bool(m) and m.group(1) == day, f"{label} schema dateModified {value!r} is not the real edit date {day}")


def visible_text(html_fragment: str) -> str:
    text = re.sub(r"<[^>]+>", "", html_fragment)
    text = text.replace("&amp;", "&").replace("&rsquo;", "’").replace("&mdash;", "—").replace("&middot;", "·")
    return re.sub(r"\s+", " ", text).strip()


def validate_subpage(path: Path, canonical: str, expected_title: str, required: list[str], failures: list[str], *, expect_faq: bool, crumb_name: str) -> None:
    def check(ok: bool, message: str) -> None:
        if not ok:
            failures.append(message)

    html = path.read_text(encoding="utf-8")
    label = str(path.relative_to(ROOT))
    for snippet in required:
        check(snippet in html, f"{label} missing required text: {snippet[:80]}")
    lowered = html.lower()
    for bad in SUBPAGE_FORBIDDEN:
        check(bad.lower() not in lowered, f"{label} contains forbidden string: {bad}")
    check("css/site.css" not in html, f"{label} must use inline hashed styles, not /css/site.css")
    parser = Parser()
    parser.feed(html)
    title = "".join(parser.title_parts).strip()
    check(title == expected_title, f"{label} unexpected title: {title}")
    check(parser.h1_count == 1, f"{label} expected one visible h1, found {parser.h1_count}")
    check(parser.has_main and parser.has_header and parser.has_footer and parser.has_nav, f"{label} missing landmark")
    check(parser.skip, f"{label} skip link missing")
    description = meta(parser, name="description")
    check(50 <= len(description) <= 160, f"{label} description length {len(description)}")
    check(meta(parser, prop="og:description") == description, f"{label} og:description mismatch")
    check(meta(parser, name="twitter:description") == description, f"{label} twitter:description mismatch")
    page_canonical = next((href for rel, href in parser.links if rel == "canonical"), "")
    check(page_canonical == canonical, f"{label} canonical {page_canonical}")
    check(meta(parser, prop="og:url") == canonical, f"{label} og:url mismatch")
    check(meta(parser, prop="og:title") == title, f"{label} og:title mismatch")
    check(meta(parser, name="twitter:title") == title, f"{label} twitter:title mismatch")
    check(meta(parser, name="robots") == "index, follow", f"{label} robots meta is not index, follow")
    check("/about/" in parser.hrefs, f"{label} nav missing /about/")
    check("/faq/" in parser.hrefs, f"{label} nav missing /faq/")
    check("/#press" in parser.hrefs, f"{label} Press nav should point to the homepage press section")
    ids = set(parser.ids)
    for href in parser.hrefs:
        if href.startswith("#") and href != "#":
            check(href[1:] in ids, f"{label} broken in-page link {href}")
    previous = 0
    for level, text in parser.headings:
        check(level <= previous + 1, f"{label} heading level skips to h{level}: {text}")
        previous = level
    check(len(parser.scripts) == 1, f"{label} expected one JSON-LD script")
    try:
        data = json.loads(parser.scripts[0][1]) if parser.scripts else {}
    except json.JSONDecodeError as exc:
        failures.append(f"{label} JSON-LD did not parse: {exc}")
        data = {}
    dumped = json.dumps(data)
    for bad in SUBPAGE_FORBIDDEN:
        check(bad.lower() not in dumped.lower(), f"{label} JSON-LD contains forbidden string: {bad}")
    graph = data.get("@graph", [])
    person = next((node for node in graph if node.get("@type") == "Person"), None)
    page = next((node for node in graph if node.get("@type") == "WebPage"), None)
    website = next((node for node in graph if node.get("@type") == "WebSite"), None)
    check(person is not None, f"{label} Person node missing")
    check(page is not None, f"{label} WebPage node missing")
    check(website is not None, f"{label} WebSite node missing")
    if person:
        check(person.get("name") == "Kevin S. Murdock", f"{label} schema name mismatch")
        check(person.get("alternateName") == ["Kevin Murdock", "Kevin Scott Murdock"], f"{label} schema alternateName mismatch")
        check(person.get("jobTitle") == "Healthcare Entrepreneur", f"{label} schema jobTitle mismatch")
        check(person.get("description") == CLEAN_PERSON_DESCRIPTION, f"{label} schema description mismatch")
        check(person.get("alumniOf", {}).get("name") == "The Citadel", f"{label} schema alumni mismatch")
        check("Greenville" in person.get("homeLocation", {}).get("name", ""), f"{label} schema location mismatch")
        check("sameAs" not in person, f"{label} schema sameAs is outside the approved clean facts")
    # BreadcrumbList (2026-12-30): one trail, Home > this page, linked from the WebPage, so a
    # search result can show "kevinsmurdock.com > About" instead of a bare URL. Nothing visible.
    crumbs = [node for node in graph if node.get("@type") == "BreadcrumbList"]
    check(len(crumbs) == 1, f"{label} expected one BreadcrumbList, found {len(crumbs)}")
    if len(crumbs) == 1:
        trail = crumbs[0].get("itemListElement") or []
        check([item.get("position") for item in trail] == [1, 2], f"{label} breadcrumb positions are not 1, 2")
        check([item.get("@type") for item in trail] == ["ListItem", "ListItem"], f"{label} breadcrumb items are not ListItem")
        if len(trail) == 2:
            check(trail[0].get("name") == "Home" and trail[0].get("item") == "https://kevinsmurdock.com/", f"{label} breadcrumb does not start at Home")
            check(trail[1].get("item") == canonical, f"{label} breadcrumb does not end at the page itself")
            check(trail[1].get("name") == crumb_name, f"{label} breadcrumb name {trail[1].get('name')!r} is not {crumb_name!r}")
            check(f">{crumb_name}</a>" in html, f"{label} breadcrumb name {crumb_name!r} is not the page's nav link text")
        check(crumbs[0].get("@id") == canonical + "#breadcrumb", f"{label} breadcrumb @id mismatch")
        check((page or {}).get("breadcrumb", {}).get("@id") == canonical + "#breadcrumb", f"{label} WebPage does not point to its breadcrumb")
    if page:
        check(page.get("url") == canonical, f"{label} WebPage url mismatch")
        check_date_modified(page.get("dateModified"), "2026-12-20", label, check)
        check(page.get("description") == description, f"{label} WebPage description mismatch")
    if expect_faq:
        faq_page = next((node for node in graph if node.get("@type") == "FAQPage"), None)
        check(faq_page is not None, f"{label} FAQPage node missing")
        faq_section = re.search(r'<section id="faq".*?</section>', html, flags=re.S)
        check(faq_section is not None, f"{label} visible FAQ section missing")
        visible: list[tuple[str, str]] = []
        if faq_section:
            pairs = re.findall(r"<h3>(.*?)</h3>\s*<p>(.*?)</p>", faq_section.group(0), flags=re.S)
            for question, answer in pairs:
                visible.append((visible_text(question), visible_text(answer)))
        schema_qs = (faq_page or {}).get("mainEntity") or []
        check(len(schema_qs) == len(visible), f"{label} FAQPage has {len(schema_qs)} questions, page has {len(visible)}")
        for schema_q, visible_pair in zip(schema_qs, visible):
            name = schema_q.get("name", "")
            answer = (schema_q.get("acceptedAnswer") or {}).get("text", "")
            check(name == visible_pair[0], f"{label} FAQ schema question mismatch: {name!r} != {visible_pair[0]!r}")
            check(answer == visible_pair[1], f"{label} FAQ schema answer mismatch for {name}")
    else:
        check(all(node.get("@type") != "FAQPage" for node in graph), f"{label} should not carry FAQPage schema")
        check(all(node.get("@type") != "NewsArticle" for node in graph), f"{label} should not carry NewsArticle schema")


def main() -> int:
    failures: list[str] = []

    def check(ok: bool, message: str) -> None:
        if not ok:
            failures.append(message)

    html = INDEX.read_text(encoding="utf-8")
    check(not (ROOT / "kevin_context.md").exists(), "kevin_context.md must not be published from this repo")
    for snippet in REQUIRED_SNIPPETS:
        check(snippet in html, f"missing required text: {snippet[:80]}")
    check(html.count(ATTORNEY) == 1, "attorney statement must appear exactly once")
    for bad in FORBIDDEN:
        check(bad not in html, f"forbidden string present: {bad}")
    # The dead YouTube id may remain only inside an HTML comment.
    outside_comments = re.sub(r"<!--.*?-->", "", html, flags=re.S)
    check("hVFLJjfg_ls" not in outside_comments, "dead YouTube id remains outside an HTML comment")
    check("hVFLJjfg_ls" in html, "investigation comment should retain the dead YouTube id")

    parser = Parser()
    parser.feed(html)
    title = "".join(parser.title_parts).strip()
    check(title == "Kevin S. Murdock | Healthcare Entrepreneur | Greenville, SC", f"unexpected title: {title}")
    check(parser.h1_count == 1, f"expected one visible h1, found {parser.h1_count}")
    check(any(level == 1 and "Kevin S." in text and "Murdock" in text for level, text in parser.headings), "h1 is not the name")
    check(parser.has_main and parser.has_header and parser.has_footer and parser.has_nav, "missing landmark: header, nav, main, or footer")
    check(parser.skip, "skip link missing")
    check("video" in parser.ids, "#video anchor missing")
    check(meta(parser, name="description") == DESCRIPTION, "meta description mismatch")
    check(meta(parser, prop="og:description") == DESCRIPTION, "og:description mismatch")
    check(meta(parser, name="twitter:description") == DESCRIPTION, "twitter:description mismatch")
    check(50 <= len(DESCRIPTION) <= 160, f"description length {len(DESCRIPTION)}")
    canonical = next((href for rel, href in parser.links if rel == "canonical"), "")
    check(canonical == "https://kevinsmurdock.com/", f"canonical {canonical}")
    check(meta(parser, prop="og:url") == "https://kevinsmurdock.com/", "og:url mismatch")
    check(meta(parser, prop="og:title") == title, "og:title mismatch")
    check(meta(parser, name="twitter:title") == title, "twitter:title mismatch")
    check(meta(parser, prop="og:image") == "https://kevinsmurdock.com/og-image.png", "og:image is not the local card")
    check(meta(parser, name="twitter:image") == "https://kevinsmurdock.com/og-image.png", "twitter:image mismatch")
    check(meta(parser, name="robots") == "index, follow", "robots meta is not index, follow")
    check("noindex" not in meta(parser, name="robots").lower(), "noindex present")

    ids = set(parser.ids)
    for href in parser.hrefs:
        if href.startswith("#") and href != "#":
            check(href[1:] in ids, f"broken in-page link {href}")
    check(all(alt is not None and alt.strip() for src, alt in parser.images), "image missing alt")
    needed_controls = {"name", "email", "subject", "message"}
    check(needed_controls <= parser.control_ids, f"form controls missing: {needed_controls - parser.control_ids}")
    check(needed_controls <= parser.labels, f"form labels missing: {needed_controls - parser.labels}")

    previous = 0
    for level, text in parser.headings:
        check(level <= previous + 1, f"heading level skips to h{level}: {text}")
        previous = level

    check(len(parser.scripts) == 1, "expected one JSON-LD script")
    try:
        data = json.loads(parser.scripts[0][1])
    except json.JSONDecodeError as exc:
        failures.append(f"JSON-LD did not parse: {exc}")
        data = {}
    graph = data.get("@graph", [])
    person = next((node for node in graph if node.get("@type") == "Person"), None)
    page = next((node for node in graph if node.get("@type") == "ProfilePage"), None)
    website = next((node for node in graph if node.get("@type") == "WebSite"), None)
    check(person is not None, "Person node missing")
    check(page is not None, "ProfilePage node missing")
    check(website is not None, "WebSite node missing")
    if person:
        check(person.get("name") == "Kevin S. Murdock", "schema name mismatch")
        check(person.get("jobTitle") == "Healthcare Entrepreneur", "schema jobTitle mismatch")
        check(person.get("worksFor") is None, "schema worksFor must match the page, which names no current employer")
        check("image" not in person, "schema image is not backed by an approved portrait")
        check(person.get("description") == DESCRIPTION, "schema description mismatch")
        check(person.get("alumniOf", {}).get("name") == "The Citadel", "schema alumni mismatch")
        check("Greenville" in person.get("homeLocation", {}).get("name", ""), "schema location mismatch")
        same = person.get("sameAs", [])
        check("https://www.linkedin.com/in/kevin-murdock-7a64a229/" in same, "LinkedIn missing from sameAs")
        check("https://www.crunchbase.com/person/kevin-murdock-aa5f" in same, "Crunchbase missing from sameAs")
        check("https://firstinandpunished.com" in same, "firstinandpunished.com missing from sameAs")
        check("https://kevinsmurdock.com" not in same and "https://kevinsmurdock.com/" not in same, "canonical URL should not also be sameAs")
        check(all(not str(url).lower().endswith("rep-os.ai") for url in same), "RepOS URL in sameAs")
    if page:
        check_date_modified(page.get("dateModified"), "2026-11-10", "index.html", check)
        check(page.get("description") == DESCRIPTION, "ProfilePage description mismatch")

    faq_page = next((node for node in graph if node.get("@type") == "FAQPage"), None)
    check(faq_page is not None, "FAQPage node missing")
    if person:
        subject = person.get("subjectOf") or []
        if not isinstance(subject, list):
            subject = [subject]
        subject_ids = {
            item.get("@id") if isinstance(item, dict) else str(item)
            for item in subject
        }
        articles = [node for node in graph if node.get("@type") == "NewsArticle"]
        article_urls = {node.get("url") for node in articles}
        article_ids = {node.get("@id") for node in articles}
        for url in SOURCE_URLS:
            check(url in article_urls, f"NewsArticle missing for {url}")
        check(article_ids <= subject_ids, "Person subjectOf does not reference every NewsArticle")
        check(len(articles) >= 18, "expected at least eighteen NewsArticle nodes")
    if faq_page:
        faq_section = re.search(r'<section id="faq".*?</section>', html, flags=re.S)
        check(faq_section is not None, "visible FAQ section missing")
        visible: list[tuple[str, str]] = []
        if faq_section:
            pairs = re.findall(
                r"<h3>(.*?)</h3>\s*<p>(.*?)</p>",
                faq_section.group(0),
                flags=re.S,
            )
            for question, answer in pairs:
                q_text = re.sub(r"<[^>]+>", "", question)
                a_text = re.sub(r"<[^>]+>", "", answer)
                q_text = re.sub(r"\s+", " ", q_text).replace("&rsquo;", "’").replace("&amp;", "&").strip()
                a_text = re.sub(r"\s+", " ", a_text).replace("&rsquo;", "’").replace("&amp;", "&").strip()
                visible.append((q_text, a_text))
        schema_qs = faq_page.get("mainEntity") or []
        check(len(schema_qs) == len(visible), f"FAQPage has {len(schema_qs)} questions, page has {len(visible)}")
        for required in FAQ_REQUIRED:
            check(any(question == required for question, _answer in visible), f"visible FAQ missing {required}")
        for schema_q, visible_pair in zip(schema_qs, visible):
            name = schema_q.get("name", "")
            answer = (schema_q.get("acceptedAnswer") or {}).get("text", "")
            check(name == visible_pair[0], f"FAQ schema question mismatch: {name!r} != {visible_pair[0]!r}")
            check(answer == visible_pair[1], f"FAQ schema answer mismatch for {name}")

    check(LLMS.exists(), "llms.txt missing")
    if LLMS.exists():
        llms = LLMS.read_text(encoding="utf-8")
        check("https://kevinsmurdock.com/" in llms, "llms.txt does not link the homepage")
        check("https://kevinsmurdock.com/#press" in llms, "llms.txt does not link the press section")
        check("https://kevinsmurdock.com/#faq" in llms, "llms.txt does not link the FAQ section")
        check("https://kevinsmurdock.com/about/" in llms, "llms.txt does not link /about/")
        check("https://kevinsmurdock.com/faq/" in llms, "llms.txt does not link /faq/")
        check("https://kevinsmurdock.com/press/" not in llms, "llms.txt must not publish /press/")
        for url in SOURCE_URLS:
            check(url in llms, f"llms.txt missing source {url}")
        check("The Citadel Class of 1992" in llms, "llms.txt missing Citadel Class of 1992")
        check("first private commercial testing facility in South Carolina" in llms, "llms.txt missing FDA-validation fact")
        check("announced expansion" in llms, "llms.txt should describe the 2022 investment as an announced expansion")
        check("company press release" in llms.lower(), "llms.txt should label the March 24, 2020 PR Newswire item as a company press release")
        for bad in ("indictment", "consent judgment", "lawsuit"):
            check(bad not in llms.lower(), f"llms.txt contains legal-matter wording: {bad}")

    css_vars = dict(re.findall(r"(--[a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{6})", html))
    pairs = [
        ("--text-on-navy", "--navy", 4.5),
        ("--muted-on-navy", "--navy", 4.5),
        ("--muted-on-navy", "--navy-2", 4.5),
        ("--text-on-navy", "--navy-2", 4.5),
        ("--gold-on-navy", "--navy", 4.5),
        ("--gold-on-navy", "--navy-2", 4.5),
        ("--ink", "--cream", 4.5),
        ("--muted", "--cream", 4.5),
        ("--muted", "--paper", 4.5),
        ("--gold-text", "--cream", 4.5),
        ("--gold-text", "--paper", 4.5),
        ("--navy", "--gold-on-navy", 4.5),
    ]
    for fg, bg, minimum in pairs:
        check(fg in css_vars and bg in css_vars, f"missing color variable {fg} or {bg}")
        if fg in css_vars and bg in css_vars:
            ratio = contrast(css_vars[fg], css_vars[bg])
            check(ratio >= minimum, f"contrast {fg} on {bg} is {ratio:.2f}, need {minimum}")
    for match in re.finditer(r"rgba\(\s*255\s*,\s*255\s*,\s*255\s*,\s*([0-9.]+)\s*\)", html):
        check(float(match.group(1)) >= 0.85, f"low-contrast white alpha {match.group(0)}")

    check(ROBOTS.read_text(encoding="utf-8") == ROBOTS_EXPECTED, "robots.txt changed")
    sitemap = SITEMAP.read_text(encoding="utf-8")
    check("<loc>https://kevinsmurdock.com/</loc>" in sitemap, "sitemap loc missing")
    check("<lastmod>2026-11-10</lastmod>" in sitemap, "sitemap lastmod is not the real content-change date")
    check("<changefreq>weekly</changefreq>" in sitemap, "sitemap changefreq changed")
    check("<priority>1.0</priority>" in sitemap, "sitemap priority changed")
    check("<loc>https://kevinsmurdock.com/about/</loc>" in sitemap, "sitemap missing /about/")
    check("<loc>https://kevinsmurdock.com/faq/</loc>" in sitemap, "sitemap missing /faq/")
    check("<loc>https://kevinsmurdock.com/press/</loc>" not in sitemap, "sitemap must not list /press/")
    check("<lastmod>2026-12-20</lastmod>" in sitemap, "sitemap lastmod for the new pages is not the real content-change date")
    check(sitemap.count("<loc>") == 3, "sitemap should list the homepage, /about/, and /faq/")
    check('href="/about/"' in html, "homepage About nav should point to /about/")
    check('href="/faq/"' in html, "homepage FAQ nav should point to /faq/")
    check('href="#press"' in html, "homepage Press nav should stay on the homepage press section")
    check(not PRESS.exists(), "/press/ must not be published in this change")
    check(ABOUT.exists(), "about/index.html missing")
    check(FAQ.exists(), "faq/index.html missing")
    if ABOUT.exists():
        validate_subpage(ABOUT, "https://kevinsmurdock.com/about/", "About Kevin S. Murdock | Greenville, South Carolina", ABOUT_REQUIRED, failures, expect_faq=False, crumb_name="About")
    if FAQ.exists():
        validate_subpage(FAQ, "https://kevinsmurdock.com/faq/", "FAQ | Kevin S. Murdock | Greenville, South Carolina", FAQ_PAGE_REQUIRED, failures, expect_faq=True, crumb_name="FAQ")
    check(OG.exists() and OG.read_bytes().startswith(b"\x89PNG"), "og-image.png missing or not a PNG")
    check(OG.stat().st_size < 400_000, "og image unexpectedly large")
    check((ROOT / "favicon.svg").exists(), "favicon missing")

    if failures:
        print(f"FAILED {len(failures)} check(s):")
        for item in failures:
            print(f"  - {item}")
        return 1
    print("PASSED local site gate")
    print(f"  description length: {len(DESCRIPTION)}")
    print(f"  visible headings: {len(parser.headings)}")
    print(f"  in-page anchors: {sum(1 for href in parser.hrefs if href.startswith('#'))}")
    print(f"  og image bytes: {OG.stat().st_size}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
