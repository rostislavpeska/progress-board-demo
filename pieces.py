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
        page = StaticPage()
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


if __name__ == "__main__":
    if sys.argv[1] == "list":
        print("matrix=" + json.dumps(slots(Path("slots")), separators=(",", ":")))
    else:
        piece(sys.argv[2], os.environ["PAGE_OUTPUT"], sys.argv[3])
