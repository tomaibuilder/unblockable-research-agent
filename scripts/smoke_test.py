#!/usr/bin/env python3
"""Smoke test for the Unblockable Research Agent.

Run after setting up `.env`:

    .venv/bin/python scripts/smoke_test.py
    .venv/bin/python scripts/smoke_test.py --compare-direct

The default test is intentionally small: one search and one fetch. The optional
comparison mode checks a handful of public pages with direct requests and proxy
requests so you can see whether the proxy layer is working without hammering any
site.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

ROOT = Path(__file__).resolve().parents[1]
RESEARCH = ROOT / "scripts" / "research.py"
PYTHON = sys.executable

DEFAULT_QUERY = "Claude Code skills docs"
DEFAULT_COMPARE_URLS = [
    "https://example.com",
    "https://code.claude.com/docs/en/skills",
    "https://www.reddit.com/r/ClaudeCode/",
    "https://news.ycombinator.com/",
]


def load_research_module():
    spec = importlib.util.spec_from_file_location("research", RESEARCH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load {RESEARCH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_json(*args: str) -> dict:
    proc = subprocess.run(
        [PYTHON, str(RESEARCH), *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
        timeout=90,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or f"exit {proc.returncode}")
    return json.loads(proc.stdout)


def direct_status(url: str, timeout: int = 15) -> str:
    req = Request(url, headers={"User-Agent": "Mozilla/5.0 smoke-test"})
    try:
        with urlopen(req, timeout=timeout) as resp:  # noqa: S310 - user-provided smoke URLs are expected
            return str(resp.status)
    except HTTPError as exc:
        return str(exc.code)
    except URLError as exc:
        return "error: " + str(exc.reason)[:80]
    except Exception as exc:  # noqa: BLE001 - report smoke failures as data
        return "error: " + str(exc)[:80]


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke test the DataImpulse-backed research skill")
    parser.add_argument("--query", default=DEFAULT_QUERY)
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--compare-direct", action="store_true")
    parser.add_argument("--compare-url", action="append", dest="compare_urls")
    args = parser.parse_args()

    research = load_research_module()
    research.load_dotenv()
    research.build_proxy()  # validates credentials before we do network work

    print(f"Searching through proxy: {args.query!r}")
    search = run_json("search", args.query, "--limit", str(args.limit))
    urls = search.get("urls", [])
    print(f"Search source: {search.get('source', 'unknown')}")
    print(f"URLs returned: {len(urls)}")
    for url in urls:
        print("-", url)

    if not urls:
        print("FAIL: search returned no URLs")
        return 1

    print("\nFetching first result through proxy:", urls[0])
    fetched = run_json("fetch", urls[0])
    first = fetched["results"][0]
    print("Status:", first.get("status"))
    print("Title:", first.get("title"))
    print("Word count:", first.get("word_count"))
    if first.get("status") == "error" or not first.get("markdown"):
        print("FAIL: proxy fetch did not return markdown")
        return 1

    if args.compare_direct:
        print("\nDirect vs proxy comparison:")
        urls_to_compare = args.compare_urls or DEFAULT_COMPARE_URLS
        for url in urls_to_compare:
            direct = direct_status(url)
            proxied = run_json("fetch", url)
            result = proxied["results"][0]
            proxy_status = result.get("status")
            words = result.get("word_count")
            print(f"- {url}")
            print(f"  direct={direct} proxy={proxy_status} proxy_words={words}")

    print("\nPASS: smoke test completed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
