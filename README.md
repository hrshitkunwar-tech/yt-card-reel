# yt-card-reel

[![tests](https://github.com/hrshitkunwar-tech/yt-card-reel/actions/workflows/test.yml/badge.svg)](https://github.com/hrshitkunwar-tech/yt-card-reel/actions/workflows/test.yml) [![secret scan](https://github.com/hrshitkunwar-tech/yt-card-reel/actions/workflows/secret-scan.yml/badge.svg)](https://github.com/hrshitkunwar-tech/yt-card-reel/actions/workflows/secret-scan.yml) [![release](https://img.shields.io/github/v/release/hrshitkunwar-tech/yt-card-reel)](https://github.com/hrshitkunwar-tech/yt-card-reel/releases) [![licence: MIT](https://img.shields.io/badge/licence-MIT-blue)](LICENSE) [![python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)](pyproject.toml)

A command-line tool that renders a YouTube-style video result card as a transparent PNG, ready to overlay on a short video.

## What it does

- Draws a card with the thumbnail, a duration badge, a red watched bar, the title, and a line with the channel, view count and age.
- Rounds the corners and saves with transparency, so the card can sit over any background.
- Cuts the title and metadata line to the card width with an ellipsis.
- Reads metadata from a JSON file that uses yt-dlp's field names, so it works offline. Or it fetches metadata for a URL through yt-dlp.
- Ships a Claude Code skill (`SKILL.md`) for listicle videos that time each card to the voiceover line that mentions it.

## 30-second quickstart

Needs Python 3.9+ and Pillow 10.1+.

```bash
pip install .
yt-card --meta docs/example-meta.json --thumb your-thumb.jpg -o card.png
```

With a URL instead (needs `yt-dlp` on PATH and network access):

```bash
pip install ".[url]"
yt-card "https://www.youtube.com/watch?v=VIDEO_ID" -o card.png
```

Or run the script directly: `python3 card_maker.py ...`

Run the tests with `python3 -m unittest discover -s tests -v`. They run offline with synthetic thumbnails, URL mode is tested with a mocked yt-dlp call, and the ffmpeg overlay test is skipped if ffmpeg is not installed.

## Example output

The input is a synthetic 1280x720 thumbnail, a gradient with a circle drawn by Pillow, plus the metadata in [docs/example-meta.json](docs/example-meta.json):

```json
{
  "title": "How a synthetic test card renders with a long title that needs trimming",
  "channel": "Example Channel",
  "view_count": 48210,
  "duration": 754,
  "upload_date": "20260915"
}
```

```bash
yt-card --meta example-meta.json --thumb thumb.png -o card.png --today 2026-12-05
```

Output:

```
card: card.png 780x588 | How a synthetic test card renders with a long titl
```

The rendered card is [docs/example-card.png](docs/example-card.png). The title is cut to fit, `754` seconds shows as `12:34`, `48210` views as `48K views`, and the upload date as `2 months ago`.

To place it on a video for a time window with ffmpeg:

```bash
ffmpeg -i base.mp4 -loop 1 -i card.png \
  -filter_complex "[0][1]overlay=x=(W-w)/2:y=(H-h)/2:enable='between(t,1.2,4.8)'" \
  -t 6 -c:a copy out.mp4
```

## Options

| Flag | What it does |
|---|---|
| `URL` | Video URL. Metadata is fetched with `yt-dlp --dump-json --skip-download`. |
| `--meta FILE` | Metadata JSON: `title`, `channel` (or `uploader`), `view_count`, `duration` (seconds), `upload_date` (YYYYMMDD), optional `thumbnail` (URL or path). |
| `--thumb PATH_OR_URL` | Thumbnail image. Overrides `thumbnail` in the metadata. Without either, a grey placeholder is used. |
| `-o, --out FILE` | Output PNG. Required. |
| `--width PX` | Card width. Default 780. Everything else scales with it. |
| `--progress F` | Watched-bar length as a fraction from 0 to 1. Default 0.35. `0` hides it. |
| `--font FILE`, `--font-bold FILE` | Fonts for body text, and for the title and badge. |
| `--today YYYY-MM-DD` | Reference date for the age text, for reproducible renders. |

Exit codes: `0` ok, `1` missing input, bad metadata, or a failed fetch.

## Limits

- This is not affiliated with or endorsed by YouTube. The card imitates the look of a result card. Thumbnails, titles and channel names belong to their owners. Use cards for commentary or recommendation, credit the creators, and check the platform's terms where you publish.
- The layout is an approximation of the card, not a copy of YouTube's current UI, and it does not change when YouTube does.
- URL mode depends on yt-dlp and on the site responding. It sends the URL to the video host. The offline mode sends nothing.
- Fonts: without `--font`, it uses the first of Helvetica Neue or Helvetica (macOS), DejaVu Sans (Linux) or Arial (Windows) that exists. If none is found it falls back to Pillow's built-in font, which has no bold weight.
- One line of title only. Long titles are cut, not wrapped.
- View counts are rounded down to K, and to one decimal for M and B. Ages are approximate: 30-day months, 365-day years.
- It renders still PNGs only. Animation and timing are left to your editor or ffmpeg.

## Why not a screenshot?

A screenshot carries the page around the card, is fixed to one resolution, and needs cleanup before it can sit over video. This renders a clean transparent card at any width from metadata, and the same metadata file gives the same card every time.

## Licence

MIT. See [LICENSE](LICENSE). The Mindlyft name and logo are not covered by this licence.

---

Built by Mindlyft: https://mindlyft.io/r/gh
