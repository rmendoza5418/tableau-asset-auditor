from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from src.checks.governance import check_missing_metadata
from src.checks.stale import check_stale_workbooks
from src.models import AuditFinding, CheckCategory, Severity

NOW = datetime(2026, 6, 1, tzinfo=timezone.utc)


def workbook(days_old, connection_type="sqlserver", **kwargs):
    defaults = dict(
        id="wb-1",
        name="Sales Overview",
        updated_at=NOW - timedelta(days=days_old),
        connections=[SimpleNamespace(connection_type=connection_type)],
        view_count=None,
        project_name="Finance",
        owner_id="owner-1",
        description="Monthly sales performance by region and segment",
    )
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


def make_finding(severity, **kwargs):
    return AuditFinding(
        asset_id="a", asset_name="a", asset_type="workbook", project=None,
        owner=None, category=CheckCategory.STALE, severity=severity,
        issue="x", description="x", recommendation="x", **kwargs,
    )


def test_priority_score_orders_by_severity():
    assert make_finding(Severity.CRITICAL).priority_score > make_finding(Severity.HIGH).priority_score
    assert make_finding(Severity.HIGH).priority_score > make_finding(Severity.LOW).priority_score


def test_priority_score_boosts_large_stale_extracts():
    plain = make_finding(Severity.HIGH)
    boosted = make_finding(Severity.HIGH, extract_size_mb=1000, days_since_access=300)
    assert boosted.priority_score > plain.priority_score


def test_recent_workbook_is_not_flagged():
    assert check_stale_workbooks([workbook(10)], stale_days=90, now=NOW) == []


def test_stale_workbook_without_extract_is_medium():
    findings = check_stale_workbooks([workbook(150)], stale_days=90, now=NOW)
    assert len(findings) == 1
    assert findings[0].severity == Severity.MEDIUM


def test_stale_workbook_with_old_extract_is_critical():
    findings = check_stale_workbooks([workbook(200, connection_type="hyper")], stale_days=90, now=NOW)
    assert findings[0].severity == Severity.CRITICAL


def test_missing_metadata_is_flagged_by_number_of_gaps():
    complete = workbook(1)
    one_gap = workbook(1, id="wb-2", description="short")
    two_gaps = workbook(1, id="wb-3", description="", project_name="Default")
    findings = check_missing_metadata([complete, one_gap, two_gaps])
    by_id = {f.asset_id: f for f in findings}
    assert "wb-1" not in by_id
    assert by_id["wb-2"].severity == Severity.MEDIUM
    assert by_id["wb-3"].severity == Severity.HIGH
