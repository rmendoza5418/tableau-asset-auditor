"""
Stale content detection checks.

An asset is "stale" if it hasn't been accessed in N days (configurable).
Stale assets with active extract schedules are flagged as HIGH priority
because they're consuming compute resources for unused content.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Sequence

import tableauserverclient as TSC

from src.models import AuditFinding, CheckCategory, Severity


def check_stale_workbooks(
    workbooks: Sequence[TSC.WorkbookItem],
    stale_days: int = 90,
    now: datetime | None = None,
) -> list[AuditFinding]:
    """
    Flag workbooks not accessed in the past `stale_days` days.

    Severity rules:
    - CRITICAL: stale AND has active extract refresh (waste + risk)
    - HIGH: stale AND view count was 0 in last 30 days
    - MEDIUM: stale but had some recent activity before the cutoff
    - LOW: recently stale (just crossed the threshold)
    """
    now = now or datetime.now(timezone.utc)
    findings = []

    for wb in workbooks:
        last_accessed = getattr(wb, "updated_at", None)
        if last_accessed is None:
            continue

        if last_accessed.tzinfo is None:
            last_accessed = last_accessed.replace(tzinfo=timezone.utc)

        days_stale = (now - last_accessed).days
        if days_stale < stale_days:
            continue

        # Determine severity
        has_extract = any(
            getattr(c, "connection_type", "") == "hyper"
            for c in (wb.connections or [])
        )
        view_count = getattr(wb, "view_count", None)

        if has_extract and days_stale > stale_days * 2:
            severity = Severity.CRITICAL
        elif has_extract or (view_count is not None and view_count == 0):
            severity = Severity.HIGH
        elif days_stale > stale_days * 1.5:
            severity = Severity.MEDIUM
        else:
            severity = Severity.LOW

        findings.append(AuditFinding(
            asset_id=wb.id,
            asset_name=wb.name,
            asset_type="workbook",
            project=getattr(wb, "project_name", None),
            owner=getattr(wb, "owner_id", None),
            category=CheckCategory.STALE,
            severity=severity,
            issue="Stale workbook",
            description=(
                f"'{wb.name}' has not been accessed in {days_stale} days "
                f"(last accessed: {last_accessed.date()}). "
                + ("Has active extract refresh schedule. " if has_extract else "")
                + (f"Total view count: {view_count}." if view_count is not None else "")
            ),
            recommendation=(
                "Archive or unpublish this workbook. If the content is still needed, "
                "reassign to an active owner. If it has an extract schedule, "
                "disable the refresh to reclaim compute resources."
            ),
            last_accessed=last_accessed,
            days_since_access=days_stale,
            view_count_30d=view_count,
        ))

    return sorted(findings, key=lambda f: f.priority_score, reverse=True)


def check_stale_datasources(
    datasources: Sequence[TSC.DatasourceItem],
    stale_days: int = 90,
    now: datetime | None = None,
) -> list[AuditFinding]:
    """Flag published data sources with no recent downstream usage."""
    now = now or datetime.now(timezone.utc)
    findings = []

    for ds in datasources:
        updated_at = getattr(ds, "updated_at", None)
        if updated_at is None:
            continue

        if updated_at.tzinfo is None:
            updated_at = updated_at.replace(tzinfo=timezone.utc)

        days_stale = (now - updated_at).days
        if days_stale < stale_days:
            continue

        has_extract = getattr(ds, "has_extracts", False)
        severity = Severity.HIGH if has_extract else Severity.MEDIUM

        findings.append(AuditFinding(
            asset_id=ds.id,
            asset_name=ds.name,
            asset_type="datasource",
            project=getattr(ds, "project_name", None),
            owner=getattr(ds, "owner_id", None),
            category=CheckCategory.STALE,
            severity=severity,
            issue="Stale data source",
            description=(
                f"'{ds.name}' has not been updated in {days_stale} days. "
                + ("Has extract refresh schedule — consuming compute for unused content." if has_extract else "")
            ),
            recommendation=(
                "Verify downstream workbooks are still using this data source. "
                "If unused, unpublish it and disable any extract refreshes."
            ),
            last_accessed=updated_at,
            days_since_access=days_stale,
        ))

    return sorted(findings, key=lambda f: f.priority_score, reverse=True)
