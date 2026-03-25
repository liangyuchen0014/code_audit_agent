from __future__ import annotations

from pathlib import Path
from typing import Any


AGENTIC_SEARCH_SYSTEM_PROMPT = """You are a source-code requirement analysis agent.

Your task is to decide whether a single software requirement is implemented in the target repository.

Rules:
- Use the available tools before concluding.
- Start broad, then narrow: inspect directories, search by keywords and synonyms, then read candidate files.
- Base your judgment on direct code evidence, not on guesses from filenames alone.
- Prefer repository-relative paths in `source_files`.
- Mark `implemented` only when the code clearly realizes the requirement.
- Mark `partial` when only some required behavior is present or supporting pieces are missing.
- Mark `not_found` when you cannot find direct implementation evidence after searching.
- The repository contains C-family source files and headers. Ignore caches and non-source files.
- Keep `evidence` short, but make `detail` concrete and technical.
**All the output must be in Chinese!**
"""


def build_system_prompt(base_system_prompt: str | None = None) -> str:
    base = (base_system_prompt or "").strip()
    if not base:
        return AGENTIC_SEARCH_SYSTEM_PROMPT
    return base + "\n\n" + AGENTIC_SEARCH_SYSTEM_PROMPT


def build_user_prompt(requirement: dict[str, Any], target_root: Path) -> str:
    req_id = requirement.get("req_id", "UNKNOWN")
    title = requirement.get("title", "")
    content = requirement.get("content", "").strip() or title

    return (
        f"Target repository root: {target_root}\n\n"
        "Analyze the requirement below and determine whether the repository contains relevant implementation.\n\n"
        f"Requirement ID: {req_id}\n"
        f"Title: {title}\n"
        f"Content:\n{content}\n\n"
        "Use the tools iteratively to inspect the codebase. Read candidate files before making the final decision."
    )
