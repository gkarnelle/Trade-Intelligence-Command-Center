
"""Collect public CSMS bulletin links from CBP's official archive page."""
import json, re, datetime, urllib.request
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

URL = 'https://www.cbp.gov/trade/automated/cargo-systems-messaging-service'

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.href = None
        self.parts = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.href = dict(attrs).get('href')
            self.parts = []

    def handle_data(self, data):
        if self.href:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == 'a' and self.href:
            self.links.append((
                self.href,
                ' '.join(' '.join(self.parts).split())
            ))
            self.href = None

def get(url):
    request = urllib.request.Request(
        url,
        headers={'User-Agent': 'TradeIntelligencePreview/1.0'}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode('utf-8', errors='replace')

def main():
    parser = Links()
    parser.feed(get(URL))
    rows = []
    seen = set()

    for href, title in parser.links:
        url = urljoin(URL, href)
        match = re.search(r'CSMS\s*#?\s*(\d{6,})', title, re.I)

        if not match or urlparse(url).hostname != 'content.govdelivery.com' or match[1] in seen:
            continue

        seen.add(match[1])

        rows.append({
            'title': title,
            'type': 'CSMS',
            'html_url': url,
            'publication_date': None,
            'abstract': '',
            'agencies': [
                {'name': 'U.S. Customs and Border Protection'}
            ],
            'csms_id': match[1]
        })

    if not rows:
        raise SystemExit(
            'No CSMS links found in archive HTML. '
            'The page may use an embedded widget; '
            'no snapshot written.'
        )

    # Retrieve publication dates from official bulletins.
    import time

    for row in rows[:20]:
        try:
            html = get(row['html_url'])
            match = re.search(
                r'sent this bulletin at\s+(\d{1,2}/\d{1,2}/\d{4})',
                html,
                re.I
            )

            if match:
                row['publication_date'] = datetime.datetime.strptime(
                    match[1], '%m/%d/%Y'
                ).date().isoformat()

        except Exception as error:
            print(
                'Bulletin date unavailable:',
                row['csms_id'],
                error
            )

        time.sleep(0.5)

    output = Path(__file__).with_name('cbp-preview.json')

    output.write_text(
        json.dumps({
            'collected_at': datetime.datetime.now(
                datetime.timezone.utc
            ).isoformat(),
            'results': rows[:20]
        }, indent=2)
    )

    print('Saved', min(len(rows), 20), 'messages to', output)

if __name__ == '__main__':
    main()
