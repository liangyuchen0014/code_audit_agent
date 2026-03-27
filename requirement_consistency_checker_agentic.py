from __future__ import annotations

import argparse
import json
import os
import queue
import random
import threading
import traceback
from pathlib import Path
from typing import Any, Callable, Generator

from langchain_agentic_search.artifacts import AgenticSearchRun
from langchain_agentic_search.config import CONFIG_PATH, load_llm_settings, load_runtime_paths
from langchain_agentic_search.filesystem import DEFAULT_SOURCE_EXTENSIONS
from langchain_agentic_search.persistence import persist_run_outputs
from langchain_agentic_search.pipeline import run_agentic_search_with_artifacts
from utils.requirement_doc_parser import parse_requirement_doc


BASE_DIR = Path(__file__).resolve().parent
GENERATED_ROOT = BASE_DIR / "generated"
GENERATED_REPORTS = GENERATED_ROOT / "reports"
DEFAULT_OUTPUT_DIR = GENERATED_REPORTS / "agentic_search"


def _flatten_requirements(
    categories: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    flattened: list[dict[str, Any]] = []

    def walk(item: dict[str, Any]) -> None:
        flattened.append(item)
        for child in item.get("children", []) or []:
            if isinstance(child, dict):
                walk(child)

    for items in categories.values():
        for item in items:
            if isinstance(item, dict):
                walk(item)

    return flattened


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Agentic requirement consistency checker powered by LangChain."
    )
    parser.add_argument(
        "--target-root",
        required=True,
        help="Code repository root searched by the agent, e.g. D:/All_Programs/embed_code_demo/code",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Random seed for reproducible requirement sampling.",
    )
    parser.add_argument(
        "--config",
        default=str(CONFIG_PATH),
        help="Path to config.yaml used for requirement document and model settings.",
    )
    parser.add_argument(
        "--extensions",
        default=",".join(sorted(DEFAULT_SOURCE_EXTENSIONS)),
        help="Comma-separated source file extensions exposed to the agent.",
    )
    parser.add_argument(
        "--output-dir",
        default=str(DEFAULT_OUTPUT_DIR),
        help="Directory used to store result.csv and per-run markdown reports.",
    )
    return parser.parse_args()


def _parse_extensions(raw_value: str) -> set[str]:
    return {ext.strip().lower() for ext in raw_value.split(",") if ext.strip()}


def _normalize_requirement(requirement: dict[str, Any]) -> dict[str, str]:
    req_id = str(requirement.get("req_id") or requirement.get("id") or "UNKNOWN").strip() or "UNKNOWN"
    title = str(requirement.get("title") or req_id).strip() or req_id
    content = str(
        requirement.get("content")
        or requirement.get("description")
        or title
    ).strip() or title
    return {
        "req_id": req_id,
        "title": title,
        "content": content,
    }


def _normalize_source_dirs(source_dirs: list[str]) -> list[Path]:
    normalized: list[Path] = []
    seen: set[str] = set()

    for raw_dir in source_dirs:
        raw_text = str(raw_dir or "").strip()
        if not raw_text:
            continue
        resolved = Path(raw_text).resolve()
        if not resolved.is_dir():
            raise FileNotFoundError(f"source directory not found: {resolved}")
        key = str(resolved).lower()
        if key in seen:
            continue
        seen.add(key)
        normalized.append(resolved)

    if not normalized:
        raise ValueError("at least one valid source directory is required")

    return normalized


def resolve_target_scope(source_dirs: list[str]) -> tuple[Path, list[str]]:
    normalized_dirs = _normalize_source_dirs(source_dirs)
    try:
        common_root_text = os.path.commonpath([str(path) for path in normalized_dirs])
    except ValueError as exc:
        raise ValueError("source directories must be on the same drive and share a common root") from exc

    target_root = Path(common_root_text).resolve()
    if not target_root.is_dir():
        raise FileNotFoundError(f"derived target root not found: {target_root}")

    allowed_subpaths: list[str] = []
    seen: set[str] = set()
    for source_dir in normalized_dirs:
        rel_path = source_dir.relative_to(target_root).as_posix()
        rel_path = "" if rel_path == "." else rel_path
        if rel_path in seen:
            continue
        seen.add(rel_path)
        allowed_subpaths.append(rel_path)

    allowed_subpaths.sort()
    return target_root, allowed_subpaths


def _path_to_generated_url(path: str | None) -> str:
    if not path:
        return ""

    candidate = Path(path)
    try:
        resolved = candidate.resolve()
    except Exception:
        return ""

    try:
        rel_reports = resolved.relative_to(GENERATED_REPORTS).as_posix()
        return f"/generated-reports/{rel_reports}"
    except ValueError:
        return ""


def build_artifacts_payload(run: AgenticSearchRun) -> dict[str, str]:
    return {
        "markdown_path": run.markdown_path or "",
        "markdown_url": _path_to_generated_url(run.markdown_path),
        "csv_path": run.csv_path or "",
        "csv_url": _path_to_generated_url(run.csv_path),
    }


def run_requirement_consistency_agentic(
    requirement: dict[str, Any],
    source_dirs: list[str],
    *,
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
    extensions: set[str] | None = None,
    metadata: dict[str, Any] | None = None,
    log_callback: Callable[[str], None] | None = None,
) -> AgenticSearchRun:
    requirement_payload = _normalize_requirement(requirement)
    target_root, allowed_subpaths = resolve_target_scope(source_dirs)
    llm_settings = load_llm_settings()
    run = run_agentic_search_with_artifacts(
        requirement=requirement_payload,
        target_root=target_root,
        llm_settings=llm_settings,
        extensions=extensions or DEFAULT_SOURCE_EXTENSIONS,
        allowed_subpaths=allowed_subpaths,
        metadata={
            **(metadata or {}),
            "source_dirs": [str(path) for path in _normalize_source_dirs(source_dirs)],
        },
        log_callback=log_callback,
    )
    return persist_run_outputs(run, Path(output_dir).resolve())


def _sse(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def stream_requirement_consistency_agentic(
    *,
    req_id: str,
    req_title: str,
    req_description: str,
    source_dirs: list[str],
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
    extensions: set[str] | None = None,
) -> Generator[str, None, None]:
    if not req_id and not req_title:
        yield _sse({"type": "error", "message": "请提供需求 ID 或标题。"})
        yield _sse({"type": "done"})
        return

    if not source_dirs:
        yield _sse({"type": "error", "message": "请至少提供一个源码目录。"})
        yield _sse({"type": "done"})
        return

    event_queue: queue.Queue[dict[str, Any]] = queue.Queue()
    requirement = {
        "req_id": req_id,
        "title": req_title,
        "content": req_description or req_title,
    }

    def emit(payload: dict[str, Any]) -> None:
        event_queue.put(payload)

    def log_callback(message: str) -> None:
        emit({"type": "log", "message": message})

    def worker() -> None:
        try:
            target_root, allowed_subpaths = resolve_target_scope(source_dirs)
            emit({"type": "progress", "pct": 5, "message": "准备 Agentic Search 校验"})
            emit(
                {
                    "type": "log",
                    "message": (
                        f"[Scope] target_root={target_root} "
                        f"allowed_subpaths={allowed_subpaths or ['.']}"
                    ),
                }
            )
            emit({"type": "progress", "pct": 15, "message": "启动 Agentic Search"})
            run = run_requirement_consistency_agentic(
                requirement=requirement,
                source_dirs=source_dirs,
                output_dir=output_dir,
                extensions=extensions,
                metadata={"source_dirs": source_dirs},
                log_callback=log_callback,
            )
            result = run.result
            emit(
                {
                    "type": "result",
                    "req_id": result.req_id,
                    "title": result.title,
                    "status": result.status,
                    "confidence": result.confidence,
                    "evidence": result.evidence,
                    "source_files": result.source_files,
                    "detail": result.detail,
                    "artifacts": build_artifacts_payload(run),
                }
            )
            emit({"type": "progress", "pct": 100, "message": f"校验完成：{result.status}"})
        except Exception as exc:
            emit({"type": "error", "message": str(exc)})
            emit({"type": "log", "message": traceback.format_exc()})
        finally:
            emit({"type": "done"})

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()

    while True:
        payload = event_queue.get()
        yield _sse(payload)
        if payload.get("type") == "done":
            break


def main() -> None:
    args = parse_args()
    if args.seed is not None:
        random.seed(args.seed)

    config_path = Path(args.config)
    req_doc_path, _ = load_runtime_paths(config_path)
    llm_settings = load_llm_settings(config_path)

    print("=== Step 1: Parse requirement document ===")
    print(f"req_doc_path: {req_doc_path}")
    parse_result = parse_requirement_doc(req_doc_path)
    all_requirements = _flatten_requirements(parse_result.categories)
    if not all_requirements:
        raise RuntimeError("No requirement items found in the parsed requirement document.")

    requirement = random.choice(all_requirements)
    print(f"requirement_total: {len(all_requirements)}")
    if args.seed is not None:
        print(f"seed: {args.seed}")
    print(
        f"sampled_requirement: {requirement.get('req_id', 'UNKNOWN')} | {requirement.get('title', '')}"
    )

    target_root = Path(args.target_root).resolve()
    extensions = _parse_extensions(args.extensions)
    print("\n=== Step 2: Run agentic search ===")
    print(f"target_root: {target_root}")
    print(f"extensions: {sorted(extensions)}")

    run = run_agentic_search_with_artifacts(
        requirement=_normalize_requirement(requirement),
        target_root=target_root,
        llm_settings=llm_settings,
        extensions=extensions,
    )
    run = persist_run_outputs(run, Path(args.output_dir).resolve())

    print("\n=== Result ===")
    print(json.dumps(run.result.__dict__, ensure_ascii=False, indent=2))
    print("\n=== Token Usage ===")
    print(
        json.dumps(
            {
                "input_tokens": run.input_tokens,
                "cached_input_tokens": run.cached_input_tokens,
                "uncached_input_tokens": run.uncached_input_tokens,
                "output_tokens": run.output_tokens,
                "total_tokens": run.total_tokens,
                "usage_by_model": run.usage_by_model,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    print("\n=== Saved Outputs ===")
    print(f"csv_path: {run.csv_path}")
    print(f"markdown_path: {run.markdown_path}")


__all__ = [
    "DEFAULT_OUTPUT_DIR",
    "build_artifacts_payload",
    "resolve_target_scope",
    "run_requirement_consistency_agentic",
    "stream_requirement_consistency_agentic",
]


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ERROR] {exc}")
        traceback.print_exc()
        raise
