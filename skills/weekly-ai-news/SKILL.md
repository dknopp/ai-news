---
name: weekly-ai-news
description: Research and write a nicely formatted, developer-focused summary of what happened in the world of AI over the past week. Use when the user asks for this week's AI news, a weekly AI digest or roundup, or when run on a weekly schedule.
argument-hint: "[optional: end date YYYY-MM-DD or focus topic]"
---

# Weekly AI News Digest

> **Draft:** the report format and coverage list are still to be defined. The steps
> below are a working placeholder.

Produce a summary of the most important AI news from the **7 days ending today**
(or ending on the date given in `$ARGUMENTS`), written for a software developer
who wants to stay current without reading everything.

## Steps

1. Work out the date window (start = end − 7 days) and state it at the top of the report.
2. Search the web for news in that window. Run several searches in parallel and
   prefer primary sources (official blogs, release notes, papers, repos) over
   aggregators. Drop anything published outside the window.
3. Deduplicate stories and keep only what matters to a developer.
4. Write the report in Markdown (format TBD).
5. Save it to `ai-news/YYYY-MM-DD.md` in the current working directory (create the
   folder if needed) and print a short summary with the file path.

## Rules

- Every item links to a source. Never invent releases, numbers or quotes.
- If something cannot be confirmed, leave it out rather than guess.
