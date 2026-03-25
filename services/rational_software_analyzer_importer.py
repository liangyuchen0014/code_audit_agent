# Copyright (c) 2026-2036 BJSASC.

from __future__ import annotations

from pathlib import Path

from services.commercial_import_base import BaseCommercialImporter


class RationalSoftwareAnalyzerImporter(BaseCommercialImporter):
    tool_name = "rational-software-analyzer"

    def sniff(self, report_path: Path) -> bool:
        if not report_path.is_file():
            return False
        text = report_path.read_text(encoding="utf-8", errors="replace")[:4000].lower()
        return "rational" in text or "software analyzer" in text or "\"issuetype\"" in text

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
        for item in root.findall(".//issue") + root.findall(".//finding") + root.findall(".//result"):
            issues.append(
                {
                    "rule_id": item.attrib.get("issueType") or item.attrib.get("rule") or item.attrib.get("id", ""),
                    "rule_name": item.attrib.get("title") or item.attrib.get("name") or "",
                    "severity": item.attrib.get("severity") or "warning",
                    "message": item.attrib.get("description") or item.attrib.get("message") or "",
                    "file": item.attrib.get("file") or "",
                    "line": item.attrib.get("line") or 0,
                    "column": item.attrib.get("column") or 0,
                    "function": item.attrib.get("function") or item.attrib.get("method") or "",
                    "standard": item.attrib.get("standardsTag") or "",
                }
            )
        return issues

    def normalize_issue(self, raw_issue: dict[str, object], *, project_name: str, source_report_path: Path):
        return self.build_issue(
            rule_id=str(raw_issue.get("rule_id") or raw_issue.get("issueType") or raw_issue.get("rule") or self.tool_name),
            message=str(raw_issue.get("message") or raw_issue.get("description") or ""),
            file_path=str(raw_issue.get("file") or ""),
            line=int(raw_issue.get("line") or 0),
            column=int(raw_issue.get("column") or 0),
            severity=str(raw_issue.get("severity") or "warning"),
            category=str(raw_issue.get("category") or raw_issue.get("standard") or ""),
            cwe=str(raw_issue.get("cwe") or ""),
            source_report_path=source_report_path,
        )
