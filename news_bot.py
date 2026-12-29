#!/usr/bin/env python3
"""Information Technology — daily world news digest bot.

Fetches public RSS feeds from regions around the world (no API key needed),
deduplicates headlines, ranks important/surprising items with simple
keyword/source scoring, writes a Markdown + HTML digest grouped by region,
and optionally emails it via SMTP environment variables.

Secrets are read only from environment variables; never hard-code them.
"""
from __future__ import annotations

import argparse
import html
import os
import re
import smtplib
import sys
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

# Public RSS feeds grouped by region. Headlines + links only.
FEEDS: dict[str, list[tuple[str, str]]] = {
    "Global": [
        ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml"),
        ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
        ("DW English", "https://rss.dw.com/rdf/rss-en-all"),
        ("France 24", "https://www.france24.com/en/rss"),
    ],
    "Asia": [
        ("BBC Asia", "https://feeds.bbci.co.uk/news/world/asia/rss.xml"),
        ("The Hindu", "https://www.thehindu.com/news/national/feeder/default.rss"),
        ("Channel NewsAsia", "https://www.channelnewsasia.com/api/v1/rss-outbound-feed?_format=xml&category=6311"),
        ("Japan Times", "https://www.japantimes.co.jp/feed/"),
    ],
    "Europe": [
        ("BBC Europe", "https://feeds.bbci.co.uk/news/world/europe/rss.xml"),
        ("Euronews", "https://www.euronews.com/rss?format=mrss&level=theme&name=news"),
        ("The Guardian Europe", "https://www.theguardian.com/world/europe-news/rss"),
    ],
    "Americas": [
        ("BBC US & Canada", "https://feeds.bbci.co.uk/news/world/us_and_canada/rss.xml"),
        ("BBC Latin America", "https://feeds.bbci.co.uk/news/world/latin_america/rss.xml"),
        ("NPR News", "https://feeds.npr.org/1001/rss.xml"),
    ],
    "Africa": [
        ("BBC Africa", "https://feeds.bbci.co.uk/news/world/africa/rss.xml"),
        ("AllAfrica", "https://allafrica.com/tools/headlines/rdf/latest/headlines.rdf"),
    ],
    "Middle East": [
        ("BBC Middle East", "https://feeds.bbci.co.uk/news/world/middle_east/rss.xml"),
        ("Middle East Eye", "https://www.middleeasteye.net/rss"),
    ],
    "Oceania": [
        ("ABC Australia", "https://www.abc.net.au/news/feed/51120/rss.xml"),
        ("RNZ New Zealand", "https://www.rnz.co.nz/rss/national.xml"),
    ],
    "Science & Technology": [
        ("BBC Technology", "https://feeds.bbci.co.uk/news/technology/rss.xml"),
        ("BBC Science", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"),
        ("NASA Breaking News", "https://www.nasa.gov/rss/dyn/breaking_news.rss"),
    ],
}

IMPORTANT_KEYWORDS = {
    "war": 5, "ceasefire": 5, "election": 4, "president": 3, "prime minister": 3,
    "earthquake": 5, "flood": 4, "storm": 3, "hurricane": 4, "wildfire": 4,
    "killed": 4, "dead": 3, "attack": 4, "missile": 4, "nuclear": 5,
    "summit": 3, "agreement": 3, "deal": 2, "court": 2, "law": 2,
    "economy": 3, "inflation": 3, "market": 2, "oil": 2, "climate": 3,
    "vaccine": 3, "outbreak": 4, "virus": 3, "space": 2, "launch": 2,
}
SURPRISE_KEYWORDS = {
    "first ever": 4, "record": 3, "rare": 3, "mystery": 3, "surprise": 3,
    "unexpected": 3, "discovered": 3, "ancient": 2, "giant": 2, "tiny": 1,
    "wins": 2, "champion": 2, "miracle": 3, "strange": 3, "unusual": 3,
}
SOURCE_WEIGHT = {"BBC": 2, "Al Jazeera": 2, "The Hindu": 2, "NASA": 2}


@dataclass
class Item:
    title: str
    link: str
    source: str
    region: str
    summary: str = ""
    score: int = 0
    tags: list[str] = field(default_factory=list)


def clean(text: str | None) -> str:
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def fetch_feed(source: str, url: str, region: str, timeout: int = 20) -> list[Item]:
    req = urllib.request.Request(url, headers={"User-Agent": "information-technology-news-bot/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read()
    root = ET.fromstring(data)
    items: list[Item] = []
    # RSS 2.0 <item> and Atom <entry> and RDF <item>
    ns = {"atom": "http://www.w3.org/2005/Atom", "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#"}
    nodes = root.findall(".//item") or root.findall(".//atom:entry", ns)
    for node in nodes[:30]:
        def find(*tags: str) -> str:
            for tag in tags:
                el = node.find(tag, ns) if ":" in tag else node.find(tag)
                if el is not None and el.text:
                    return clean(el.text)
                if el is not None and el.get("href"):
                    return el.get("href", "")
            return ""
        title = find("title", "atom:title")
        link = find("link", "atom:link")
        summary = find("description", "atom:summary", "atom:content")
        if title and link:
            items.append(Item(title=title, link=link, source=source, region=region, summary=summary[:300]))
    return items


def score(item: Item) -> Item:
    text = f"{item.title} {item.summary}".lower()
    total = 0
    tags: list[str] = []
    for word, pts in IMPORTANT_KEYWORDS.items():
        if word in text:
            total += pts
            tags.append("important")
            break
    for word, pts in SURPRISE_KEYWORDS.items():
        if word in text:
            total += pts
            tags.append("surprising")
            break
    for prefix, pts in SOURCE_WEIGHT.items():
        if item.source.startswith(prefix):
            total += pts
    item.score = total
    item.tags = sorted(set(tags))
    return item


def collect(limit_per_region: int = 8) -> dict[str, list[Item]]:
    seen: set[str] = set()
    grouped: dict[str, list[Item]] = {}
    for region, feeds in FEEDS.items():
        region_items: list[Item] = []
        for source, url in feeds:
            try:
                fetched = fetch_feed(source, url, region)
            except Exception as exc:  # keep going if one feed is down
                print(f"WARN: {source} feed failed: {exc}", file=sys.stderr)
                continue
            for item in fetched:
                key = re.sub(r"[^a-z0-9]+", " ", item.title.lower()).strip()
                if key in seen:
                    continue
                seen.add(key)
                region_items.append(score(item))
        region_items.sort(key=lambda i: i.score, reverse=True)
        grouped[region] = region_items[:limit_per_region]
    return grouped


def render_markdown(grouped: dict[str, list[Item]], date_str: str) -> str:
    lines = [
        f"# Information Technology — World News Digest ({date_str})",
        "",
        "Important and surprising headlines from countries around the world.",
        "Sources are public RSS headlines with links to the original articles.",
        "",
    ]
    top = sorted((i for items in grouped.values() for i in items), key=lambda i: i.score, reverse=True)[:10]
    if top:
        lines += ["## Top stories", ""]
        for i in top:
            tag = f" ({', '.join(i.tags)})" if i.tags else ""
            lines.append(f"- [{i.title}]({i.link}) — {i.source}, {i.region}{tag}")
        lines.append("")
    for region, items in grouped.items():
        if not items:
            continue
        lines += [f"## {region}", ""]
        for i in items:
            lines.append(f"- [{i.title}]({i.link}) — {i.source}")
            if i.summary:
                lines.append(f"  {i.summary}")
        lines.append("")
    return "\n".join(lines)


def render_html(grouped: dict[str, list[Item]], date_str: str) -> str:
    parts = [
        "<!doctype html><html><head><meta charset='utf-8'>",
        f"<title>World News Digest {html.escape(date_str)}</title></head><body>",
        f"<h1>Information Technology — World News Digest ({html.escape(date_str)})</h1>",
        "<p>Important and surprising headlines from countries around the world. "
        "Headlines link to the original articles.</p>",
    ]
    top = sorted((i for items in grouped.values() for i in items), key=lambda i: i.score, reverse=True)[:10]
    if top:
        parts.append("<h2>Top stories</h2><ul>")
        for i in top:
            parts.append(
                f"<li><a href='{html.escape(i.link)}'>{html.escape(i.title)}</a>"
                f" — {html.escape(i.source)}, {html.escape(i.region)}</li>"
            )
        parts.append("</ul>")
    for region, items in grouped.items():
        if not items:
            continue
        parts.append(f"<h2>{html.escape(region)}</h2><ul>")
        for i in items:
            parts.append(
                f"<li><a href='{html.escape(i.link)}'>{html.escape(i.title)}</a>"
                f" — {html.escape(i.source)}"
                + (f"<br>{html.escape(i.summary)}" if i.summary else "")
                + "</li>"
            )
        parts.append("</ul>")
    parts.append("</body></html>")
    return "\n".join(parts)


def send_email(subject: str, text_body: str, html_body: str) -> bool:
    """Send via SMTP env vars. Returns False (skip) if not configured."""
    to = os.environ.get("NEWS_EMAIL_TO", "").strip()
    host = os.environ.get("SMTP_HOST", "").strip()
    if not to or not host:
        print("Email skipped: NEWS_EMAIL_TO / SMTP_HOST secrets not configured.")
        return False
    port = int(os.environ.get("SMTP_PORT", "587"))
    user = os.environ.get("SMTP_USER", "").strip()
    password = os.environ.get("SMTP_PASSWORD", "")
    sender = os.environ.get("SMTP_FROM", "").strip() or user or to
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")
    with smtplib.SMTP(host, port, timeout=30) as smtp:
        smtp.starttls()
        if user:
            smtp.login(user, password)
        smtp.send_message(msg)
    print(f"Email sent to {to}")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Daily world news digest bot")
    parser.add_argument("--output-dir", default="digests", help="Directory for digest files")
    parser.add_argument("--email", action="store_true", help="Also email the digest if SMTP secrets are set")
    parser.add_argument("--limit", type=int, default=8, help="Max items per region")
    args = parser.parse_args()

    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    grouped = collect(limit_per_region=args.limit)
    total = sum(len(v) for v in grouped.values())
    if total == 0:
        print("ERROR: no headlines fetched from any feed", file=sys.stderr)
        return 1
    md = render_markdown(grouped, date_str)
    html_body = render_html(grouped, date_str)
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{date_str}.md").write_text(md, encoding="utf-8")
    (out / f"{date_str}.html").write_text(html_body, encoding="utf-8")
    (out / "latest.md").write_text(md, encoding="utf-8")
    print(f"Digest written: {total} headlines across {len([v for v in grouped.values() if v])} regions -> {out}/{date_str}.md")
    if args.email:
        send_email(f"Information Technology — World News Digest {date_str}", md, html_body)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
