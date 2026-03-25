from __future__ import annotations

import traceback
from datetime import datetime
from pathlib import Path
from time import perf_counter
from typing import Callable
from typing import Any

from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy
from langchain_core.callbacks import get_usage_metadata_callback
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage

from requirement_consistency_checker import ConsistencyResult, LLMSettings, load_llm_settings

from langchain_agentic_search.artifacts import AgenticSearchRun
from langchain_agentic_search.config import build_chat_model
from langchain_agentic_search.filesystem import CodebaseExplorer, DEFAULT_SOURCE_EXTENSIONS
from langchain_agentic_search.prompting import build_system_prompt, build_user_prompt
from langchain_agentic_search.runtime_logging import AgentRunLogger
from langchain_agentic_search.schemas import AgenticSearchAssessment
from langchain_agentic_search.tools import build_agent_tools


def _normalize_status(value: str) -> str:
    return value if value in {"implemented", "partial", "not_found"} else "not_found"


def _normalize_confidence(value: str) -> str:
    return value if value in {"high", "medium", "low"} else "low"


def _sanitize_source_files(
    source_files: list[str],
    explorer: CodebaseExplorer,
) -> list[str]:
    normalized: list[str] = []
    seen: set[str] = set()

    for raw_path in source_files:
        try:
            rel_path = explorer.to_relative_path(raw_path)
        except ValueError:
            try:
                rel_path = explorer.to_relative_path(str(raw_path).replace("\\", "/"))
            except ValueError:
                continue

        if rel_path in seen:
            continue
        if not explorer.is_allowed_path(rel_path):
            continue
        seen.add(rel_path)
        normalized.append(rel_path)

    return normalized


def _to_consistency_result(
    requirement: dict[str, Any],
    assessment: AgenticSearchAssessment,
    explorer: CodebaseExplorer,
) -> ConsistencyResult:
    req_id = requirement.get("req_id", "UNKNOWN")
    title = requirement.get("title", "")
    return ConsistencyResult(
        req_id=req_id,
        title=title,
        status=_normalize_status(assessment.status),
        confidence=_normalize_confidence(assessment.confidence),
        evidence=assessment.evidence.strip(),
        source_files=_sanitize_source_files(assessment.source_files, explorer),
        detail=assessment.detail.strip(),
    )


def _coerce_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts: list[str] = []
        for item in value:
            if isinstance(item, dict):
                text = item.get("text")
                parts.append(text if isinstance(text, str) else str(item))
            else:
                parts.append(str(item))
        return "\n".join(part for part in parts if part)
    return str(value)


def _message_role(message: BaseMessage) -> str:
    if isinstance(message, HumanMessage):
        return "user"
    if isinstance(message, AIMessage):
        return "assistant"
    if isinstance(message, ToolMessage):
        return "tool"
    if isinstance(message, SystemMessage):
        return "system"
    return "unknown"


def _message_type(message: BaseMessage) -> str:
    return message.__class__.__name__


def extract_transcript(messages: list[BaseMessage]) -> list[dict[str, Any]]:
    transcript: list[dict[str, Any]] = []
    for index, message in enumerate(messages, start=1):
        entry: dict[str, Any] = {
            "index": index,
            "role": _message_role(message),
            "message_type": _message_type(message),
            "content": _coerce_text(getattr(message, "content", "")),
        }

        if isinstance(message, AIMessage):
            entry["tool_calls"] = getattr(message, "tool_calls", []) or []
            entry["usage_metadata"] = getattr(message, "usage_metadata", None) or {}
            entry["response_metadata"] = getattr(message, "response_metadata", None) or {}
        elif isinstance(message, ToolMessage):
            entry["name"] = getattr(message, "name", "") or ""
            entry["tool_call_id"] = getattr(message, "tool_call_id", "") or ""
        else:
            entry["usage_metadata"] = getattr(message, "usage_metadata", None) or {}
            entry["response_metadata"] = getattr(message, "response_metadata", None) or {}

        transcript.append(entry)
    return transcript


def _cached_tokens_from_usage(usage: dict[str, Any]) -> int:
    input_details = usage.get("input_token_details", {})
    if not isinstance(input_details, dict):
        return 0
    return int(input_details.get("cache_read", 0) or 0)


def aggregate_usage(
    usage_by_model: dict[str, dict[str, Any]] | None,
    messages: list[BaseMessage],
) -> tuple[int, int, int, int, int, dict[str, dict[str, Any]]]:
    if usage_by_model:
        input_tokens = sum(int(meta.get("input_tokens", 0)) for meta in usage_by_model.values())
        cached_input_tokens = sum(_cached_tokens_from_usage(meta) for meta in usage_by_model.values())
        uncached_input_tokens = max(input_tokens - cached_input_tokens, 0)
        output_tokens = sum(int(meta.get("output_tokens", 0)) for meta in usage_by_model.values())
        total_tokens = sum(int(meta.get("total_tokens", 0)) for meta in usage_by_model.values())
        return (
            input_tokens,
            cached_input_tokens,
            uncached_input_tokens,
            output_tokens,
            total_tokens,
            usage_by_model,
        )

    aggregate: dict[str, dict[str, Any]] = {}
    for message in messages:
        if not isinstance(message, AIMessage):
            continue
        usage = getattr(message, "usage_metadata", None) or {}
        response_metadata = getattr(message, "response_metadata", None) or {}
        if not usage:
            continue
        model_name = response_metadata.get("model_name") or response_metadata.get("model") or "unknown"
        current = aggregate.setdefault(
            model_name,
            {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "input_token_details": {"cache_read": 0}},
        )
        current["input_tokens"] += int(usage.get("input_tokens", 0))
        current["output_tokens"] += int(usage.get("output_tokens", 0))
        current["total_tokens"] += int(usage.get("total_tokens", 0))
        input_details = current.setdefault("input_token_details", {"cache_read": 0})
        if isinstance(input_details, dict):
            input_details["cache_read"] = int(input_details.get("cache_read", 0)) + _cached_tokens_from_usage(usage)

    input_tokens = sum(int(meta.get("input_tokens", 0)) for meta in aggregate.values())
    cached_input_tokens = sum(_cached_tokens_from_usage(meta) for meta in aggregate.values())
    uncached_input_tokens = max(input_tokens - cached_input_tokens, 0)
    output_tokens = sum(int(meta.get("output_tokens", 0)) for meta in aggregate.values())
    total_tokens = sum(int(meta.get("total_tokens", 0)) for meta in aggregate.values())
    return (
        input_tokens,
        cached_input_tokens,
        uncached_input_tokens,
        output_tokens,
        total_tokens,
        aggregate,
    )


def _build_error_run(
    requirement: dict[str, Any],
    target_root: Path,
    model_name: str,
    generated_at: str,
    duration_sec: float,
    evidence: str,
    detail: str,
    transcript: list[dict[str, Any]] | None = None,
    metadata: dict[str, Any] | None = None,
) -> AgenticSearchRun:
    return AgenticSearchRun(
        result=ConsistencyResult(
            req_id=requirement.get("req_id", "UNKNOWN"),
            title=requirement.get("title", ""),
            status="error",
            confidence="low",
            evidence=evidence,
            source_files=[],
            detail=detail,
        ),
        generated_at=generated_at,
        duration_sec=round(duration_sec, 3),
        model_name=model_name,
        target_root=str(target_root),
        input_tokens=0,
        cached_input_tokens=0,
        uncached_input_tokens=0,
        output_tokens=0,
        total_tokens=0,
        usage_by_model={},
        transcript=transcript or [],
        metadata=metadata or {},
    )


def run_agentic_search_with_artifacts(
    requirement: dict[str, Any],
    target_root: Path,
    llm_settings: LLMSettings | None = None,
    extensions: set[str] | None = None,
    allowed_subpaths: list[str] | None = None,
    metadata: dict[str, Any] | None = None,
    log_callback: Callable[[str], None] | None = None,
) -> AgenticSearchRun:
    if llm_settings is None:
        llm_settings = load_llm_settings()

    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    started_at = perf_counter()
    model_name = llm_settings.model
    metadata = dict(metadata or {})

    try:
        explorer = CodebaseExplorer(
            root=target_root,
            allowed_extensions=extensions or DEFAULT_SOURCE_EXTENSIONS,
            allowed_subpaths=allowed_subpaths,
        )
        model = build_chat_model(llm_settings)
        logger = AgentRunLogger(log_callback=log_callback)
        tools = build_agent_tools(explorer)
        agent = create_agent(
            model=model,
            tools=tools,
            system_prompt=build_system_prompt(llm_settings.system_prompt),
            response_format=ToolStrategy(
                schema=AgenticSearchAssessment,
                tool_message_content="Structured requirement consistency assessment captured.",
                handle_errors="Return exactly one valid structured assessment with all required fields.",
            ),
        )

        with get_usage_metadata_callback() as usage_callback:
            raw_result = agent.invoke(
                {
                    "messages": [
                        {
                            "role": "user",
                            "content": build_user_prompt(requirement, target_root=target_root),
                        }
                    ]
                },
                config={"callbacks": [logger]},
            )

        messages = raw_result.get("messages", [])
        transcript = extract_transcript(messages)
        (
            input_tokens,
            cached_input_tokens,
            uncached_input_tokens,
            output_tokens,
            total_tokens,
            usage_by_model,
        ) = aggregate_usage(
            usage_callback.usage_metadata,
            messages,
        )

        structured_response = raw_result.get("structured_response")
        if structured_response is None:
            return AgenticSearchRun(
                result=ConsistencyResult(
                    req_id=requirement.get("req_id", "UNKNOWN"),
                    title=requirement.get("title", ""),
                    status="error",
                    confidence="low",
                    evidence="Agent completed without a structured response.",
                    source_files=[],
                    detail=str(raw_result),
                ),
                generated_at=generated_at,
                duration_sec=round(perf_counter() - started_at, 3),
                model_name=model_name,
                target_root=str(target_root),
                input_tokens=input_tokens,
                cached_input_tokens=cached_input_tokens,
                uncached_input_tokens=uncached_input_tokens,
                output_tokens=output_tokens,
                total_tokens=total_tokens,
                usage_by_model=usage_by_model,
                transcript=transcript,
                metadata=metadata,
            )

        if isinstance(structured_response, AgenticSearchAssessment):
            assessment = structured_response
        else:
            assessment = AgenticSearchAssessment.model_validate(structured_response)

        return AgenticSearchRun(
            result=_to_consistency_result(requirement, assessment, explorer),
            generated_at=generated_at,
            duration_sec=round(perf_counter() - started_at, 3),
            model_name=model_name,
            target_root=str(target_root),
            input_tokens=input_tokens,
            cached_input_tokens=cached_input_tokens,
            uncached_input_tokens=uncached_input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            usage_by_model=usage_by_model,
            transcript=transcript,
            metadata=metadata,
        )

    except Exception as exc:
        return _build_error_run(
            requirement=requirement,
            target_root=target_root,
            model_name=model_name,
            generated_at=generated_at,
            duration_sec=perf_counter() - started_at,
            evidence=f"Agentic search failed: {exc}",
            detail=traceback.format_exc(),
            metadata=metadata,
        )


def run_agentic_search(
    requirement: dict[str, Any],
    target_root: Path,
    llm_settings: LLMSettings | None = None,
    extensions: set[str] | None = None,
    allowed_subpaths: list[str] | None = None,
    metadata: dict[str, Any] | None = None,
    log_callback: Callable[[str], None] | None = None,
) -> ConsistencyResult:
    return run_agentic_search_with_artifacts(
        requirement=requirement,
        target_root=target_root,
        llm_settings=llm_settings,
        extensions=extensions,
        allowed_subpaths=allowed_subpaths,
        metadata=metadata,
        log_callback=log_callback,
    ).result
