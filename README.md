# ai-news

A [Claude Code](https://claude.com/claude-code) plugin that writes a weekly AI
digest for senior software engineers: a nicely formatted HTML report with
linked sources and article images, so you can keep up and keep learning
without reading everything.

## What each issue covers

| Section | What's in it |
| --- | --- |
| **Geopolitics & policy** | Regulation, hearings, export controls, international relations, public opinion |
| **Up-and-coming trends** | Model releases, new dev tools and betas, new engineering approaches |
| **Useful, popular skills** | Trending Claude Code skills, plugins and MCP servers, with install commands |
| **Continued learning** | New videos from [IBM Technology](https://www.youtube.com/@IBMTechnology) and [AI Engineer](https://www.youtube.com/@aiDotEngineer), plus the week's best articles and courses |
| **Cybersecurity & AI** | New risks, how companies defend, and how AI is improving security |

Each item has a summary, a "why it matters" note for engineers, source links,
and the article's preview image when there is one.

## No repeats week to week

Every issue is saved to a fixed folder along with a `history.jsonl` of the
stories it covered. The next run reads the last four weeks of history and skips
anything already covered. The exceptions are real new developments (marked
**Update**) and the week's dominant story (marked **Hot**).

Issues older than 6 months are deleted automatically on each run, along with
their images and history entries, so the folder and the index stay small.

```
~/ai-news/                 (or $AI_NEWS_DIR)
  index.html               all issues with headline and TL;DR
  history.jsonl            stories already covered
  artifact.json            link to the AI Weekly artifact (if published)
  artifact/                latest issue staged for publishing
  reports/
    2026-12-04.html
    img/2026-12-04/…       downloaded article images
```

## Install

In Claude Code:

```
/plugin marketplace add dknopp/ai-news
/plugin install ai-news@ai-news
```

Requires Python 3 (standard library only) for the helper script.

## Use

```
/ai-news:weekly-ai-news              # the 7 days ending today
/ai-news:weekly-ai-news 2026-11-27   # the 7 days ending on that date
```

Then open `~/ai-news/index.html` in a browser.

### Desktop shortcut (Windows)

```
/ai-news:install-shortcut
```

This adds an **AI Weekly** shortcut to your desktop. It opens the index page in
its own Chrome app window, with no tabs or address bar, using the AI Weekly
icon. It falls back to Edge if Chrome isn't installed. Pass a name to change
the shortcut's label.

### Read it on your phone (Claude artifact)

If the session has Claude's artifact tools (the Claude desktop app does), each
run also publishes the issue as a private artifact called **AI Weekly**. Every
run republishes the same artifact, so its claude.ai link stays the same: bookmark
it, or open it from the Claude mobile app. Only the latest issue is published;
past issues remain in the local folder.

The session must be able to read the output folder (`~/ai-news`). Run it from
that folder, or add it to the session.

## Run it weekly

- **Claude desktop app:** create a scheduled task that runs
  `/ai-news:weekly-ai-news` once a week (e.g. Friday morning).
- **Cloud:** use `/schedule` in Claude Code to create a weekly task with the same
  prompt. Cloud runs don't write to your machine, so point `AI_NEWS_DIR` at a
  folder that persists (e.g. a git repo the task commits to).

## Layout

```
.claude-plugin/
  plugin.json            plugin manifest
  marketplace.json       lets this repo be added as a marketplace
skills/weekly-ai-news/
  SKILL.md               research and writing instructions
  assets/template.html   report template (styles, light/dark)
  assets/favicon.ico     page and shortcut icon
  scripts/news_tools.py  YouTube feeds, page images, history, pruning, index, shortcut
skills/install-shortcut/
  SKILL.md               /ai-news:install-shortcut command
```

To track more YouTube channels, add them to `CHANNELS` in
`scripts/news_tools.py`.

## License

MIT
