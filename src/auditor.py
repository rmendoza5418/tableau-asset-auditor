"""
Tableau Asset Auditor — CLI entry point and orchestration.

Usage:
    python -m src.auditor --config config/config.yaml
    python -m src.auditor --config config/config.yaml --checks stale,governance
    python -m src.auditor --config config/config.yaml --format csv
    python -m src.auditor --dry-run    # Authenticate and count assets only
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

from src.client import TableauClient
from src.models import AuditFinding, AuditSummary, Severity
from src.checks.stale import check_stale_workbooks, check_stale_datasources
from src.checks.governance import (
    check_missing_metadata,
    check_uncertified_high_usage,
    check_personal_space_sprawl,
)
from src.report import generate_html_report, generate_csv_report

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def load_config(path: str) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def run_audit(config: dict, enabled_checks: list[str]) -> tuple[list[AuditFinding], AuditSummary]:
    """Connect to Tableau, run all enabled checks, return findings and summary."""
    thresholds = config.get("thresholds", {})
    stale_days = thresholds.get("stale_days", 90)

    findings: list[AuditFinding] = []

    with TableauClient.from_config(config) as client:
        # Fetch assets
        logger.info("Fetching workbooks...")
        workbooks = client.get_all_workbooks()

        logger.info("Fetching data sources...")
        datasources = client.get_all_datasources()

        logger.info("Fetching users...")
        users = client.get_all_users()

        # Run checks
        if "stale" in enabled_checks:
            logger.info("Running stale content checks...")
            findings += check_stale_workbooks(workbooks, stale_days=stale_days)
            findings += check_stale_datasources(datasources, stale_days=stale_days)

        if "governance" in enabled_checks:
            logger.info("Running governance checks...")
            findings += check_missing_metadata(workbooks)
            findings += check_uncertified_high_usage(
                workbooks,
                min_views_for_certification=thresholds.get("min_views_for_certification", 50),
            )
            findings += check_personal_space_sprawl(
                workbooks,
                threshold=thresholds.get("personal_space_threshold", 3),
            )

    # Build summary
    now = datetime.now(timezone.utc)
    severity_counts = {s.value: 0 for s in Severity}
    for f in findings:
        severity_counts[f.severity.value] += 1

    category_counts: dict[str, int] = {}
    for f in findings:
        category_counts[f.category.value] = category_counts.get(f.category.value, 0) + 1

    # Health score: 100 - weighted penalty per finding
    WEIGHTS = {Severity.CRITICAL: 10, Severity.HIGH: 4, Severity.MEDIUM: 1.5, Severity.LOW: 0.5, Severity.INFO: 0}
    penalty = sum(WEIGHTS[f.severity] for f in findings)
    health_score = max(0, 100 - penalty)

    summary = AuditSummary(
        run_timestamp=now,
        server_url=config["server"]["url"],
        site_name=config["server"].get("site", "default"),
        total_workbooks=len(workbooks),
        total_datasources=len(datasources),
        total_users=len(users),
        total_findings=len(findings),
        findings_by_severity=severity_counts,
        findings_by_category=category_counts,
        health_score=health_score,
        critical_count=severity_counts.get("critical", 0),
        stale_asset_count=category_counts.get("stale", 0),
        orphaned_extract_count=sum(
            1 for f in findings
            if f.category.value == "extracts" and "orphan" in f.issue.lower()
        ),
        total_extract_size_gb=sum(
            (f.extract_size_mb or 0) for f in findings if f.extract_size_mb
        ) / 1024,
    )

    return sorted(findings, key=lambda f: f.priority_score, reverse=True), summary


def main():
    parser = argparse.ArgumentParser(description="Tableau Asset Auditor")
    parser.add_argument("--config", default="config/config.yaml", help="Path to config file")
    parser.add_argument(
        "--checks", default="stale,extracts,governance,permissions,duplicates",
        help="Comma-separated list of checks to run"
    )
    parser.add_argument("--format", choices=["html", "csv", "json"], default="html")
    parser.add_argument("--dry-run", action="store_true", help="Authenticate and count assets only")
    args = parser.parse_args()

    config = load_config(args.config)
    enabled_checks = [c.strip() for c in args.checks.split(",")]
    output_dir = Path(config.get("output", {}).get("directory", "./output"))
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.dry_run:
        logger.info("DRY RUN — authenticating and counting assets only.")
        with TableauClient.from_config(config) as client:
            wbs = client.get_all_workbooks()
            ds = client.get_all_datasources()
            users = client.get_all_users()
        print(f"Found: {len(wbs)} workbooks, {len(ds)} data sources, {len(users)} users.")
        return

    findings, summary = run_audit(config, enabled_checks)

    print(f"\n{summary}\n")
    print(f"Top 10 findings:")
    for f in findings[:10]:
        print(f"  [{f.severity.value.upper():8s}] {f.asset_name} — {f.issue}")

    timestamp = datetime.now().strftime("%Y-%m-%d")

    if args.format == "html":
        out_path = output_dir / f"audit_report_{timestamp}.html"
        generate_html_report(findings, summary, out_path)
        print(f"\nHTML report → {out_path}")

    elif args.format == "csv":
        out_path = output_dir / f"audit_report_{timestamp}.csv"
        generate_csv_report(findings, out_path)
        print(f"\nCSV report → {out_path}")

    elif args.format == "json":
        out_path = output_dir / f"audit_report_{timestamp}.json"
        data = [
            {
                "asset_id": f.asset_id, "asset_name": f.asset_name, "asset_type": f.asset_type,
                "project": f.project, "owner": f.owner, "category": f.category.value,
                "severity": f.severity.value, "issue": f.issue, "description": f.description,
                "recommendation": f.recommendation, "priority_score": f.priority_score,
                "days_since_access": f.days_since_access, "extract_size_mb": f.extract_size_mb,
            }
            for f in findings
        ]
        out_path.write_text(json.dumps(data, indent=2, default=str))
        print(f"\nJSON report → {out_path}")


if __name__ == "__main__":
    main()
