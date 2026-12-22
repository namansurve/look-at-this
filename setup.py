#!/usr/bin/env python3
"""Easy setup for look-at-this. Run:  python3 setup.py   (Windows: python setup.py)

Asks for your Gemini key, checks it, then installs the skill for Claude Code
and/or makes a private zip to upload to the Claude app. The key goes only into
files on this computer, and to Google once, to check that it works.
"""
import getpass, os, shutil, sys, urllib.error, urllib.request, zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent
SKILL = REPO / "look-at-this"
SKIP = {"__pycache__", ".DS_Store", "config.env"}


def check(key):
    req = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models",
                                 headers={"x-goog-api-key": key})
    try:
        urllib.request.urlopen(req, timeout=20)
        return True, "The key works."
    except urllib.error.HTTPError as e:
        return False, f"Google refused that key (error {e.code})."
    except Exception:
        return None, "Could not reach Google to check the key. Keeping it anyway."


def ask_key():
    print("\nStep 1. Your free Gemini key")
    print("  Get one at https://aistudio.google.com/apikey (sign in, then Create API key).")
    print("  Nothing shows while you paste, that is normal. Press Enter to skip.\n")
    while True:
        key = getpass.getpass("  Paste your key: ").strip().strip("\"'")
        if not key:
            print("  Skipped. Captions research still works. Run this again to add a key.")
            return None
        if any(c.isspace() for c in key):
            print("  That has spaces in it. Copy only the key and try again.")
            continue
        ok, msg = check(key)
        print("  " + msg)
        if ok is not False:
            return key


def files():
    for f in sorted(SKILL.rglob("*")):
        if f.is_file() and not SKIP & set(f.relative_to(SKILL).parts):
            yield f, f.relative_to(SKILL)


def config(key):
    return f"GEMINI_API_KEY={key}\n"


def private(path):
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def install_code(key):
    dst = Path.home() / ".claude" / "skills" / "look-at-this"
    for f, rel in files():
        (dst / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dst / rel)
    if key:
        (dst / "config.env").write_text(config(key), encoding="utf-8")
        private(dst / "config.env")
    print(f"  Installed in {dst}\n  In Claude Code, type /look-at-this")


def make_zip(key):
    out = REPO / ("look-at-this-PRIVATE.zip" if key else "look-at-this-no-key.zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f, rel in files():
            z.write(f, (Path("look-at-this") / rel).as_posix())
        if key:
            z.writestr("look-at-this/config.env", config(key))
    private(out)
    print(f"  Made {out}\n  Upload it in Claude (see docs/INSTALL.md).")
    if key:
        print("  Your key is inside this zip, so don't send it to anyone.")


def main():
    if not (SKILL / "SKILL.md").exists():
        sys.exit("Can't find the look-at-this folder next to setup.py. Download the whole repo.")
    print("look at this - setup")
    key = ask_key()
    print("\nStep 2. Where do you use Claude?\n  1  Claude app or website\n  2  Claude Code\n  3  Both\n")
    while (c := input("  Type 1, 2 or 3: ").strip()) not in {"1", "2", "3"}:
        pass
    print()
    if c in "13":
        make_zip(key)
    if c in "23":
        install_code(key)
    print("\nDone. Try: /look-at-this what do people struggle with in Figma auto layout?")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nStopped. Nothing else was changed.")
