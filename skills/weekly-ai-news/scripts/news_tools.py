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

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
