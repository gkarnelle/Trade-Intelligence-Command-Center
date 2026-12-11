
"""
Trade Intelligence Command Center
Experimental CBP CSMS Intelligence Collector

Source: U.S. Customs and Border Protection
Delivery: GovDelivery RSS
"""

import json
import re
import urllib.request
import xml.etree.ElementTree as ET

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse


RSS_URL = (
    "https://content.govdelivery.com/accounts/"
    "USDHSCBP/widgets/USDHSCBP_WIDGET_2.rss"
)

MAX_MESSAGES = 100
MAX_DESCRIPTION_LENGTH = 1500

OUTPUT_FILE = Path(__file__).with_name("cbp-preview.json")


# --------------------------------------------------
# HTML and CSS cleaning
# --------------------------------------------------

class BulletinCleaner(HTMLParser):

    BLOCK_TAGS = {
        "p", "div", "br", "li", "tr", "td",
        "h1", "h2", "h3", "h4", "ul", "ol"
    }

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.ignored = []

    def handle_starttag(self, tag, attrs):
        if tag in {"style", "script", "head"}:
            self.ignored.append(tag)

        elif not self.ignored and tag in self.BLOCK_TAGS:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if self.ignored:
            if tag == self.ignored[-1]:
                self.ignored.pop()
            return

        if tag in self.BLOCK_TAGS:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.ignored:
            self.parts.append(data)

    def get_text(self):
        return " ".join("".join(self.parts).split())


def clean_description(value):
    parser = BulletinCleaner()
    parser.feed(value or "")
    parser.close()

    text = parser.get_text()

    return text[:MAX_DESCRIPTION_LENGTH]


# --------------------------------------------------
# Publication date normalization
# --------------------------------------------------

def parse_publication_date(value):

    if not value:
        return None, None

    try:
        published = parsedate_to_datetime(value)

        return (
            published.date().isoformat(),
            published.isoformat()
        )

    except (ValueError, TypeError, OverflowError):
        return None, None


# --------------------------------------------------
# Retrieve official RSS feed
# --------------------------------------------------

def fetch_rss():

    print("Connecting to CBP GovDelivery RSS...")
    print("Source:", RSS_URL)

    request = urllib.request.Request(
        RSS_URL,
        headers={
            "User-Agent": "TradeIntelligencePreview/2.0",
            "Accept": (
                "application/rss+xml, "
                "application/xml, text/xml"
            )
        }
    )

    with urllib.request.urlopen(
        request, timeout=60
    ) as response:

        raw_data = response.read()

        print("HTTP status:", response.status)
        print("Bytes received:", len(raw_data))

    return raw_data


# --------------------------------------------------
# Validate official bulletin URLs
# --------------------------------------------------

def valid_bulletin_url(link):

    parsed = urlparse(link)

    return (
        parsed.scheme == "https"
        and parsed.hostname == "content.govdelivery.com"
        and (
            parsed.path.startswith(
                "/accounts/USDHSCBP/bulletins/"
            )
            or parsed.path.startswith(
                "/bulletins/gd/USDHSCBP-"
            )
        )
    )


# --------------------------------------------------
# Extract and standardize CSMS records
# --------------------------------------------------

def parse_rss(raw_data):

    root = ET.fromstring(raw_data)
    items = root.findall("./channel/item")

    print("RSS items found:", len(items))

    results = []
    seen = set()
    skipped = 0

    for item in items:

        title = " ".join(
            (item.findtext("title") or "").split()
        )

        link = (item.findtext("link") or "").strip()
        guid = (item.findtext("guid") or "").strip()

        match = re.search(
            r"CSMS\s*#?\s*(\d{6,})",
            title,
            re.IGNORECASE
        )

        if not match or not valid_bulletin_url(link):
            skipped += 1
            continue

        csms_id = match.group(1)

        if guid.isdigit() and guid != csms_id:
            skipped += 1
            continue

        if csms_id in seen:
            skipped += 1
            continue

        seen.add(csms_id)

        publication_date, published_at = (
            parse_publication_date(
                item.findtext("pubDate")
            )
        )

        description = clean_description(
            item.findtext("description")
        )

        results.append({
            "csms_id": csms_id,
            "title": title,
            "type": "CSMS",
            "html_url": link,
            "publication_date": publication_date,
            "published_at": published_at,
            "abstract": description,
            "agencies": [
                {
                    "name": (
                        "U.S. Customs and Border Protection"
                    )
                }
            ],
            "effective_on": None,
            "comments_close_on": None,
            "source": "CBP GovDelivery RSS"
        })

    def sort_key(row):
        value = row["published_at"]

        if value:
            date = datetime.fromisoformat(value)

            if date.tzinfo is None:
                date = date.replace(tzinfo=timezone.utc)

            return date.timestamp()

        return float("-inf")

    results.sort(key=sort_key, reverse=True)

    print("Valid CSMS records:", len(results))
    print("Skipped records:", skipped)

    return results[:MAX_MESSAGES]


# --------------------------------------------------
# Validate and save JSON snapshot
# --------------------------------------------------

def save_snapshot(results):

    if not results:
        raise SystemExit(
            "No valid CSMS messages collected. "
            "Existing snapshot preserved."
        )

    output = {
        "source": "CBP CSMS",
        "source_url": RSS_URL,
        "collected_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "record_count": len(results),
        "results": results
    }

    temporary_file = OUTPUT_FILE.with_suffix(
        ".json.tmp"
    )

    temporary_file.write_text(
        json.dumps(
            output,
            indent=2,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    temporary_file.replace(OUTPUT_FILE)

    print("Snapshot saved:", OUTPUT_FILE.name)
    print("Total messages:", len(results))

    missing_dates = sum(
        not row["publication_date"]
        for row in results
    )

    print("Records missing dates:", missing_dates)


# --------------------------------------------------
# Main collection process
# --------------------------------------------------

def main():

    print("=" * 55)
    print("CBP CSMS Intelligence Collector")
    print("=" * 55)

    raw_data = fetch_rss()
    results = parse_rss(raw_data)

    save_snapshot(results)

    print("\nLatest collected messages:")

    for row in results[:5]:
        print(
            row["publication_date"],
            row["title"]
        )

    print("\nCBP collection completed successfully.")


if __name__ == "__main__":
    main()
