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
