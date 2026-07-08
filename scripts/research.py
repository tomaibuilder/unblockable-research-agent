#!/usr/bin/env python3
"""
research.py - the proxy layer for the Unblockable Research Agent.

Every web request your research agent makes is routed through the DataImpulse
residential proxy network, so it stops getting IP-banned, CAPTCHA-walled, and
rate-limited the moment it touches the real web.

Two modes:

  search   Find source URLs for a query (DuckDuckGo HTML, routed through the proxy).
  fetch    Pull one or more URLs and return clean, LLM-ready markdown.

Examples:
  python research.py search "claude code best practices" --limit 8
  python research.py fetch https://example.com https://another.com --country us
  python research.py fetch https://example.com --sticky --session 3

Credentials are read from the environment or a .env file in the skill root:
  DATAIMPULSE_LOGIN       your DataImpulse proxy username
  DATAIMPULSE_PASSWORD    your DataImpulse proxy password
  DATAIMPULSE_COUNTRY     optional default country code, e.g. "us"

Output is always JSON on stdout so Claude (or any caller) can parse it directly.
"""

import argparse
import json
import os
import random
import sys
import time
from urllib.parse import quote, urljoin, urlparse, parse_qs, unquote

try:
    import requests
except ImportError:
    sys.stderr.write(
        "Missing dependency 'requests'. Run: pip install -r requirements.txt\n"
    )
    sys.exit(2)

# trafilatura gives clean main-content extraction (no nav/ads/boilerplate).
# We degrade gracefully to a crude text fallback if it is not installed.
try:
    import trafilatura
    HAVE_TRAFILATURA = True
except ImportError:
    HAVE_TRAFILATURA = False


GATEWAY = "gw.dataimpulse.com"
ROTATING_PORT = 823
STICKY_PORT_BASE = 10000

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
]


def load_dotenv():
    """Minimal .env loader so the skill has zero setup dependencies."""
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (os.path.join(here, "..", ".env"), os.path.join(here, ".env")):
        path = os.path.abspath(candidate)
        if not os.path.exists(path):
            continue
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                os.environ.setdefault(key, value)


def build_proxy(country=None, sticky=False, session=0, ttl=30):
    """Build a DataImpulse proxy URL.

    Rotating (default): a fresh residential IP on every request, port 823.
    Sticky: the same IP held for `ttl` minutes, ports 10000-20000. Use a
    distinct `session` number to hold several independent sticky IPs at once.
    """
    login = (os.environ.get("PROXY_LOGIN") or os.environ.get("DATAIMPULSE_LOGIN", "")).strip()
    password = (os.environ.get("PROXY_PASSWORD") or os.environ.get("DATAIMPULSE_PASSWORD", "")).strip()
    placeholder_values = {
        "your_proxy_username_here",
        "your_proxy_password_here",
        "",
    }
    if login in placeholder_values or password in placeholder_values:
        sys.stderr.write(
            "DataImpulse credentials not set. Copy .env.example to .env and fill in\n"
            "DATAIMPULSE_LOGIN and DATAIMPULSE_PASSWORD (get them from your DataImpulse\n"
            "dashboard). See README.md for the 2-minute setup.\n"
        )
        sys.exit(2)

    params = []
    if country:
        params.append("cr." + country.lower())
    if sticky:
        params.append("sessttl." + str(ttl))

    user = login
    if params:
        user = login + "__" + ";".join(params)

    # PROXY_HOST / PROXY_PORT in .env override the DataImpulse defaults, so the
    # skill can point at any provider. Country targeting and sticky-session
    # syntax are DataImpulse-specific and may differ elsewhere.
    gateway = os.environ.get("PROXY_HOST", "").strip() or GATEWAY
    port = int(os.environ.get("PROXY_PORT", "").strip() or ROTATING_PORT)
    if sticky:
        port = STICKY_PORT_BASE + (session % 10000)

    proxy_url = "http://%s:%s@%s:%d" % (
        quote(user, safe="._;"),
        quote(password, safe=""),
        gateway,
        port,
    )
    return {"http": proxy_url, "https": proxy_url}


def proxied_get(url, proxies, timeout=30, retries=3):
    """GET a URL through the proxy with retries and a rotating user-agent.

    On the rotating port each retry lands on a new exit IP automatically, so a
    block or timeout on one IP is simply retried from another.
    """
    last_error = None
    for attempt in range(retries):
        headers = {
            "User-Agent": random.choice(USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }
        try:
            resp = requests.get(
                url,
                headers=headers,
                proxies=proxies,
                timeout=timeout,
                allow_redirects=True,
            )
            if resp.status_code in (403, 429, 503) and attempt < retries - 1:
                last_error = "HTTP %d (blocked), retrying on a fresh IP" % resp.status_code
                time.sleep(1.5 * (attempt + 1))
                continue
            return resp
        except requests.RequestException as exc:
            last_error = str(exc)
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(last_error or "request failed")


def extract_markdown(html, url):
    """Pull the main article content out of raw HTML as clean markdown."""
    if HAVE_TRAFILATURA:
        text = trafilatura.extract(
            html,
            url=url,
            include_links=True,
            include_formatting=True,
            output_format="markdown",
            favor_precision=True,
        )
        if text:
            return text
    # Fallback: strip tags crudely so the agent still gets usable text.
    import re
    text = re.sub(r"(?is)<(script|style|noscript).*?</\1>", " ", html)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def page_title(html):
    import re
    m = re.search(r"(?is)<title[^>]*>(.*?)</title>", html or "")
    return m.group(1).strip() if m else ""


def blocked_reason(html, status_code=None):
    """Detect pages that technically load but are not useful content."""
    haystack = ((page_title(html) or "") + "\n" + (html or "")[:5000]).lower()
    patterns = (
        ("captcha", "captcha challenge"),
        ("verify you are human", "human verification challenge"),
        ("please wait for verification", "verification wall"),
        ("access denied", "access denied page"),
        ("temporarily blocked", "temporary block page"),
        ("unusual traffic", "unusual traffic challenge"),
    )
    for needle, reason in patterns:
        if needle in haystack:
            return reason
    if status_code in (401, 403, 407, 429, 503):
        return "HTTP %s block or rate-limit response" % status_code
    return None


def cmd_fetch(args):
    proxies = build_proxy(
        country=args.country, sticky=args.sticky, session=args.session, ttl=args.ttl
    )
    results = []
    for url in args.urls:
        record = {"url": url}
        try:
            resp = proxied_get(url, proxies, timeout=args.timeout, retries=args.retries)
            record["status"] = resp.status_code
            record["final_url"] = resp.url
            title = page_title(resp.text)
            block = blocked_reason(resp.text, resp.status_code)
            if block:
                record["status"] = "blocked"
                record["title"] = title
                record["error"] = block
                if args.raw:
                    record["html"] = resp.text
                else:
                    record["markdown"] = ""
                    record["word_count"] = 0
            elif args.raw:
                record["html"] = resp.text
            else:
                md = extract_markdown(resp.text, resp.url)
                record["title"] = title
                record["markdown"] = md
                record["word_count"] = len(md.split())
        except Exception as exc:  # noqa: BLE001 - surface any failure as data
            record["status"] = "error"
            record["error"] = str(exc)
        results.append(record)
    json.dump({"mode": "fetch", "results": results}, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")


def cmd_search(args):
    """Discover source URLs via search-engine HTML endpoints, through the proxy."""
    try:
        proxies = build_proxy(country=args.country, sticky=False, ttl=args.ttl)

        import html
        import re

        def add_link(links, href):
            href = html.unescape(href)
            if "uddg=" in href:
                qs = parse_qs(urlparse(href).query)
                if "uddg" in qs:
                    href = unquote(qs["uddg"][0])
            elif href.startswith("//"):
                href = "https:" + href
            skip_hosts = (
                "duckduckgo.com/y.js",
                "ad_provider=",
                "brave.com/search",
                "search.brave.com",
                "bing.com",
                "w3.org",
                "schema.org",
            )
            if not href.startswith("http") or any(bad in href for bad in skip_hosts):
                return
            if href not in links:
                links.append(href)

        links = []

        # Try DuckDuckGo's lightweight HTML endpoint first.
        ddg_endpoint = "https://html.duckduckgo.com/html/?q=" + quote(args.query)
        ddg_resp = proxied_get(ddg_endpoint, proxies, timeout=args.timeout, retries=args.retries)
        for m in re.finditer(r'result__a"[^>]*href="([^"]+)"', ddg_resp.text):
            add_link(links, m.group(1))
            if len(links) >= args.limit:
                break

        # DuckDuckGo sometimes returns a 202 landing/interstitial with no result__a
        # links. Brave's static HTML currently exposes usable result hrefs, so use it
        # as a fallback before giving up.
        source = "duckduckgo"
        if len(links) < args.limit:
            brave_endpoint = "https://search.brave.com/search?q=" + quote(args.query)
            brave_resp = proxied_get(brave_endpoint, proxies, timeout=args.timeout, retries=args.retries)
            for pattern in (
                r'<a[^>]+href="(https?://[^"]+)"[^>]*>(?:\s*<[^>]+>)*[^<]+',
                r'href="(https?://[^"]+)"',
            ):
                for m in re.finditer(pattern, brave_resp.text):
                    add_link(links, m.group(1))
                    if len(links) >= args.limit:
                        break
                if len(links) >= args.limit:
                    break
            if links:
                source = "brave"

        payload = {"mode": "search", "query": args.query, "source": source, "urls": links[:args.limit]}
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001 - surface any failure as data
        payload = {"mode": "search", "query": args.query, "status": "error", "error": str(exc), "urls": []}

    json.dump(payload, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description="Unblockable Research Agent proxy layer")
    sub = parser.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--country", default=os.environ.get("DATAIMPULSE_COUNTRY") or None,
                        help="Two-letter country code to route through, e.g. us, gb, de")
    common.add_argument("--timeout", type=int, default=30)
    common.add_argument("--retries", type=int, default=3)
    common.add_argument("--ttl", type=int, default=30, help="Sticky session minutes")

    p_fetch = sub.add_parser("fetch", parents=[common], help="Fetch URLs as clean markdown")
    p_fetch.add_argument("urls", nargs="+")
    p_fetch.add_argument("--raw", action="store_true", help="Return raw HTML instead of markdown")
    p_fetch.add_argument("--sticky", action="store_true", help="Hold one IP across requests")
    p_fetch.add_argument("--session", type=int, default=0, help="Sticky session id (0-9999)")
    p_fetch.set_defaults(func=cmd_fetch)

    p_search = sub.add_parser("search", parents=[common], help="Find source URLs for a query")
    p_search.add_argument("query")
    p_search.add_argument("--limit", type=int, default=8)
    p_search.set_defaults(func=cmd_search)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
