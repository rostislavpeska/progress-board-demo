"""Assemble the registered boards on the hosted runner without listing their reader URLs."""
import base64
import gzip
import hashlib
import io
import json
import os
import re
import sys
import tarfile
from pathlib import Path

from publish import CSP, MAX_ENCODED, MAX_HTML, StaticPage, validate


# This one fixed review is built from checked-in assets only. It follows
# the parent board's registration and retirement. All submitted HTML stays static.
REVIEW_SLOT = "933c51526b6e97f376ed1e870808f67ee6fcf892c809bbed75824a27735f7f48"


class ReviewBoard(StaticPage):
    """Allow one same-folder review link, only on the enrolled board."""
    linked = False

    def handle_starttag(self, tag, attrs):
        if tag == "a" and attrs == [("href", "review/")] and not self.linked:
            self.linked = True
            return
        super().handle_starttag(tag, attrs)


def review_page():
    root = Path(__file__).parent / "review"
    template = (root / "index.html").read_text(encoding="utf-8")
    script = (root / "controls.js").read_text(encoding="utf-8")
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    for name in ("small", "medium", "large"):
        data = base64.b64encode((root / (name + ".png")).read_bytes()).decode()
        template = template.replace("{{" + name + "}}", data)
    return template.replace("{{digest}}", digest).replace("{{controls}}", script).encode()


def slots(directory):
    rows = [{"slot": "root", "asset": "PROGRESS_SITE"}]
    for path in sorted(directory.glob("*.json")):
        if not re.fullmatch(r"[a-f0-9]{64}", path.stem):
            raise ValueError("Invalid publication reference")
        entry = json.loads(path.read_text(encoding="utf-8"))
        former = entry.pop("previous_asset", None)
        if former is not None and not re.fullmatch(r"BOARD_[0-9A-F]{64}", former):
            raise ValueError("Invalid previous board version")
        if entry == {"retired": True}:
            continue
        if set(entry) != {"asset", "measured"} or not re.fullmatch(r"BOARD_[0-9A-F]{64}", entry["asset"]):
            raise ValueError("Invalid registered board version")
        rows.append({"slot": path.stem, "asset": entry["asset"]})
    return {"include": rows}


def piece(slot, encoded, out):
    if not encoded or len(encoded) > MAX_ENCODED:
        raise ValueError("Missing or oversized board publication")
    with gzip.GzipFile(fileobj=io.BytesIO(base64.b64decode(encoded, validate=True))) as bundle:
        raw = bundle.read(MAX_HTML + 1)
    if len(raw) > MAX_HTML:
        raise ValueError("Oversized board publication")
    record = json.loads(raw)
    if slot == "root":
        pages = {k: record[k] for k in ("index.html", "404.html")}
        validate(pages)
    else:
        identifier, html = record["id"], record["html"]
        if not re.fullmatch(r"[a-f0-9]{32}", identifier) or hashlib.sha256(identifier.encode()).hexdigest() != slot:
            raise ValueError("Board does not match its registration")
        if not isinstance(html, str) or html.count("<head>") != 1:
            raise ValueError("Unexpected HTML document")
        page = ReviewBoard() if slot == REVIEW_SLOT else StaticPage()
        page.feed(html)
        page.close()
        if not page.noindex:
            raise ValueError("Missing noindex or nofollow")
        pages = {identifier + "/index.html": html}
    with tarfile.open(out, "w") as archive:
        for name, html in pages.items():
            contents = html.replace("<head>", "<head>" + CSP, 1).encode()
            info = tarfile.TarInfo(name)
            info.size = len(contents)
            archive.addfile(info, io.BytesIO(contents))
        if slot == REVIEW_SLOT:
            contents = review_page()
            info = tarfile.TarInfo(identifier + "/review/index.html")
            info.size = len(contents)
            archive.addfile(info, io.BytesIO(contents))


if __name__ == "__main__":
    if sys.argv[1] == "list":
        print("matrix=" + json.dumps(slots(Path("slots")), separators=(",", ":")))
    else:
        piece(sys.argv[2], os.environ["PAGE_OUTPUT"], sys.argv[3])
