"""Public CDA HTML search. This is not a documented CDA API."""

import re
from html.parser import HTMLParser
from urllib.parse import quote, urljoin, urlsplit
from urllib.request import Request, urlopen

BASE_URL = "https://www.cda.pl"
USER_AGENT = "Mozilla/5.0 (compatible; CDAClient/0.1)"
BROWSE_FEEDS = {"featured": "/video", "latest": "/video/najnowsze", "top": "/video"}


def video_url(value):
    parsed = urlsplit(urljoin(BASE_URL, value))
    if parsed.scheme not in ("http", "https") or parsed.hostname not in (
        "cda.pl", "www.cda.pl", "m.cda.pl"
    ):
        raise ValueError("Please enter a CDA video URL.")
    match = re.fullmatch(r"/video/([0-9a-z]+)(?:/vfilm)?/?", parsed.path)
    if not match:
        raise ValueError("Please enter a CDA video URL.")
    return BASE_URL + "/video/" + match[1]


def search_url(query, page=1):
    if not query.strip() or int(page) < 1:
        raise ValueError("A search query and a positive page number are required.")
    suffix = "/p" + str(int(page)) if int(page) > 1 else ""
    return BASE_URL + "/video/show/" + quote(query.strip(), safe="") + suffix


def browse_url(feed="featured", page=1):
    if feed not in BROWSE_FEEDS or int(page) < 1:
        raise ValueError("Invalid browse category or page number.")
    suffix = "/p" + str(int(page)) if int(page) > 1 else ""
    query = "?k=miesiac&o=top" if feed == "top" else ""
    return BASE_URL + BROWSE_FEEDS[feed] + suffix + query


class SearchParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items = []
        self.has_next = False
        self.card = None
        self.depth = 0
        self.capture = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = attrs.get("class", "").split()
        if tag == "a" and "sbmNext" in classes:
            self.has_next = True
        if tag == "div":
            if self.card is not None:
                self.depth += 1
            elif "video-clip-wrapper" in classes or "videoInfo" in classes:
                self.card = {"title": "", "url": "", "thumbnail": "", "duration": 0,
                             "description": "", "premium": False}
                self.depth = 1
        if self.card is None:
            return
        if tag == "label" and attrs.get("title"):
            self.card["description"] = re.sub(r"<[^>]+>", "\n", attrs["title"]).strip()
        if tag == "img" and ("video-clip-image" in classes or "videoMiniaturka" in classes):
            self.card["thumbnail"] = urljoin(BASE_URL, attrs.get("src", ""))
            if not self.card["description"] and attrs.get("title"):
                self.card["description"] = attrs["title"]
        if "flag-video-premium" in classes:
            self.card["premium"] = True
            if self.capture == "title":
                self.capture = None
        if tag == "a" and "link-title-visit" in classes:
            try:
                self.card["url"] = video_url(attrs.get("href", ""))
                self.capture = "title"
            except ValueError:
                pass  # Folder and collection cards are not video results.
        if tag == "span" and "timeElem" in classes:
            self.capture = "time"
            self.card["time"] = ""

    def handle_data(self, data):
        if self.card is not None and self.capture:
            self.card[self.capture] += data

    def handle_endtag(self, tag):
        if (tag == "a" and self.capture == "title") or (tag == "span" and self.capture == "time"):
            self.capture = None
        if tag == "div" and self.card is not None:
            self.depth -= 1
            if self.depth == 0:
                card = self.card
                self.card = None
                card["title"] = " ".join(card["title"].split())
                duration = card.pop("time", "").strip()
                if re.fullmatch(r"\d+(?::\d{2}){1,2}", duration):
                    for part in duration.split(":"):
                        card["duration"] = card["duration"] * 60 + int(part)
                if card["url"] and card["title"] and not any(
                    item["url"] == card["url"] for item in self.items
                ):
                    self.items.append(card)


def parse_search(html):
    parser = SearchParser()
    parser.feed(html)
    return parser.items, parser.has_next


def listing(url):
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=30) as response:
        html = response.read().decode("utf-8", errors="replace")
    items, has_next = parse_search(html)
    if not items and not re.search(r"(?:video\s*\(0\)|nie znaleziono|brak wynik)", html, re.I):
        raise ValueError("CDA returned an unrecognized search page. Try again later.")
    return items, has_next


def search(query, page=1):
    return listing(search_url(query, page))


def browse(feed="featured", page=1):
    return listing(browse_url(feed, page))
