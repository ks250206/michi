import tempfile
from pathlib import Path
import unittest
from ssg import publish


class ExportTest(unittest.TestCase):
    def test_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "public"
            for url in ["/../bad", "//bad", "/%2e%2e/file", "/x%2fy", "/a\\b", "/?a"]:
                with self.assertRaises(ValueError):
                    publish([dict(path=url, html="")], root)
            with self.assertRaises(ValueError):
                publish([dict(path="/x", html=""), dict(path="/x/", html="")], root)
            self.assertFalse(root.exists())
            root.symlink_to(tmp)
            with self.assertRaises(FileExistsError):
                publish([dict(path="/", html="")], root)
            root.unlink()
            publish([dict(path="/a/b", html="日本語")], root, True)
            self.assertEqual((root / "a/b.html").read_text(), "日本語")


if __name__ == "__main__":
    unittest.main()
