# Copyright (c) 2026-2036 BJSASC.

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

from services import unified_report


@dataclass
class CommercialImportResult:
    task_id: str
    tool: str
    project_name: str
    source_report_path: Path
    normalized_json_path: Path
    issue_count: int
    issues: list[unified_report.UnifiedIssue]


class CommercialReportImporter(Protocol):
    tool_name: str

    def sniff(self, report_path: Path) -> bool:
        ...

    def parse(self, report_path: Path) -> list[dict[str, object]]:
        ...

    def normalize(self, report_path: Path, project_name: str = "") -> list[unified_report.UnifiedIssue]:
        ...


class BaseCommercialImporter:
    tool_name = ""

    def sniff(self, report_path: Path) -> bool:
        return report_path.is_file()

    def parse(self, report_path: Path) -> list[dict[str, object]]:
        raise NotImplementedError

    def normalize(self, report_path: Path, project_name: str = "") -> list[unified_report.UnifiedIssue]:
        raw_issues = self.parse(report_path)
        issues = [self.normalize_issue(item, project_name=project_name, source_report_path=report_path) for item in raw_issues]
        return [issue for issue in issues if issue is not None]

    def normalize_issue(
        self,
        raw_issue: dict[str, object],
        *,
        project_name: str,
        source_report_path: Path,
    ) -> unified_report.UnifiedIssue | None:
        raise NotImplementedError

    def read_json(self, report_path: Path) -> object:
        return json.loads(report_path.read_text(encoding="utf-8", errors="replace"))

    def read_xml_root(self, report_path: Path) -> ET.Element:
        return ET.parse(report_path).getroot()

    def build_issue(
        self,
        *,
        rule_id: str,
        message: str,
        file_path: str = "",
        line: int = 0,
        column: int = 0,
        severity: str = "warning",
        category: str = "",
        cwe: str = "",
        source_report_path: Path,
    ) -> unified_report.UnifiedIssue:
        normalized_severity = unified_report.normalize_severity(severity)
        return unified_report.UnifiedIssue(
            tool=self.tool_name,
            file=file_path,
            line=line,
            column=column,
            severity=normalized_severity,
            category=category or unified_report.classify_category(self.tool_name, rule_id, normalized_severity),
            rule_id=rule_id or self.tool_name,
            message=message.strip(),
            cwe=cwe.strip(),
            source_url=str(source_report_path),
        )


def write_normalized_issues(output_path: Path, issues: list[unified_report.UnifiedIssue]) -> None:
    payload = {
        "summary": {
            "total_issues": len(issues),
            "tools": {},
            "severities": {},
            "categories": {},
        },
        "issues": [asdict(issue) for issue in issues],
    }
    normalized_report = unified_report.build_report(unified_report.from_issue_dicts(payload["issues"]))
    output_path.write_text(json.dumps(normalized_report, ensure_ascii=False, indent=2), encoding="utf-8")
