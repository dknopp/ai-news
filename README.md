# ai-news

A [Claude Code](https://claude.com/claude-code) plugin that writes a weekly,
developer-focused digest of what happened in the world of AI, so you can keep
up without reading everything.

> Status: early. The report format is still being defined.

## Install

In Claude Code:

```
/plugin marketplace add dknopp/ai-news
/plugin install ai-news@ai-news
```

## Use

Run it on demand:

```
/ai-news:weekly-ai-news
```

Optionally pass an end date (`2026-12-04`) or a focus topic.

The digest is saved to `ai-news/YYYY-MM-DD.md` in the folder you run it from.

## Run it weekly

- **Claude desktop app:** create a scheduled task that runs
  `/ai-news:weekly-ai-news` once a week.
- **Cloud:** use `/schedule` in Claude Code to create a weekly cloud task with
  the same prompt.

## Layout

```
.claude-plugin/
  plugin.json        plugin manifest
  marketplace.json   lets this repo be added as a marketplace
skills/
  weekly-ai-news/
    SKILL.md         the digest skill
```

## License

MIT
