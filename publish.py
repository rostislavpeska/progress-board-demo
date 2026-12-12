"""Publish a small generated progress site without storing the board files in public Git."""
import argparse
import base64
import gzip
import io
import json
import os
import re
import subprocess
from html.parser import HTMLParser
from pathlib import Path


PAYLOAD = "PROGRESS_SITE"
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


def pack(directory):
    if not directory.is_dir():
        raise ValueError("Expected a generated site directory")
    site = {}
    for path in directory.rglob("*"):
        if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            raise ValueError("The generated site cannot contain links")
        if path.is_file():
            site[path.relative_to(directory).as_posix()] = path.read_text(encoding="utf-8")
    validate(site)
    raw = json.dumps(site, ensure_ascii=False, sort_keys=True).encode("utf-8")
    encoded = base64.b64encode(gzip.compress(raw, mtime=0))
    if len(raw) > MAX_HTML or len(encoded) > MAX_ENCODED:
        raise ValueError("Site exceeds the limit for this demo publisher")
    return encoded


def restore(directory):
    encoded = os.environ[PAYLOAD]
    if len(encoded) > MAX_ENCODED:
        raise ValueError("Site exceeds the demo limit")
    with gzip.GzipFile(fileobj=io.BytesIO(base64.b64decode(encoded, validate=True))) as bundle:
        raw = bundle.read(MAX_HTML + 1)
    if len(raw) > MAX_HTML:
        raise ValueError("Site exceeds the demo limit")
    site = json.loads(raw)
    validate(site)
    directory.mkdir()
    for filename, html in site.items():
        path = directory / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(html.replace("<head>", "<head>" + CSP, 1), encoding="utf-8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    publish = sub.add_parser("publish", help="Send a complete generated site and trigger Pages")
    publish.add_argument("site", type=Path)
    publish.add_argument("--repo", required=True, help="Dedicated public Pages repository owner/name")
    unpack = sub.add_parser("restore", help="Restore the current site on the Pages runner")
    unpack.add_argument("site", type=Path)
    args = cli.parse_args()
    if args.command == "publish":
        subprocess.run(["gh", "secret", "set", PAYLOAD, "--repo", args.repo], input=pack(args.site), check=True)
        subprocess.run(["gh", "workflow", "run", "publish.yml", "--ref", "main", "--repo", args.repo], check=True)
    else:
        restore(args.site)
