from __future__ import annotations

from langchain.tools import tool

from .filesystem import CodebaseExplorer


def build_agent_tools(explorer: CodebaseExplorer) -> list:
    @tool
    def list_dir(relative_path: str = "") -> str:
        """List visible directories and source files under a repository-relative path."""
        return explorer.list_dir(relative_path=relative_path)

    @tool
    def glob_search(pattern: str = "**/*") -> str:
        """Find repository-relative files or directories using a glob pattern like src/**/*.c."""
        return explorer.glob_search(pattern=pattern)

    @tool
    def grep_code(pattern: str, include_glob: str = "**/*", case_sensitive: bool = False) -> str:
        """Search source code lines with a regex pattern, optionally limited by a glob include filter."""
        return explorer.grep_code(
            pattern=pattern,
            include_glob=include_glob,
            case_sensitive=case_sensitive,
        )

    @tool
    def read_source_file(path: str, start_line: int = 1, max_lines: int = 200) -> str:
        """Read a repository-relative source file with line numbers for close inspection."""
        return explorer.read_file(path=path, start_line=start_line, max_lines=max_lines)

    return [list_dir, glob_search, grep_code, read_source_file]
