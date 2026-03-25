from __future__ import annotations

import re
from pathlib import Path


DEFAULT_SOURCE_EXTENSIONS = {
    ".c",
    ".cc",
    ".cpp",
    ".cxx",
    ".h",
    ".hpp",
    ".hxx",
    ".inl",
    ".s",
}
DEFAULT_IGNORED_DIR_NAMES = {
    ".git",
    ".hg",
    ".svn",
    "__pycache__",
}
DEFAULT_IGNORED_DIR_PREFIXES = (".aider.tags.cache",)


class CodebaseExplorer:
    def __init__(
        self,
        root: Path,
        allowed_extensions: set[str] | None = None,
        allowed_subpaths: list[str] | None = None,
        ignored_dir_names: set[str] | None = None,
        max_file_size_bytes: int = 1_000_000,
    ) -> None:
        resolved_root = root.resolve()
        if not resolved_root.is_dir():
            raise FileNotFoundError(f"target root not found or not a directory: {resolved_root}")

        self.root = resolved_root
        self.allowed_extensions = {
            ext.lower()
            for ext in (allowed_extensions or DEFAULT_SOURCE_EXTENSIONS)
        }
        self.allowed_subpaths = self._normalize_allowed_subpaths(allowed_subpaths)
        self.ignored_dir_names = set(ignored_dir_names or DEFAULT_IGNORED_DIR_NAMES)
        self.max_file_size_bytes = max_file_size_bytes

    def resolve_path(self, relative_path: str | Path = "") -> Path:
        raw_path = str(relative_path or "").strip().replace("\\", "/")
        candidate = (self.root / raw_path).resolve() if raw_path else self.root

        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise ValueError(f"path escapes target root: {relative_path}") from exc

        if any(self._is_ignored_dir_name(part) for part in candidate.parts):
            raise ValueError(f"path is inside an ignored directory: {relative_path}")

        return candidate

    def to_relative_path(self, path: str | Path) -> str:
        candidate = Path(path)
        if not candidate.is_absolute():
            candidate = self.resolve_path(candidate)
        else:
            candidate = candidate.resolve()

        try:
            relative = candidate.relative_to(self.root)
        except ValueError as exc:
            raise ValueError(f"path is outside target root: {path}") from exc

        return relative.as_posix()

    def list_dir(self, relative_path: str = "", max_entries: int = 200) -> str:
        directory = self.resolve_path(relative_path)
        if not directory.exists():
            raise FileNotFoundError(f"path does not exist: {relative_path or '.'}")
        if not directory.is_dir():
            raise ValueError(f"path is not a directory: {relative_path}")
        if not self._is_visible_path(directory):
            raise ValueError(f"path is outside allowed source scope: {relative_path or '.'}")

        lines: list[str] = []
        for child in sorted(directory.iterdir(), key=lambda item: (not item.is_dir(), item.name.lower())):
            if child.is_dir():
                if self._is_ignored_dir_name(child.name):
                    continue
                if not self._is_visible_path(child):
                    continue
                lines.append(f"DIR  {self.to_relative_path(child)}/")
                continue

            if self._is_allowed_file(child):
                lines.append(f"FILE {self.to_relative_path(child)}")

            if len(lines) >= max_entries:
                break

        if not lines:
            return "(no visible entries)"

        if len(lines) >= max_entries:
            lines.append(f"... truncated to {max_entries} entries")

        return "\n".join(lines)

    def glob_search(self, pattern: str = "**/*", limit: int = 200) -> str:
        normalized_pattern = (pattern or "").strip()
        if not normalized_pattern:
            raise ValueError("glob pattern must not be empty")
        if normalized_pattern.startswith("/"):
            raise ValueError("glob pattern must be relative to the target root")

        matches: list[str] = []
        try:
            iterator = self.root.glob(normalized_pattern)
        except ValueError as exc:
            raise ValueError(f"invalid glob pattern: {pattern}") from exc

        for match in iterator:
            if match.is_dir():
                if self._is_ignored_dir_name(match.name):
                    continue
                if not self._is_visible_path(match):
                    continue
                matches.append(f"DIR  {self.to_relative_path(match)}/")
            elif self._is_allowed_file(match):
                matches.append(f"FILE {self.to_relative_path(match)}")

            if len(matches) >= limit:
                break

        if not matches:
            return "(no matches)"

        if len(matches) >= limit:
            matches.append(f"... truncated to {limit} matches")

        return "\n".join(sorted(matches))

    def grep_code(
        self,
        pattern: str,
        include_glob: str = "**/*",
        case_sensitive: bool = False,
        max_matches: int = 100,
    ) -> str:
        if not pattern.strip():
            raise ValueError("grep pattern must not be empty")

        flags = re.MULTILINE
        if not case_sensitive:
            flags |= re.IGNORECASE

        try:
            compiled = re.compile(pattern, flags)
        except re.error as exc:
            raise ValueError(f"invalid regex pattern: {pattern}") from exc

        matches: list[str] = []
        for file_path in self._iter_allowed_files(include_glob):
            try:
                content = file_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue

            for line_no, line in enumerate(content.splitlines(), start=1):
                if not compiled.search(line):
                    continue
                rel_path = self.to_relative_path(file_path)
                snippet = line.strip()
                matches.append(f"{rel_path}:{line_no}: {snippet[:240]}")
                if len(matches) >= max_matches:
                    matches.append(f"... truncated to {max_matches} matches")
                    return "\n".join(matches)

        return "\n".join(matches) if matches else "(no matches)"

    def read_file(
        self,
        path: str,
        start_line: int = 1,
        max_lines: int = 200,
    ) -> str:
        file_path = self.resolve_path(path)
        if not file_path.exists():
            raise FileNotFoundError(f"file not found: {path}")
        if not file_path.is_file():
            raise ValueError(f"path is not a file: {path}")
        if not self._is_allowed_file(file_path):
            raise ValueError(f"file is not an allowed source file: {path}")

        safe_start_line = max(1, start_line)
        safe_max_lines = min(max(1, max_lines), 200)

        content = file_path.read_text(encoding="utf-8", errors="ignore")
        lines = content.splitlines()
        start_index = safe_start_line - 1
        end_index = min(len(lines), start_index + safe_max_lines)

        rel_path = self.to_relative_path(file_path)
        numbered_lines = [
            f"{line_no:5d}: {line}"
            for line_no, line in enumerate(lines[start_index:end_index], start=safe_start_line)
        ]
        header = (
            f"FILE {rel_path}\n"
            f"LINES {safe_start_line}-{end_index if end_index else safe_start_line - 1}"
        )
        return header + ("\n" + "\n".join(numbered_lines) if numbered_lines else "\n(no content)")

    def is_allowed_path(self, path: str | Path) -> bool:
        try:
            resolved = self.resolve_path(path)
        except (FileNotFoundError, ValueError):
            return False

        return resolved.is_file() and self._is_allowed_file(resolved)

    def _iter_allowed_files(self, include_glob: str) -> list[Path]:
        normalized_pattern = (include_glob or "").strip() or "**/*"
        try:
            iterator = self.root.glob(normalized_pattern)
        except ValueError as exc:
            raise ValueError(f"invalid include glob: {include_glob}") from exc

        files: list[Path] = []
        for candidate in iterator:
            if self._is_allowed_file(candidate):
                files.append(candidate)
        files.sort()
        return files

    def _is_allowed_file(self, path: Path) -> bool:
        if not path.is_file():
            return False
        if path.suffix.lower() not in self.allowed_extensions:
            return False
        if not self._is_visible_path(path):
            return False
        if any(self._is_ignored_dir_name(part) for part in path.relative_to(self.root).parts[:-1]):
            return False
        try:
            return path.stat().st_size <= self.max_file_size_bytes
        except OSError:
            return False

    def _normalize_allowed_subpaths(self, allowed_subpaths: list[str] | None) -> list[str]:
        if not allowed_subpaths:
            return []

        normalized: list[str] = []
        seen: set[str] = set()
        for raw_path in allowed_subpaths:
            raw_text = str(raw_path or "").strip()
            if not raw_text or raw_text in {".", "./"}:
                rel_path = ""
            else:
                candidate = (self.root / raw_text).resolve()
                try:
                    rel_path = candidate.relative_to(self.root).as_posix()
                except ValueError as exc:
                    raise ValueError(f"allowed subpath escapes target root: {raw_path}") from exc

            if rel_path in seen:
                continue
            seen.add(rel_path)
            normalized.append(rel_path)

        normalized.sort()
        return normalized

    def _is_visible_path(self, path: Path) -> bool:
        if not self.allowed_subpaths:
            return True

        try:
            rel_path = path.relative_to(self.root).as_posix()
        except ValueError:
            return False

        is_dir = path.is_dir()
        return self._is_allowed_relative_path(rel_path, is_dir=is_dir)

    def _is_allowed_relative_path(self, rel_path: str, *, is_dir: bool) -> bool:
        normalized = rel_path.strip().replace("\\", "/").strip("/")
        if not self.allowed_subpaths:
            return True
        if normalized == "":
            return is_dir

        for allowed in self.allowed_subpaths:
            if allowed == "":
                return True
            if normalized == allowed or normalized.startswith(allowed + "/"):
                return True
            if is_dir and allowed.startswith(normalized + "/"):
                return True
        return False

    def _is_ignored_dir_name(self, name: str) -> bool:
        return name in self.ignored_dir_names or any(
            name.startswith(prefix) for prefix in DEFAULT_IGNORED_DIR_PREFIXES
        )
