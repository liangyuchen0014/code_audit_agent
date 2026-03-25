# Copyright (c) 2026-2036 BJSASC.

from __future__ import annotations

from pathlib import Path

from services.commercial_import_base import BaseCommercialImporter


class McCabeQAImporter(BaseCommercialImporter):
    tool_name = "mccabe-qa"

    def sniff(self, report_path: Path) -> bool:
        if not report_path.is_file():
            return False
        text = report_path.read_text(encoding="utf-8", errors="replace")[:4000].lower()
        return "mccabe" in text or "\"metricid\"" in text or "\"metricname\"" in text

    def parse(self, report_path: Path) -> list[dict[str, object]]:
        if report_path.suffix.lower() == ".json":
            payload = self.read_json(report_path)
            if isinstance(payload, list):
                return [item for item in payload if isinstance(item, dict)]
            if isinstance(payload, dict):
                for key in ("issues", "results", "metrics", "warnings"):
                    value = payload.get(key)
                    if isinstance(value, list):
                        return [item for item in value if isinstance(item, dict)]
            return []

        root = self.read_xml_root(report_path)
        issues: list[dict[str, object]] = []
        for item in root.findall(".//issue") + root.findall(".//metric") + root.findall(".//warning"):
            issues.append(
                {
                    "rule_id": item.attrib.get("metricId") or item.attrib.get("warningId") or item.attrib.get("id", ""),
                    "rule_name": item.attrib.get("metricName") or item.attrib.get("name") or "",
                    "severity": item.attrib.get("level") or item.attrib.get("severity") or "warning",
                    "message": item.attrib.get("description") or item.attrib.get("message") or "",
                    "file": item.attrib.get("file") or "",
                    "line": item.attrib.get("line") or 0,
                    "column": item.attrib.get("column") or 0,
                    "function": item.attrib.get("function") or item.attrib.get("module") or "",
                    "standard": item.attrib.get("qualityGate") or item.attrib.get("standard") or "",
                }
            )
        return issues

    def normalize_issue(self, raw_issue: dict[str, object], *, project_name: str, source_report_path: Path):
        return self.build_issue(
            rule_id=str(raw_issue.get("rule_id") or raw_issue.get("metricId") or raw_issue.get("warningId") or self.tool_name),
            message=str(raw_issue.get("message") or raw_issue.get("description") or ""),
            file_path=str(raw_issue.get("file") or ""),
            line=int(raw_issue.get("line") or 0),
            column=int(raw_issue.get("column") or 0),
            severity=str(raw_issue.get("severity") or raw_issue.get("level") or "warning"),
            category=str(raw_issue.get("category") or raw_issue.get("standard") or ""),
            cwe=str(raw_issue.get("cwe") or ""),
            source_report_path=source_report_path,
        )
