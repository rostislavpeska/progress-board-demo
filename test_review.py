"""The fixed example belongs to one board. Submitted HTML stays static."""
import base64
import gzip
import hashlib
import tempfile
from pathlib import Path
import json
import re
import tarfile
import unittest
from unittest.mock import patch

from pieces import piece


def render(identifier, markup):
    data = json.dumps(dict(id=identifier, html=markup)).encode()
    with tempfile.TemporaryDirectory() as folder:
        output = Path(folder) / "piece.tar"
        piece(hashlib.sha256(identifier.encode()).hexdigest(),
              base64.b64encode(gzip.compress(data)), output)
        with tarfile.open(output) as archive:
            return {m.name: archive.extractfile(m).read() for m in archive}


class ReviewTests(unittest.TestCase):
    html = '<html><head><meta name="robots" content="noindex,nofollow"></head><body>Board</body></html>'

    def test_texture_review_has_separate_links_and_reuses_question_controls(self):
        fake = "d" * 32
        ids = ["tx-preview", "tx-role", "tx-path", "tx-debug"]
        rows = "".join(self.item(k).replace("Waiting", "Your decision") for k in ids)
        markup = self.html.replace("Board", rows)
        with self.assertRaises(ValueError):
            render(fake, markup)
        with patch("pieces.TEXTURE_SLOT", hashlib.sha256(fake.encode()).hexdigest()):
            output = render(fake, markup)
            self.assertEqual(len(output), 6)
            self.assertIn(b'id="copy-all"', output[f"{fake}/index.html"])
            self.assertIn(b'url=../', output[f"{fake}/review/index.html"])
            self.assertNotIn(b'<script>', output[f"{fake}/review/index.html"])
            for key in ids:
                detail = output[f"{fake}/review/{key}/index.html"]
                self.assertIn(f'href="http://127.0.0.1:11440/#{key}"'.encode(), detail)
                for marker in (b'id="pick"', b'id="accept"', b'id="refuse"', b'noindex,nofollow', b"connect-src 'none'"):
                    self.assertIn(marker, detail)
                self.assertNotIn(b'11470', detail)
            for bad in (markup.replace("tx-path", "F16"), markup.replace("tx-path", "other"),
                        markup.replace("review/tx-path/", "https://example.org/"),
                        markup.replace("Your decision", "Waiting")):
                with self.assertRaises(ValueError):
                    render(fake, bad)

    def test_only_the_registered_parent_gets_the_fixed_review(self):
        fake = "1" * 32
        normal = render(fake, self.html)
        self.assertEqual(list(normal), [fake + '/index.html'])
        with patch("pieces.REVIEW_SLOT", hashlib.sha256(fake.encode()).hexdigest()):
            output = render(fake, self.html)
            self.assertEqual(output.pop(fake + '/index.html'), normal[fake + '/index.html'])
            self.assertEqual(list(output), [fake + '/review/index.html'])
            review = output[fake + '/review/index.html']
            self.assertIn(b'noindex,nofollow', review)
            self.assertIn(b"connect-src 'none'", review)
            js, = re.findall(rb'<script>(.*?)</script>', review, re.S)
            self.assertIn(b"'sha256-" + base64.b64encode(hashlib.sha256(js).digest()) + b"'", review)
            images = re.findall(rb'src="data:image/png;base64,([^"]+)"', review)
            self.assertEqual(len(images), 3)
            for image in images:
                png = base64.b64decode(image, validate=True)
                self.assertEqual(hashlib.sha256(png).hexdigest(),
                                 "4150eab0e3ea7aa12e5726a08b7aa2e5d4ecb96a4a08297ebb2aa2d57d2fcee3")
            self.assertNotIn(fake.encode(), review)
            self.assertNotRegex(js, rb'fetch\(|XMLHttpRequest|sendBeacon|WebSocket')
            self.assertNotIn(b'http:', review)
            self.assertNotIn(b'https:', review)

    def test_publishers_cannot_send_active_content(self):
        fake = "2" * 32
        with patch("pieces.REVIEW_SLOT", hashlib.sha256(fake.encode()).hexdigest()):
            for tag in ('<script>run()</script>', '<img src="photo">', '<button>Send</button>'):
                with self.assertRaises(ValueError):
                    render(fake, self.html.replace('Board', tag))

    def test_only_the_enrolled_board_can_link_to_its_own_review(self):
        fake = "3" * 32
        link = '<a href="review/">Review cube framing</a>'
        html = self.html.replace('Board', link)
        with self.assertRaises(ValueError):
            render(fake, html)
        with patch("pieces.REVIEW_SLOT", hashlib.sha256(fake.encode()).hexdigest()):
            self.assertIn(link.encode(), render(fake, html)[fake + '/index.html'])
            for bad in (link + link, link.replace('review/', '../other/'),
                        link.replace('review/', 'https://example.org/'),
                        link.replace('review/', 'review/" onclick="run()')):
                with self.assertRaises(ValueError):
                    render(fake, self.html.replace('Board', bad))

    def item(self, key):
        return (f'<div id="{key}"><code>{key}</code><span class="waiting">Waiting</span>'
                '<h3>Colour &amp; detail</h3><p class="result">Measured</p>'
                '<p><strong>Viewer team</strong> · Next check</p>'
                '<p class="criterion">Keep &lt;img src=x&gt; {{controls}} as text.</p>'
                f'<a href="review/{key}/">Details</a></div>')

    def test_current_questions_are_separate_from_previous_acceptance(self):
        fake = "8" * 32
        keys = "F05 F06 F01 F02 F03 F04 F16 F07 F10 F11 F12".split()
        rows = [self.item(k).replace("Waiting", "Your decision").replace("Keep &lt;", "Judge &lt;") for k in keys]
        with patch("pieces.REVIEW_SLOT", hashlib.sha256(fake.encode()).hexdigest()):
            pages = render(fake, self.html.replace("Board", "".join(rows) + self.item("F25")))
        for i, key in enumerate(keys):
            page = pages[f"{fake}/review/{key}/index.html"].decode()
            self.assertNotIn(f'href="http://127.0.0.1:11470/#{key}"', page)
            self.assertIn('id="draft-status"', page)
            self.assertIn('id="pick"', page)
            self.assertNotIn('id="copy"', page)
            self.assertNotIn('id="copy-all"', page)
            self.assertNotIn('id="share"', page)
            if i + 1 < len(keys):
                self.assertIn(f'href="../{keys[i+1]}/"', page)
            self.assertIn(f'href="../../#{key}"', page)
            self.assertNotIn("Comment only", page.split("<script>")[0])
            self.assertNotIn("<img src=x>", page)
            self.assertIn("connect-src 'none'", page)
            self.assertNotIn("Open F05 pictures on the test PC", page)
            self.assertEqual('id="neither"' in page, key in ("F04", "F06"))
            if key not in ("F04", "F06"):
                self.assertIn(">Accept</button>", page)
                self.assertIn(">Refuse</button>", page)
            if key in ("F02", "F03", "F04"):
                self.assertIn("Already accepted", page)
                self.assertNotIn("Cube scale test v1 only", page)
        parent = pages[f"{fake}/index.html"]
        self.assertEqual(parent.count(b'id="copy-all"'), 1)
        self.assertNotIn(b'id="accept"', parent)
        self.assertIn(b"Copy all answers", parent)
        self.assertIn(b"connect-src 'none'", parent)
        self.assertEqual(sum(body.count(b'id="copy-all"') for body in pages.values()), 1)
        self.assertNotIn(b'id="note"', pages[f"{fake}/review/F25/index.html"])
        self.assertNotIn(b'id="accept"', pages[f"{fake}/review/index.html"])
        self.assertEqual(sum(body.count(b'id="draft-status"') for body in pages.values()), len(keys))
        self.assertIn(b'../..', pages[f"{fake}/review/F10/index.html"])
        self.assertIn(b'Open the FBX', pages[f"{fake}/review/F10/index.html"])
        self.assertIn(b'Open the PSD', pages[f"{fake}/review/F07/index.html"])
        self.assertIn(b'sketchfab.com/', pages[f"{fake}/review/F03/index.html"])
        self.assertIn(b"Extra shadows", pages[f"{fake}/review/F06/index.html"])
        self.assertIn(b"Brighter", pages[f"{fake}/review/F04/index.html"])
        self.assertNotIn(b'127.0.0.1', pages[f"{fake}/review/F25/index.html"])
        self.assertNotIn(b'id="accept"', pages[f"{fake}/review/F25/index.html"])
        for path, body in pages.items():
            if b'<script>' in body:
                script, = re.findall(rb'<script>(.*?)</script>', body, re.S)
                self.assertIn(b"'sha256-" + base64.b64encode(hashlib.sha256(script).digest()) + b"'", body)
                self.assertNotRegex(script, rb'fetch\(|XMLHttpRequest|sendBeacon|WebSocket')
            self.assertIn(b'noindex,nofollow', body)

    def test_list_actions_are_limited_to_the_registered_current_queue(self):
        fake = "9" * 32
        markup = self.html.replace("Board", self.item("F05").replace("Waiting", "Your decision"))
        with self.assertRaises(ValueError):
            render(fake, markup)
        with patch("pieces.REVIEW_SLOT", hashlib.sha256(fake.encode()).hexdigest()):
            for content in ('<script>alert(1)</script>', '<img src="local">', '<button>Copy</button>'):
                with self.assertRaises(ValueError):
                    render(fake, markup.replace("</body>", content + "</body>"))
            closed = render(fake, markup.replace("Your decision", "Closed"))
            self.assertNotIn(b'id="copy-all"', closed[f"{fake}/index.html"])
            self.assertNotIn(b'id="accept"', closed[f"{fake}/review/F05/index.html"])

    def test_details_are_static_siblings_with_only_approved_assets(self):
        fake = "4" * 32
        keys = [f"F{i:02}" for i in range(1,36)]
        html = self.html.replace("Board", "".join(map(self.item, keys)))
        with self.assertRaises(ValueError):
            render(fake, html)
        with patch("pieces.REVIEW_SLOT", hashlib.sha256(fake.encode()).hexdigest()):
            output = render(fake, html)
        self.assertEqual(len(output), 37)
        for key in keys:
            detail = output[f"{fake}/review/{key}/index.html"]
            self.assertIn(f'href="../../#{key}"'.encode(), detail)
            self.assertIn(b"Colour &amp; detail", detail)
            self.assertIn(b"Viewer team", detail)
            self.assertIn(b"Waiting", detail)
            self.assertIn(b"Keep &lt;img src=x&gt; {{controls}} as text.", detail)
            self.assertIn(b"noindex,nofollow", detail)
            self.assertEqual(b'id="accept"' in detail, key in ("F02", "F03", "F04"))
            self.assertEqual(detail.count(b"<script>"), 1)
            self.assertNotIn(b"<img src=x>", detail)
            self.assertIn(b"connect-src 'none'", detail)
            js, = re.findall(rb'<script>(.*?)</script>', detail, re.S)
            self.assertIn(b"'sha256-" + base64.b64encode(hashlib.sha256(js).digest()) + b"'", detail)
            self.assertNotRegex(js, rb'fetch\(|XMLHttpRequest|sendBeacon|WebSocket')
            if key not in ("F03", "F04", "F06", "F22"):
                self.assertNotIn(b'https:', detail)
        self.assertIn(b'href="F03/"', output[f"{fake}/review/index.html"])
        for key, name, model, creator, digest in [
            ("F03", "Wooden Crate", "52db72999260498dbe0417cc933bf214", "pixelzedge",
             "269140ff1c087d42d12c36a64a7ea668b70cfa219d031ee4a3b57466ada41fa6"),
            ("F04", "Lantern", "dde9b5da1c10447ba15a35450f66b498", "plaggy",
             "ca66a520974ace2cecbc5555cfaa93f3d51f2d53d3c906421f59a009a477f24c"),
        ]:
            detail = output[f"{fake}/review/{key}/index.html"]
            image, = re.findall(rb'src="data:image/webp;base64,([^"]+)"', detail)
            self.assertEqual(hashlib.sha256(base64.b64decode(image,validate=True)).hexdigest(), digest)
            self.assertIn(name.encode(), detail)
            self.assertIn(creator.encode(), detail)
            source, licence = re.findall(rb'href="(https:[^"]+)"', detail)
            self.assertTrue(source.startswith(b'https://sketchfab.com/3d-models/'))
            self.assertTrue(source.endswith(model.encode()))
            self.assertEqual(licence, b"https://creativecommons.org/licenses/by/4.0/")

    def test_no_duplicates_mismatched_paths_or_publisher_urls(self):
        fake = "5" * 32
        row = self.item("F04")
        with patch("pieces.REVIEW_SLOT", hashlib.sha256(fake.encode()).hexdigest()):
            for bad in (row + row, row.replace("review/F04", "review/F03"),
                        row.replace("criterion", "notes"), self.item("../outside"),
                        self.item("x%2Fy"), self.item("a" * 49),
                        row.replace('href=', 'onclick="run()" href=')):
                with self.assertRaises(ValueError):
                    render(fake, self.html.replace("Board", bad))

    def test_existing_one_link_board_works_without_a_shared_tool_update(self):
        fake = "6" * 32
        def single_link(i):
            row = self.item(f"F{i:02}").replace(f'<div id="F{i:02}">', '<div>')
            link = '<a href="review/">Review all</a>' if i == 2 else ''
            return row[:row.index('<p class="criterion">')] + link + "</div>"
        html = self.html.replace("Board", "".join(single_link(i) for i in range(1,36)))
        with patch("pieces.REVIEW_SLOT", hashlib.sha256(fake.encode()).hexdigest()):
            output = render(fake, html)
        self.assertEqual(len(output), 37)
        index = output[f"{fake}/review/index.html"]
        self.assertIn(b"All 35 items", index)
        for i in range(1,36):
            self.assertIn(f'href="F{i:02}/"'.encode(), index)
            detail = output[f"{fake}/review/F{i:02}/index.html"]
            self.assertIn(b"Viewer team", detail)
            self.assertIn(b"Measured", detail)
            self.assertIn(b'href="../../"', detail)
            self.assertNotIn(b'{{check}}', detail)
        self.assertIn(b'pixelzedge', output[f"{fake}/review/F03/index.html"])
        self.assertIn(b'plaggy', output[f"{fake}/review/F04/index.html"])
        self.assertIn(b'Next check', output[f"{fake}/review/F35/index.html"])

    def test_direct_item_is_standalone_and_does_not_repeat_an_accepted_decision(self):
        fake = "7" * 32
        markup = self.item("F02") + self.item("F03").replace('Colour &amp; detail', 'Wooden Crate · Saved image accepted').replace('Keep &lt;', 'Accepted · Keep &lt;') + self.item("F04")
        with patch("pieces.REVIEW_SLOT", hashlib.sha256(fake.encode()).hexdigest()):
            output = render(fake, self.html.replace("Board", markup))
        for code in ("F02", "F03", "F04"):
            page = output[f"{fake}/review/{code}/index.html"]
            self.assertNotIn(b'class="index"', page)
            self.assertNotIn(b'class="examples"', page)
            self.assertNotIn(b'href="../F', page)
            self.assertIn(f'href="../../#{code}"'.encode(), page)
            self.assertIn(b'id="note"', page)
        saved = output[f"{fake}/review/F03/index.html"]
        self.assertIn(b'pixelzedge', saved)
        self.assertNotIn(b'id="accept"', saved)
        self.assertNotIn(b'id="refuse"', saved)
        self.assertIn(b'Add a note', saved)
        self.assertIn(b'id="accept"', output[f"{fake}/review/F04/index.html"])
