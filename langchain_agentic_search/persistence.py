from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from langchain_agentic_search.artifacts import AgenticSearchRun


CSV_FIELDNAMES = [
    "generated_at",
    "req_id",
    "title",
    "status",
    "confidence",
    "evidence",
    "source_files",
    "detail",
    "target_root",
    "model_name",
    "input_tokens",
    "cached_input_tokens",
    "uncached_input_tokens",
    "output_tokens",
    "total_tokens",
    "duration_sec",
    "seed",
    "markdown_path",
]


def _safe_filename_fragment(value: str) -> str:
    safe = re.sub(r"[^0-9A-Za-z._-]+", "_", value).strip("_")
    return safe or "UNKNOWN"


def _role_label(role: str) -> str:
    return {
        "user": "用户",
        "assistant": "助手",
        "tool": "工具",
        "system": "系统",
    }.get(role, role)


def _render_transcript_markdown(transcript: list[dict[str, object]]) -> str:
    if not transcript:
        return "_未捕获到对话轨迹。_"

    lines: list[str] = []
    for index, entry in enumerate(transcript, start=1):
        role = _role_label(str(entry.get("role", "unknown")))
        message_type = str(entry.get("message_type", "message"))
        lines.append(f"### {index}. {role}（{message_type}）")
        if entry.get("name"):
            lines.append(f"- 名称：`{entry['name']}`")
        if entry.get("tool_call_id"):
            lines.append(f"- Tool Call ID：`{entry['tool_call_id']}`")
        tool_calls = entry.get("tool_calls") or []
        if tool_calls:
            lines.append("工具调用：")
            lines.append("```json")
            lines.append(json.dumps(tool_calls, ensure_ascii=False, indent=2))
            lines.append("```")
        usage = entry.get("usage_metadata") or {}
        if usage:
            lines.append(
                f"- Token：输入={usage.get('input_tokens', 0)}，"
                f"输出={usage.get('output_tokens', 0)}，总计={usage.get('total_tokens', 0)}"
            )
        content = str(entry.get("content", ""))
        lines.append("```text")
        lines.append(content if content else "(empty)")
        lines.append("```")
        lines.append("")
    return "\n".join(lines).rstrip()


def render_run_markdown(run: AgenticSearchRun) -> str:
    result = run.result
    source_files = result.source_files or []
    source_file_lines = "\n".join(f"- `{path}`" for path in source_files) or "_未找到相关源码文件。_"
    usage_json = json.dumps(run.usage_by_model, ensure_ascii=False, indent=2)
    transcript_md = _render_transcript_markdown(run.transcript)
    seed = run.metadata.get("seed")

    lines = [
        f"# 需求一致性分析结果：{result.req_id}",
        "",
        "## 需求信息",
        f"- 生成时间：`{run.generated_at}`",
        f"- 需求 ID：`{result.req_id}`",
        f"- 标题：{result.title}",
        f"- 目标代码根目录：`{run.target_root}`",
        "",
        "## 结果摘要",
        f"- 状态：`{result.status}`",
        f"- 置信度：`{result.confidence}`",
        f"- 模型：`{run.model_name}`",
        f"- 耗时：`{run.duration_sec}` 秒",
    ]
    if seed is not None:
        lines.append(f"- 随机种子：`{seed}`")

    lines.extend(
        [
            "",
            "## Token 统计",
            f"- 输入 Token：`{run.input_tokens}`",
            f"- 缓存命中输入 Token：`{run.cached_input_tokens}`",
            f"- 未命中缓存输入 Token：`{run.uncached_input_tokens}`",
            f"- 输出 Token：`{run.output_tokens}`",
            f"- 总 Token：`{run.total_tokens}`",
            "",
            "```json",
            usage_json,
            "```",
            "",
            "## 相关源码文件",
            source_file_lines,
            "",
            "## 证据摘要",
            "```text",
            result.evidence or "(empty)",
            "```",
            "",
            "## 详细分析",
            "```text",
            result.detail or "(empty)",
            "```",
            "",
            "## 完整对话轨迹",
            transcript_md,
            "",
        ]
    )
    return "\n".join(lines)


def persist_run_outputs(run: AgenticSearchRun, output_dir: Path) -> AgenticSearchRun:
    output_dir.mkdir(parents=True, exist_ok=True)
    markdown_dir = output_dir / "result_md"
    markdown_dir.mkdir(parents=True, exist_ok=True)

    safe_req_id = _safe_filename_fragment(run.result.req_id)
    timestamp = run.generated_at.replace(":", "").replace("-", "").replace(" ", "_")
    markdown_path = markdown_dir / f"{timestamp}_{safe_req_id}.md"
    markdown_path.write_text(render_run_markdown(run), encoding="utf-8")

    csv_path = output_dir / "result.csv"
    file_exists = csv_path.exists()
    with csv_path.open("a", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_FIELDNAMES)
        if not file_exists:
            writer.writeheader()
        writer.writerow(
            {
                "generated_at": run.generated_at,
                "req_id": run.result.req_id,
                "title": run.result.title,
                "status": run.result.status,
                "confidence": run.result.confidence,
                "evidence": run.result.evidence,
                "source_files": json.dumps(run.result.source_files, ensure_ascii=False),
                "detail": run.result.detail,
                "target_root": run.target_root,
                "model_name": run.model_name,
                "input_tokens": run.input_tokens,
                "cached_input_tokens": run.cached_input_tokens,
                "uncached_input_tokens": run.uncached_input_tokens,
                "output_tokens": run.output_tokens,
                "total_tokens": run.total_tokens,
                "duration_sec": run.duration_sec,
                "seed": run.metadata.get("seed", ""),
                "markdown_path": str(markdown_path),
            }
        )

    run.csv_path = str(csv_path)
    run.markdown_path = str(markdown_path)
    return run
