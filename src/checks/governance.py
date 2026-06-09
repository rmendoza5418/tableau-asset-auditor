"""
Governance and certification checks.

Enforces metadata standards: every published workbook should have an owner,
description, project assignment, and (for certified content) a certification note.
"""

from __future__ import annotations

from typing import Sequence
import tableauserverclient as TSC

from src.models import AuditFinding, CheckCategory, Severity


REQUIRED_DESCRIPTION_MIN_LENGTH = 20   # characters


def check_missing_metadata(
    workbooks: Sequence[TSC.WorkbookItem],
) -> list[AuditFinding]:
    """
    Flag workbooks missing required governance metadata.

    A workbook must have:
    - An assigned project (not "Default" or personal space)
    - A description of at least 20 characters
    - An owner that is an active user (owner_id populated)
    """
    findings = []

    for wb in workbooks:
        issues = []
        project_name = getattr(wb, "project_name", "") or ""
        description = getattr(wb, "description", "") or ""
        owner_id = getattr(wb, "owner_id", None)

        if not project_name or project_name.lower() in ("default", ""):
            issues.append("missing project assignment")

        if len(description.strip()) < REQUIRED_DESCRIPTION_MIN_LENGTH:
            issues.append("missing or insufficient description")

        if not owner_id:
            issues.append("no assigned owner")

        if not issues:
            continue

        severity = Severity.HIGH if len(issues) >= 2 else Severity.MEDIUM

        findings.append(AuditFinding(
            asset_id=wb.id,
            asset_name=wb.name,
            asset_type="workbook",
            project=project_name or None,
            owner=owner_id,
            category=CheckCategory.GOVERNANCE,
            severity=severity,
            issue="Metadata gaps",
            description=f"'{wb.name}' is missing: {', '.join(issues)}.",
            recommendation=(
                "Open the workbook in Tableau Server web UI → Edit Details. "
                "Add a meaningful description, assign to the correct project, "
                "and set an active owner who is responsible for its accuracy."
            ),
        ))

    return findings


def check_uncertified_high_usage(
    workbooks: Sequence[TSC.WorkbookItem],
    min_views_for_certification: int = 50,
) -> list[AuditFinding]:
    """
    Flag workbooks with high view counts that haven't been certified.

    High-usage uncertified workbooks are a governance risk: users may be
    making decisions from content that hasn't been quality-reviewed.
    """
    findings = []

    for wb in workbooks:
        view_count = getattr(wb, "view_count", 0) or 0
        certified = getattr(wb, "show_tabs", False)  # TSC proxy for certification status

        if view_count >= min_views_for_certification and not certified:
            findings.append(AuditFinding(
                asset_id=wb.id,
                asset_name=wb.name,
                asset_type="workbook",
                project=getattr(wb, "project_name", None),
                owner=getattr(wb, "owner_id", None),
                category=CheckCategory.GOVERNANCE,
                severity=Severity.MEDIUM,
                issue="High-usage, uncertified content",
                description=(
                    f"'{wb.name}' has {view_count} views but has not been certified. "
                    "Users may be relying on unreviewed content for decisions."
                ),
                recommendation=(
                    "Review accuracy, assign a data steward, and certify via "
                    "Tableau Server → Workbook → Certification. "
                    "Add a certification note describing who validated it and when."
                ),
                view_count_30d=view_count,
            ))

    return findings


def check_personal_space_sprawl(
    workbooks: Sequence[TSC.WorkbookItem],
    threshold: int = 3,
) -> list[AuditFinding]:
    """
    Flag users with more than `threshold` workbooks in personal/My Content spaces.

    Personal space content is invisible to the organization and bypasses
    governance — it's often where shadow analytics proliferates.
    """
    from collections import defaultdict

    personal_workbooks: dict[str, list[TSC.WorkbookItem]] = defaultdict(list)

    for wb in workbooks:
        project = (getattr(wb, "project_name", "") or "").lower()
        if "my content" in project or "personal" in project or project == "":
            owner = getattr(wb, "owner_id", "unknown")
            personal_workbooks[owner].append(wb)

    findings = []
    for owner_id, wbs in personal_workbooks.items():
        if len(wbs) <= threshold:
            continue
        findings.append(AuditFinding(
            asset_id=owner_id,
            asset_name=f"User {owner_id} personal space",
            asset_type="user",
            project="Personal / My Content",
            owner=owner_id,
            category=CheckCategory.GOVERNANCE,
            severity=Severity.LOW,
            issue="Personal space sprawl",
            description=(
                f"User {owner_id} has {len(wbs)} workbooks in personal space: "
                f"{', '.join(w.name for w in wbs[:5])}{'...' if len(wbs) > 5 else ''}."
            ),
            recommendation=(
                "Work with this user to migrate governance-relevant content to "
                "a shared project. Content with high view counts should be "
                "promoted to official projects and certified."
            ),
        ))

    return findings
