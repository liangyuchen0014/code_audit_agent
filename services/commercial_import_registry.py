# Copyright (c) 2026-2036 BJSASC.

from __future__ import annotations

from pathlib import Path

from services.commercial_import_base import BaseCommercialImporter, CommercialImportResult, write_normalized_issues
from services.coverity_importer import CoverityImporter
from services.klocwork_importer import KlocworkImporter
from services.mccabe_qa_importer import McCabeQAImporter
from services.rational_software_analyzer_importer import RationalSoftwareAnalyzerImporter
from services.specchecker_importer import SpecCheckerImporter


IMPORTERS: dict[str, BaseCommercialImporter] = {
    "coverity": CoverityImporter(),
    "klocwork": KlocworkImporter(),
    "specchecker": SpecCheckerImporter(),
    "rational-software-analyzer": RationalSoftwareAnalyzerImporter(),
    "mccabe-qa": McCabeQAImporter(),
}


def list_supported_tools() -> list[str]:
    return sorted(IMPORTERS)


def get_importer(tool_name: str) -> BaseCommercialImporter | None:
    return IMPORTERS.get(tool_name.strip().lower())


def auto_detect_importer(report_path: Path) -> BaseCommercialImporter | None:
    for importer in IMPORTERS.values():
        try:
            if importer.sniff(report_path):
                return importer
        except Exception:
            continue
    return None


def import_report(
    *,
    task_id: str,
    tool_name: str,
    report_path: Path,
    generated_files_dir: Path,
    project_name: str = "",
) -> CommercialImportResult:
    importer = get_importer(tool_name)
    if importer is None:
        raise RuntimeError(f"Unsupported commercial importer: {tool_name}")

    issues = importer.normalize(report_path, project_name=project_name)
    normalized_json_path = generated_files_dir / f"{task_id}_{importer.tool_name}_imported.json"
    write_normalized_issues(normalized_json_path, issues)
    return CommercialImportResult(
        task_id=task_id,
        tool=importer.tool_name,
        project_name=project_name,
        source_report_path=report_path,
        normalized_json_path=normalized_json_path,
        issue_count=len(issues),
        issues=issues,
    )
