# The Unblockable Research Agent

A Claude Code skill that researches the live web without getting blocked.

Point it at a topic and it searches the open web, scrapes the pages, and hands
back clean markdown for Claude to summarize. The difference from a normal
research agent is the network layer: every request is routed through the
DataImpulse residential proxy network, so the agent stops dying on 403s,
CAPTCHAs, and rate limits the moment it leaves your sandbox and touches real
sites.

## What you get

- `search` the open web for sources on any topic, through the proxy.
- `fetch` any page as clean, article-only markdown (nav and ads stripped).
- Rotating residential IPs, so one blocked IP is just retried from another.
- Country targeting (`--country us`) to see local SERPs, pricing, and funnels.
- Sticky sessions for multi-page flows that need a consistent identity.

## Setup (about 2 minutes)

### 1. Get a DataImpulse account

Sign up here: **{{AFFILIATE_LINK}}**

DataImpulse is pay-as-you-go residential proxy access. Open the dashboard and
copy your proxy **username** and **password**.

### 2. Install the skill

Clone this repo into your Claude Code skills folder:

```bash
git clone <this-repo-url> ~/.claude/skills/unblockable-research-agent
cd ~/.claude/skills/unblockable-research-agent
pip install -r requirements.txt
```

### 3. Add your credentials

```bash
cp .env.example .env
```

Open `.env` and paste in your DataImpulse `DATAIMPULSE_LOGIN` and
`DATAIMPULSE_PASSWORD`. The `.env` file is gitignored, so your credentials stay
on your machine.

## Use it

In Claude Code, just ask:

> Research what people are saying about Claude Code skills this month and give me
> the five best sources.

Claude runs the skill: it searches for sources through the proxy, fetches each
page as clean markdown, and writes you a synthesized answer with links.

Or call the script directly:

```bash
python scripts/research.py search "claude code best practices" --limit 8
python scripts/research.py fetch https://example.com --country us
```

## How it works

`scripts/research.py` builds a DataImpulse proxy connection string, routes every
request through it with retries and a rotating user-agent, then extracts the main
content of each page with [trafilatura](https://trafilatura.readthedocs.io/) so
the model gets clean text instead of a wall of HTML.

Rotating IPs use the gateway on port `823` (a fresh IP per request). Sticky
sessions use ports `10000`-`20000` to hold one IP for a set number of minutes.

## Please be reasonable

This is built for research at a sane scale. Respect each site's terms and robots
policy. Don't use it to hammer anyone.
