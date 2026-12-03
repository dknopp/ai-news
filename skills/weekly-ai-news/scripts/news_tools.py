#!/usr/bin/env python3
"""Helpers for the weekly-ai-news skill. Standard library only.

Subcommands
  youtube --since YYYY-MM-DD [--until YYYY-MM-DD]
      List videos from the tracked YouTube channels published in the window.
  meta URL [URL ...] [--download DIR]
      Read each page's title, preview image (og:image / twitter:image) and
      publish date. With --download, save each image into DIR and report the
      local file name.
  history --dir DIR [--weeks N]
      Print the stories covered in the last N weeks (default 4) from
      DIR/history.jsonl, oldest first.
  prune --dir DIR [--months N]
      Delete reports, image folders and history entries older than N months
      (default 6).
  index --dir DIR
      Rebuild DIR/index.html listing every report with its headline and TL;DR.
  shortcut --dir DIR [--name NAME] [--browser PATH]
      Windows: put a desktop shortcut that opens DIR/index.html as a Chrome
      (or Edge) app window, using the plugin's icon.
  artifact --dir DIR [--week YYYY-MM-DD]
      Stage a report (default: the latest) in DIR/artifact/ as index.html plus
      its images, ready to publish as a Claude artifact.

All output is JSON on stdout.
"""

import argparse
import datetime as dt
import hashlib
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

CHANNELS = {
    "IBM Technology": "UCKWaEZ-_VweaEx1j62do_vQ",
    "AI Engineer": "UCLKPca3kwwd-B59HNr-_lvA",
}

UA = "Mozilla/5.0 (compatible; weekly-ai-news/0.2)"
TIMEOUT = 20
IMAGE_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/avif": ".avif",
}
MAX_IMAGE_BYTES = 5 * 1024 * 1024


def fetch(url, limit=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        data = resp.read(limit) if limit else resp.read()
        return data, resp.headers.get_content_type(), resp.geturl()


def parse_date(s):
    return dt.date.fromisoformat(s[:10])


# --- youtube ---------------------------------------------------------------

def cmd_youtube(args):
    since = parse_date(args.since)
    until = parse_date(args.until) if args.until else dt.date.today()
    ns = {
        "a": "http://www.w3.org/2005/Atom",
        "yt": "http://www.youtube.com/xml/schemas/2015",
        "media": "http://search.yahoo.com/mrss/",
    }
    out, errors = [], []
    for name, cid in CHANNELS.items():
        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}"
        try:
            data, _, _ = fetch(url)
            root = ET.fromstring(data)
        except Exception as e:  # noqa: BLE001
            errors.append({"channel": name, "error": str(e)})
            continue
        for entry in root.findall("a:entry", ns):
            published = entry.findtext("a:published", "", ns)
            if not published or not (since <= parse_date(published) <= until):
                continue
            vid = entry.findtext("yt:videoId", "", ns)
            desc = entry.findtext("media:group/media:description", "", ns) or ""
            out.append({
                "channel": name,
                "title": entry.findtext("a:title", "", ns),
                "url": f"https://www.youtube.com/watch?v={vid}",
                "published": published[:10],
                "thumbnail": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
                "description": desc.strip()[:600],
            })
    out.sort(key=lambda v: v["published"], reverse=True)
    json.dump({"videos": out, "errors": errors}, sys.stdout, indent=2)


# --- meta ------------------------------------------------------------------

META_RE = re.compile(r"<meta\s+[^>]*>", re.I)
ATTR_RE = re.compile(r'([a-zA-Z:_-]+)\s*=\s*("([^"]*)"|\'([^\']*)\')')
TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)


def page_meta(page_html):
    found = {}
    for tag in META_RE.findall(page_html):
        attrs = {m[0].lower(): (m[2] or m[3]) for m in ATTR_RE.findall(tag)}
        key = (attrs.get("property") or attrs.get("name") or attrs.get("itemprop") or "").lower()
        if key and "content" in attrs and key not in found:
            found[key] = html.unescape(attrs["content"]).strip()
    title = found.get("og:title") or found.get("twitter:title")
    if not title:
        m = TITLE_RE.search(page_html)
        title = html.unescape(m.group(1)).strip() if m else None
    image = (found.get("og:image:secure_url") or found.get("og:image")
             or found.get("twitter:image") or found.get("twitter:image:src"))
    published = (found.get("article:published_time") or found.get("og:published_time")
                 or found.get("datepublished") or found.get("pubdate") or found.get("date"))
    return {
        "title": title,
        "image": image,
        "published": published,
        "site": found.get("og:site_name"),
        "description": (found.get("og:description") or found.get("description") or "")[:400] or None,
    }


def youtube_id(url):
    p = urllib.parse.urlparse(url)
    if p.netloc.endswith("youtu.be"):
        return p.path.lstrip("/") or None
    if "youtube.com" in p.netloc:
        return urllib.parse.parse_qs(p.query).get("v", [None])[0]
    return None


def download_image(img_url, dest_dir):
    data, ctype, _ = fetch(img_url, limit=MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("image larger than 5 MB")
    ext = IMAGE_TYPES.get(ctype)
    if not ext:
        raise ValueError(f"not an image ({ctype})")
    name = hashlib.sha1(img_url.encode()).hexdigest()[:16] + ext
    os.makedirs(dest_dir, exist_ok=True)
    with open(os.path.join(dest_dir, name), "wb") as f:
        f.write(data)
    return name


def cmd_meta(args):
    results = []
    for url in args.urls:
        item = {"url": url}
        try:
            vid = youtube_id(url)
            if vid:
                item.update(title=None, image=f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
                            published=None, site="YouTube", description=None)
            else:
                data, ctype, final = fetch(url, limit=2_000_000)
                if ctype not in ("text/html", "application/xhtml+xml"):
                    raise ValueError(f"not an HTML page ({ctype})")
                item.update(page_meta(data.decode("utf-8", "replace")))
                if item.get("image"):
                    item["image"] = urllib.parse.urljoin(final, item["image"])
            if args.download and item.get("image"):
                try:
                    item["local_image"] = download_image(item["image"], args.download)
                except Exception as e:  # noqa: BLE001
                    item["image_error"] = str(e)
        except Exception as e:  # noqa: BLE001
            item["error"] = str(e)
        results.append(item)
    json.dump(results, sys.stdout, indent=2)


# --- history ---------------------------------------------------------------

def cmd_history(args):
    path = os.path.join(args.dir, "history.jsonl")
    cutoff = dt.date.today() - dt.timedelta(weeks=args.weeks)
    items = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                    if parse_date(rec.get("week", "1970-01-01")) >= cutoff:
                        items.append(rec)
                except (ValueError, TypeError):
                    continue
    json.dump({"file": path, "exists": os.path.exists(path), "items": items}, sys.stdout, indent=2)


# --- prune -----------------------------------------------------------------

REPORT_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.html$")
DATE_DIR_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def months_ago(today, months):
    y, m = today.year, today.month - months
    while m <= 0:
        m += 12
        y -= 1
    day = min(today.day, [31, 29 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 28,
                          31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1])
    return dt.date(y, m, day)


def cmd_prune(args):
    """Delete reports, their image folders and history entries older than N months.

    Only touches files this skill creates: reports/YYYY-MM-DD.html,
    reports/img/YYYY-MM-DD/ and lines in history.jsonl.
    """
    import shutil

    cutoff = months_ago(dt.date.today(), args.months)
    reports = os.path.join(args.dir, "reports")
    removed = {"cutoff": cutoff.isoformat(), "reports": [], "image_dirs": [], "history_lines": 0}

    if os.path.isdir(reports):
        for name in os.listdir(reports):
            m = REPORT_RE.match(name)
            if m and parse_date(m.group(1)) < cutoff:
                os.remove(os.path.join(reports, name))
                removed["reports"].append(name)
        img_root = os.path.join(reports, "img")
        if os.path.isdir(img_root):
            for name in os.listdir(img_root):
                path = os.path.join(img_root, name)
                if DATE_DIR_RE.match(name) and os.path.isdir(path) and parse_date(name) < cutoff:
                    shutil.rmtree(path)
                    removed["image_dirs"].append(name)

    hist = os.path.join(args.dir, "history.jsonl")
    if os.path.exists(hist):
        keep = []
        with open(hist, encoding="utf-8") as f:
            for line in f:
                try:
                    if parse_date(json.loads(line).get("week", "")) < cutoff:
                        removed["history_lines"] += 1
                        continue
                except (ValueError, TypeError):
                    pass
                keep.append(line)
        with open(hist, "w", encoding="utf-8") as f:
            f.writelines(keep)

    json.dump(removed, sys.stdout, indent=2)


# --- index -----------------------------------------------------------------

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")


def install_favicon(out_dir):
    """Copy the plugin's icon to OUT/favicon.ico (pages link to it there)."""
    import shutil

    src = os.path.join(ASSETS, "favicon.ico")
    dst = os.path.join(out_dir, "favicon.ico")
    if os.path.exists(src):
        os.makedirs(out_dir, exist_ok=True)
        shutil.copyfile(src, dst)
        return dst
    return None

H1_RE = re.compile(r"<h1>(.*?)</h1>", re.S)
RANGE_RE = re.compile(r'<div class="range">(.*?)</div>', re.S)
TLDR_RE = re.compile(r'<div class="tldr">.*?<ul>(.*?)</ul>', re.S)
STYLE_RE = re.compile(r"<style>.*?</style>", re.S)

INDEX_CSS = """<style>
  .issue { background: var(--card); border: 1px solid var(--border); border-radius: 12px;
           padding: 18px 22px; margin-bottom: 16px; }
  .issue h2 { margin: 0 0 2px; font-size: 20px; line-height: 1.3; }
  .issue .meta { margin-bottom: 10px; }
  .issue ul { margin: 0; padding-left: 20px; }
  .issue li { margin-bottom: 4px; }
  .issue.latest { border-left: 4px solid var(--accent); }
  details summary { cursor: pointer; color: var(--accent); font-size: 14px; }
  details[open] summary { margin-bottom: 8px; }
</style>"""


def cmd_index(args):
    """Rebuild index.html: every report, newest first, with its headline and TL;DR."""
    reports = os.path.join(args.dir, "reports")
    entries = []
    if os.path.isdir(reports):
        for name in os.listdir(reports):
            m = REPORT_RE.match(name)
            if not m:
                continue
            with open(os.path.join(reports, name), encoding="utf-8") as f:
                page = f.read()
            h1 = H1_RE.search(page)
            rng = RANGE_RE.search(page)
            tldr = TLDR_RE.search(page)
            entries.append({
                "date": m.group(1),
                "headline": h1.group(1).strip() if h1 else m.group(1),
                "range": rng.group(1).strip() if rng else f"Week ending {m.group(1)}",
                "tldr": tldr.group(1).strip() if tldr else "",
            })
    entries.sort(key=lambda e: e["date"], reverse=True)

    with open(os.path.join(ASSETS, "template.html"), encoding="utf-8") as f:
        base_css = STYLE_RE.search(f.read()).group(0)
    install_favicon(args.dir)

    blocks = []
    for i, e in enumerate(entries):
        link = f'reports/{e["date"]}.html'
        tldr = f"<ul>{e['tldr']}</ul>" if e["tldr"] else ""
        if i > 0 and tldr:
            tldr = f"<details><summary>TL;DR</summary>{tldr}</details>"
        blocks.append(
            f'<div class="issue{" latest" if i == 0 else ""}">'
            f'<h2><a href="{link}">{e["headline"]}</a></h2>'
            f'<div class="meta">{e["range"]}</div>{tldr}</div>'
        )
    body = "\n".join(blocks) or '<p class="empty">No issues yet.</p>'

    html_out = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI Weekly for Engineers · All issues</title>
<link rel="icon" href="favicon.ico">
{base_css}
{INDEX_CSS}
</head>
<body>
<main>
  <header class="top">
    <div class="kicker">AI Weekly for Engineers</div>
    <h1>All issues</h1>
    <div class="range">{len(entries)} issue{"s" if len(entries) != 1 else ""} · issues older than {args.keep_months} months are removed automatically</div>
  </header>
{body}
</main>
</body>
</html>
"""
    out = os.path.join(args.dir, "index.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(html_out)
    json.dump({"index": out, "issues": len(entries)}, sys.stdout, indent=2)


# --- shortcut --------------------------------------------------------------

BROWSERS = [
    ("Chrome", r"Google\Chrome\Application\chrome.exe"),
    ("Edge", r"Microsoft\Edge\Application\msedge.exe"),
]


def find_browser():
    roots = [os.environ.get(k) for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    for name, rel in BROWSERS:
        for root in roots:
            if root:
                path = os.path.join(root, rel)
                if os.path.exists(path):
                    return name, path
    return None, None


def cmd_shortcut(args):
    """Create a desktop shortcut that opens index.html as a Chrome (or Edge) app window."""
    import pathlib
    import subprocess

    if os.name != "nt":
        json.dump({"error": "Desktop shortcuts are only supported on Windows."}, sys.stdout, indent=2)
        sys.exit(1)

    out_dir = os.path.abspath(os.path.expanduser(args.dir))
    index = os.path.join(out_dir, "index.html")
    if not os.path.exists(index):
        json.dump({"error": f"{index} does not exist. Run the weekly-ai-news skill first."}, sys.stdout, indent=2)
        sys.exit(1)
    icon = install_favicon(out_dir)

    if args.browser:
        browser_name, browser = "custom", args.browser
    else:
        browser_name, browser = find_browser()
    if not browser or not os.path.exists(browser):
        json.dump({"error": "Chrome or Edge not found. Pass --browser with the path to chrome.exe."},
                  sys.stdout, indent=2)
        sys.exit(1)

    url = pathlib.Path(index).as_uri()
    # Paths go to PowerShell through environment variables, never through the script text.
    env = dict(os.environ, AINEWS_NAME=args.name, AINEWS_TARGET=browser,
               AINEWS_ARGS=f'--app="{url}"', AINEWS_ICON=icon or "", AINEWS_WORKDIR=out_dir)
    ps = r"""
$ErrorActionPreference = 'Stop'
$desktop = [Environment]::GetFolderPath('Desktop')
$lnk = Join-Path $desktop ($env:AINEWS_NAME + '.lnk')
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
$s.TargetPath = $env:AINEWS_TARGET
$s.Arguments = $env:AINEWS_ARGS
$s.WorkingDirectory = $env:AINEWS_WORKDIR
$s.Description = 'AI Weekly for Engineers'
if ($env:AINEWS_ICON) { $s.IconLocation = $env:AINEWS_ICON + ',0' }
$s.Save()
Write-Output $lnk
"""
    res = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                         env=env, capture_output=True, text=True)
    if res.returncode != 0:
        json.dump({"error": res.stderr.strip() or "PowerShell failed"}, sys.stdout, indent=2)
        sys.exit(1)
    json.dump({"shortcut": res.stdout.strip(), "browser": browser_name, "target": browser,
               "arguments": f'--app="{url}"', "icon": icon}, sys.stdout, indent=2)


# --- artifact --------------------------------------------------------------

# Artifact pages can't load remote images, and the viewer sets data-theme on the
# root instead of relying only on prefers-color-scheme.
ARTIFACT_CSS = """
  :root[data-theme=dark] { --bg: #111214; --card: #1a1b1e; --text: #e8e8ea; --muted: #a0a3a8;
                           --border: #2c2d31; --accent: #7c9cff; --chip: #23273a; color-scheme: dark; }
  :root[data-theme=light] { --bg: #f7f7f5; --card: #ffffff; --text: #1d1d1f; --muted: #5f6368;
                            --border: #e4e4e0; --accent: #3b5bdb; --chip: #eef1fb; color-scheme: light; }
  body { overflow-x: clip; }
"""
ARTIFACT_IMG_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
THUMB_RE = re.compile(r'(<article class="item)(">\s*)<a class="thumb" href="[^"]*"><img src="([^"]*)"[^>]*></a>', re.S)


def cmd_artifact(args):
    """Stage one report as a self-contained folder ready to publish as a Claude artifact."""
    import shutil

    out_dir = os.path.abspath(os.path.expanduser(args.dir))
    reports = os.path.join(out_dir, "reports")
    if args.week:
        week = args.week
    else:
        weeks = sorted(m.group(1) for m in map(REPORT_RE.match, os.listdir(reports)) if m) if os.path.isdir(reports) else []
        if not weeks:
            json.dump({"error": "No reports found. Run the weekly-ai-news skill first."}, sys.stdout, indent=2)
            sys.exit(1)
        week = weeks[-1]
    src = os.path.join(reports, f"{week}.html")
    if not os.path.exists(src):
        json.dump({"error": f"{src} does not exist."}, sys.stdout, indent=2)
        sys.exit(1)
    with open(src, encoding="utf-8") as f:
        page = f.read()

    stage = os.path.join(out_dir, "artifact")
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(os.path.join(stage, "img"))
    files, dropped = [], []

    def thumb(m):
        img = m.group(3)
        local = os.path.join(reports, *img.split("/"))
        ext = os.path.splitext(img)[1].lower()
        if img.startswith(("img/", "./img/")) and ext in ARTIFACT_IMG_EXT and os.path.isfile(local):
            name = os.path.basename(local)
            dst = os.path.join(stage, "img", name)
            if not os.path.exists(dst):
                shutil.copyfile(local, dst)
                files.append({"as": f"img/{name}", "path": dst})
            return m.group(0).replace(f'src="{img}"', f'src="img/{name}"')
        dropped.append(img)  # remote or unsupported image: show the item without one
        return f"{m.group(1)} noimg{m.group(2)}"

    page = THUMB_RE.sub(thumb, page)
    page = re.sub(r'<link rel="icon"[^>]*>\n?', "", page)
    # Links to the index and older issues only work in the local folder.
    page = re.sub(r'\s*· <a href="(?!https?:)[^"]*\.html">[^<]*</a>', "", page)
    page = page.replace("</style>", ARTIFACT_CSS + "</style>", 1)

    index = os.path.join(stage, "index.html")
    with open(index, "w", encoding="utf-8") as f:
        f.write(page)
    files.insert(0, {"as": "index.html", "path": index})
    h1 = H1_RE.search(page)
    json.dump({"week": week, "headline": html.unescape(h1.group(1).strip()) if h1 else week,
               "stage": stage, "files": files, "images_dropped": dropped}, sys.stdout, indent=2)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    y = sub.add_parser("youtube")
    y.add_argument("--since", required=True)
    y.add_argument("--until")
    y.set_defaults(func=cmd_youtube)

    m = sub.add_parser("meta")
    m.add_argument("urls", nargs="+")
    m.add_argument("--download")
    m.set_defaults(func=cmd_meta)

    h = sub.add_parser("history")
    h.add_argument("--dir", required=True)
    h.add_argument("--weeks", type=int, default=4)
    h.set_defaults(func=cmd_history)

    p = sub.add_parser("prune")
    p.add_argument("--dir", required=True)
    p.add_argument("--months", type=int, default=6)
    p.set_defaults(func=cmd_prune)

    i = sub.add_parser("index")
    i.add_argument("--dir", required=True)
    i.add_argument("--keep-months", type=int, default=6)
    i.set_defaults(func=cmd_index)

    s = sub.add_parser("shortcut")
    s.add_argument("--dir", required=True)
    s.add_argument("--name", default="AI Weekly")
    s.add_argument("--browser", help="path to chrome.exe (default: auto-detect Chrome, then Edge)")
    s.set_defaults(func=cmd_shortcut)

    a = sub.add_parser("artifact")
    a.add_argument("--dir", required=True)
    a.add_argument("--week", help="report date YYYY-MM-DD (default: the latest)")
    a.set_defaults(func=cmd_artifact)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
