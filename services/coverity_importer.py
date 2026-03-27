# Copyright (c) 2026-2036 BJSASC.

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile

from services.commercial_import_base import BaseCommercialImporter


class CoverityImporter(BaseCommercialImporter):
    tool_name = "coverity"

    def sniff(self, report_path: Path) -> bool:
        if not report_path.is_file():
            return False
        if report_path.suffix.lower() == ".xlsx":
            try:
                headers = set(self._read_xlsx_headers(report_path))
            except Exception:
                return False
            return {"CID", "Checker/Rule", "Defect description"}.issubset(headers)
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
        if report_path.suffix.lower() == ".xlsx":
            return self._parse_xlsx(report_path)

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

    def _parse_xlsx(self, report_path: Path) -> list[dict[str, object]]:
        rows = self._read_xlsx_rows(report_path)
        issues: list[dict[str, object]] = []
        for row in rows:
            issues.append(
                {
                    "rule_id": row.get("Checker/Rule", ""),
                    "rule_name": row.get("Category", ""),
                    "severity": row.get("Severity") or row.get("Risk band") or row.get("Impact", "warning"),
                    "message": row.get("Event description") or row.get("Defect description", ""),
                    "file": row.get("File", ""),
                    "line": row.get("Line", 0),
                    "column": 0,
                    "cwe": row.get("CWE", ""),
                    "category": row.get("Category", ""),
                }
            )
        return issues

    def _read_xlsx_headers(self, report_path: Path) -> list[str]:
        rows = self._read_sheet_rows(report_path)
        return rows[0] if rows else []

    def _read_xlsx_rows(self, report_path: Path) -> list[dict[str, object]]:
        rows = self._read_sheet_rows(report_path)
        if len(rows) < 2:
            return []

        headers = rows[0]
        parsed_rows: list[dict[str, object]] = []
        for values in rows[1:]:
            if not any(str(value).strip() for value in values):
                continue
            parsed_rows.append(
                {headers[index]: values[index] for index in range(min(len(headers), len(values))) if headers[index]}
            )
        return parsed_rows

    def _read_sheet_rows(self, report_path: Path) -> list[list[str]]:
        namespace = {"a": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}

        def column_index(cell_ref: str) -> int:
            letters = "".join(char for char in cell_ref if char.isalpha())
            index = 0
            for char in letters:
                index = index * 26 + (ord(char.upper()) - ord("A") + 1)
            return max(index - 1, 0)

        def cell_value(cell: ET.Element) -> str:
            cell_type = cell.attrib.get("t")
            if cell_type == "inlineStr":
                return "".join(node.text or "" for node in cell.findall(".//a:t", namespace))
            value_node = cell.find("a:v", namespace)
            if value_node is None or value_node.text is None:
                return ""
            return value_node.text

        with ZipFile(report_path) as archive:
            root = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))

        rows: list[list[str]] = []
        for row in root.findall(".//a:sheetData/a:row", namespace):
            row_map: dict[int, str] = {}
            max_index = -1
            for cell in row.findall("a:c", namespace):
                idx = column_index(cell.attrib.get("r", "A1"))
                row_map[idx] = cell_value(cell)
                max_index = max(max_index, idx)
            rows.append([row_map.get(index, "") for index in range(max_index + 1)])
        return rows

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
