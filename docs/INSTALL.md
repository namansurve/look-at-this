# Install Look at This

## Easy setup, for everyone with Python

1. [Get your free Gemini key](API-KEY.md), or skip it for now.
2. On the repo page, click the green **Code** button > **Download ZIP**, then unzip it.
3. Open a terminal in that folder:
   - **Mac:** right-click the folder > Services > New Terminal at Folder
   - **Windows:** open the folder, type `cmd` in the address bar, press Enter
4. Run `python3 setup.py` (Windows: `python setup.py`) and answer two questions.

For Claude Code, you're done. For the Claude app, setup makes `look-at-this-PRIVATE.zip`. Upload it with the steps below.

## Claude app or website

1. **Turn on skills.** In Claude, go to Settings > Capabilities and switch on **Code execution and file creation** (newer versions call it **Create and edit files**).
2. **Get the zip.** Use the one `setup.py` made, or [download the version without a key](https://github.com/namansurve/look-at-this/raw/main/dist/look-at-this.zip). Don't unzip it.
3. **Upload it.** Open [claude.ai/plugins](https://claude.ai/plugins) (Plugins in the sidebar), click **Add**, then **Upload plugin**, and choose the zip.
   - If your sidebar says **Customize** instead: Customize > Skills > **+** > **Create skill** > **Upload a skill**.
4. **Check it's on** in your skills list, then start a new chat.

On a work or school account, an admin may need to allow skills first. Menus can move, so if yours look different, see [Claude's own guide](https://support.claude.com/en/articles/12512180-use-skills-in-claude).

## Claude Code

**Easiest:** paste this into Claude Code.

```
Install the skill from https://github.com/namansurve/look-at-this into my personal skills folder (~/.claude/skills). Show me what it does before you install it.
```

**Or by hand, Mac and Linux:**

```bash
git clone https://github.com/namansurve/look-at-this.git
mkdir -p ~/.claude/skills
cp -r look-at-this/look-at-this ~/.claude/skills/
```

**Windows (PowerShell):**

```powershell
git clone https://github.com/namansurve/look-at-this.git
New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
Copy-Item -Recurse -Force look-at-this\look-at-this "$HOME\.claude\skills\"
```

Type `/look-at-this` to use it. If it doesn't show up, run `/reload-skills`.

To add your key, see [API-KEY.md](API-KEY.md).

## Extra tools for Claude Code

The skill installs yt-dlp when it needs it. For frames and audio you also need ffmpeg:

- **Mac:** `brew install ffmpeg`
- **Windows:** `winget install ffmpeg`
- **Linux:** `sudo apt install ffmpeg`

To transcribe audio on your own computer without Gemini: `pip install faster-whisper`. The first use downloads a speech model.

## Check that it works

Ask: `Use look at this and run doctor.` It lists what works and how to fix the rest.

If it says YouTube can't be reached on a Team or Enterprise account, an owner may need to allow these in the organization's network settings: `youtube.com`, `googlevideo.com`, `ytimg.com`, `suggestqueries.google.com`, `generativelanguage.googleapis.com`, plus the package managers.

## Update or remove

- **Claude app:** delete the old one in your skills list (**...** > Delete), then upload the new zip.
- **Claude Code:** repeat the install steps to update. To remove it, delete the folder `~/.claude/skills/look-at-this`.

Notes stay in `~/look-at-this` until you delete that folder.
