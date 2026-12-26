import os
import sys
import unittest
from unittest.mock import MagicMock, patch

import requests

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src")))
import core


class TestCore(unittest.TestCase):
    def test_fetch_fitgirl_links_dlinks_dedup_and_optional(self):
        html = """
        <html>
          <head><title>The Witcher 3 – FitGirl Repacks</title></head>
          <body>
            <h1 class="entry-title">The Witcher 3: Wild Hunt</h1>
            <div class="dlinks">
              <a href="https://fuckingfast.co/aaa111#The_Witcher_3_--_fitgirl-repacks.site_--_.part01.rar">part1</a>
              <a href="https://fuckingfast.co/aaa111#The_Witcher_3_--_fitgirl-repacks.site_--_.part01.rar">dup</a>
              <a href="https://fuckingfast.co/bbb222#fg-optional-bonus-content.bin">opt</a>
              <a href="https://fuckingfast.co/ccc333#fg-selective-english-vo.bin">sel</a>
              <a href="https://otherhost.example/file.rar">other</a>
            </div>
          </body>
        </html>
        """
        mock_resp = MagicMock()
        mock_resp.text = html
        mock_resp.raise_for_status.return_value = None

        with patch("core.requests.get", return_value=mock_resp):
            title, items = core.fetch_fitgirl_links("https://fitgirl-repacks.site/the-witcher-3/")

        self.assertEqual(title, "The Witcher 3: Wild Hunt")
        self.assertEqual(len(items), 3)
        self.assertFalse(items[0].is_optional)
        self.assertTrue(items[1].is_optional)
        self.assertTrue(items[2].is_optional)

    def test_fetch_fitgirl_links_fallback_and_missing_fragment(self):
        html = """
        <html>
          <head><title>Test Game – FitGirl Repacks</title></head>
          <body>
            <a href="https://fuckingfast.co/xyz987">No Fragment</a>
          </body>
        </html>
        """
        mock_resp = MagicMock()
        mock_resp.text = html
        mock_resp.raise_for_status.return_value = None

        with patch("core.requests.get", return_value=mock_resp):
            title, items = core.fetch_fitgirl_links("https://fitgirl-repacks.site/test-game/")

        self.assertEqual(title, "Test Game")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].display_name, "xyz987")

    def test_fetch_fitgirl_links_invalid_url_and_no_mirror(self):
        with self.assertRaises(ValueError):
            core.fetch_fitgirl_links("not-a-url")

        mock_resp = MagicMock()
        mock_resp.text = "<html><body><div class='dlinks'><a href='https://example.com/a'>a</a></div></body></html>"
        mock_resp.raise_for_status.return_value = None

        with patch("core.requests.get", return_value=mock_resp):
            with self.assertRaises(ValueError):
                core.fetch_fitgirl_links("https://fitgirl-repacks.site/no-mirror/")

    def test_fetch_fitgirl_links_timeout(self):
        with patch("core.requests.get", side_effect=requests.exceptions.Timeout("timed out")):
            with self.assertRaises(RuntimeError):
                core.fetch_fitgirl_links("https://fitgirl-repacks.site/timeout/")

    def test_detect_chromium_browser_rejects_firefox(self):
        real_browser = core.detect_chromium_browser()
        self.assertIsNotNone(real_browser)
        self.assertIn(os.path.basename(real_browser).lower(), core.CHROMIUM_EXES)

        with patch("core._get_registry_default_browser", return_value=r"C:\Program Files\Mozilla Firefox\firefox.exe"):
            fallback = core.detect_chromium_browser()
            self.assertIsNotNone(fallback)
            self.assertNotEqual(os.path.basename(fallback).lower(), "firefox.exe")
            self.assertIn(os.path.basename(fallback).lower(), core.CHROMIUM_EXES)

    def test_get_profile_dir_and_suggest_filename(self):
        profile_dir = core.get_profile_dir()
        local_app_data = os.environ.get("LOCALAPPDATA")
        if os.name == "nt" and local_app_data:
            self.assertTrue(profile_dir.startswith(local_app_data))
        self.assertNotIn("_MEI", profile_dir)

        fname = core.suggest_txt_filename('The Witcher 3: Wild Hunt / Complete?*')
        self.assertTrue(fname.endswith("_direct_links.txt"))
        for bad in '<>:"/\\|?*':
            self.assertNotIn(bad, fname)


if __name__ == "__main__":
    unittest.main()
