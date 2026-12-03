---
name: install-shortcut
description: Put a desktop shortcut (Windows) that opens the AI Weekly index page as a Chrome app window with the AI Weekly icon. Use when the user asks to install, add or recreate the AI news desktop shortcut or app.
argument-hint: "[optional: shortcut name, default \"AI Weekly\"]"
disable-model-invocation: true
---

# Install the AI Weekly desktop shortcut

Create a Windows desktop shortcut that opens the digest's `index.html` in its own
Chrome app window (`chrome.exe --app="file:///…/index.html"`), with the plugin's
icon.

1. **Output folder (`OUT`):** the `AI_NEWS_DIR` environment variable if set,
   otherwise `~/ai-news`. This is the same rule the `weekly-ai-news` skill uses.
2. **Script:** `../weekly-ai-news/scripts/news_tools.py`, relative to this skill's
   base directory (shown when the skill loads). Run it with `python3`, or
   `python` if `python3` is not found.
3. If `OUT/index.html` does not exist yet, tell the user to run
   `/ai-news:weekly-ai-news` first and stop.
4. Run:
   ```
   python3 SCRIPT shortcut --dir OUT
   ```
   If `$ARGUMENTS` is non-empty, add `--name "$ARGUMENTS"`. The script finds
   Chrome (falling back to Edge). It copies the icon to `OUT/favicon.ico` and
   writes `<Desktop>/<name>.lnk`, replacing any existing shortcut with that name.
5. Report the shortcut path and which browser it uses. If the script reports
   that no browser was found, ask the user for the path to `chrome.exe` and rerun
   with `--browser "<path>"`. On macOS or Linux, say that only Windows is
   supported for now.
