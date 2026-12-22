# Manual

## Ask for what you need

| You want | Say |
|---|---|
| A quick look | `/look-at-this quick: best ways to organise Figma layers` |
| Proper research | `/look-at-this deep: why do people quit budgeting apps?` |
| One video | `/look-at-this read this one: <link>` |
| Other languages | Add "in Hindi and English" |
| Screens and interfaces | Add "show me what's on screen" |
| Viewer reactions | Add "and what do viewers say" |
| A document | Add "as a doc" |

## What you get

- The answer in a few lines
- Findings by theme, each with a timestamp link, the layer it came from and how sure it is
- Where videos disagree
- The videos used, why they were picked, and anything that couldn't be read

## Your notes

Every run is saved as Markdown in `~/look-at-this/Research`: one note per run, one per video, plus the frames. Open that folder as a vault in [Obsidian](https://obsidian.md) and the links between notes work. Obsidian is optional.

In the Claude app that folder doesn't last, so save the notes Claude sends you.

## Settings

Put these in `config.env`:

| Setting | What it does |
|---|---|
| `GEMINI_API_KEY` | Your free Gemini key |
| `LAT_HOME` | Where files go. Default `~/look-at-this` |
| `LAT_VAULT` | Where notes go, for example your own Obsidian vault |
| `LAT_TZ` | Time zone for dates, like `Asia/Kolkata` |

## Use the script yourself

```bash
python3 look-at-this/scripts/lat.py doctor
python3 look-at-this/scripts/lat.py search "figma auto layout" --n 5
python3 look-at-this/scripts/lat.py captions "https://youtu.be/VIDEO_ID"
python3 look-at-this/scripts/lat.py look VIDEO_ID --at 75,130
```

`--help` lists everything. If an id starts with a hyphen, use the full link.

## If something goes wrong

| Problem | Try |
|---|---|
| "YouTube blocked this machine" | Add a Gemini key, or use Claude Code on your own computer |
| No captions found | It moves on to audio or `watch`. Both can need the key |
| Works one day, breaks the next | YouTube changes often. Run `pip install -U yt-dlp` |
| Too slow | Ask for "quick", or fewer videos |
| A finding looks wrong | Click its timestamp, then tell Claude what you saw |
