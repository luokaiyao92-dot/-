---
name: x-feishu-archive
description: Archive the readable text of a user-authorized article URL into a configured Feishu Wiki collection with deterministic Markdown conversion, idempotent records, and remote verification. Use when the user asks to archive a web link to Feishu; do not use to bypass access controls or to summarize articles.
---

# Link → Feishu Wiki archive

Run `scripts/main.py` rather than manually copying article text. Normal conversion and publishing are deterministic; do not send the full article into the model context.

## Operating rules

- Archive only publicly readable pages or content for which the user has supplied access. Do not bypass authentication, paywalls, CAPTCHAs, robots controls, or other restrictions.
- Extract the article's text and source metadata without summarising, translating, or rewriting it. Abort before publishing when extraction is empty or marked incomplete.
- Extract and classify the page before publishing. This is the default for every archive: preserve every detected chapter level, paragraph, list, code block, table cell, bold text, hyperlink and technical requirement. Use the Wiki document title for the article title; publish only source H1–H6 as native heading blocks, so the title is never repeated as a body Heading 1. Do not ask the user to repeat this preference.
- `--publish` is an explicit external write and must be separately authorized by the user. A failed or interrupted publish must resume the recorded document rather than create a second one.
- Read `references/configuration.md` before configuring credentials or a Wiki target.
- Treat the state record as the idempotency authority: a verified matching source URL returns the prior result instead of creating another document.

## Invocation

```bash
python3 scripts/main.py "https://example.com/article" --config config/local.json --publish
```

For a Codex request, ask for the URL and use the same command. Only report compact status, the Markdown path, and the resulting Wiki URL; expose a minimal error fragment only when an exception requires analysis.
