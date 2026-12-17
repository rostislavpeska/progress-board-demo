"""Trusted UI for enrolled reviews. Never copy publisher-supplied scripts or URLs."""
from base64 import b64encode
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re

ROOT = Path(__file__).parent / "review"

# The PC resolves these fixed aliases to application routes, without publishing private paths.
SOURCES = {
    "F03": ("Rotate the crate",),
    "F04": ("Rotate the lantern",),
    "F07": ("Open the PNG model", "Open the PSD model"),
    "F10": ("Open the FBX model",),
    "F11": ("Open earlier version", "Open linked version"),
    "F12": ("Open Texture Study",),
    "F16": ("Open 15 layers", "Open two materials"),
}
STEPS = {
    "F07": "Switch between Render, 3D Model and Textures & UVs. Then check the explanation on the PSD example.",
    "F10": "In Dependencies, choose Link file. Check the suggested thumbnail, try a search and cancel.",
    "F11": "Find the missing texture in the earlier version. Compare the same row in the linked version.",
    "F12": "Open Download. Check which icon means the model alone and which includes its textures.",
    "F16": "In Textures & UVs, change the texture set, then the layer. Check that the controls stay usable at a narrow width.",
}
# A new subject or different question gets its own answer. Reordering the queue preserves drafts.
def queue_data(items, queue, scopes):
    return [{"id": key, "subject": scopes[key], "key": key + "-" + sha256(
        (scopes[key] + "\n" + items[key]["check"]).encode()).hexdigest()[:16]}
        for key in queue]


def controls(html, entries, detail=False):
    data = json.dumps(entries, ensure_ascii=True).replace("<", "\\u003c")
    script = '"use strict";\nconst queue = ' + data + ';\n' + (ROOT / "answers.js").read_text(encoding="utf-8")
    digest = b64encode(sha256(script.encode()).digest()).decode()
    policy = (f'<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
              f'script-src \'sha256-{digest}\'; style-src \'unsafe-inline\'; img-src data: blob:; '
              'connect-src \'none\'; base-uri \'none\'; form-action \'none\'">')
    style = (ROOT / "answers.css").read_text(encoding="utf-8")
    html = html.replace("<head>", "<head>" + policy, 1)
    html = html.replace("</head>", f"<style>{style}</style></head>", 1)
    if not detail:
        toolbar = (ROOT / "toolbar.html").read_text(encoding="utf-8")
        if "</header>" in html:
            html = html.replace("</header>", "</header>" + toolbar, 1)
        else:
            html = html.replace("<body>", "<body>" + toolbar, 1)
    return html.replace("</body>", f"<script>{script}</script></body>", 1)


def source_links(key, models):
    if key in ("tx-preview", "tx-role", "tx-path", "tx-debug"):
        return ('<aside class="sources"><a href="http://127.0.0.1:11440/#' + key +
                '" target="_blank" rel="noopener noreferrer">Open example on this PC ↗</a></aside>')
    links = []
    for index, label in enumerate(SOURCES.get(key, ())):
        links.append(f'<a href="http://127.0.0.1:11470/#source-{key}-{index}" target="_blank" rel="noopener noreferrer">{label} ↗</a>')
    if key in models:
        _, title, author, source = models[key]
        links.append(f'<a href="{source}" target="_blank" rel="noopener noreferrer">{title} by {author} · Sketchfab ↗</a>')
    if not links:
        return ""
    return '<aside class="sources"><strong>Source · Studio links open on the test PC</strong><div>' + "".join(links) + "</div></aside>"


def review_detail(items, queue, key, scopes, prior, models, options):
    position = queue.index(key)
    row = items[key]
    previous = f'<p class="prior">✓ Already accepted · {prior[key]}</p>' if key in prior else ""
    following = queue[position+1] if position+1 < len(queue) else None
    labels = options.get(key, ("Accept", "Refuse"))
    choices = "".join(
        f'<button type="button" class="choice" id="{ident}" aria-pressed="false" disabled>{label}</button>'
        for ident, label in zip(("accept", "refuse", "neither"), labels)
    )
    fields = {
        "id": key, "number": str(position+1), "total": str(len(queue)), "question": escape(row["check"]),
        "scope": escape(scopes[key]), "title": escape(row["title"]), "prior": previous,
        "pictures": comparison(key, models), "sources": source_links(key, models),
        "steps": escape(STEPS.get(key, "")), "choices": choices,
        "result": escape(row.get("result", "")),
        "next": f'<a class="next" href="../{following}/">Next · {following} →</a>' if following else "",
    }
    template = (ROOT / "question.html").read_text(encoding="utf-8")
    page = re.sub(r"{{(\w+)}}", lambda m: fields[m[1]], template)
    return controls(page, queue_data(items, queue, scopes), detail=True).encode()


# Only files explicitly bundled with this enrolled template are candidates for public display.
VIEWS = {
    "F05": [
        ("f05-a.png", "A · Exported mask", "The building with white walls and roof."),
        ("f05-b.png", "B · Original colour", "The same view with colour restored to the walls and roof."),
    ],
    "F06": [
        ("f06-a.png", "A · Current", "The crate under current lighting."),
        ("f06-b.png", "B · Extra shadows", "The same view with darker shading behind the rails."),
    ],
    "F01": [
        ("f01-a.webp", "Texture Study", "The complete cube in the updated automatic render."),
    ],
    "F02": [
        ("f02-a.webp", "Portrait", "Two small cubes in the portrait render."),
        ("f02-b.webp", "Square", "The same subject in the square render."),
        ("f02-c.webp", "Landscape", "The same subject in the wide render."),
    ],
    "F03": [
        ("f03-a.png", "Interactive view", "Wooden crate with the bright panels visible."),
    ],
    "F04": [
        ("f04-a.png", "A · Current", "Lantern metalwork under the current exposure."),
        ("f04-b.png", "B · Brighter", "The lantern at twice the exposure."),
    ],
}


def comparison(key, models):
    if key not in VIEWS:
        return ""
    room = ROOT / "approved"
    if not room.is_dir():
        return f'<a class="source" href="http://127.0.0.1:11470/#view-{key}" target="_blank" rel="noopener noreferrer">View comparison on the test PC ↗</a>'
    cells = []
    for name, title, alt in VIEWS[key]:
        data = b64encode((room / name).read_bytes()).decode()
        mime = "image/png" if name.endswith(".png") else "image/webp"
        cells.append(f'<figure><figcaption>{title}</figcaption>'
                     f'<button type="button" aria-expanded="false" aria-label="Enlarge {title}">'
                     f'<img src="data:{mime};base64,{data}" alt="{alt}"></button></figure>')
    css = "pictures three" if len(cells) == 3 else "pictures"
    html = f'<div class="{css}">' + "".join(cells) + "</div>"
    if key in ("F03", "F04", "F06"):
        _, model, author, source = models["F03" if key == "F06" else key]
        html += (f'<p class="credit"><a href="{source}" target="_blank" rel="noopener noreferrer">{model}</a>'
                 f' by {author} · Lighting comparison · '
                 '<a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer">CC BY 4.0</a></p>')
    return html
