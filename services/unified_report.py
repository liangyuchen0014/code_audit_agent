# Copyright (c) 2026-2036 BJSASC.

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path


SEVERITY_ORDER = {"error": 0, "warning": 1, "style": 2, "information": 3}
SEVERITY_MAP = {
    "error": "error",
    "warning": "warning",
    "style": "style",
    "performance": "warning",
    "portability": "warning",
    "information": "information",
}


@dataclass
class UnifiedIssue:
    tool: str
    file: str
    line: int
    column: int
    severity: str
    category: str
    rule_id: str
    message: str
    cwe: str = ""
    source_url: str = ""


def from_issue_dicts(issues: list[dict[str, object]]) -> list[UnifiedIssue]:
    normalized: list[UnifiedIssue] = []
    for issue in issues:
        if not isinstance(issue, dict):
            continue
        normalized.append(
            UnifiedIssue(
                tool=str(issue.get("tool", "") or ""),
                file=str(issue.get("file", "") or ""),
                line=int(issue.get("line", 0) or 0),
                column=int(issue.get("column", 0) or 0),
                severity=normalize_severity(str(issue.get("severity", "warning") or "warning")),
                category=str(issue.get("category", "") or classify_category(
                    str(issue.get("tool", "") or ""),
                    str(issue.get("rule_id", "") or ""),
                    str(issue.get("severity", "warning") or "warning"),
                )),
                rule_id=str(issue.get("rule_id", "") or ""),
                message=str(issue.get("message", "") or ""),
                cwe=str(issue.get("cwe", "") or ""),
                source_url=str(issue.get("source_url", "") or ""),
            )
        )
    return normalized


def read_report_issues(report_path: Path) -> list[UnifiedIssue]:
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    issues = payload.get("issues", [])
    if not isinstance(issues, list):
        return []
    return from_issue_dicts(issues)


def normalize_severity(raw: str) -> str:
    return SEVERITY_MAP.get((raw or "").lower(), "warning")


def classify_category(tool: str, rule_id: str, severity: str) -> str:
    text = f"{tool} {rule_id} {severity}".lower()
    if "misra" in text or "cert" in text:
        return "compliance"
    if "cwe" in text or tool == "flawfinder":
        return "security"
    if severity == "style":
        return "style"
    return "reliability"


def parse_cppcheck_xml(xml_path: Path) -> list[UnifiedIssue]:
    issues: list[UnifiedIssue] = []
    tree = ET.parse(xml_path)
    for error in tree.findall(".//error"):
        location = error.find("location")
        file_path = ""
        line = 0
        column = 0
        if location is not None:
            file_path = location.attrib.get("file", "")
            line = int(location.attrib.get("line", "0") or 0)
            column = int(location.attrib.get("column", "0") or 0)
        rule_id = error.attrib.get("id", "cppcheck")
        severity = normalize_severity(error.attrib.get("severity", "warning"))
        cwe = error.attrib.get("cwe", "")
        if cwe and not cwe.upper().startswith("CWE-"):
            cwe = f"CWE-{cwe}"
        issues.append(
            UnifiedIssue(
                tool="cppcheck",
                file=file_path,
                line=line,
                column=column,
                severity=severity,
                category=classify_category("cppcheck", rule_id, severity),
                rule_id=rule_id,
                message=error.attrib.get("msg", "").strip(),
                cwe=cwe,
            )
        )
    return issues


def build_report(issues: list[UnifiedIssue]) -> dict[str, object]:
    sorted_issues = sorted(
        issues,
        key=lambda item: (
            SEVERITY_ORDER.get(item.severity, 9),
            item.file,
            item.line,
            item.column,
            item.tool,
            item.rule_id,
        ),
    )
    tool_counter = Counter(item.tool for item in sorted_issues)
    severity_counter = Counter(item.severity for item in sorted_issues)
    category_counter = Counter(item.category for item in sorted_issues)
    return {
        "summary": {
            "total_issues": len(sorted_issues),
            "tools": dict(tool_counter),
            "severities": dict(severity_counter),
            "categories": dict(category_counter),
        },
        "issues": [asdict(item) for item in sorted_issues],
    }


def write_report(report: dict[str, object], output_path: Path) -> None:
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def write_html_report(report: dict[str, object], output_path: Path, title: str) -> None:
    summary = report.get("summary", {})
    issues = report.get("issues", [])
    tool_rows = []
    for tool, count in summary.get("tools", {}).items():
        tool_rows.append(f"<tr><td>{html_escape(str(tool))}</td><td>{count}</td></tr>")

    issue_rows = []
    for issue in issues[:500]:
        location = f"{issue.get('file', '')}:{issue.get('line', 0)}:{issue.get('column', 0)}"
        issue_rows.append(
            "<tr>"
            f"<td>{html_escape(str(issue.get('tool', '')))}</td>"
            f"<td>{html_escape(str(issue.get('severity', '')))}</td>"
            f"<td>{html_escape(str(issue.get('rule_id', '')))}</td>"
            f"<td>{html_escape(location)}</td>"
            f"<td>{html_escape(str(issue.get('category', '')))}</td>"
            f"<td>{html_escape(str(issue.get('message', '')))}</td>"
            "</tr>"
        )

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html_escape(title)}</title>
  <style>
    body {{ font-family: "Segoe UI", "Microsoft YaHei", sans-serif; margin: 24px; color: #1f2937; background: #f6f8fb; }}
    h1, h2 {{ margin: 0 0 12px; }}
    .section {{ background: #fff; border: 1px solid #dbe2ea; border-radius: 12px; padding: 18px 20px; margin-bottom: 18px; }}
    .summary {{ display: grid; grid-template-columns: repeat(4, minmax(120px, 1fr)); gap: 12px; }}
    .card {{ background: #f8fafc; border: 1px solid #e5e7eb; border-radius: 10px; padding: 14px; }}
    .label {{ font-size: 12px; color: #6b7280; margin-bottom: 6px; }}
    .value {{ font-size: 24px; font-weight: 700; }}
    table {{ width: 100%; border-collapse: collapse; }}
    th, td {{ border-bottom: 1px solid #e5e7eb; padding: 10px 12px; text-align: left; vertical-align: top; font-size: 14px; }}
    th {{ background: #f8fafc; }}
    .muted {{ color: #6b7280; font-size: 13px; }}
  </style>
</head>
<body>
  <div class="section">
    <h1>{html_escape(title)}</h1>
    <div class="muted">统一汇总 cppcheck、clang-tidy、flawfinder 的归一化问题视图</div>
  </div>
  <div class="section">
    <h2>摘要</h2>
    <div class="summary">
      <div class="card"><div class="label">总问题数</div><div class="value">{summary.get("total_issues", 0)}</div></div>
      <div class="card"><div class="label">工具数</div><div class="value">{len(summary.get("tools", {}))}</div></div>
      <div class="card"><div class="label">严重问题</div><div class="value">{summary.get("severities", {}).get("error", 0)}</div></div>
      <div class="card"><div class="label">安全问题</div><div class="value">{summary.get("categories", {}).get("security", 0)}</div></div>
    </div>
  </div>
  <div class="section">
    <h2>工具分布</h2>
    <table>
      <thead><tr><th>工具</th><th>问题数</th></tr></thead>
      <tbody>{''.join(tool_rows) or '<tr><td colspan="2">无数据</td></tr>'}</tbody>
    </table>
  </div>
  <div class="section">
    <h2>统一问题列表</h2>
    <div class="muted">仅展示前 500 项，完整数据请查看统一 JSON 报告。</div>
    <table>
      <thead>
        <tr><th>工具</th><th>级别</th><th>规则</th><th>位置</th><th>分类</th><th>说明</th></tr>
      </thead>
      <tbody>{''.join(issue_rows) or '<tr><td colspan="6">无数据</td></tr>'}</tbody>
    </table>
  </div>
</body>
</html>
"""
    output_path.write_text(html, encoding="utf-8")


def html_escape(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
