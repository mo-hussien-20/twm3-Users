# Twm3 - Users

Find where a username appears across hundreds of platforms, in a clean dark
desktop app. Social media (Facebook, Instagram, Telegram, TikTok, X, YouTube,
Snapchat) and work platforms (LinkedIn, GitHub) are checked first; everything
else from the site list follows below.

![Twm3 - Users screenshot](docs/screenshot.png)

📺 **Video walkthrough:** [شاهد شرح الأداة على يوتيوب]((https://youtu.be/-QZqh-0kHVI))

## Features

- Checks 480+ platforms, using the open-source site list from the
  [Sherlock Project](https://github.com/sherlock-project/sherlock)
- A built-in control test (a random username) flags sites that answer "found"
  for everything, instead of reporting a false positive
- Username variations (`mo_hussien_20` -> `mohussien20`, `mo.hussien20`, ...)
- Search history, with the ability to re-run or compare two searches
- Export to HTML (a styled report), CSV, JSON, or plain text
- Optional HTTP/SOCKS proxy support
- Sound + taskbar alert when a scan finishes
- Adjustable thread count, and an "include adult sites" switch (off by default)

## How to use

1. **Open the app.** Either run `Twm3-Users.exe` (no installation needed), or
   run it from source — see [Run from source](#run-from-source) below.
2. **Type a username** (without `@`) in the search box.
3. Optionally turn on:
   - **Adult sites** — include NSFW platforms in the scan (off by default)
   - **Try variations** — also try common variations of the username
     (e.g. `mo_hussien_20` → `mohussien20`, `mo.hussien20`)
   - Adjust the **Threads** slider — more threads scan faster, but a very high
     number can get you rate-limited by some sites; 10–20 works well
4. Press **Search** (or hit Enter). Watch the progress bar — you can press
   **Stop** at any time.
5. Read the results:
   - **Found** (green) — the account exists
   - **Not found** — no account with that username
   - **Blocked / unverified** (amber) — the site blocked the automated
     request, or it answers "found" for any username; press **Open** to check
     by hand in your browser
   - **Not checked - open to verify** — a pinned platform (like Facebook)
     that isn't in the site list; press **Open** to check manually
6. Use the **Open** / **Copy** buttons on any result to visit the profile or
   copy its link.
7. Press **Export** to save the results as an HTML report, CSV, JSON, or
   plain text.

### History, Settings, About

- **History** (top right, or `Ctrl+H`): every past search is saved here. Tick
  one entry to **view** or **re-run** it, or tick two to **compare** them (see
  what accounts appeared or disappeared between the two searches).
- **Settings**: set an HTTP/SOCKS proxy (with a **Test** button to confirm it
  works), and toggle the finish sound/taskbar alert.
- **About**: app version and links to the Twm3 channels.

### Keyboard shortcuts

| Shortcut | Action |
|---|---|
| `Enter` | Start the search |
| `Ctrl+E` | Export results |
| `Ctrl+H` | Open history |
| `Esc` | Stop the current scan |

## Requirements

- Python 3.10 or newer (Windows, macOS, or Linux)
- The packages in `requirements.txt`

## Run from source

```bash
pip install -r requirements.txt
python app.py
```

## Build a Windows .exe

Place `icon.ico` and an `icons/` folder (platform logos, optional) next to
`app.py`, then run:

```bat
build.bat
```

This installs the requirements and builds `dist\Twm3-Users.exe` with
PyInstaller, bundling `data.json`, the icon, and customtkinter's theme files.
Run `build.bat debug` instead to get a build with a console window, useful
for seeing errors while testing.

## Project files

| File | Purpose |
|---|---|
| `app.py` | The GUI (customtkinter) |
| `engine.py` | Checks a single site for a username (with optional proxy) |
| `tools.py` | Username variations, history, config, and the HTML report builder |
| `data.json` | The site list (from Sherlock Project, MIT licensed) |
| `build.bat` | One-click Windows build script |

Settings and search history are stored in `%APPDATA%\Twm3-Users\` (Windows) or
the equivalent user config directory on other platforms.

## Responsible use

This tool only checks **publicly accessible** profile pages — it does not
access private data, passwords, or anything behind a login. Use it only on
accounts you own, or for legitimate, consensual research (e.g. OSINT
training, CTFs). Searching for a person without their consent can be unlawful
depending on your jurisdiction and intent; you are responsible for complying
with the terms of service of every platform you check and with applicable
law.

## Credits

- Site list adapted from [Sherlock Project](https://github.com/sherlock-project/sherlock) (MIT License)
- Built by [Twm3](https://www.twm3.org)

## License

MIT — see [LICENSE](LICENSE).
