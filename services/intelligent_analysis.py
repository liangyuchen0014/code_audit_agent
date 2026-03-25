# Copyright (c) 2026-2036 BJSASC.

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from openai import OpenAI

from config import LLM_SETTINGS

_AGENTS_CONFIG_PATH = Path(__file__).resolve().parent.parent / "prompt" / "agents_config.json"


def _load_insight_prompts() -> tuple[str, str]:
    try:
        cfg = json.loads(_AGENTS_CONFIG_PATH.read_text(encoding="utf-8"))
        agent = cfg.get("intelligent_analysis", {})
        return (
            agent.get("system_prompt", "") or LLM_SETTINGS.system_prompt,
            agent.get("user_prompt_template", ""),
        )
    except Exception:
        return LLM_SETTINGS.system_prompt, ""


SummaryRecord = dict[str, str | int]
ISSUE_PRIORITY = {"error": 0, "warning": 1, "style": 2, "information": 3}
SOURCE_SUFFIXES = {".c", ".cc", ".cpp", ".cxx", ".h", ".hpp"}


@dataclass
class IntelligentAnalysisResult:
    analysis_text: str
    prompt_text: str
    summary_list: list[SummaryRecord]


def analyze_issue_summary(
    base_dir: Path,
    xml_path: Path,
    summary_by_id: dict[str, SummaryRecord],
) -> IntelligentAnalysisResult:
    prompt_text = load_analysis_prompt(base_dir)
    summary_list = list(summary_by_id.values())

    if not summary_list:
        return IntelligentAnalysisResult(
            analysis_text="XML 中未检测到可用于智能分析的问题摘要。",
            prompt_text=prompt_text,
            summary_list=[],
        )

    if not LLM_SETTINGS.api_key or LLM_SETTINGS.api_key == "MOONSHOT_API_KEY":
        raise RuntimeError("请先在 config.py 中配置 api_key，才能执行智能研判")

    user_prompt = build_user_prompt(xml_path, prompt_text, summary_list)
    client = OpenAI(api_key=LLM_SETTINGS.api_key, base_url=LLM_SETTINGS.base_url)
    completion = client.chat.completions.create(
        model=LLM_SETTINGS.model,
        temperature=LLM_SETTINGS.temperature,
        messages=[
            {"role": "system", "content": LLM_SETTINGS.system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )
    analysis_text = (completion.choices[0].message.content or "").strip()
    if not analysis_text:
        raise RuntimeError("大模型未返回有效分析结果")

    return IntelligentAnalysisResult(
        analysis_text=analysis_text,
        prompt_text=prompt_text,
        summary_list=summary_list,
    )


def analyze_unified_report(
    report_path: Path,
    report_payload: dict[str, object],
    workspace_root: Path | None = None,
) -> str:
    if not LLM_SETTINGS.api_key or LLM_SETTINGS.api_key == "MOONSHOT_API_KEY":
        raise RuntimeError("请先在 config.py 中配置 api_key，才能执行智能研判")

    workspace_root = (workspace_root or Path.cwd()).resolve()
    summary = report_payload.get("summary", {})
    issues = report_payload.get("issues", [])
    prioritized_issues = prioritize_issues(issues)
    located_samples = build_located_issue_samples(prioritized_issues, workspace_root)

    insight_system_prompt, user_prompt_tpl = _load_insight_prompts()
    if user_prompt_tpl:
        user_prompt = user_prompt_tpl.format(
            report_path=report_path,
            workspace_root=workspace_root,
            summary_json=json.dumps(summary, ensure_ascii=False, indent=2),
            located_samples_json=json.dumps(located_samples, ensure_ascii=False, indent=2),
        )
    else:
        user_prompt = (
            f"统一报告路径：{report_path}\n"
            f"工作区根目录：{workspace_root}\n\n"
            "以下是来自 cppcheck、clang-tidy、flawfinder 的统一代码审查报告。\n"
            "请基于安全关键软件场景进行智能研判，并且必须尽量结合问题定位信息给出可执行的整改参考方案。\n\n"
            "请按以下结构输出中文结果：\n"
            "1. 总体结论：是否可以通过质量门禁，主要风险是什么\n"
            "2. 高优先级问题定位分析：逐项说明文件、行号、问题成因、风险影响\n"
            "3. 解决参考方案：针对每个高优先级问题给出建议修改方向、注意事项、是否需要补测试\n"
            "4. 疑似误报或需人工复核项：说明为什么需要人工确认\n"
            "5. 整改顺序建议：给出分批处理方案\n\n"
            "要求：\n"
            "- 不要只复述摘要，要结合定位样本进行分析\n"
            "- 如果源码上下文不足，明确写出还需要查看哪些函数或调用链\n"
            "- 给出修复建议时，要尽量落到代码层面，例如边界检查、初始化、替换危险函数、增加返回值校验等\n"
            "- 对安全关键模块更谨慎，优先关注中断、驱动、内存、并发、字符串拷贝、未初始化变量等问题\n\n"
            f"报告摘要：\n{json.dumps(summary, ensure_ascii=False, indent=2)}\n\n"
            f"优先问题样本（含定位上下文）：\n{json.dumps(located_samples, ensure_ascii=False, indent=2)}"
        )

    client = OpenAI(api_key=LLM_SETTINGS.api_key, base_url=LLM_SETTINGS.base_url)
    completion = client.chat.completions.create(
        model=LLM_SETTINGS.model,
        temperature=LLM_SETTINGS.temperature,
        messages=[
            {"role": "system", "content": insight_system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )
    analysis_text = (completion.choices[0].message.content or "").strip()
    if not analysis_text:
        raise RuntimeError("大模型未返回有效研判结果")
    return analysis_text


def prioritize_issues(issues: object, limit: int = 18) -> list[dict[str, object]]:
    if not isinstance(issues, list):
        return []

    normalized: list[dict[str, object]] = []
    seen: set[tuple[str, str, int, int, str]] = set()
    for issue in issues:
        if not isinstance(issue, dict):
            continue
        file_path = str(issue.get("file", "") or "")
        line = int(issue.get("line", 0) or 0)
        column = int(issue.get("column", 0) or 0)
        key = (
            str(issue.get("tool", "") or ""),
            file_path,
            line,
            column,
            str(issue.get("rule_id", "") or ""),
        )
        if key in seen:
            continue
        seen.add(key)
        normalized.append(issue)

    normalized.sort(
        key=lambda item: (
            ISSUE_PRIORITY.get(str(item.get("severity", "warning")), 9),
            1 if str(item.get("file", "") or "") else 0,
            str(item.get("category", "") or ""),
            str(item.get("tool", "") or ""),
            str(item.get("rule_id", "") or ""),
        )
    )
    return normalized[:limit]


def build_located_issue_samples(
    issues: list[dict[str, object]],
    workspace_root: Path,
    context_radius: int = 4,
) -> list[dict[str, object]]:
    return [build_issue_sample(issue, workspace_root, context_radius) for issue in issues]


def build_issue_sample(
    issue: dict[str, object],
    workspace_root: Path,
    context_radius: int,
) -> dict[str, object]:
    raw_file = str(issue.get("file", "") or "")
    resolved_path = resolve_issue_file(raw_file, workspace_root)
    location = {
        "raw_file": raw_file,
        "resolved_file": str(resolved_path) if resolved_path else "",
        "line": int(issue.get("line", 0) or 0),
        "column": int(issue.get("column", 0) or 0),
    }
    snippet = ""
    if resolved_path:
        snippet = extract_source_snippet(
            resolved_path,
            location["line"],
            context_radius=context_radius,
        )

    return {
        "tool": str(issue.get("tool", "") or ""),
        "severity": str(issue.get("severity", "") or ""),
        "category": str(issue.get("category", "") or ""),
        "rule_id": str(issue.get("rule_id", "") or ""),
        "message": str(issue.get("message", "") or ""),
        "cwe": str(issue.get("cwe", "") or ""),
        "location": location,
        "source_snippet": snippet,
    }


def resolve_issue_file(raw_file: str, workspace_root: Path) -> Path | None:
    if not raw_file:
        return None

    normalized = raw_file.replace("\\", "/")
    direct_candidates = [
        Path(normalized),
        workspace_root / normalized,
    ]
    for candidate in direct_candidates:
        try:
            resolved = candidate.resolve()
        except Exception:
            resolved = candidate
        if resolved.is_file():
            return resolved

    raw_name = Path(normalized).name
    if not raw_name:
        return None

    suffix_path = normalized.lower().split("/code/", 1)[-1] if "/code/" in normalized.lower() else ""
    source_roots = [workspace_root / "code", workspace_root]
    for source_root in source_roots:
        if not source_root.exists():
            continue
        matches = list(source_root.rglob(raw_name))
        if not matches:
            continue
        if suffix_path:
            for match in matches:
                match_text = match.as_posix().lower()
                if match_text.endswith(suffix_path):
                    return match
        return matches[0]

    return None


def extract_source_snippet(source_path: Path, line: int, context_radius: int = 4) -> str:
    try:
        lines = source_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception:
        return ""

    if not lines:
        return ""

    if line <= 0:
        line = 1
    start = max(1, line - context_radius)
    end = min(len(lines), line + context_radius)
    snippet_lines = []
    for index in range(start, end + 1):
        marker = ">" if index == line else " "
        snippet_lines.append(f"{marker}{index:5d}: {lines[index - 1]}")
    return "\n".join(snippet_lines)


def load_analysis_prompt(base_dir: Path) -> str:
    prompt_path = base_dir / "prompt" / "误报清洗.txt"
    if not prompt_path.is_file():
        raise RuntimeError(f"未找到提示词文件: {prompt_path}")
    text = prompt_path.read_text(encoding="utf-8").strip()
    if not text:
        raise RuntimeError("提示词文件为空，请先完善 prompt/误报清洗.txt")
    return text


def build_user_prompt(
    xml_path: Path,
    prompt_text: str,
    summary_list: list[SummaryRecord],
) -> str:
    summary_json = json.dumps(summary_list, ensure_ascii=False, indent=2)
    return (
        f"源 XML 路径：{xml_path}\n\n"
        "以下是从 cppcheck XML 中提取的问题类型统计列表，已经按出现次数从高到低排序。\n"
        "请严格基于下面的任务说明，对每一种问题类型做嵌入式安全关键场景下的保留/降级/疑似误报研判。\n\n"
        f"任务说明：\n{prompt_text}\n\n"
        f"问题类型统计：\n{summary_json}\n\n"
        "补充要求：\n"
        "1. 不能脱离嵌入式系统、实时性和安全关键场景空泛作答。\n"
        "2. 如仅凭统计信息无法判断，必须明确写出需要结合源码上下文复核。\n"
        "3. 需要同时考虑安全性、运行可靠性与维护性。\n"
        "4. 输出使用清晰分段的中文。"
    )
