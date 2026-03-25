# Copyright (c) 2026-2036 BJSASC.

from __future__ import annotations

from pathlib import Path

from services.commercial_import_base import BaseCommercialImporter


class KlocworkImporter(BaseCommercialImporter):
    tool_name = "klocwork"

    def sniff(self, report_path: Path) -> bool:
        if not report_path.is_file():
            return False
        text = report_path.read_text(encoding="utf-8", errors="replace")[:4000].lower()
        return "klocwork" in text or "\"checkername\"" in text or "\"code\"" in text

    def parse(self, report_path: Path) -> list[dict[str, object]]:
        if report_path.suffix.lower() == ".json":
            payload = self.read_json(report_path)
            if isinstance(payload, list):
                return [item for item in payload if isinstance(item, dict)]
            if isinstance(payload, dict):
                for key in ("issues", "results", "findings"):
                    value = payload.get(key)
                    if isinstance(value, list):
                        return [item for item in value if isinstance(item, dict)]
            return []

        root = self.read_xml_root(report_path)
        issues: list[dict[str, object]] = []
        for item in root.findall(".//issue") + root.findall(".//error") + root.findall(".//warning"):
            issues.append(
                {
                    "rule_id": item.attrib.get("checker") or item.attrib.get("code") or item.attrib.get("id", ""),
                    "rule_name": item.attrib.get("checkerName") or item.attrib.get("name", ""),
                    "severity": item.attrib.get("severity") or item.attrib.get("level", "warning"),
                    "message": item.attrib.get("message") or item.attrib.get("msg", ""),
                    "file": item.attrib.get("file", ""),
                    "line": item.attrib.get("line", 0),
                    "column": item.attrib.get("column", 0),
                    "cwe": item.attrib.get("cwe", ""),
                }
            )
        return issues

    def normalize_issue(self, raw_issue: dict[str, object], *, project_name: str, source_report_path: Path):
        return self.build_issue(
            rule_id=str(raw_issue.get("rule_id") or raw_issue.get("checker") or raw_issue.get("code") or "klocwork"),
            message=str(raw_issue.get("message") or ""),
            file_path=str(raw_issue.get("file") or ""),
            line=int(raw_issue.get("line") or 0),
            column=int(raw_issue.get("column") or 0),
            severity=str(raw_issue.get("severity") or raw_issue.get("level") or "warning"),
            category=str(raw_issue.get("category") or ""),
            cwe=str(raw_issue.get("cwe") or ""),
            source_report_path=source_report_path,
        )
