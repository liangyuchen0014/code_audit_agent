# Copyright (c) 2026-2036 BJSASC.
from __future__ import annotations

import json
import logging
import time
from collections.abc import Generator
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import uvicorn
from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from requirement_consistency_checker_agentic import stream_requirement_consistency_agentic

from services import (
    commercial_import_registry,
    doc_parse_agent,
    experience_checker,
    experience_library,
    intelligent_analysis,
    unified_report,
)


BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"
GENERATED_ROOT = BASE_DIR / "generated"
GENERATED_FILES = GENERATED_ROOT / "files"
GENERATED_REPORTS = GENERATED_ROOT / "reports"

for directory in (GENERATED_ROOT, GENERATED_FILES, GENERATED_REPORTS):
    directory.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
from services.experience_library import ExperienceEntry
logger = logging.getLogger("code_review_agent")

app = FastAPI(title="Code Review Agent")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/generated-files", StaticFiles(directory=GENERATED_FILES), name="generated-files")
app.mount("/generated-reports", StaticFiles(directory=GENERATED_REPORTS), name="generated-reports")
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

SUPPORTED_COMMERCIAL_IMPORTERS = set(commercial_import_registry.list_supported_tools())


@app.middleware("http")
async def log_requests(request, call_next):
    start = time.perf_counter()
    logger.info("HTTP %s %s started", request.method, request.url.path)
    try:
        response = await call_next(request)
    except Exception:
        elapsed_ms = round((time.perf_counter() - start) * 1000)
        logger.exception(
            "HTTP %s %s failed after %sms",
            request.method,
            request.url.path,
            elapsed_ms,
        )
        raise
    elapsed_ms = round((time.perf_counter() - start) * 1000)
    logger.info(
        "HTTP %s %s completed status=%s elapsed=%sms",
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
    )
    return response


@app.on_event("startup")
def _on_startup() -> None:
    json_seed = GENERATED_ROOT / "experience_library.json"
    experience_library.init_db(
        json_seed_path=json_seed if json_seed.is_file() else None
    )


# ---------- 请求模型 ----------

class MergeReportRequest(BaseModel):
    task_id: str = ""
    report_title: str = "szos_report"
    imported_report_paths: list[str] = []


class UnifiedInsightRequest(BaseModel):
    report_path: str = ""


class CommercialImportRequest(BaseModel):
    tool: str = ""
    report_path: str = ""
    project_name: str = ""


class ExperienceEntryRequest(BaseModel):
    title: str = ""
    category: str = ""
    domain: str = ""
    severity: str = "medium"
    description: str = ""
    check_pattern: str = ""
    suggestion: str = ""


class ParseDocRequest(BaseModel):
    filename: str = ""
    content_b64: str = ""  # base64编码的文件内容


class CheckReqRequest(BaseModel):
    req_id: str = ""
    req_title: str = ""
    req_description: str = ""
    source_dirs: list[str] = []


class ExperienceCheckRequest(BaseModel):
    source_dirs: list[str] = []


# ---------- 工具函数 ----------

@dataclass
class ExperienceCheckPreparation:
    source_dirs: list[str]
    entries: list[ExperienceEntry]
    logs: list[str]

def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

def normalize_tool_name(tool: str) -> str:
    return tool.strip().lower().replace("_", "-")


def is_generated_path(raw_path: str, suffixes: tuple[str, ...]) -> bool:
    if not raw_path:
        return False
    try:
        candidate = Path(raw_path)
    except Exception:
        return False
    if candidate.suffix.lower() not in suffixes:
        return False
    if not candidate.is_file():
        return False
    candidate_text = str(candidate).replace("/", "\\").lower()
    generated_text = str(GENERATED_ROOT).replace("/", "\\").lower()
    return candidate_text.startswith(generated_text)


def build_artifacts_payload(
    task_id: str,
    *,
    unified_json_path: Path | None = None,
    unified_html_path: Path | None = None,
) -> dict[str, str]:
    artifacts: dict[str, str] = {
        "task_id": task_id,
        "report_url": "",
        "report_path": "",
        "unified_json_url": "",
        "unified_json_path": "",
        "unified_html_url": "",
        "unified_html_path": "",
    }
    if unified_json_path:
        artifacts["unified_json_url"] = f"/generated-files/{unified_json_path.name}"
        artifacts["unified_json_path"] = str(unified_json_path)
    if unified_html_path:
        unified_url = f"/generated-reports/{task_id}/{unified_html_path.name}"
        artifacts["report_url"] = unified_url
        artifacts["report_path"] = str(unified_html_path)
        artifacts["unified_html_url"] = unified_url
        artifacts["unified_html_path"] = str(unified_html_path)
    return artifacts


def _prepare_experience_check(
    request: ExperienceCheckRequest,
) -> tuple[ExperienceCheckPreparation, str]:
    cleaned_dirs = [d.strip() for d in request.source_dirs if d.strip()]
    logger.info("Experience check requested. source_dirs=%s", cleaned_dirs)
    logs = [f"经验库检查请求，源码目录数: {len(cleaned_dirs)}"]
    if not cleaned_dirs:
        logs.append("未提供源码目录。")
        logger.warning("Experience check rejected: no source directories")
        return ExperienceCheckPreparation([], [], logs), "请提供至少一个源码目录。"

    missing = [d for d in cleaned_dirs if not Path(d).is_dir()]
    if missing:
        logs.extend([f"目录不存在: {d}" for d in missing])
        logger.warning("Experience check rejected: missing directories=%s", missing)
        return ExperienceCheckPreparation([], [], logs), "一个或多个源码目录不存在。"

    entries = experience_library.list_entries()
    if not entries:
        logs.append("经验库为空，请先添加条目。")
        logger.warning("Experience check rejected: experience library is empty")
        return ExperienceCheckPreparation(cleaned_dirs, [], logs), "经验库为空，请先添加条目。"

    return ExperienceCheckPreparation(cleaned_dirs, entries, logs), ""


def _merge_unique_logs(*groups: list[str]) -> list[str]:
    merged: list[str] = []
    seen: set[str] = set()
    for group in groups:
        for line in group:
            if line in seen:
                continue
            seen.add(line)
            merged.append(line)
    return merged


def build_import_artifacts_payload(task_id: str, normalized_json_path: Path) -> dict[str, str]:
    return {
        "task_id": task_id,
        "normalized_json_url": f"/generated-files/{normalized_json_path.name}",
        "normalized_json_path": str(normalized_json_path),
    }


def no_cache_file_response(path: Path, media_type: str | None = None) -> FileResponse:
    response = FileResponse(path, media_type=media_type)
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


# ---------- 静态文件路由 ----------

@app.get("/")
def index() -> FileResponse:
    return no_cache_file_response(WEB_DIR / "index.html")


@app.get("/health")
def health() -> JSONResponse:
    return JSONResponse(
        {
            "status": "ok",
            "name": "Code Review Agent",
            "generated_root": str(GENERATED_ROOT),
            "supported_commercial_importers": sorted(SUPPORTED_COMMERCIAL_IMPORTERS),
            "experience_library_entries": len(experience_library.list_entries()),
        }
    )


# ---------- 文件上传（浏览器文件选择器） ----------

@app.post("/api/upload/report")
async def upload_report_file(file: UploadFile = File(...)) -> JSONResponse:
    """将浏览器选择的报告文件保存到 generated/files/，返回服务端绝对路径。"""
    if not file.filename:
        return JSONResponse({"status": "error", "message": "未提供文件。"})
    # 保留原始文件名，加时间戳避免冲突
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_name = file.filename.replace("/", "_").replace("\\", "_")
    dest = GENERATED_FILES / f"upload_{ts}_{safe_name}"
    content = await file.read()
    dest.write_bytes(content)
    return JSONResponse({
        "status": "ok",
        "server_path": str(dest),
        "filename": file.filename,
    })


# ---------- 商业工具报告导入 ----------

@app.post("/api/import/commercial-report")
def import_commercial_report(request: CommercialImportRequest) -> JSONResponse:
    tool_name = normalize_tool_name(request.tool)
    logs = [f"请求导入商业报告: {tool_name or '自动识别'}"]
    if not request.report_path.strip():
        logs.append("未提供报告路径。")
        return JSONResponse({"status": "error", "message": "请提供报告路径。", "logs": logs})

    report_path = Path(request.report_path).resolve()
    if not report_path.is_file():
        logs.append(f"报告文件不存在: {report_path}")
        return JSONResponse({"status": "error", "message": "商业报告文件不存在。", "logs": logs})

    importer = (
        commercial_import_registry.get_importer(tool_name)
        if tool_name
        else commercial_import_registry.auto_detect_importer(report_path)
    )
    if importer is None:
        logs.append("未找到匹配的导入器。")
        logs.append(f"支持的导入器: {', '.join(sorted(SUPPORTED_COMMERCIAL_IMPORTERS))}")
        return JSONResponse({"status": "error", "message": "不支持的商业报告格式。", "logs": logs})

    task_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    try:
        result = commercial_import_registry.import_report(
            task_id=task_id,
            tool_name=importer.tool_name,
            report_path=report_path,
            generated_files_dir=GENERATED_FILES,
            project_name=request.project_name.strip(),
        )
    except Exception as exc:
        logs.append(f"导入失败: {exc}")
        return JSONResponse({"status": "error", "message": str(exc), "logs": logs})

    logs.append(f"导入器: {result.tool}")
    logs.append(f"源报告: {result.source_report_path}")
    logs.append(f"归一化报告: {result.normalized_json_path}")
    logs.append(f"导入问题数: {result.issue_count}")
    return JSONResponse(
        {
            "status": "ok",
            "message": "商业报告导入成功。",
            "summary": {
                "tool": result.tool,
                "project_name": result.project_name,
                "issue_count": result.issue_count,
            },
            "artifacts": build_import_artifacts_payload(task_id, result.normalized_json_path),
            "issues": [issue.__dict__ for issue in result.issues[:100]],
            "logs": logs,
        }
    )


# ---------- 统一报告合并 ----------

@app.post("/api/reports/merge")
def merge_reports(request: MergeReportRequest) -> JSONResponse:
    logs = ["开始合并导入报告，生成统一报告。"]
    unified_issues: list[unified_report.UnifiedIssue] = []

    for imported_report_path in request.imported_report_paths or []:
        if not is_generated_path(imported_report_path, (".json",)):
            return JSONResponse({"status": "error", "message": "导入报告路径无效。", "logs": logs})
        imported_path = Path(imported_report_path)
        unified_issues.extend(unified_report.read_report_issues(imported_path))
        logs.append(f"已加载报告: {imported_path.name}")

    if not unified_issues:
        logs.append("没有可合并的报告。请先导入商业工具报告或运行经验库检查。")
        return JSONResponse({"status": "error", "message": "没有可用的报告数据。", "logs": logs})

    task_id = request.task_id.strip() or datetime.now().strftime("%Y%m%d_%H%M%S")
    report_payload = unified_report.build_report(unified_issues)
    unified_json_path = GENERATED_FILES / f"{task_id}_unified_report.json"
    unified_html_path = GENERATED_REPORTS / task_id / "unified_report.html"
    unified_html_path.parent.mkdir(parents=True, exist_ok=True)
    unified_report.write_report(report_payload, unified_json_path)
    unified_report.write_html_report(report_payload, unified_html_path, request.report_title or "统一分析报告")
    logs.append(f"统一 JSON 已生成: {unified_json_path}")
    logs.append(f"统一 HTML 已生成: {unified_html_path}")
    logs.append(f"总问题数: {report_payload['summary']['total_issues']}")

    return JSONResponse(
        {
            "status": "ok",
            "message": "统一报告已生成。",
            "summary": {
                "report_title": request.report_title,
                "error_count": report_payload["summary"]["total_issues"],
            },
            "artifacts": build_artifacts_payload(
                task_id,
                unified_json_path=unified_json_path,
                unified_html_path=unified_html_path,
            ),
            "unified_report": {
                **report_payload["summary"],
                "issues": report_payload["issues"][:200],
            },
            "logs": logs,
        }
    )


# ---------- 智能研判 ----------

@app.post("/api/insight/unified")
def run_unified_insight(request: UnifiedInsightRequest) -> JSONResponse:
    logs = ["开始基于统一报告进行智能研判。"]
    if not is_generated_path(request.report_path, (".json",)):
        logs.append("统一报告路径无效或缺失。")
        return JSONResponse({"status": "error", "message": "无效的统一报告路径。", "logs": logs})

    report_path = Path(request.report_path)
    try:
        report_payload = json.loads(report_path.read_text(encoding="utf-8"))
        analysis_text = intelligent_analysis.analyze_unified_report(report_path, report_payload, BASE_DIR)
    except Exception as exc:
        logs.append(f"智能研判失败: {exc}")
        return JSONResponse({"status": "error", "message": str(exc), "logs": logs})

    logs.append(f"已加载统一报告: {report_path.name}")
    logs.append("智能研判完成。")
    return JSONResponse(
        {
            "status": "ok",
            "message": "智能研判完成。",
            "report_path": str(report_path),
            "analysis_text": analysis_text,
            "logs": logs,
        }
    )


# ---------- 经验库管理 ----------

@app.get("/api/experience-library")
def get_experience_library() -> JSONResponse:
    entries = experience_library.list_entries()
    return JSONResponse({"status": "ok", "entries": [asdict(e) for e in entries]})


@app.post("/api/experience-library/check")
def run_experience_check(request: ExperienceCheckRequest) -> JSONResponse:
    preparation, error_message = _prepare_experience_check(request)
    if error_message:
        return JSONResponse({"status": "error", "message": error_message, "logs": preparation.logs})

    task_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    progress_logs: list[str] = []

    def progress_callback(**payload: object) -> None:
        message = payload.get("message")
        if isinstance(message, str) and message.strip():
            progress_logs.append(message.strip())
            logger.info("Experience check progress: %s", message.strip())

    try:
        result = experience_checker.run_check(
            source_dirs=preparation.source_dirs,
            entries=preparation.entries,
            generated_files_dir=GENERATED_FILES,
            task_id=task_id,
            progress_callback=progress_callback,
        )
    except Exception as exc:
        logs = _merge_unique_logs(preparation.logs, progress_logs, [f"经验库检查失败: {exc}"])
        logger.exception("Experience check failed")
        return JSONResponse({"status": "error", "message": str(exc), "logs": logs})

    logs = _merge_unique_logs(preparation.logs, progress_logs, result.logs)
    logger.info(
        "Experience check completed. checked_files=%s issues=%s report=%s",
        result.checked_files,
        len(result.issues),
        result.normalized_json_path,
    )
    payload = experience_checker.serialize_result(result)
    return JSONResponse(
        {
            "status": "ok",
            "message": f"经验库检查完成，共发现 {len(result.issues)} 个问题。",
            **payload,
            "logs": logs,
        }
    )


@app.post("/api/experience-library/check/stream")
def run_experience_check_stream(request: ExperienceCheckRequest) -> StreamingResponse:
    preparation, error_message = _prepare_experience_check(request)

    def _err() -> Generator[str, None, None]:
        for line in (preparation.logs if preparation else []):
            yield _sse({"type": "log", "message": line})
        yield _sse({"type": "error", "message": error_message or "经验库检查失败"})
        yield _sse({"type": "done"})

    if error_message:
        return StreamingResponse(_err(), media_type="text/event-stream")

    task_id = datetime.now().strftime("%Y%m%d_%H%M%S")

    def _stream() -> Generator[str, None, None]:
        for line in preparation.logs:
            yield _sse({"type": "log", "message": line})
        yield _sse({"type": "progress", "message": "开始经验智能校验", "pct": 5})
        for event in experience_checker.stream_check(
            source_dirs=preparation.source_dirs,
            entries=preparation.entries,
            generated_files_dir=GENERATED_FILES,
            task_id=task_id,
        ):
            yield _sse(event)

    return StreamingResponse(
        _stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/experience-library")
def create_experience_entry(body: ExperienceEntryRequest) -> JSONResponse:
    if not body.title.strip():
        return JSONResponse({"status": "error", "message": "条目标题不能为空。"})
    entry = experience_library.add_entry(body.model_dump())
    return JSONResponse({"status": "ok", "entry": asdict(entry)})


@app.put("/api/experience-library/{entry_id}")
def update_experience_entry(entry_id: str, body: ExperienceEntryRequest) -> JSONResponse:
    updated = experience_library.update_entry(entry_id, body.model_dump())
    if not updated:
        return JSONResponse({"status": "error", "message": "条目不存在。"}, status_code=404)
    return JSONResponse({"status": "ok", "entry": asdict(updated)})


@app.delete("/api/experience-library/{entry_id}")
def delete_experience_entry(entry_id: str) -> JSONResponse:
    success = experience_library.delete_entry(entry_id)
    if not success:
        return JSONResponse({"status": "error", "message": "条目不存在。"}, status_code=404)
    return JSONResponse({"status": "ok"})


# ---------- 文档解析 Agent ----------

@app.post("/api/agents/parse-requirements")
def parse_requirements_api(request: ParseDocRequest) -> JSONResponse:
    if not request.filename or not request.content_b64:
        return JSONResponse({"status": "error", "message": "请提供文件名和内容。"})
    try:
        result = doc_parse_agent.parse_document(
            filename=request.filename,
            content_b64=request.content_b64,
            agent_key="requirement_parse",
        )
        return JSONResponse(result)
    except Exception as exc:
        return JSONResponse({"status": "error", "message": str(exc)})


@app.post("/api/agents/parse-requirements/stream")
def parse_requirements_stream(request: ParseDocRequest) -> StreamingResponse:
    if not request.filename or not request.content_b64:
        def _err():
            yield 'data: {"type":"error","message":"请提供文件名和内容。"}\n\ndata: {"type":"done"}\n\n'
        return StreamingResponse(_err(), media_type="text/event-stream")
    return StreamingResponse(
        doc_parse_agent.parse_document_stream(
            filename=request.filename,
            content_b64=request.content_b64,
            agent_key="requirement_parse",
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/agents/parse-design")
def parse_design_api(request: ParseDocRequest) -> JSONResponse:
    if not request.filename or not request.content_b64:
        return JSONResponse({"status": "error", "message": "请提供文件名和内容。"})
    try:
        result = doc_parse_agent.parse_document(
            filename=request.filename,
            content_b64=request.content_b64,
            agent_key="design__parse",
        )
        return JSONResponse(result)
    except Exception as exc:
        return JSONResponse({"status": "error", "message": str(exc)})


@app.post("/api/agents/parse-design/stream")
def parse_design_stream(request: ParseDocRequest) -> StreamingResponse:
    if not request.filename or not request.content_b64:
        def _err():
            yield 'data: {"type":"error","message":"请提供文件名和内容。"}\n\ndata: {"type":"done"}\n\n'
        return StreamingResponse(_err(), media_type="text/event-stream")
    return StreamingResponse(
        doc_parse_agent.parse_document_stream(
            filename=request.filename,
            content_b64=request.content_b64,
            agent_key="design__parse",
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

@app.post("/api/agents/check-requirement/stream")
def check_requirement_stream_endpoint(request: CheckReqRequest) -> StreamingResponse:
    if not request.req_id and not request.req_title:
        def _err():
            yield 'data: {"type":"error","message":"\u8bf7提供需求 ID 和标题。"}\n\ndata: {"type":"done"}\n\n'
        return StreamingResponse(_err(), media_type="text/event-stream")
    return StreamingResponse(
        stream_requirement_consistency_agentic(
            req_id=request.req_id,
            req_title=request.req_title,
            req_description=request.req_description,
            source_dirs=request.source_dirs,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/agents/config")
def get_agents_config() -> JSONResponse:
    """返回所有 Agent 的配置信息（名称、描述、图标），不含 prompt 模板内容。"""
    try:
        cfg = doc_parse_agent.load_agents_config()
        public = {k: {"name": v["name"], "description": v["description"], "icon": v["icon"]}
                  for k, v in cfg.items()}
        return JSONResponse({"status": "ok", "agents": public})
    except Exception as exc:
        return JSONResponse({"status": "error", "message": str(exc)})


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)

