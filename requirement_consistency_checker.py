from __future__ import annotations

import argparse
import json
import random
import re
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from openai import OpenAI

from utils.code_snippet import scan_source_files
from utils.requirement_doc_parser import parse_requirement_doc


CONFIG_PATH = Path(__file__).with_name("config") / "config.yaml"


@dataclass
class LLMSettings:
    api_key: str
    model: str
    base_url: str
    temperature: float
    system_prompt: str


@dataclass
class ConsistencyResult:
    """保持与 services.requirement_checker.ConsistencyResult 一致。"""

    req_id: str
    title: str
    status: str  # "implemented" | "partial" | "not_found" | "error"
    confidence: str  # "high" | "medium" | "low"
    evidence: str
    source_files: list[str]
    detail: str


_CONSISTENCY_SYSTEM_PROMPT = (
    "你是一位嵌入式软件需求追踪专家。你的任务是判断给定的软件需求条目是否在提供的源码中得到了有效实现。\n"
    "你需要仔细分析需求描述和源码内容，寻找实现该需求的函数、模块、数据结构等证据。\n"
    "如果无法确认，必须如实标注，不能臆断。\n"
    "请严格以 JSON 格式输出结果。"
)


def _parse_scalar(value: str) -> str:
    value = value.strip()
    if (value.startswith('"') and value.endswith('"')) or (
        value.startswith("'") and value.endswith("'")
    ):
        value = value[1:-1]
    return value


def load_config(config_path: Path | None = None) -> dict[str, Any]:
    """读取 export/config/config.yaml 中运行所需配置。"""
    if config_path is None:
        config_path = CONFIG_PATH

    if not config_path.is_file():
        raise FileNotFoundError(f"配置文件不存在: {config_path}")

    req_doc_path = ""
    source_dirs: list[str] = []
    llm: dict[str, str] = {}
    in_source_dirs = False
    in_llm = False

    for raw_line in config_path.read_text(encoding="utf-8").splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if stripped.startswith("req_doc_path:"):
            req_doc_path = _parse_scalar(stripped.split(":", 1)[1])
            in_source_dirs = False
            in_llm = False
            continue

        if stripped == "source_dirs:":
            in_source_dirs = True
            in_llm = False
            continue

        if stripped == "llm_settings:":
            in_llm = True
            in_source_dirs = False
            continue

        if in_source_dirs and stripped.startswith("-"):
            source_dirs.append(_parse_scalar(stripped[1:]))
            continue

        if in_llm and ":" in stripped and not stripped.startswith("-"):
            key, value = stripped.split(":", 1)
            llm[key.strip()] = _parse_scalar(value)
            continue

        in_source_dirs = False
        in_llm = False

    if not req_doc_path:
        raise ValueError("config.yaml 缺少 req_doc_path")
    if not source_dirs:
        raise ValueError("config.yaml 缺少 source_dirs")

    return {
        "req_doc_path": req_doc_path,
        "source_dirs": source_dirs,
        "llm_settings": llm,
    }


def load_runtime_paths(config_path: Path | None = None) -> tuple[Path, list[str]]:
    """从 export/config.yaml 读取 req_doc_path 和 source_dirs。"""
    config = load_config(config_path)
    return Path(config["req_doc_path"]), config["source_dirs"]


def _flatten_requirements(
    categories: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """将 parse_result.categories 展平为可随机抽取的需求列表（含子需求）。"""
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


def load_llm_settings(config_path: Path | None = None) -> LLMSettings:
    """从 export/config.yaml 读取 llm_settings；解析失败时回退到根目录 config.py。"""
    try:
        config = load_config(config_path)
        llm = config.get("llm_settings", {})
        required = {"api_key", "model", "base_url", "temperature", "system_prompt"}
        if required.issubset(llm.keys()):
            return LLMSettings(
                api_key=llm["api_key"],
                model=llm["model"],
                base_url=llm["base_url"],
                temperature=float(llm["temperature"]),
                system_prompt=llm["system_prompt"],
            )
    except (FileNotFoundError, ValueError):
        pass

    # 回退：复用项目根目录 config.py
    from config import LLM_SETTINGS  # type: ignore

    return LLMSettings(
        api_key=LLM_SETTINGS.api_key,
        model=LLM_SETTINGS.model,
        base_url=LLM_SETTINGS.base_url,
        temperature=float(LLM_SETTINGS.temperature),
        system_prompt=LLM_SETTINGS.system_prompt,
    )


def build_code_context(
    code_summary: str | list[dict[str, str]], max_chars: int = 60000
) -> str:
    """将 code summary 统一转换为 LLM 可用上下文。"""
    if isinstance(code_summary, str):
        code_context = code_summary
    else:
        parts: list[str] = []
        for row in code_summary[:80]:
            name = row.get("name", "unknown")
            path = row.get("path", "")
            summary = row.get("summary", "")
            parts.append(f"=== {name} ({path}) ===\n{summary}")
        code_context = "\n\n".join(parts)

    if len(code_context) > max_chars:
        code_context = code_context[:max_chars] + "\n\n... (更多文件省略)"
    return code_context


def _build_consistency_prompt(
    req_id: str, title: str, content: str, code_context: str
) -> str:
    return (
        f"## 需求条目\n"
        f"- **需求 ID**: {req_id}\n"
        f"- **标题**: {title}\n"
        f"- **详细描述**:\n{content}\n\n"
        f"## 源码文件摘要\n"
        f"以下是项目中的源码文件关键内容摘要（包含 include、函数签名、关键注释等）：\n\n"
        f"{code_context}\n\n"
        f"## 分析任务\n"
        f"请分析上述需求 {req_id} 是否在源码中得到了有效实现。\n\n"
        f"请严格以如下 JSON 格式输出（不要有额外的 markdown 标记）：\n"
        f"{{\n"
        f'  "status": "implemented | partial | not_found",\n'
        f'  "confidence": "high | medium | low",\n'
        f'  "evidence": "简要描述你发现的实现证据或未实现的原因（1-2句话）",\n'
        f'  "source_files": ["关联的源码文件路径1", "文件路径2"],\n'
        f'  "detail": "详细分析过程和结论，包含具体的函数名、模块名等信息"\n'
        f"}}\n\n"
        f"判断标准：\n"
        f"- **implemented**: 需求描述的功能在源码中有明确对应的实现代码\n"
        f"- **partial**: 需求有部分功能已实现，但存在缺失或不完整\n"
        f"- **not_found**: 在提供的源码中未发现与该需求对应的实现\n"
        f"- confidence 根据证据充分性判断，如果仅基于函数名推测则为 low\n"
    )


def _parse_consistency_response(
    req_id: str, title: str, response: str
) -> ConsistencyResult:
    json_match = re.search(r"\{[\s\S]*\}", response)
    if json_match:
        try:
            data = json.loads(json_match.group())
            return ConsistencyResult(
                req_id=req_id,
                title=title,
                status=data.get("status", "not_found"),
                confidence=data.get("confidence", "low"),
                evidence=data.get("evidence", ""),
                source_files=data.get("source_files", []),
                detail=data.get("detail", ""),
            )
        except json.JSONDecodeError:
            pass

    return ConsistencyResult(
        req_id=req_id,
        title=title,
        status="partial",
        confidence="low",
        evidence="LLM 返回了非结构化结果",
        source_files=[],
        detail=response,
    )


def check_requirement_consistency(
    requirement: dict[str, Any],
    code_summary: str | list[dict[str, str]],
    llm_settings: LLMSettings | None = None,
) -> ConsistencyResult:
    """输入单条需求 + code summary，输出与原服务一致的 ConsistencyResult。"""
    req_id = requirement.get("req_id", "UNKNOWN")
    title = requirement.get("title", "")
    content = requirement.get("content", "")

    if llm_settings is None:
        llm_settings = load_llm_settings()

    if not llm_settings.api_key or llm_settings.api_key == "MOONSHOT_API_KEY":
        raise RuntimeError("请先在配置中设置有效的 llm_settings.api_key")

    code_context = build_code_context(code_summary)
    if not code_context.strip():
        return ConsistencyResult(
            req_id=req_id,
            title=title,
            status="error",
            confidence="low",
            evidence="未提供可分析的 code summary",
            source_files=[],
            detail="code summary 为空，无法进行一致性校验。",
        )

    prompt = _build_consistency_prompt(req_id, title, content, code_context)

    client = OpenAI(api_key=llm_settings.api_key, base_url=llm_settings.base_url)
    completion = client.chat.completions.create(
        model=llm_settings.model,
        temperature=llm_settings.temperature,
        messages=[
            {"role": "system", "content": _CONSISTENCY_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
    )
    response_text = (completion.choices[0].message.content or "").strip()
    if not response_text:
        raise RuntimeError(f"LLM 未返回有效结果 (需求 {req_id})")

    return _parse_consistency_response(req_id, title, response_text)


def main() -> None:
    """最小验证流程：解析需求 -> 生成 code summary -> 随机抽样校验一条需求。"""
    parser = argparse.ArgumentParser(description="Requirement consistency checker demo")
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Random seed for reproducible requirement sampling.",
    )
    args = parser.parse_args()

    if args.seed is not None:
        random.seed(args.seed)

    config_path = CONFIG_PATH
    req_doc_path, source_dirs = load_runtime_paths(config_path)

    print("=== Step 1: 解析需求文档 ===")
    print(f"req_doc_path: {req_doc_path}")
    parse_result = parse_requirement_doc(req_doc_path)
    all_requirements = _flatten_requirements(parse_result.categories)
    if not all_requirements:
        raise RuntimeError("解析结果为空，未找到可用于校验的需求条目")

    requirement = random.choice(all_requirements)
    print(f"需求总数: {len(all_requirements)}")
    if args.seed is not None:
        print(f"随机种子: {args.seed}")
    print(
        f"随机需求: {requirement.get('req_id', 'UNKNOWN')} | {requirement.get('title', '')}"
    )

    print("\n=== Step 2: 生成 code summary ===")
    print(f"source_dirs: {source_dirs}")
    code_summary = scan_source_files(source_dirs=source_dirs, max_files=80)
    print(f"summary 文件数: {len(code_summary)}")

    print("\n=== Step 3: 调用一致性校验 ===")
    result = check_requirement_consistency(
        requirement=requirement,
        code_summary=code_summary,
    )

    print("\n=== Result ===")
    print(json.dumps(result.__dict__, ensure_ascii=False, indent=2))


__all__ = [
    "LLMSettings",
    "ConsistencyResult",
    "build_code_context",
    "load_llm_settings",
    "check_requirement_consistency",
    "load_runtime_paths",
    "load_config",
]


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ERROR] {exc}")
        traceback.print_exc()
        raise
