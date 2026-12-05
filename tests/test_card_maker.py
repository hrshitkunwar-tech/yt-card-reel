"""Offline tests for card_maker. All inputs are synthetic and generated in the test."""
import contextlib
import datetime
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image, ImageDraw  # noqa: E402

import card_maker as cm  # noqa: E402

TODAY = datetime.date(2026, 12, 5)
META = {
    "title": "Example video title for a synthetic test card",
    "channel": "Example Channel",
    "view_count": 1234567,
    "duration": 754,
    "upload_date": "20250101",
}


def synthetic_thumb(size=(1280, 720)):
    """A blue-to-green gradient with a yellow square."""
    w, h = size
    im = Image.new("RGB", size)
    d = ImageDraw.Draw(im)
    for x in range(w):
        d.line([(x, 0), (x, h)], fill=(0, int(255 * x / w), 200))
    d.rectangle([w // 3, h // 3, w // 2, h // 2], fill=(255, 220, 0))
    return im


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cm.main(argv)
    return code, out.getvalue(), err.getvalue()


class FormatTests(unittest.TestCase):
    def test_duration(self):
        self.assertEqual(cm.format_duration(0), "0:00")
        self.assertEqual(cm.format_duration(754), "12:34")
        self.assertEqual(cm.format_duration(3725), "1:02:05")
        self.assertEqual(cm.format_duration(None), "0:00")

    def test_views(self):
        self.assertEqual(cm.format_views(950), "950")
        self.assertEqual(cm.format_views(12_345), "12K")
        self.assertEqual(cm.format_views(1_234_567), "1.2M")
        self.assertEqual(cm.format_views(3_400_000_000), "3.4B")
        self.assertEqual(cm.format_views(None), "0")

    def test_age(self):
        self.assertEqual(cm.format_age("20261205", TODAY), "today")
        self.assertEqual(cm.format_age("20261204", TODAY), "1 day ago")
        self.assertEqual(cm.format_age("20261201", TODAY), "4 days ago")
        self.assertEqual(cm.format_age("20261120", TODAY), "2 weeks ago")
        self.assertEqual(cm.format_age("20261001", TODAY), "2 months ago")
        self.assertEqual(cm.format_age("20251101", TODAY), "1 year ago")
        self.assertEqual(cm.format_age("20201101", TODAY), "6 years ago")
        self.assertEqual(cm.format_age("", TODAY), "")
        with self.assertRaises(cm.CardError):
            cm.format_age("2025-01-01", TODAY)

    def test_fit_text(self):
        fonts = cm.load_fonts()
        d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
        f = fonts(30)
        self.assertEqual(cm.fit_text(d, "short", f, 1000), "short")
        long = "word " * 60
        fitted = cm.fit_text(d, long, f, 300)
        self.assertTrue(fitted.endswith("…"))
        self.assertLessEqual(d.textlength(fitted, font=f), 300)


class RenderTests(unittest.TestCase):
    def test_card_geometry_and_transparency(self):
        card = cm.render_card(META, synthetic_thumb(), cm.load_fonts(), today=TODAY)
        self.assertEqual(card.mode, "RGBA")
        thumb_h = int(780 * 9 / 16)
        self.assertEqual(card.size, (780, thumb_h + 150))
        alpha = card.getchannel("A")
        self.assertEqual(alpha.getpixel((0, 0)), 0)  # rounded corner
        self.assertEqual(alpha.getpixel((card.width - 1, card.height - 1)), 0)
        self.assertEqual(alpha.getpixel((card.width // 2, card.height // 2)), 255)
        # red progress bar on the bottom edge of the thumbnail, left side only
        r, g, b, _ = card.getpixel((50, thumb_h - 2))
        self.assertEqual((r > 200, g < 50, b < 50), (True, True, True))
        r, g, b, _ = card.getpixel((700, thumb_h - 2))
        self.assertFalse(r > 200 and g < 50)
        # text area below the thumbnail has light title pixels
        text_band = card.crop((0, thumb_h + 10, card.width, thumb_h + 70)).convert("L")
        self.assertGreater(text_band.getextrema()[1], 200)

    def test_width_scales(self):
        card = cm.render_card(META, synthetic_thumb(), cm.load_fonts(), width=390, today=TODAY)
        self.assertEqual(card.size, (390, int(390 * 9 / 16) + 75))

    def test_builtin_font_fallback(self):
        with mock.patch.object(cm, "FONT_CANDIDATES", []):
            card = cm.render_card(META, synthetic_thumb(), cm.load_fonts(), today=TODAY)
        self.assertEqual(card.size, (780, int(780 * 9 / 16) + 150))

    def test_bad_font_path_is_an_error(self):
        with self.assertRaises(cm.CardError):
            cm.load_fonts("/nonexistent/font.ttf")(20)

    def test_progress_zero_hides_bar(self):
        card = cm.render_card(META, synthetic_thumb(), cm.load_fonts(), today=TODAY, progress=0)
        thumb_h = int(780 * 9 / 16)
        r, g, b, _ = card.getpixel((50, thumb_h - 2))
        self.assertFalse(r > 200 and g < 50 and b < 50)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not on PATH")
class CompositeTests(unittest.TestCase):
    """The overlay recipe documented in SKILL.md and README.md works on a card."""

    def test_overlay_with_enable_window(self):
        tmp = tempfile.mkdtemp()
        try:
            card = os.path.join(tmp, "card.png")
            out = os.path.join(tmp, "out.mp4")
            cm.render_card(META, synthetic_thumb(), cm.load_fonts(), width=540,
                           today=TODAY).save(card)
            subprocess.run([
                "ffmpeg", "-v", "error", "-y",
                "-f", "lavfi", "-i", "color=c=0x202020:s=720x1280:r=10:d=3",
                "-loop", "1", "-i", card,
                "-filter_complex",
                "[0][1]overlay=x=(W-w)/2:y=(H-h)/2:enable='between(t,1,2)'",
                "-t", "3", "-pix_fmt", "yuv420p", out], check=True)
            frames = []
            for t in ("0.5", "1.5"):
                png = os.path.join(tmp, f"f{t}.png")
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", t, "-i", out,
                                "-frames:v", "1", png], check=True)
                with Image.open(png) as im:
                    frames.append(im.convert("L").getextrema()[1])
            self.assertLess(frames[0], 60)      # before the window: plain background
            self.assertGreater(frames[1], 150)  # inside the window: card visible
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def p(self, name):
        return os.path.join(self.tmp, name)

    def test_offline_meta_and_thumb(self):
        synthetic_thumb().save(self.p("thumb.png"))
        with open(self.p("meta.json"), "w") as fh:
            json.dump(META, fh)
        code, out, err = run_cli(["--meta", self.p("meta.json"), "--thumb", self.p("thumb.png"),
                                  "-o", self.p("card.png"), "--today", "2026-12-05"])
        self.assertEqual(code, 0, err)
        self.assertIn("780x588", out)
        with Image.open(self.p("card.png")) as im:
            self.assertEqual(im.mode, "RGBA")

    def test_thumbnail_path_inside_meta(self):
        synthetic_thumb().save(self.p("thumb.png"))
        meta = dict(META, thumbnail=self.p("thumb.png"))
        with open(self.p("meta.json"), "w") as fh:
            json.dump(meta, fh)
        code, _, err = run_cli(["--meta", self.p("meta.json"), "-o", self.p("card.png")])
        self.assertEqual(code, 0, err)

    def test_no_thumbnail_uses_placeholder(self):
        with open(self.p("meta.json"), "w") as fh:
            json.dump(META, fh)
        code, _, err = run_cli(["--meta", self.p("meta.json"), "-o", self.p("card.png")])
        self.assertEqual(code, 0, err)

    def test_missing_thumb_is_an_error(self):
        with open(self.p("meta.json"), "w") as fh:
            json.dump(META, fh)
        code, _, err = run_cli(["--meta", self.p("meta.json"), "--thumb", self.p("nope.png"),
                                "-o", self.p("card.png")])
        self.assertEqual(code, 1)
        self.assertIn("not found", err)

    def test_no_source_is_an_error(self):
        code, _, err = run_cli(["-o", self.p("card.png")])
        self.assertEqual(code, 1)
        self.assertIn("--meta", err)

    def test_url_mode_uses_yt_dlp_output(self):
        synthetic_thumb().save(self.p("thumb.png"))
        fake = subprocess.CompletedProcess([], 0, json.dumps(dict(META, thumbnail=self.p("thumb.png"))), "")
        with mock.patch.object(cm.shutil, "which", return_value="/usr/bin/yt-dlp"), \
                mock.patch.object(cm.subprocess, "run", return_value=fake) as run:
            code, out, err = run_cli(["https://example.invalid/watch?v=x", "-o", self.p("card.png")])
        self.assertEqual(code, 0, err)
        self.assertIn("--skip-download", run.call_args[0][0])

    def test_url_mode_without_yt_dlp(self):
        with mock.patch.object(cm.shutil, "which", return_value=None):
            code, _, err = run_cli(["https://example.invalid/watch?v=x", "-o", self.p("card.png")])
        self.assertEqual(code, 1)
        self.assertIn("yt-dlp", err)


if __name__ == "__main__":
    unittest.main()
