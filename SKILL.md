---
name: yt-card-reel
description: Use for listicle-style short videos that recommend YouTube videos. Renders YouTube-style result cards (thumbnail, duration badge, red progress bar, title, channel, views, age) as transparent PNGs, then times each card to the voiceover line that mentions it.
---

# yt-card-reel

The script is `card_maker.py` in this skill's folder. Run it from there, or use
the `yt-card` command if the package is installed.

1. **One card per recommended video.**
   - From a URL (needs `yt-dlp` and network):
     `python3 card_maker.py "<video_url>" -o card_1.png`
   - Offline, from metadata you already have (yt-dlp field names: `title`,
     `channel`, `view_count`, `duration`, `upload_date`, optional `thumbnail`):
     `python3 card_maker.py --meta meta_1.json --thumb thumb_1.jpg -o card_1.png`
   - Pin the age text for reproducible renders with `--today YYYY-MM-DD`.
     Set `--width` to fit the frame (540 suits a 1080-wide vertical video at half width).
2. **Time each card to the voiceover.** Take the start and end of the line that
   names the video (word timestamps from a transcriber, or known line timings).
3. **Composite.** With ffmpeg, one overlay per card with an enable window:

   ```bash
   ffmpeg -i base.mp4 -loop 1 -i card_1.png \
     -filter_complex "[0][1]overlay=x=(W-w)/2:y=(H-h)/2:enable='between(t,1.2,4.8)'" \
     -t <base_duration> -c:a copy out.mp4
   ```

   Chain more inputs and overlays for more cards, or paste the PNGs in your own
   motion tool with an eased scale-in.
4. **Structure.** Hook that speaks to the viewer, the cards in sequence, a short call to action.

Look at each rendered card before compositing: titles are cut to fit the card
width, and the font falls back to Pillow's built-in face (no bold) if no system
font is found. Pass `--font` and `--font-bold` to control it.

The cards imitate YouTube's look and show other creators' thumbnails and
titles. Use them for commentary or recommendation, credit the creators, and do
not present the card as YouTube's own UI or imply endorsement.
