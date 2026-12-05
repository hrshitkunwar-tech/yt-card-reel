#!/usr/bin/env python3
"""Render a YouTube-style video result card (thumbnail, duration badge, progress bar,
title, channel, views, age) as a transparent PNG for compositing into short videos.

Offline, from a metadata JSON file and a local thumbnail:
  yt-card --meta meta.json --thumb thumb.jpg -o card.png

From a URL (needs yt-dlp on PATH and network access):
  yt-card "https://www.youtube.com/watch?v=..." -o card.png

The metadata JSON uses yt-dlp's field names: title, channel, view_count, duration
(seconds), upload_date (YYYYMMDD) and optionally thumbnail (URL or file path).
"""
import argparse
import datetime
import io
import json
import os
import shutil
import subprocess
import sys
import urllib.request

from PIL import Image, ImageDraw, ImageFont

__version__ = "0.1.0"

BASE_W = 780  # layout constants below are in pixels at this width and scale with --width
BG = (15, 15, 15, 255)
TITLE_FG = (240, 240, 240)
META_FG = (170, 170, 170)
RED = (255, 0, 0, 255)

# Tried in order when --font is not given. (regular, bold) pairs.
FONT_CANDIDATES = [
    ("/System/Library/Fonts/HelveticaNeue.ttc", 0, "/System/Library/Fonts/HelveticaNeue.ttc", 1),
    ("/System/Library/Fonts/Helvetica.ttc", 0, "/System/Library/Fonts/Helvetica.ttc", 1),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 0,
     "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0),
    ("/usr/share/fonts/dejavu/DejaVuSans.ttf", 0, "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf", 0),
    ("C:\\Windows\\Fonts\\arial.ttf", 0, "C:\\Windows\\Fonts\\arialbd.ttf", 0),
]


class CardError(Exception):
    """Raised for missing input, bad metadata or a failed fetch."""


def format_duration(seconds):
    """Format seconds as M:SS, or H:MM:SS for an hour or more."""
    s = max(0, int(round(seconds or 0)))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def format_views(n):
    """Format a view count the way result cards do: 950, 12K, 1.2M, 3.4B."""
    n = int(n or 0)
    if n >= 1_000_000_000:
        return f"{n / 1e9:.1f}B"
    if n >= 1_000_000:
        return f"{n / 1e6:.1f}M"
    if n >= 1_000:
        return f"{n // 1000}K"
    return str(n)


def _plural(n, unit):
    return f"{n} {unit}{'' if n == 1 else 's'} ago"


def format_age(upload_date, today=None):
    """Turn a YYYYMMDD upload date into '3 days ago', '2 months ago', '1 year ago'."""
    if not upload_date:
        return ""
    try:
        up = datetime.datetime.strptime(str(upload_date), "%Y%m%d").date()
    except ValueError:
        raise CardError(f"upload_date must be YYYYMMDD, got {upload_date!r}")
    today = today or datetime.date.today()
    days = (today - up).days
    if days < 1:
        return "today"
    if days < 7:
        return _plural(days, "day")
    if days < 30:
        return _plural(days // 7, "week")
    if days < 365:
        return _plural(max(1, days // 30), "month")
    return _plural(days // 365, "year")


def fit_text(draw, text, font, max_width, ellipsis="\u2026"):
    """Truncate text with an ellipsis so it fits within max_width pixels."""
    if draw.textlength(text, font=font) <= max_width:
        return text
    while text and draw.textlength(text + ellipsis, font=font) > max_width:
        text = text[:-1]
    return text.rstrip() + ellipsis


def load_fonts(font=None, font_bold=None):
    """Return a callable f(size, bold) -> ImageFont.

    Uses --font/--font-bold if given, else the first system font found, else Pillow's
    built-in font (needs Pillow 10.1+ for sizing).
    """
    if font:
        reg = (font, 0)
        bold = (font_bold or font, 0)
    else:
        reg = bold = None
        for rp, ri, bp, bi in FONT_CANDIDATES:
            if os.path.exists(rp):
                reg = (rp, ri)
                bold = (bp, bi) if os.path.exists(bp) else (rp, ri)
                break

    def get(size, is_bold=False):
        spec = bold if is_bold else reg
        if spec:
            try:
                return ImageFont.truetype(spec[0], size, index=spec[1])
            except OSError:
                if font:
                    raise CardError(f"cannot load font {spec[0]}")
        try:
            return ImageFont.load_default(size=size)
        except TypeError:  # Pillow < 10.1
            return ImageFont.load_default()

    return get


def render_card(meta, thumb, fonts, width=BASE_W, today=None, progress=0.35):
    """Draw the card and return an RGBA image with rounded transparent corners."""
    k = width / BASE_W
    px = lambda v: max(1, int(round(v * k)))  # noqa: E731
    th = thumb.convert("RGB").resize((width, int(width * 9 / 16)), Image.LANCZOS)
    tw, thh = th.size
    card_h = thh + px(150)
    radius = px(22)

    img = Image.new("RGBA", (width, card_h), BG)
    tmask = Image.new("L", th.size, 0)
    ImageDraw.Draw(tmask).rounded_rectangle([0, 0, tw - 1, thh - 1], radius, fill=255)
    img.paste(th, (0, 0), tmask)
    d = ImageDraw.Draw(img)

    badge_font = fonts(px(30), True)
    dur = format_duration(meta.get("duration", 0))
    bw = int(d.textlength(dur, font=badge_font)) + px(22)
    d.rounded_rectangle([width - bw - px(14), thh - px(52), width - px(14), thh - px(12)],
                        px(8), fill=(0, 0, 0, 210))
    d.text((width - bw - px(3), thh - px(47)), dur, font=badge_font, fill="white")

    if progress > 0:
        d.rectangle([0, thh - px(4), int(width * min(progress, 1.0)), thh], fill=RED)

    title_font = fonts(px(34), True)
    title = fit_text(d, str(meta.get("title", "")), title_font, width - px(44))
    d.text((px(22), thh + px(16)), title, font=title_font, fill=TITLE_FG)

    parts = [str(meta.get("channel") or meta.get("uploader") or "")]
    if meta.get("view_count") is not None:
        parts.append(f"{format_views(meta['view_count'])} views")
    age = format_age(meta.get("upload_date"), today)
    if age:
        parts.append(age)
    line = " \u00b7 ".join(p for p in parts if p)
    meta_font = fonts(px(28), False)
    d.text((px(22), thh + px(72)), fit_text(d, line, meta_font, width - px(44)),
           font=meta_font, fill=META_FG)

    mask = Image.new("L", (width, card_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, width - 1, card_h - 1], radius, fill=255)
    img.putalpha(mask)
    return img


def fetch_meta(url, timeout=120):
    """Fetch metadata JSON for a video URL with yt-dlp (no download)."""
    if shutil.which("yt-dlp") is None:
        raise CardError("yt-dlp not found on PATH; install it or use --meta/--thumb")
    r = subprocess.run(["yt-dlp", "--dump-json", "--skip-download", "--no-playlist", url],
                       capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0 or not r.stdout.strip():
        raise CardError(f"yt-dlp failed: {r.stderr.strip()[-500:]}")
    return json.loads(r.stdout.splitlines()[0])


def load_thumb(src, timeout=30):
    """Open a thumbnail from a file path or an http(s) URL."""
    if src.startswith(("http://", "https://")):
        with urllib.request.urlopen(src, timeout=timeout) as resp:
            return Image.open(io.BytesIO(resp.read()))
    if not os.path.exists(src):
        raise CardError(f"thumbnail not found: {src}")
    return Image.open(src)


def build_parser():
    """Return the CLI argument parser."""
    ap = argparse.ArgumentParser(
        prog="yt-card",
        description="Render a YouTube-style video result card as a transparent PNG.")
    ap.add_argument("url", nargs="?", help="video URL (needs yt-dlp); omit when using --meta")
    ap.add_argument("-o", "--out", required=True, help="output PNG path")
    ap.add_argument("--meta", help="metadata JSON file (yt-dlp field names)")
    ap.add_argument("--thumb", help="thumbnail image path or URL (overrides meta 'thumbnail')")
    ap.add_argument("--width", type=int, default=BASE_W, help=f"card width px (default {BASE_W})")
    ap.add_argument("--progress", type=float, default=0.35,
                    help="red watched-bar fraction 0-1, 0 to hide (default 0.35)")
    ap.add_argument("--font", help="TrueType/OpenType font for regular text")
    ap.add_argument("--font-bold", help="font for title and duration (default: --font)")
    ap.add_argument("--today", help="reference date YYYY-MM-DD for the age text (default: today)")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return ap


def main(argv=None):
    """CLI entry point. Returns a process exit code."""
    a = build_parser().parse_args(argv)
    try:
        if a.meta:
            with open(a.meta, encoding="utf-8") as fh:
                meta = json.load(fh)
        elif a.url:
            meta = fetch_meta(a.url)
        else:
            raise CardError("give a video URL or --meta FILE")
        thumb_src = a.thumb or meta.get("thumbnail")
        if thumb_src:
            thumb = load_thumb(thumb_src)
        else:
            thumb = Image.new("RGB", (16, 9), (60, 60, 60))
        today = datetime.date.fromisoformat(a.today) if a.today else None
        card = render_card(meta, thumb, load_fonts(a.font, a.font_bold), a.width, today,
                           a.progress)
    except (CardError, OSError, ValueError) as e:
        sys.stderr.write(f"error: {e}\n")
        return 1
    card.save(a.out)
    print(f"card: {a.out} {card.size[0]}x{card.size[1]} | {str(meta.get('title', ''))[:50]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
