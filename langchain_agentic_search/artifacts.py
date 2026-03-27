from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ConsistencyResult:
    req_id: str
    title: str
    status: str
    confidence: str
    evidence: str
    source_files: list[str]
    detail: str


@dataclass
class AgenticSearchRun:
    result: ConsistencyResult
    generated_at: str
    duration_sec: float
    model_name: str
    target_root: str
    input_tokens: int
    cached_input_tokens: int
    uncached_input_tokens: int
    output_tokens: int
    total_tokens: int
    usage_by_model: dict[str, dict[str, Any]]
    transcript: list[dict[str, Any]]
    metadata: dict[str, Any] = field(default_factory=dict)
    csv_path: str | None = None
    markdown_path: str | None = None
