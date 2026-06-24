---
name: unblockable-research-agent
description: Research any topic on the live web without getting blocked. Use when you need an agent to search the open web, scrape pages, track competitor or SERP data, or pull fresh sources for a report and the target sites would normally IP-ban, CAPTCHA-wall, or rate-limit a bot. Routes every request through the DataImpulse residential proxy network, then returns clean markdown to summarize. Triggers on "research X on the web", "scrape these sites", "what's being said about X", "pull sources on X", "track rankings/prices for X".
---

# Unblockable Research Agent

A normal research agent dies the moment it touches the real web. It hits a few
pages, the site flags the datacenter IP, and then every request comes back as a
403, a CAPTCHA, or an empty page. This skill fixes the one piece that breaks:
the network layer. Every request is routed through the DataImpulse residential
proxy network, so the agent looks like real users in real locations and keeps
running at scale.

## Setup (once)

1. Create a DataImpulse account at https://dataimpulse.com/?aff=403395 and grab
   your proxy **username** and **password** from the dashboard. See `README.md`
   for the 2-minute walkthrough.
2. Copy `.env.example` to `.env` and fill in `DATAIMPULSE_LOGIN` and
   `DATAIMPULSE_PASSWORD`. Optionally set `DATAIMPULSE_COUNTRY` (e.g. `us`).
3. Install the dependencies once: `python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt`.

The `.env` file is gitignored. Credentials never leave the user's machine.

## How to run a research task

When the user asks you to research something on the live web, work in three steps
and lean on `scripts/research.py` for every request that touches a website.

### 1. Find sources

If you do not already have target URLs, discover them:

```
.venv/bin/python scripts/research.py search "<the user's topic>" --limit 8
```

This returns a JSON list of source URLs, pulled through the proxy so the search
itself does not get throttled. Pick the URLs that actually match the task and
discard the rest.

### 2. Fetch the pages as clean markdown

Fetch the chosen URLs in one call. The script strips nav, ads, and boilerplate
and hands back article-only markdown that is ready to read:

```
.venv/bin/python scripts/research.py fetch <url1> <url2> <url3>
```

Useful flags:

- `--country us` route through a specific country (geo-test funnels, pull local
  SERPs, see region-specific pricing). Any two-letter code works.
- `--sticky --session 2` hold one IP across several requests when a site tracks a
  session (logins, multi-page flows, carts). Use a different `--session` number
  for each parallel identity.
- `--raw` return raw HTML instead of markdown when you need to parse structure
  yourself.

Each result comes back as JSON with `status`, `title`, `markdown`, and
`word_count`. A page that still fails after retries comes back with
`"status": "error"` and a reason. A page that technically loads but is a CAPTCHA,
verification wall, access-denied page, or rate-limit response comes back with
`"status": "blocked"`. Route around failed or blocked pages instead of stalling
or pretending the content was scraped.

### 3. Synthesize

Read the returned markdown and write the answer the user actually asked for: a
summary, a comparison table, a ranked list, a competitor sweep. Cite each claim
back to its source URL. Never invent a fact that is not in the fetched content.

## What the proxy layer buys you

- The agent keeps working past the first few pages instead of dying on a 403.
- Rotating residential IPs mean one blocked IP is just retried from another.
- Country targeting lets you see the web the way a local user sees it.
- Sticky sessions let multi-page flows hold a consistent identity.

## Honesty rules

- Only report what the fetched pages actually say. No fabricated stats or quotes.
- Respect each site's terms and robots policy. This is for research at a
  reasonable scale, not abuse.
