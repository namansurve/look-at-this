# Get your free Gemini key

The key lets the skill look at what's on screen, and watch videos when YouTube blocks it. You can use the skill without one.

## 1. Make the key

1. Go to [aistudio.google.com/apikey](https://aistudio.google.com/apikey) and sign in with a Google account.
2. New accounts often get a key automatically. If not, click **Create API key** and follow the steps.
3. Copy it. **Don't set up billing.** A project without billing stays on the free tier.

## 2. Add it to the skill

**Easy way:** run `python3 setup.py` in the repo folder and paste the key when asked.

**By hand:**

1. In the `look-at-this` folder (the inner one, next to `SKILL.md`), make a copy of `config.example.env`.
2. Name the copy `config.env`.
3. Open it in a text editor and replace `PASTE_YOUR_KEY_HERE` with your key. Save.
4. For the Claude app, zip that inner folder again and upload it. For Claude Code, copy the folder to `~/.claude/skills`.

Some text editors add `.txt` to the end. Make sure the name is exactly `config.env`.

**If you know environment variables:** set `GEMINI_API_KEY`. It wins over the file.

## 3. Check it

Ask Claude: `Use look at this and run doctor.` You should see "Everything works."

## Keep it safe

- Don't paste the key in a chat, a screenshot or a GitHub issue.
- Don't share a zip with `PRIVATE` in its name. Your key is inside.
- Think it leaked? Delete it on the same Google page, make a new one, and run `setup.py` again.

## If it's refused

| Message | Fix |
|---|---|
| Google refused the key (400 or 403) | Copy it again without spaces, or make a new one |
| Failed on every model, 429 | The free limit is used up. Wait and try later |
| Free tier unavailable | Google may want your age or account verified first, check AI Studio |
