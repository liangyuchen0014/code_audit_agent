# Copyright (c) 2026-2036 BJSASC.

from __future__ import annotations

from pathlib import Path

from services.commercial_import_base import BaseCommercialImporter


class CoverityImporter(BaseCommercialImporter):
    tool_name = "coverity"

    def sniff(self, report_path: Path) -> bool:
        if not report_path.is_file():
            return False
        text = report_path.read_text(encoding="utf-8", errors="replace")[:4000].lower()
        return "coverity" in text or "checkername" in text or "mergeddefect" in text

    def parse(self, report_path: Path) -> list[dict[str, object]]:
        if report_path.suffix.lower() == ".json":
            payload = self.read_json(report_path)
            if isinstance(payload, list):
                return [item for item in payload if isinstance(item, dict)]
            if isinstance(payload, dict):
                for key in ("issues", "defects", "results"):
                    value = payload.get(key)
                    if isinstance(value, list):
                        return [item for item in value if isinstance(item, dict)]
            return []

        root = self.read_xml_root(report_path)
        issues: list[dict[str, object]] = []
        for defect in root.findall(".//error") + root.findall(".//defect") + root.findall(".//issue"):
            issues.append(
                {
                    "rule_id": defect.attrib.get("checkerName") or defect.attrib.get("checker") or defect.attrib.get("id", ""),
                    "rule_name": defect.attrib.get("subtype") or defect.attrib.get("type") or defect.attrib.get("name", ""),
                    "severity": defect.attrib.get("severity") or defect.attrib.get("impact", "warning"),
                    "message": defect.attrib.get("message") or defect.attrib.get("description") or defect.attrib.get("msg", ""),
                    "file": defect.attrib.get("file") or defect.attrib.get("filePathname", ""),
                    "line": defect.attrib.get("line") or defect.attrib.get("lineNumber", 0),
                    "column": defect.attrib.get("column") or defect.attrib.get("columnNumber", 0),
                    "cwe": defect.attrib.get("cwe") or defect.attrib.get("cweCategory", ""),
                }
            )
        return issues

    def normalize_issue(self, raw_issue: dict[str, object], *, project_name: str, source_report_path: Path):
        return self.build_issue(
            rule_id=str(raw_issue.get("rule_id") or raw_issue.get("checkerName") or "coverity"),
            message=str(
                raw_issue.get("message")
                or raw_issue.get("mainEventDescription")
                or raw_issue.get("eventDescription")
                or raw_issue.get("description")
                or ""
            ),
            file_path=str(raw_issue.get("file") or raw_issue.get("filePathname") or ""),
            line=int(raw_issue.get("line") or raw_issue.get("lineNumber") or 0),
            column=int(raw_issue.get("column") or raw_issue.get("columnNumber") or 0),
            severity=str(raw_issue.get("severity") or raw_issue.get("impact") or "warning"),
            category=str(raw_issue.get("category") or raw_issue.get("classification") or ""),
            cwe=str(raw_issue.get("cwe") or raw_issue.get("cweCategory") or ""),
            source_report_path=source_report_path,
        )
