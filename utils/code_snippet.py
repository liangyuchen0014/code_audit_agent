from __future__ import annotations

import os
import re
from pathlib import Path


DEFAULT_EXTENSIONS = {".c", ".h", ".cpp", ".hpp", ".cc", ".cxx", ".hxx", ".inl"}


def extract_code_summary(content: str, max_chars: int = 3000) -> str:
    """Extract key lines from C/C++ source text."""
    lines = content.split("\n")
    important_lines: list[str] = []

    for line in lines:
        stripped = line.strip()
        if (
            stripped.startswith("#include")
            or stripped.startswith("#define")
            or stripped.startswith("//")
            or stripped.startswith("/*")
            or stripped.startswith("* ")
            or stripped.startswith("*/")
            or re.match(
                r"^(static\s+|extern\s+|inline\s+|void\s+|int\s+|char\s+|unsigned\s+|signed\s+|long\s+|short\s+|float\s+|double\s+|struct\s+|enum\s+|typedef\s+|bool\s+|uint\d+_t\s+|int\d+_t\s+)",
                stripped,
            )
            or re.match(r"^\w[\w\s*]+\w\s*\(", stripped)
        ):
            important_lines.append(stripped)

    summary = "\n".join(important_lines)
    if len(summary) > max_chars:
        summary = summary[:max_chars] + "\n... (truncated)"
    return summary


def scan_source_files(
    source_dirs: list[str],
    max_files: int = 500,
    extensions: set[str] | None = None,
    summary_max_chars: int = 3000,
) -> list[dict[str, str]]:
    """Scan source directories and return path/name/summary records."""
    allowed_ext = extensions if extensions is not None else DEFAULT_EXTENSIONS
    files: list[dict[str, str]] = []

    for src_dir in source_dirs:
        src_path = Path(src_dir)
        if not src_path.is_dir():
            continue

        for root, _, filenames in os.walk(src_path):
            for fname in filenames:
                if Path(fname).suffix.lower() not in allowed_ext:
                    continue

                fpath = Path(root) / fname
                try:
                    content = fpath.read_text(encoding="utf-8", errors="ignore")
                    summary = extract_code_summary(content, max_chars=summary_max_chars)
                    files.append(
                        {
                            "path": str(fpath),
                            "name": fname,
                            "summary": summary,
                        }
                    )
                except Exception:
                    continue

                if len(files) >= max_files:
                    return files

    return files


__all__ = ["extract_code_summary", "scan_source_files", "DEFAULT_EXTENSIONS"]
