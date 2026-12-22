import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

import main


class PageCachingTests(unittest.TestCase):
    def test_an_update_reaches_the_browser_without_a_forced_reload(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            (root / "assets").mkdir()
            (root / "assets" / "index-abc.js").write_text("1")
            (root / "logo.svg").write_text("<svg/>")
            (root / "index.html").write_text("page")
            with patch.object(main, "STATIC_DIR", str(root)):
                client = TestClient(main.app)
                for path in ("/", "/mapping", "/index.html", "/logo.svg"):
                    with self.subTest(path=path):
                        self.assertEqual(client.get(path).headers["cache-control"], "no-cache")
                self.assertIn("immutable", client.get("/assets/index-abc.js").headers["cache-control"])


if __name__ == "__main__":
    unittest.main()
