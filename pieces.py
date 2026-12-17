"""Assemble the registered boards on the hosted runner without listing their reader URLs."""
import base64
import gzip
import hashlib
from html import escape
import io
import json
import os
import re
import sys
import tarfile
from pathlib import Path

from publish import CSP, MAX_ENCODED, MAX_HTML, StaticPage, validate
import review_flow


# Only these registered reviews use the fixed templates. Publisher data stays static.
REVIEW_SLOT = "933c51526b6e97f376ed1e870808f67ee6fcf892c809bbed75824a27735f7f48"
TEXTURE_SLOT = "ba8567cf37b25568a3a71a84c55c228c554b29a98909673067320a5590cd5c54"
TEXTURE_SCOPES = {
    "tx-preview": "Compare the three saved previews.",
    "tx-role": "Textures and supporting files",
    "tx-path": "Replacing a texture",
    "tx-debug": "Debug",
}


class ReviewBoard(StaticPage):
    """Read plain text from the enrolled board. Never copy submitted markup."""

    def __init__(self):
        super().__init__()
        self.linked = False
        self.items = {}
        self.row = self.field = None

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            if attrs == [("href", "review/")] and not self.linked:
                self.linked = True
                return
            if self.row and self.row.get("anchor"):
                key = self.row["anchor"]
                if (re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}", key)
                        and key == self.row.get("key") and attrs == [("href", f"review/{key}/")] and key not in self.items
                        and all(self.row.get(k, "").strip() for k in ("title", "check", "state", "next"))):
                    self.items[key] = self.row.copy()
                    return
            raise ValueError("Invalid item review link")
        super().handle_starttag(tag, attrs)
        values = dict(attrs)
        if tag == "div":
            self.row = {"anchor": values.get("id", "")}
        if self.row:
            if tag == "code":
                self.field = "key"
            elif tag == "span":
                self.field = "state"
            elif tag == "h3":
                self.field = "title"
            elif tag == "p":
                self.field = {"result": "result", "criterion": "check"}.get(values.get("class"), "next")

    def handle_data(self, data):
        if self.row and self.field:
            self.row[self.field] = self.row.get(self.field, "") + data

    def handle_endtag(self, tag):
        if tag in ("p", "span", "h3", "div", "code"):
            self.field = None
        if tag == "div" and self.row:
            # The original pilot has a single entry link and no row anchors.
            key = self.row.get("key", "")
            if not self.row["anchor"] and re.fullmatch(r"F(?:0[1-9]|[12][0-9]|3[0-5])", key):
                if key in self.items or not all(self.row.get(k) for k in ("title", "state", "next")):
                    raise ValueError("Invalid pilot row")
                self.items[key] = self.row
            self.row = None


# Only these checked-in pictures and source links are allowed on this board.
MODELS = {
    "F03": ("crate", "Wooden Crate", "pixelzedge", "https://sketchfab.com/3d-models/wooden-crate-game-ready-low-poly-pbr-3d-model-52db72999260498dbe0417cc933bf214"),
    "F04": ("lantern", "Lantern", "plaggy", "https://sketchfab.com/3d-models/cc0-lantern-dde9b5da1c10447ba15a35450f66b498"),
}
REFERENCES = {"F22": "F03", "F06": "F04"}
QUESTIONS = {
    "F02": ("Is this framing right for the cube?", "Cube scale test v1 only · Complex scene still open"),
    "F03": ("Do the bright panels still look like the original wood?",
            "Wooden Crate · Saved image of 15 Dec 2026 only · Compare the panels with Sketchfab."),
    "F04": ("Can you read the lantern’s dark surfaces and fine details?",
            "Lantern · Saved image of 15 Dec 2026 only · Compare the metalwork with Sketchfab."),
}
ROOT = Path(__file__).parent / "review"

# A decision belongs to a specific comparison, even when the item number was reused.
CURRENT = {
    "F01": "Texture Study · full cube framing",
    "F02": "Complex scene · portrait, square and landscape only",
    "F03": "Wooden Crate · interactive panels only",
    "F04": "Lantern · interactive exposure only",
    "F05": "Building · restored wall and roof colour",
    "F06": "Crate · contact shadows",
    "F07": "Preview · loading and recovery on three tabs",
    "F10": "Dependencies · file table and search",
    "F11": "Dependencies · saved versions",
    "F12": "Download · archive and model icons",
    "F16": "Textures · set, layer and zoom controls",
}
PREVIOUS = {"F02": "the cube scale test", "F03": "the saved crate picture", "F04": "the saved lantern picture"}
OPTIONS = {"F04": ("Accept current", "Brighter", "Refuse both"),
           "F06": ("Accept current", "Extra shadows", "Refuse both")}


def current(items, scopes=CURRENT):
    return [code for code, row in items.items() if code in scopes
            and row.get("state") == "Your decision" and row.get("anchor") == code
            and not row.get("check", "").startswith("Accepted · ")]


def choices(key):
    labels = OPTIONS.get(key, ("Accept", "Refuse"))
    return '<div class="choices" role="group" aria-label="Your decision">' + "".join(
        f'<button id="{ident}" aria-pressed="false">{label}</button>'
        for ident, label in zip(("accept", "refuse", "neither"), labels)
    ) + "</div>"


def image(name):
    return base64.b64encode((ROOT / name).read_bytes()).decode()


def visual(key):
    if key == "F02":
        template = (ROOT / "scales.html").read_text(encoding="utf-8")
        return re.sub(r"{{(small|medium|large)}}", lambda m: image(m[1] + ".png"), template)
    model = REFERENCES.get(key, key)
    if model not in MODELS:
        return ""
    filename, title, author, source = MODELS[model]
    context = "Reference only · " if key in REFERENCES else ""
    return f"""<a class="source" href="{source}" target="_blank" rel="noopener noreferrer">Open {title} on Sketchfab ↗</a>
<figure class="model"><img alt="Saved render of {title}" width="1280" height="720" src="data:image/webp;base64,{image(filename + '.webp')}">
<figcaption><strong>{context}{title} by {author}</strong>
<span>Rendered from the original model · 15 Dec 2026 · <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer">CC BY 4.0 ↗</a></span></figcaption></figure>"""


def back_to_list(original):
    target = b"../" if original else b"../../"
    return (b'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            b'<meta name="robots" content="noindex,nofollow"><meta http-equiv="refresh" content="0;url=' + target +
            b'"><title>Feedback</title></head><body><a href="' + target + b'">All feedback</a></body></html>')


def review_page(items, key=None):
    original = key is None
    queue = current(items)
    if queue and key not in queue:
        return back_to_list(original)
    if key in queue:
        return review_flow.review_detail(items, queue, key, CURRENT, PREVIOUS, MODELS, OPTIONS)
    key = key or "F02"
    entry = {k: escape(v) for k, v in items.get(key, {}).items()}
    prefix = "" if original else "../"
    links = []
    for code, label in (("F03", "Wooden Crate"), ("F04", "Lantern"), ("F02", "Cube scales")):
        if original and code in items:
            if code == key:
                links.append(f'<strong aria-current="page">{label}</strong>')
            else:
                links.append(f'<a href="{prefix}{code}/" target="_blank" rel="noopener">{label} ↗</a>')
    navigation = '<div class="examples"><small>Compare</small>' + "".join(links) + "</div>" if links else ""
    if original and items:
        rows = "".join(
            f'<a href="{prefix}{code}/" target="_blank" rel="noopener"><b>{code}</b> {escape(row["title"])}</a>'
            for code, row in sorted(items.items())
        )
        navigation += f'<details class="index"><summary>All {len(items)} items</summary><div>{rows}</div></details>'
    details = ""
    if entry:
        result = f'<h2>What we found</h2><p>{entry["result"]}</p>' if entry.get("result") else ""
        details = f'<section class="evidence">{result}<h2>Next step</h2><p>{entry["next"]}</p></section>'
    title = entry.get("title", "Does the cube have enough room?")
    prompts = {
        "F02": "Compare the space above and below each cube. Only the size changed. The camera adjusted automatically.",
        "F03": "Compare the bright panels and wood grain with the creator’s original model.",
        "F04": "Compare the dark frame and metalwork with the creator’s original model.",
        "F06": "The lantern is a reference. A matched pair with and without occlusion is still needed.",
        "F22": "The crate is a reference. A render alone cannot verify the stored geometry counts.",
    }
    question, scope = QUESTIONS.get(key, ("Add feedback", title + " · Comment only. This leaves the item’s status unchanged."))
    accepted = key in QUESTIONS and (entry.get("check", "").startswith("Accepted · ")
                                    or entry.get("state") in {"Closed", "Accepted", "Verified"})
    if accepted:
        question = "Add a note"
        scope = title + " · Your earlier decision is saved. Any new note is separate."
    picture = visual(key)
    controls = choices("") if key in QUESTIONS and not accepted else ""
    script = (ROOT / "controls.js").read_text(encoding="utf-8")
    fields = {
        "key": key, "title": title, "state": entry.get("state", "Scale test · v1"),
        "check": entry.get("check", prompts.get(key, "")),
        "back": prefix + "../" + ("#" + key if entry.get("anchor") else ""),
        "navigation": navigation, "visual": picture, "details": details,
        "question": question, "scope": scope,
        "choices": controls,
        "controls": script, "digest": base64.b64encode(hashlib.sha256(script.encode()).digest()).decode(),
    }
    template = (ROOT / "index.html").read_text(encoding="utf-8")
    # Substitute once. Placeholder-like text from an item remains literal.
    return re.sub(r"{{(\w+)}}", lambda m: fields[m[1]], template).encode()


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
        page = ReviewBoard() if slot in (REVIEW_SLOT, TEXTURE_SLOT) else StaticPage()
        page.feed(html)
        page.close()
        if not page.noindex:
            raise ValueError("Missing noindex or nofollow")
        pages = {identifier + "/index.html": html}
    scopes = TEXTURE_SCOPES if slot == TEXTURE_SLOT else CURRENT
    queue = current(page.items, scopes) if slot in (REVIEW_SLOT, TEXTURE_SLOT) else []
    if slot == TEXTURE_SLOT and (page.linked or list(page.items) != queue):
        raise ValueError("Only active texture review links are allowed")
    with tarfile.open(out, "w") as archive:
        for name, html in pages.items():
            if queue:
                controls = review_flow.queue_data(page.items, queue, scopes)
                contents = review_flow.controls(html, controls).encode()
            else:
                contents = html.replace("<head>", "<head>" + CSP, 1).encode()
            info = tarfile.TarInfo(name)
            info.size = len(contents)
            archive.addfile(info, io.BytesIO(contents))
        if slot not in (REVIEW_SLOT, TEXTURE_SLOT):
            return
        for key in [None, *page.items]:
            if slot == REVIEW_SLOT:
                contents = review_page(page.items, key)
            elif key is None:
                contents = back_to_list(True)
            else:
                contents = review_flow.review_detail(page.items, queue, key, scopes, {}, {}, {})
            folder = key + "/" if key else ""
            info = tarfile.TarInfo(identifier + "/review/" + folder + "index.html")
            info.size = len(contents)
            archive.addfile(info, io.BytesIO(contents))


if __name__ == "__main__":
    if sys.argv[1] == "list":
        print("matrix=" + json.dumps(slots(Path("slots")), separators=(",", ":")))
    else:
        piece(sys.argv[2], os.environ["PAGE_OUTPUT"], sys.argv[3])
