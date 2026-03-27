# Copyright (c) 2026-2036 BJSASC.
from __future__ import annotations

import json
import logging
import queue
import threading
from collections.abc import Generator
from dataclasses import asdict, dataclass
from pathlib import Path

from config import LLM_SETTINGS
from services.experience_library import ExperienceEntry
from services.unified_report import UnifiedIssue

_AGENTS_CONFIG_PATH = Path(__file__).resolve().parent.parent / "prompt" / "agents_config.json"
logger = logging.getLogger("code_review_agent.experience_checker")


def _load_exp_check_prompts() -> tuple[str, str]:
    try:
        cfg = json.loads(_AGENTS_CONFIG_PATH.read_text(encoding="utf-8"))
        agent = cfg.get("experience_check", {})
        return (
            agent.get("system_prompt", "") or LLM_SETTINGS.system_prompt,
            agent.get("user_prompt_template", ""),
        )
    except Exception:
        return LLM_SETTINGS.system_prompt, ""


def _render_user_prompt(template: str, *, entries_text: str, filename: str, code_snippet: str) -> str:
    return (
        template
        .replace("{entries_text}", entries_text)
        .replace("{filename}", filename)
        .replace("{code_snippet}", code_snippet)
    )

SOURCE_EXTENSIONS = {".c", ".cpp", ".cc", ".cxx", ".h", ".hpp", ".hh"}
MAX_FILE_SIZE = 50 * 1024  # 50 KB
MAX_CODE_CHARS = 8000
LLM_REQUEST_TIMEOUT_SECONDS = 120


@dataclass
class ExperienceCheckResult:
    issues: list[UnifiedIssue]
    checked_files: int
    entries_checked: int
    normalized_json_path: str
    logs: list[str]


def _calc_progress_pct(checked: int, total: int) -> int:
    if total <= 0:
        return 5
    return min(95, 10 + int(checked * 80 / total))


def _emit_progress(
    progress_callback,
    *,
    message: str,
    kind: str,
    checked: int = 0,
    total: int = 0,
    pct: int | None = None,
) -> None:
    if not progress_callback or not message.strip():
        return
    progress_callback(
        message=message,
        kind=kind,
        checked=checked,
        total=total,
        pct=_calc_progress_pct(checked, total) if pct is None else pct,
    )


def _strip_markdown_code_fence(raw_text: str) -> str:
    if not raw_text.startswith("```"):
        return raw_text
    lines = raw_text.split("\n")
    stripped = "\n".join(lines[1:])
    if "```" in stripped:
        stripped = stripped[: stripped.rfind("```")]
    return stripped


def _build_issue(item: dict, entries: list[ExperienceEntry], file_path: Path) -> UnifiedIssue:
    entry_id_prefix = str(item.get("entry_id", ""))
    entry = next(
        (e for e in entries if e.id.startswith(entry_id_prefix) or e.id == entry_id_prefix),
        None,
    )
    return UnifiedIssue(
        tool="经验库检查",
        rule_id=str(item.get("title") or (entry.title if entry else "未知条目")),
        severity=(entry.severity if entry else "warning"),
        message=str(item.get("message", "")),
        file=str(file_path),
        line=int(item.get("line") or 0),
        column=0,
        category=(entry.category if entry else "经验库"),
        cwe="",
        source_url="",
    )


def _append_log(
    logs: list[str],
    progress_callback,
    message: str,
    *,
    checked: int = 0,
    total: int = 0,
    pct: int | None = None,
) -> None:
    logs.append(message)
    _emit_progress(
        progress_callback,
        message=message,
        kind="log",
        checked=checked,
        total=total,
        pct=pct,
    )


def serialize_result(result: ExperienceCheckResult) -> dict[str, object]:
    return {
        "summary": {
            "checked_files": result.checked_files,
            "entries_checked": result.entries_checked,
            "issue_count": len(result.issues),
        },
        "artifacts": {
            "normalized_json_path": result.normalized_json_path,
            "normalized_json_url": (
                f"/generated-files/{Path(result.normalized_json_path).name}"
                if result.normalized_json_path
                else ""
            ),
        },
        "issues": [asdict(issue) for issue in result.issues[:200]],
        "logs": result.logs,
    }


def collect_source_files(source_dirs: list[str]) -> list[Path]:
    files: list[Path] = []
    for dir_path in source_dirs:
        d = Path(dir_path)
        if not d.is_dir():
            continue
        for f in sorted(d.rglob("*")):
            if f.is_file() and f.suffix.lower() in SOURCE_EXTENSIONS:
                try:
                    if f.stat().st_size <= MAX_FILE_SIZE:
                        files.append(f)
                except OSError:
                    pass
    return files


def run_check(
    source_dirs: list[str],
    entries: list[ExperienceEntry],
    generated_files_dir: Path,
    task_id: str,
    progress_callback=None,
) -> ExperienceCheckResult:
    import openai

    if not entries:
        return ExperienceCheckResult(
            issues=[],
            checked_files=0,
            entries_checked=0,
            normalized_json_path="",
            logs=["经验库为空，无法执行检查。请先添加经验库条目。"],
        )

    source_files = collect_source_files(source_dirs)
    if not source_files:
        return ExperienceCheckResult(
            issues=[],
            checked_files=0,
            entries_checked=len(entries),
            normalized_json_path="",
            logs=["未找到源码文件（.c/.cpp/.h 等），请检查源码目录配置。"],
        )

    logs: list[str] = [
        f"经验库条目数: {len(entries)}",
        f"待检查源文件数: {len(source_files)}",
    ]
    _emit_progress(progress_callback, message=logs[0], kind="log", pct=3)
    _emit_progress(progress_callback, message=logs[1], kind="log", pct=5)
    all_issues: list[UnifiedIssue] = []

    client = openai.OpenAI(api_key=LLM_SETTINGS.api_key, base_url=LLM_SETTINGS.base_url)
    system_prompt, user_prompt_tpl = _load_exp_check_prompts()

    entries_text = "\n".join(
        f"{i + 1}. [ID:{e.id[:8]}] {e.title}\n"
        f"   类别:{e.category}  严重度:{e.severity}\n"
        f"   规则描述:{e.description}\n"
        f"   检查关键点:{e.check_pattern}\n"
        f"   修改建议:{e.suggestion}"
        for i, e in enumerate(entries)
    )

    checked = 0
    for file_path in source_files:
        try:
            code = file_path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            logger.warning("Failed to read source file: %s", file_path)
            continue

        checked += 1
        logger.info("Checking source file %s/%s: %s", checked, len(source_files), file_path)
        _emit_progress(
            progress_callback,
            message=f"正在检查 ({checked}/{len(source_files)}): {file_path.name}",
            kind="progress",
            checked=checked,
            total=len(source_files),
        )

        code_snippet = code[:MAX_CODE_CHARS]
        if user_prompt_tpl:
            prompt = _render_user_prompt(
                user_prompt_tpl,
                entries_text=entries_text,
                filename=file_path.name,
                code_snippet=code_snippet,
            )
        else:
            prompt = (
                "以下是代码审查经验库条目：\n"
                f"{entries_text}\n\n"
                f"以下是源码文件 `{file_path.name}` 的内容（可能有截断）：\n```c\n{code_snippet}\n```\n\n"
                "请逐条检查源码中是否存在与经验库条目不符的代码写法。\n"
                "对于每个发现的问题，严格以如下 JSON 数组格式输出（每个问题一个对象）：\n"
                '[{"entry_id":"条目ID前8位","title":"条目标题","line":行号,"message":"具体问题说明","suggestion":"修改建议"}]\n'
                "如果没有发现任何问题，输出空数组 []。\n"
                "只输出 JSON，不要包含任何其他文字或 Markdown 代码块格式。"
            )

        try:
            response = client.chat.completions.create(
                model=LLM_SETTINGS.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt},
                ],
                timeout=LLM_REQUEST_TIMEOUT_SECONDS,
            )
            raw = _strip_markdown_code_fence((response.choices[0].message.content or "[]").strip())
            found_items = json.loads(raw)
            if not isinstance(found_items, list):
                found_items = []
            for item in found_items:
                all_issues.append(_build_issue(item, entries, file_path))
            logger.info(
                "Finished source file: %s. findings=%s",
                file_path,
                len(found_items),
            )
            file_log = f"{file_path.name}: 发现 {len(found_items)} 个问题"
            _append_log(
                logs,
                progress_callback,
                file_log,
                checked=checked,
                total=len(source_files),
            )
        except (json.JSONDecodeError, Exception) as exc:
            logger.exception("Experience check failed for file: %s", file_path)
            file_log = f"{file_path.name}: 检查失败 - {type(exc).__name__}: {exc}"
            _append_log(
                logs,
                progress_callback,
                file_log,
                checked=checked,
                total=len(source_files),
            )

    summary_log = f"检查完成，共检查 {checked} 个文件，发现 {len(all_issues)} 个问题。"
    _append_log(
        logs,
        progress_callback,
        summary_log,
        checked=checked,
        total=len(source_files),
        pct=100,
    )

    # 写出归一化 JSON 报告（与商业工具导入结果格式相同）
    normalized_json_path = generated_files_dir / f"{task_id}_experience_check.json"
    payload = {
        "summary": {"total_issues": len(all_issues), "tools": {"经验库检查": len(all_issues)}},
        "issues": [asdict(issue) for issue in all_issues],
    }
    normalized_json_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    return ExperienceCheckResult(
        issues=all_issues,
        checked_files=checked,
        entries_checked=len(entries),
        normalized_json_path=str(normalized_json_path),
        logs=logs,
    )


def stream_check(
    source_dirs: list[str],
    entries: list[ExperienceEntry],
    generated_files_dir: Path,
    task_id: str,
) -> Generator[dict[str, object], None, None]:
    event_queue: queue.Queue[dict[str, object]] = queue.Queue()

    def emit(payload: dict[str, object]) -> None:
        event_queue.put(payload)

    def progress_callback(**payload: object) -> None:
        message = payload.get("message")
        if isinstance(message, str) and message.strip():
            event_type = "progress" if payload.get("kind") == "progress" else "log"
            emit(
                {
                    "type": event_type,
                    "message": message.strip(),
                    "checked": int(payload.get("checked") or 0),
                    "total": int(payload.get("total") or 0),
                    "pct": int(payload.get("pct") or 0),
                }
            )

    def worker() -> None:
        try:
            result = run_check(
                source_dirs=source_dirs,
                entries=entries,
                generated_files_dir=generated_files_dir,
                task_id=task_id,
                progress_callback=progress_callback,
            )
            emit(
                {
                    "type": "result",
                    "status": "ok",
                    "message": f"经验库检查完成，共发现 {len(result.issues)} 个问题。",
                    **serialize_result(result),
                }
            )
        except Exception as exc:
            logger.exception("Experience check stream failed")
            emit({"type": "error", "message": str(exc)})
        finally:
            emit({"type": "done"})

    threading.Thread(target=worker, daemon=True).start()

    while True:
        event = event_queue.get()
        yield event
        if event.get("type") == "done":
            break
