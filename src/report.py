"""Report generation — HTML and CSV output."""

from __future__ import annotations

import csv
from pathlib import Path
from src.models import AuditFinding, AuditSummary, Severity

SEVERITY_COLORS = {
    Severity.CRITICAL: "#D62728",
    Severity.HIGH: "#FF7F0E",
    Severity.MEDIUM: "#BCBD22",
    Severity.LOW: "#17BECF",
    Severity.INFO: "#AAAAAA",
}


def generate_html_report(
    findings: list[AuditFinding],
    summary: AuditSummary,
    output_path: Path,
) -> None:
    """Generate a self-contained HTML audit report."""
    rows = ""
    for f in findings:
        color = SEVERITY_COLORS.get(f.severity, "#CCC")
        rows += f"""
        <tr>
            <td><span style="color:{color};font-weight:bold">{f.severity.value.upper()}</span></td>
            <td>{f.asset_type}</td>
            <td>{f.asset_name}</td>
            <td>{f.project or '—'}</td>
            <td>{f.category.value}</td>
            <td>{f.issue}</td>
            <td style="max-width:300px;font-size:12px">{f.recommendation}</td>
            <td>{f.days_since_access or '—'}</td>
        </tr>"""

    health_color = "#2CA02C" if summary.health_score >= 75 else "#FF7F0E" if summary.health_score >= 50 else "#D62728"

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Tableau Asset Audit — {summary.run_timestamp.date()}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; margin: 40px; color: #333; }}
  h1 {{ font-size: 22px; }} h2 {{ font-size: 16px; color: #555; margin-top: 32px; }}
  .kpi-row {{ display: flex; gap: 20px; margin: 20px 0; }}
  .kpi {{ background: #f8f8f8; border-radius: 8px; padding: 16px 24px; min-width: 140px; }}
  .kpi-value {{ font-size: 28px; font-weight: bold; }}
  .kpi-label {{ font-size: 12px; color: #777; }}
  table {{ border-collapse: collapse; width: 100%; font-size: 13px; }}
  th {{ background: #f0f0f0; text-align: left; padding: 8px 12px; border-bottom: 2px solid #ddd; }}
  td {{ padding: 7px 12px; border-bottom: 1px solid #eee; vertical-align: top; }}
  tr:hover td {{ background: #fafafa; }}
</style>
</head>
<body>
<h1>Tableau Asset Audit Report</h1>
<p style="color:#777">{summary.server_url} / {summary.site_name} — {summary.run_timestamp.strftime('%Y-%m-%d %H:%M UTC')}</p>

<div class="kpi-row">
  <div class="kpi"><div class="kpi-value" style="color:{health_color}">{summary.health_score:.0f}</div><div class="kpi-label">Health Score (0–100)</div></div>
  <div class="kpi"><div class="kpi-value">{summary.total_findings}</div><div class="kpi-label">Total Findings</div></div>
  <div class="kpi"><div class="kpi-value" style="color:#D62728">{summary.critical_count}</div><div class="kpi-label">Critical</div></div>
  <div class="kpi"><div class="kpi-value">{summary.stale_asset_count}</div><div class="kpi-label">Stale Assets</div></div>
  <div class="kpi"><div class="kpi-value">{summary.orphaned_extract_count}</div><div class="kpi-label">Orphaned Extracts</div></div>
  <div class="kpi"><div class="kpi-value">{summary.total_workbooks}</div><div class="kpi-label">Total Workbooks</div></div>
</div>

<h2>All Findings — Sorted by Priority</h2>
<table>
<thead>
  <tr>
    <th>Severity</th><th>Type</th><th>Asset</th><th>Project</th>
    <th>Category</th><th>Issue</th><th>Recommendation</th><th>Days Stale</th>
  </tr>
</thead>
<tbody>{rows}</tbody>
</table>
</body>
</html>"""

    output_path.write_text(html, encoding="utf-8")


def generate_csv_report(findings: list[AuditFinding], output_path: Path) -> None:
    """Generate a CSV report for import into Tableau or Excel."""
    fields = [
        "severity", "asset_type", "asset_name", "project", "owner",
        "category", "issue", "description", "recommendation",
        "days_since_access", "extract_size_mb", "view_count_30d", "priority_score",
    ]
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for finding in findings:
            writer.writerow({
                "severity": finding.severity.value,
                "asset_type": finding.asset_type,
                "asset_name": finding.asset_name,
                "project": finding.project or "",
                "owner": finding.owner or "",
                "category": finding.category.value,
                "issue": finding.issue,
                "description": finding.description,
                "recommendation": finding.recommendation,
                "days_since_access": finding.days_since_access or "",
                "extract_size_mb": finding.extract_size_mb or "",
                "view_count_30d": finding.view_count_30d or "",
                "priority_score": finding.priority_score,
            })
