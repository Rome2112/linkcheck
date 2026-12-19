#!/usr/bin/env python3
"""Check HTTP(S) links found in Markdown files."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from html import escape
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

URL_PATTERN = re.compile(r"https?://[^\s<>()]+", re.IGNORECASE)
TRAILING_PUNCTUATION = ".,!?;:"
TIMEOUT = 8


@dataclass
class LinkResult:
    url: str
    status: int | None
    error: str | None
    sources: list[str]

    @property
    def ok(self) -> bool:
        return self.error is None and self.status is not None and self.status < 400


def extract_links(root: Path) -> tuple[dict[str, list[str]], int]:
    """Return unique URLs and their Markdown source paths."""
    links: dict[str, set[str]] = {}
    markdown_files = 0

    for directory, subdirectories, filenames in os.walk(root):
        subdirectories[:] = [name for name in subdirectories if name != ".git"]
        for filename in filenames:
            if not filename.endswith(".md"):
                continue
            markdown_files += 1
            path = Path(directory) / filename
            source = path.relative_to(root).as_posix()
            text = path.read_text(encoding="utf-8", errors="replace")
            for match in URL_PATTERN.finditer(text):
                url = match.group(0).rstrip(TRAILING_PUNCTUATION)
                if url:
                    links.setdefault(url, set()).add(source)

    return {url: sorted(sources) for url, sources in links.items()}, markdown_files


def _request(url: str, method: str) -> int:
    request = Request(
        url,
        method=method,
        headers={"User-Agent": "linkcheck/1.0"},
    )
    with urlopen(request, timeout=TIMEOUT) as response:
        return response.status


def check_url(url: str) -> tuple[int | None, str | None]:
    """Check a URL with HEAD, retrying with GET when HEAD is disallowed."""
    try:
        try:
            status = _request(url, "HEAD")
        except HTTPError as error:
            if error.code not in (403, 405):
                return error.code, None
            status = _request(url, "GET")
        return status, None
    except HTTPError as error:
        return error.code, None
    except (URLError, TimeoutError, OSError, ValueError) as error:
        reason = getattr(error, "reason", error)
        return None, str(reason)


def check_links(links: dict[str, list[str]]) -> list[LinkResult]:
    results: list[LinkResult] = []
    with ThreadPoolExecutor(max_workers=min(16, max(1, len(links)))) as executor:
        futures = {executor.submit(check_url, url): url for url in links}
        for future in as_completed(futures):
            url = futures[future]
            status, error = future.result()
            results.append(LinkResult(url, status, error, links[url]))
    return sorted(results, key=lambda result: result.url)


def render_html_report(results: list[LinkResult]) -> str:
    rows = []
    for result in results:
        status = "Error" if result.error else str(result.status)
        state = "OK" if result.ok else "Broken"
        detail = result.error or ""
        sources = "<br>".join(escape(source) for source in result.sources)
        rows.append(
            "<tr>"
            f'<td><span class="badge {"ok" if result.ok else "broken"}">{state}</span></td>'
            f"<td>{escape(status)}{f' — {escape(detail)}' if detail else ''}</td>"
            f'<td><a href="{escape(result.url, quote=True)}">{escape(result.url)}</a></td>'
            f"<td>{sources}</td>"
            "</tr>"
        )
    table_rows = "\n".join(rows) or '<tr><td colspan="4">No links found.</td></tr>'
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Link check report</title>
  <style>
    :root {{ color-scheme: dark; font: 15px/1.5 system-ui, sans-serif; }}
    body {{ margin: 0; padding: 2rem; background: #0d1117; color: #e6edf3; }}
    main {{ max-width: 1100px; margin: auto; }}
    h1 {{ font-size: 1.8rem; }}
    table {{ width: 100%; border-collapse: collapse; background: #161b22; }}
    th, td {{ padding: .8rem; border: 1px solid #30363d; text-align: left; vertical-align: top; }}
    th {{ background: #21262d; }}
    a {{ color: #79c0ff; overflow-wrap: anywhere; }}
    .badge {{ border-radius: 1rem; padding: .15rem .55rem; font-weight: 700; }}
    .ok {{ color: #3fb950; background: #1b3325; }}
    .broken {{ color: #ff7b72; background: #3d1f24; }}
    @media (max-width: 700px) {{ body {{ padding: 1rem; }} }}
  </style>
</head>
<body>
  <main>
    <h1>Link check report</h1>
    <p>{len(results)} unique HTTP(S) links checked; {sum(not r.ok for r in results)} broken.</p>
    <table>
      <thead><tr><th>Status</th><th>HTTP / Error</th><th>URL</th><th>Source files</th></tr></thead>
      <tbody>{table_rows}</tbody>
    </table>
  </main>
</body>
</html>
"""


def write_reports(results: list[LinkResult], html: bool, json_report: bool) -> None:
    if html:
        output = Path("_site")
        output.mkdir(parents=True, exist_ok=True)
        (output / "index.html").write_text(render_html_report(results), encoding="utf-8")
    if json_report:
        Path("linkcheck-report.json").write_text(
            json.dumps([asdict(result) | {"ok": result.ok} for result in results], indent=2)
            + "\n",
            encoding="utf-8",
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check HTTP(S) links in Markdown files.")
    parser.add_argument("target", type=Path, help="directory to scan")
    parser.add_argument("--html", action="store_true", help="write _site/index.html")
    parser.add_argument("--json", action="store_true", help="write linkcheck-report.json")
    args = parser.parse_args(argv)

    root = args.target.resolve()
    if not root.is_dir():
        parser.error(f"target is not a directory: {args.target}")

    links, markdown_files = extract_links(root)
    results = check_links(links)
    broken = [result for result in results if not result.ok]

    print(f"Checked {len(results)} unique links in {markdown_files} Markdown files.")
    if broken:
        print(f"{len(broken)} broken link(s):")
        for result in broken:
            status = f"HTTP {result.status}" if result.status is not None else f"Error: {result.error}"
            print(f"- {result.url} — {status}")
            print(f"  Sources: {', '.join(result.sources)}")
    else:
        print("All links are reachable.")

    write_reports(results, args.html, args.json)
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
