# Tableau Asset Auditor

[![CI](https://github.com/rmendoza5418/tableau-asset-auditor/actions/workflows/ci.yml/badge.svg)](https://github.com/rmendoza5418/tableau-asset-auditor/actions/workflows/ci.yml)

A Python CLI tool that connects to Tableau Server or Tableau Cloud and generates a comprehensive health report of your environment — flagging stale content, unused extracts, broken connections, and governance gaps.

Built for BI teams managing large Tableau deployments where manual auditing is impractical at scale.

## Why This Exists

Enterprise Tableau environments accumulate debt fast: abandoned workbooks nobody views, extracts running nightly for dashboards that haven't been opened in a year, broken data source connections silently failing, and dozens of personal spaces that bypass governance entirely. At scale (1,000+ assets), you can't find these manually.

This tool automates the audit and produces an actionable prioritized report.

## What It Flags

| Category | Check |
|---|---|
| **Stale Content** | Workbooks/views not accessed in N days (configurable, default 90) |
| **Orphaned Extracts** | Scheduled refreshes running on content with 0 recent views |
| **Certification Gaps** | Published workbooks missing owner, description, or project assignment |
| **Oversized Extracts** | Extracts exceeding size threshold (default 500MB) |
| **Broken Connections** | Data sources with failed refresh history |
| **Personal Space Sprawl** | High-value content buried in personal spaces, not visible to the org |
| **Duplicate Detection** | Workbooks with near-identical names across projects |
| **Stale Permissions** | Groups/users with site-admin or Creator licenses but zero recent activity |

## Quick Start

```bash
pip install -r requirements.txt

# Configure your server connection
cp config/config.example.yaml config/config.yaml
# Edit config.yaml with your server URL, token name, and token value

# Run the full audit
python -m src.auditor --config config/config.yaml

# Or target specific checks
python -m src.auditor --config config/config.yaml --checks stale,extracts,governance

# Output options
python -m src.auditor --config config/config.yaml --format csv   # CSV report
python -m src.auditor --config config/config.yaml --format html  # HTML report (default)
python -m src.auditor --config config/config.yaml --format json  # Raw JSON
```

## Configuration

```yaml
# config/config.yaml
server:
  url: https://your-tableau-server.com
  site: your-site-name          # leave blank for default site
  token_name: your-pat-name     # Personal Access Token name
  token_value: your-pat-value   # Personal Access Token value
  api_version: "3.19"           # Tableau REST API version

thresholds:
  stale_days: 90                # Views not accessed in N days = stale
  extract_size_mb: 500          # Extracts larger than this = flagged
  min_views_for_extract: 5      # Extracts with fewer views = orphaned
  personal_space_threshold: 3   # Workbooks in personal space before flagging

output:
  directory: ./output
  include_usage_stats: true
  top_n_largest: 20
```

## Output

The audit generates an HTML report in `./output/` with:
- **Executive summary** — asset counts, health score, critical issue count
- **Prioritized issue list** — sorted by impact (stale + high-extract = top priority)
- **Per-category tables** — filterable, sortable
- **Trend section** — compares against previous audit if prior report exists

Sample output structure:
```
output/
├── audit_report_2024-01-15.html
├── audit_report_2024-01-15.csv
└── raw/
    ├── workbooks.json
    ├── datasources.json
    └── users.json
```

## Architecture

```
tableau-asset-auditor/
├── src/
│   ├── auditor.py          # CLI entry point and orchestration
│   ├── client.py           # Tableau REST API client wrapper (uses tableauserverclient)
│   ├── checks/
│   │   ├── stale.py        # Stale content detection
│   │   ├── extracts.py     # Extract health checks
│   │   ├── governance.py   # Certification and metadata checks
│   │   └── permissions.py  # License and permission checks
│   ├── report.py           # Report generation (HTML, CSV, JSON)
│   └── models.py           # Data classes for audit findings
├── config/
│   ├── config.example.yaml
│   └── config.yaml         # gitignored — contains credentials
├── tests/
│   └── test_checks.py
└── requirements.txt
```

## Requirements

- Tableau Server 2021.1+ or Tableau Cloud
- Personal Access Token with Site Administrator Explorer or higher
- Python 3.10+

## Privacy & Security

- Credentials are loaded from `config.yaml` (gitignored) or environment variables
- No data leaves your environment — the tool reads from your Tableau API and writes reports locally
- Audit reports contain asset names and usage stats, not underlying data

## Tests

```bash
pip install -r requirements.txt pytest
pytest
```

Tests run automatically on every push and pull request through GitHub Actions.
