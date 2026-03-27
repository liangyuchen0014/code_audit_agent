# Copyright (c) 2026-2036 BJSASC.
"""Document parsing agent service."""

from __future__ import annotations

import base64
import io
import json
import re
from collections.abc import Generator
from pathlib import Path
from typing import Literal

from openai import OpenAI

from config import LLM_SETTINGS


PROJECT_ROOT = Path(__file__).resolve().parent.parent
AGENTS_CONFIG_PATH = PROJECT_ROOT / "prompt" / "agents_config.json"

AgentKey = Literal["requirement_parse", "design__parse"]
_AGENT_KEY_ALIASES = {
    "design_description": "design__parse",
}


def load_agents_config() -> dict[str, dict]:
    if not AGENTS_CONFIG_PATH.is_file():
        raise FileNotFoundError(f"agents config not found: {AGENTS_CONFIG_PATH}")
    return json.loads(AGENTS_CONFIG_PATH.read_text(encoding="utf-8"))


def _resolve_agent_key(agent_key: str) -> str:
    return _AGENT_KEY_ALIASES.get(agent_key, agent_key)


def extract_text_from_docx(content_bytes: bytes) -> str:
    from docx import Document  # type: ignore

    document = Document(io.BytesIO(content_bytes))
    lines: list[str] = []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if text:
            lines.append(text)
    return "\n".join(lines)


def extract_text_from_txt(content_bytes: bytes) -> str:
    for encoding in ("utf-8", "gbk", "latin-1"):
        try:
            return content_bytes.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content_bytes.decode("utf-8", errors="replace")


def extract_text(filename: str, content_bytes: bytes) -> str:
    if filename.lower().endswith(".docx"):
        return extract_text_from_docx(content_bytes)
    return extract_text_from_txt(content_bytes)


def _build_user_prompt(template: str, filename: str, content: str) -> str:
    return template.replace("{filename}", filename).replace("{content}", content[:8000])


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


def _extract_json_payload(raw_text: str) -> dict:
    match = re.search(r"\{[\s\S]*\}", raw_text)
    if not match:
        raise RuntimeError(f"model output is not valid JSON: {raw_text[:200]}")
    return json.loads(match.group())


def _build_result_event(parsed: dict, filename: str) -> dict:
    nodes = parsed.get("nodes")
    if nodes is not None:
        return {
            "type": "result",
            "nodes": nodes,
            "document_title": parsed.get("document_title", filename),
            "filename": filename,
        }
    return {
        "type": "result",
        "categories": parsed.get("categories", []),
        "document_title": parsed.get("document_title", filename),
        "filename": filename,
    }


def parse_document_stream(
    filename: str,
    content_b64: str,
    agent_key: AgentKey | str,
) -> Generator[str, None, None]:
    try:
        if not LLM_SETTINGS.api_key or LLM_SETTINGS.api_key.startswith("MOONSHOT_API_KEY"):
            yield _sse({"type": "error", "message": "请先在 config.py 中配置有效的 LLM_API_KEY"})
            yield _sse({"type": "done"})
            return

        resolved_agent_key = _resolve_agent_key(agent_key)
        agents_cfg = load_agents_config()
        agent = agents_cfg.get(resolved_agent_key)
        if not agent:
            yield _sse({"type": "error", "message": f"未找到 Agent 配置: {resolved_agent_key}"})
            yield _sse({"type": "done"})
            return

        yield _sse({"type": "progress", "message": f"正在读取文档: {filename}", "pct": 10})

        content_bytes = base64.b64decode(content_b64)
        text = extract_text(filename, content_bytes)
        if not text.strip():
            yield _sse({"type": "error", "message": f"文档内容为空或无法提取文本: {filename}"})
            yield _sse({"type": "done"})
            return

        yield _sse(
            {
                "type": "progress",
                "message": f"文档读取完成，共 {len(text)} 字符，正在调用大模型解析...",
                "pct": 25,
            }
        )

        user_prompt = _build_user_prompt(agent["user_prompt_template"], filename, text)
        client = OpenAI(api_key=LLM_SETTINGS.api_key, base_url=LLM_SETTINGS.base_url)
        stream = client.chat.completions.create(
            model=LLM_SETTINGS.model,
            temperature=LLM_SETTINGS.temperature,
            stream=True,
            messages=[
                {"role": "system", "content": agent["system_prompt"]},
                {"role": "user", "content": user_prompt},
            ],
        )

        full_text = ""
        token_buf = ""
        for chunk in stream:
            delta = (chunk.choices[0].delta.content or "") if chunk.choices else ""
            if not delta:
                continue
            full_text += delta
            token_buf += delta
            if len(token_buf) >= 20:
                yield _sse({"type": "token", "delta": token_buf, "total_chars": len(full_text)})
                token_buf = ""

        if token_buf:
            yield _sse({"type": "token", "delta": token_buf, "total_chars": len(full_text)})

        yield _sse({"type": "progress", "message": "大模型返回完毕，正在提取结构化结果...", "pct": 90})
        parsed = _extract_json_payload(full_text)
        result_event = _build_result_event(parsed, filename)
        yield _sse(result_event)

        if "nodes" in result_event:
            yield _sse({"type": "progress", "message": "解析完成", "pct": 100})
        else:
            total_items = sum(len(category.get("items", [])) for category in result_event.get("categories", []))
            yield _sse({"type": "progress", "message": f"提取完成，共 {total_items} 个条目", "pct": 100})
    except Exception as exc:
        yield _sse({"type": "error", "message": str(exc)})

    yield _sse({"type": "done"})


def parse_document(
    filename: str,
    content_b64: str,
    agent_key: AgentKey | str,
) -> dict:
    result_payload: dict | None = None
    last_error = ""

    for raw_event in parse_document_stream(filename, content_b64, agent_key):
        line = raw_event.strip()
        if not line.startswith("data: "):
            continue
        event = json.loads(line[6:])
        if event["type"] == "result":
            result_payload = event
        elif event["type"] == "error":
            last_error = event.get("message", "")

    if result_payload is None:
        raise RuntimeError(last_error or "document parsing failed")

    return {
        "status": "ok",
        "agent": _resolve_agent_key(agent_key),
        "filename": filename,
        "document_title": result_payload.get("document_title", filename),
        "nodes": result_payload.get("nodes"),
        "categories": result_payload.get("categories", []),
    }
