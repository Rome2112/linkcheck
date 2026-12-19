# linkcheck

A zero-dependency Python 3.12 CLI that finds HTTP(S) links in Markdown files, checks them concurrently, and can publish a dark HTML report with GitHub Pages.

## Usage

```sh
python3 linkcheck.py .
python3 linkcheck.py . --html
python3 linkcheck.py . --json
```

The HTML report is written to `_site/index.html`; JSON output is written to `linkcheck-report.json`. The command exits with status `1` when any link fails.

To publish the report, enable **Settings → Pages → Source: GitHub Actions**. The included workflow checks links and deploys the report on pushes to `main` and on manual runs.

These sample links give the workflow links to check on its first push:

- [Python documentation](https://docs.python.org/3/)
- [GitHub Actions documentation](https://docs.github.com/en/actions)
- [GitHub Pages documentation](https://docs.github.com/en/pages)
