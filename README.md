# The Unblockable Research Agent

A Claude Code skill that researches the live web through a residential proxy.

Point it at a topic and it searches the open web, scrapes the pages, and hands
back clean markdown for Claude to summarize. The difference from a normal
research agent is the network layer: every request is routed through the
DataImpulse residential proxy network, so the agent has a much better chance of
getting past 403s, CAPTCHAs, rate limits, and datacenter-IP blocks.

## What you get

- `search` the open web for sources on any topic, through the proxy.
- `fetch` any page as clean, article-only markdown with nav/ads stripped.
- Rotating residential IPs, so one blocked IP is retried from another.
- Country targeting (`--country us`) to see local SERPs, pricing, and funnels.
- Sticky sessions for multi-page flows that need a consistent identity.
- A smoke test so you can verify the setup before handing work to Claude.

## Setup (about 2 minutes)

### 1. Get a DataImpulse account

Sign up here: **https://dataimpulse.com/?aff=403395**

DataImpulse is pay-as-you-go residential proxy access. Open the dashboard and
copy your proxy **username** and **password**.

### 2. Install the skill

Clone this repo into your Claude Code skills folder and install dependencies in a
local virtual environment:

```bash
git clone https://github.com/tomaibuilder/unblockable-research-agent.git ~/.claude/skills/unblockable-research-agent
cd ~/.claude/skills/unblockable-research-agent
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
```

Why a virtual environment? It keeps this skill's Python packages away from your
system Python and avoids breaking other tools on your machine.

### 3. Add your credentials

```bash
cp .env.example .env
```

Open `.env` and paste in your DataImpulse values:

```env
DATAIMPULSE_LOGIN=your_proxy_username_here
DATAIMPULSE_PASSWORD=your_proxy_password_here
DATAIMPULSE_COUNTRY=
```

Optional: set `DATAIMPULSE_COUNTRY=us`, `gb`, `de`, etc. if you want a default
country. Leave it blank for globally rotating residential IPs.

The `.env` file is gitignored, so your credentials stay on your machine.

## Verify it works

Run a small smoke test:

```bash
.venv/bin/python scripts/smoke_test.py
```

Expected result:

- it searches for a few URLs through the proxy
- fetches the first result
- extracts clean markdown
- ends with `PASS: smoke test completed`

Optional direct-vs-proxy comparison:

```bash
.venv/bin/python scripts/smoke_test.py --compare-direct
```

This fetches a small set of public pages directly and through the proxy so you can
see that the proxy path is live. Keep this light. This is a setup check, not a
load test.

## Use it

In Claude Code, just ask:

> Research what people are saying about Claude Code skills this month and give me
> the five best sources.

Claude can invoke the skill, search for sources through the proxy, fetch chosen
pages as clean markdown, and synthesize the answer with links.

Or call the script directly:

```bash
.venv/bin/python scripts/research.py search "claude code best practices" --limit 8
.venv/bin/python scripts/research.py fetch https://example.com --country us
```

## Commands

### Search

```bash
.venv/bin/python scripts/research.py search "your topic" --limit 8
```

Returns JSON:

```json
{
  "mode": "search",
  "query": "your topic",
  "source": "brave",
  "urls": ["https://..."]
}
```

The script tries DuckDuckGo's lightweight HTML endpoint first. If that returns an
interstitial or no parseable results, it falls back to Brave Search's static HTML.

### Fetch

```bash
.venv/bin/python scripts/research.py fetch https://example.com https://another.com
```

Returns JSON with one record per URL:

```json
{
  "mode": "fetch",
  "results": [
    {
      "url": "https://example.com",
      "status": 200,
      "final_url": "https://example.com/",
      "title": "Example Domain",
      "markdown": "...",
      "word_count": 20
    }
  ]
}
```

Useful fetch flags:

- `--country us` route through a specific country.
- `--sticky --session 2` hold one IP across several requests.
- `--ttl 30` choose sticky-session duration in minutes.
- `--raw` return raw HTML instead of markdown.
- `--timeout 45 --retries 4` tune reliability for slow pages.

## Coming from NetNut (or another provider)?

NetNut's network was taken down by Google and the FBI on July 2, 2026, so if your agents ran on it, they're dead and you need a new network layer.

Switching this skill on is a two-line config change: sign up for DataImpulse, put your login and password in `.env`, and everything you point the skill at works again. No code changes, no workflow rebuild.

Already have a different provider? Point the skill at it by adding overrides to your `.env`:

```bash
PROXY_HOST=gateway.yourprovider.com
PROXY_PORT=8000
PROXY_LOGIN=your-login
PROXY_PASSWORD=your-password
```

The defaults are DataImpulse's gateway, so most people never touch these. One caveat: country targeting (`--country`) and sticky sessions use DataImpulse's parameter syntax, so those two features may need tweaking on other networks.

## How it works

`scripts/research.py` builds a DataImpulse proxy connection string, routes every
request through it with retries and a rotating user-agent, then extracts the main
content of each page with [trafilatura](https://trafilatura.readthedocs.io/) so
the model gets clean text instead of a wall of HTML.

Rotating IPs use the DataImpulse gateway on port `823` for a fresh IP per
request. Sticky sessions use ports `10000`-`20000` to hold one IP for a set
number of minutes.

## Troubleshooting

### `DataImpulse credentials not set`

Your `.env` is missing real credentials or still contains the placeholder values.
Open `.env` and replace:

```env
DATAIMPULSE_LOGIN=your_proxy_username_here
DATAIMPULSE_PASSWORD=your_proxy_password_here
```

with the actual proxy login/password from your DataImpulse dashboard.

### Search returns zero URLs

Try a less ambiguous query or increase the limit:

```bash
.venv/bin/python scripts/research.py search "Claude Code agent skills documentation Anthropic" --limit 8
```

Search engines change their HTML frequently, so this script includes a Brave
fallback when DuckDuckGo does not expose result links.

### Fetch returns `status: error`

Try:

```bash
.venv/bin/python scripts/research.py fetch https://example.com --timeout 45 --retries 4
```

Some pages are JavaScript-only, block all automated traffic, require login, or
forbid scraping in their terms. When the script detects a CAPTCHA, verification
wall, access-denied page, or rate-limit response, it returns `"status": "blocked"`
with an `error` reason instead of pretending the scrape worked. Route around
those pages instead of hammering them.

## Development

Install dev dependencies:

```bash
python3 -m venv .venv-test
. .venv-test/bin/activate
pip install -r requirements-dev.txt
pytest -q
```

## Please be reasonable

This is built for research at a sane scale. Respect each site's terms and robots
policy. Don't use it to hammer anyone, bypass logins, collect private data, or do
anything abusive. The point is reliable public-web research, not being a pest in
a fake moustache.
