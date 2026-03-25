from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class AgenticSearchAssessment(BaseModel):
    status: Literal["implemented", "partial", "not_found"] = Field(
        description="Whether the requirement appears fully implemented, partially implemented, or not found."
    )
    confidence: Literal["high", "medium", "low"] = Field(
        description="Confidence in the assessment based on the quality of the code evidence."
    )
    evidence: str = Field(
        description="A short evidence summary grounded in concrete code or the reason evidence was insufficient."
    )
    source_files: list[str] = Field(
        default_factory=list,
        description="Repository-relative source file paths that support the assessment.",
    )
    detail: str = Field(
        description="Detailed explanation including concrete functions, modules, behaviors, or missing pieces."
    )
