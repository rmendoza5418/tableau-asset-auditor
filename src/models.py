"""
Data models for Tableau Asset Auditor findings.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class Severity(str, Enum):
    CRITICAL = "critical"   # Immediate action needed (broken, security risk)
    HIGH = "high"           # Significant waste or governance gap
    MEDIUM = "medium"       # Should be addressed in next sprint
    LOW = "low"             # Nice-to-have cleanup
    INFO = "info"           # Informational only


class CheckCategory(str, Enum):
    STALE = "stale"
    EXTRACTS = "extracts"
    GOVERNANCE = "governance"
    PERMISSIONS = "permissions"
    DUPLICATES = "duplicates"


@dataclass
class AuditFinding:
    """A single audit finding attached to a specific asset."""
    asset_id: str
    asset_name: str
    asset_type: str                         # "workbook", "datasource", "view", "user"
    project: Optional[str]
    owner: Optional[str]
    category: CheckCategory
    severity: Severity
    issue: str                              # Short issue label
    description: str                        # Full description with context
    recommendation: str                     # Specific remediation step
    last_accessed: Optional[datetime] = None
    days_since_access: Optional[int] = None
    extract_size_mb: Optional[float] = None
    view_count_30d: Optional[int] = None
    metadata: dict = field(default_factory=dict)

    @property
    def priority_score(self) -> int:
        """Numeric priority for sorting. Higher = more urgent."""
        sev_score = {
            Severity.CRITICAL: 100,
            Severity.HIGH: 70,
            Severity.MEDIUM: 40,
            Severity.LOW: 15,
            Severity.INFO: 0,
        }[self.severity]

        # Boost score for large extracts that are also stale
        extract_boost = min(30, (self.extract_size_mb or 0) / 50) if self.extract_size_mb else 0
        staleness_boost = min(20, (self.days_since_access or 0) / 30) if self.days_since_access else 0
        return int(sev_score + extract_boost + staleness_boost)


@dataclass
class AuditSummary:
    """Aggregate statistics for the full audit run."""
    run_timestamp: datetime
    server_url: str
    site_name: str
    total_workbooks: int
    total_datasources: int
    total_users: int
    total_findings: int
    findings_by_severity: dict[str, int]
    findings_by_category: dict[str, int]
    health_score: float                     # 0–100, higher = healthier
    critical_count: int
    stale_asset_count: int
    orphaned_extract_count: int
    total_extract_size_gb: float

    def __str__(self) -> str:
        return (
            f"Tableau Audit — {self.server_url} / {self.site_name}\n"
            f"  Run: {self.run_timestamp.strftime('%Y-%m-%d %H:%M')}\n"
            f"  Assets: {self.total_workbooks} workbooks, {self.total_datasources} data sources\n"
            f"  Findings: {self.total_findings} total ({self.critical_count} critical)\n"
            f"  Health Score: {self.health_score:.0f}/100\n"
            f"  Stale assets: {self.stale_asset_count}\n"
            f"  Orphaned extracts: {self.orphaned_extract_count}\n"
            f"  Total extract footprint: {self.total_extract_size_gb:.1f} GB"
        )
