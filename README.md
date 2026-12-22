# Look at This

**YouTube research for Claude that also checks what's on the screen.**

Most tools only read a video's captions, so they miss it when someone says "look, it's this button here". This skill reads in layers and gives you findings with links to the exact second.

| Layer | What it does | When |
|---|---|---|
| 1. Captions | Reads what was said | Always |
| 2. Audio | Transcribes parts without captions | Only for gaps |
| 3. Visuals | Looks at frames of the video | Only when the screen matters |

Then Claude checks the answers against each other before writing anything down.

## Install

**1. Get a free Gemini key** at [aistudio.google.com/apikey](https://aistudio.google.com/apikey). It takes about 2 minutes: [step by step](docs/API-KEY.md). You can skip this and add it later.

**2. Download this repo** (green **Code** button > **Download ZIP**, then unzip) and run the setup in that folder. You need [Python](https://www.python.org/downloads/).

```bash
python3 setup.py
```

On Windows, use `python setup.py`. It asks for your key, checks it, and sets up the Claude app, Claude Code, or both.

**No Python, or no key?** [Download the ready zip](https://github.com/namansurve/look-at-this/raw/main/dist/look-at-this.zip) and upload it at [claude.ai/plugins](https://claude.ai/plugins). Captions research works straight away.

Click-by-click steps are in the [install guide](docs/INSTALL.md).

## Use it

```
/look-at-this what do beginners struggle with in Figma auto layout?
```

```
/look-at-this deep: how do small creators light their desk videos? Hindi and English
```

It only runs when you call it, so saying "look at this screenshot" won't set it off. More in the [manual](docs/MANUAL.md).

## With and without a key

| | No key | Free Gemini key |
|---|---|---|
| Search, captions, comments, notes | Yes | Yes |
| Looking at frames | Claude reads them itself | Gemini reads, Claude checks |
| Audio without captions | With faster-whisper installed | Yes |
| Backup when YouTube blocks | No | Yes |

## Good to know

- **Your key stays with you.** It's only in a file on your computer and in the private zip you upload to your own Claude. This repo has no key in it, and git is set to ignore yours.
- **YouTube often blocks cloud computers,** including the one the Claude app uses. Then you need the key, so Gemini can watch the video instead. Running it in Claude Code on your own computer is the most reliable.
- **Gemini's free tier has limits,** and Google may use what you send on the free tier to improve its products. Check their terms, and don't use it for private videos.
- **For research on public videos.** Follow YouTube's terms and respect creators' work.

## ChatGPT, Gemini or another AI

This skill is made for Claude first. A skill is mostly plain instructions, though, so you can ask your own AI to adapt it. This one also runs a Python script, so your AI needs to be able to run code with internet access. Paste this:

```
Read this Claude skill: https://github.com/namansurve/look-at-this
Start with look-at-this/SKILL.md. Tell me which parts you can do here and which you can't, then adapt it into instructions I can save and use with you. Don't pretend a missing tool works.
```

If your AI can't open links, copy the text of [`look-at-this/SKILL.md`](look-at-this/SKILL.md) into the chat. Results vary, because I've only used it with Claude.

## Thanks

Built on [yt-dlp](https://github.com/yt-dlp/yt-dlp), [ffmpeg](https://ffmpeg.org) and [faster-whisper](https://github.com/SYSTRAN/faster-whisper). I studied [TubeScout](https://github.com/not0lucky/tubescout) and yt-mcp-server before designing it.

## Licence

[MIT](LICENSE), made by Naman Surve. Use it, change it, share it, just keep the credit. Found a problem or have an idea? Open an issue. Please don't put keys or private information in it.
