"""Validate static progress-board HTML from authorized publishers."""
import re
from html.parser import HTMLParser


MAX_ENCODED = 48_000
MAX_HTML = 1_000_000
BOARD = re.compile(r"[0-9a-f]{32}/index\.html")
STATIC_TAGS = set("html head meta title style link body main header section div h1 h2 h3 p "
                  "span strong small time table thead tbody tr th td code label progress ul li".split())
STATIC_ATTRS = set("class id lang style role scope aria-hidden aria-labelledby datetime max value".split())
CSP = """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">"""


class StaticPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.noindex = False

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag not in STATIC_TAGS or len(values) != len(attrs):
            raise ValueError("Expected a generated static progress page")
        if tag == "meta":
            if values.get("name") == "robots":
                self.noindex = {"noindex", "nofollow"} <= set(re.split(r"[,\s]+", values.get("content", "").lower()))
            if "http-equiv" in values and values != {"http-equiv": "refresh", "content": "30"}:
                raise ValueError("Unexpected page refresh or directive")
            allowed = {"name", "content", "charset", "http-equiv"}
        elif tag == "link":
            if values != {"rel": "icon", "href": "data:,"}:
                raise ValueError("Unexpected external resource")
            return
        else:
            allowed = STATIC_ATTRS
        if not values.keys() <= allowed:
            raise ValueError("Unexpected HTML attribute")


def validate(site):
    if not isinstance(site, dict) or not {"index.html", "404.html"} <= site.keys():
        raise ValueError("A complete site must have index.html and 404.html")
    for filename, html in site.items():
        if filename not in {"index.html", "404.html"} and not BOARD.fullmatch(filename):
            raise ValueError("Unexpected file in site")
        if not isinstance(html, str) or html.count("<head>") != 1:
            raise ValueError("Unexpected HTML document")
        if filename in {"index.html", "404.html"} and re.search(r"\b[0-9a-f]{32}\b", html):
            raise ValueError("The landing and error pages must not list boards")
        page = StaticPage()
        page.feed(html)
        page.close()
        if not page.noindex:
            raise ValueError("Missing noindex or nofollow")
