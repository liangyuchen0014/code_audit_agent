# Copyright (c) 2026-2036 BJSASC.
"""文档解析 Agent 服务：从需求或设计文档中提取结构化条目。"""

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

AGENTS_CONFIG_PATH = Path(__file__).resolve().parent.parent / "prompt" / "agents_config.json"

AgentKey = Literal["requirement_parse", "design_description", "requirement_check", "design_check"]


def load_agents_config() -> dict:
    with open(AGENTS_CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def extract_text_from_docx(content_bytes: bytes) -> str:
    from docx import Document  # type: ignore
    doc = Document(io.BytesIO(content_bytes))
    lines = []
    for para in doc.paragraphs:
        text = para.text.strip()
        if text:
            lines.append(text)
    return "\n".join(lines)


def extract_text_from_txt(content_bytes: bytes) -> str:
    for enc in ("utf-8", "gbk", "latin-1"):
        try:
            return content_bytes.decode(enc)
        except UnicodeDecodeError:
            continue
    return content_bytes.decode("utf-8", errors="replace")


def extract_text(filename: str, content_bytes: bytes) -> str:
    name_lower = filename.lower()
    if name_lower.endswith(".docx"):
        return extract_text_from_docx(content_bytes)
    return extract_text_from_txt(content_bytes)


def _build_user_prompt(template: str, filename: str, content: str) -> str:
    return template.replace("{filename}", filename).replace("{content}", content[:8000])


def _sse(event: dict) -> str:
    """将 dict 序列化为 SSE data 行。"""
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


def parse_document_stream(
    filename: str,
    content_b64: str,
    agent_key: AgentKey,
) -> Generator[str, None, None]:
    """
    流式解析文档，以 SSE 格式逐步 yield 进度 / token / 结果事件。

    事件类型:
      {"type": "progress", "message": "...", "pct": 0-100}
      {"type": "token",    "delta": "...", "total_chars": N}
      {"type": "result",   "categories": [...]}
      {"type": "error",    "message": "..."}
      {"type": "done"}
    """
    try:
        if not LLM_SETTINGS.api_key or LLM_SETTINGS.api_key.startswith("MOONSHOT_API_KEY"):
            yield _sse({"type": "error", "message": "请先在 config.py 中配置有效的 LLM_API_KEY"})
            yield _sse({"type": "done"})
            return

        agents_cfg = load_agents_config()
        agent = agents_cfg.get(agent_key)
        if not agent:
            yield _sse({"type": "error", "message": f"未找到 Agent 配置: {agent_key}"})
            yield _sse({"type": "done"})
            return

        yield _sse({"type": "progress", "message": f"正在读取文档：{filename}", "pct": 10})

        content_bytes = base64.b64decode(content_b64)
        text = extract_text(filename, content_bytes)
        if not text.strip():
            yield _sse({"type": "error", "message": f"文档内容为空或无法提取文本：{filename}"})
            yield _sse({"type": "done"})
            return

        char_count = len(text)
        yield _sse({"type": "progress", "message": f"文档读取完成，共 {char_count} 字符，正在调用大模型解析...", "pct": 25})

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
        chunk_idx = 0
        for chunk in stream:
            delta = (chunk.choices[0].delta.content or "") if chunk.choices else ""
            if delta:
                full_text += delta
                token_buf += delta
                chunk_idx += 1
                # 每积累约 20 个字符推送一次 token 事件
                if len(token_buf) >= 20:
                    yield _sse({"type": "token", "delta": token_buf, "total_chars": len(full_text)})
                    token_buf = ""
        # 推送剩余 token
        if token_buf:
            yield _sse({"type": "token", "delta": token_buf, "total_chars": len(full_text)})

        yield _sse({"type": "progress", "message": "大模型返回完毕，正在提取结构化条目...", "pct": 90})

        json_match = re.search(r"\{[\s\S]*\}", full_text)
        if json_match:
            parsed = json.loads(json_match.group())
            nodes = parsed.get("nodes")
            categories = parsed.get("categories")
            if nodes is not None:
                # 需求解析 Agent 返回文档目录树结构
                def _count_nodes(ns: list) -> int:
                    return sum(1 + _count_nodes(n.get("children", [])) for n in ns)
                total_sections = _count_nodes(nodes)
                doc_title = parsed.get("document_title", filename)
                yield _sse({"type": "result", "nodes": nodes, "document_title": doc_title, "filename": filename})
                yield _sse({"type": "progress", "message": f"解析完成，共 {total_sections} 个章节", "pct": 100})
            else:
                cats = categories or []
                total_items = sum(len(c.get("items", [])) for c in cats)
                yield _sse({"type": "result", "categories": cats, "filename": filename})
                yield _sse({"type": "progress", "message": f"提取完成，共 {total_items} 个条目", "pct": 100})
        else:
            yield _sse({"type": "error", "message": f"大模型返回内容无法解析为 JSON：{full_text[:200]}"})

    except Exception as exc:
        yield _sse({"type": "error", "message": str(exc)})

    yield _sse({"type": "done"})


def parse_document(
    filename: str,
    content_b64: str,
    agent_key: AgentKey,
) -> dict:
    """非流式版本（兼容保留）。"""
    categories: list = []
    last_error: str = ""
    for raw_event in parse_document_stream(filename, content_b64, agent_key):
        line = raw_event.strip()
        if not line.startswith("data: "):
            continue
        event = json.loads(line[6:])
        if event["type"] == "result":
            categories = event.get("categories", [])
        elif event["type"] == "error":
            last_error = event.get("message", "")
    if last_error and not categories:
        raise RuntimeError(last_error)
    return {"status": "ok", "agent": agent_key, "filename": filename, "categories": categories}

    """
    解析文档内容，调用 LLM，返回结构化条目树。

    Returns:
        {"status": "ok", "categories": [...], "agent": agent_key, "filename": filename}
    """
    if not LLM_SETTINGS.api_key or LLM_SETTINGS.api_key.startswith("MOONSHOT_API_KEY"):
        raise RuntimeError("请先在 config.py 中配置有效的 LLM_API_KEY")

    agents_cfg = load_agents_config()
    agent = agents_cfg.get(agent_key)
    if not agent:
        raise ValueError(f"未找到 Agent 配置: {agent_key}")

    content_bytes = base64.b64decode(content_b64)
    text = extract_text(filename, content_bytes)
    if not text.strip():
        raise ValueError(f"文档内容为空或无法提取文本: {filename}")

    user_prompt = _build_user_prompt(agent["user_prompt_template"], filename, text)
    client = OpenAI(api_key=LLM_SETTINGS.api_key, base_url=LLM_SETTINGS.base_url)
    completion = client.chat.completions.create(
        model=LLM_SETTINGS.model,
        temperature=LLM_SETTINGS.temperature,
        messages=[
            {"role": "system", "content": agent["system_prompt"]},
            {"role": "user", "content": user_prompt},
        ],
    )
    raw = (completion.choices[0].message.content or "").strip()
    if not raw:
        raise RuntimeError("大模型未返回有效内容")

    # 尝试从返回中提取 JSON
    json_match = re.search(r"\{[\s\S]*\}", raw)
    if json_match:
        parsed = json.loads(json_match.group())
    else:
        raise RuntimeError(f"大模型返回内容无法解析为 JSON：{raw[:200]}")

    return {
        "status": "ok",
        "agent": agent_key,
        "filename": filename,
        "categories": parsed.get("categories", []),
    }


# 源码文件后缀
SOURCE_EXTS = {".c", ".h", ".cpp", ".cc", ".cxx", ".hpp", ".s", ".asm"}


# ── 领域关键词词典：中文需求术语 → C 代码常用标识符 ────────────────────────
_DOMAIN_KW_MAP: dict[str, list[str]] = {
    # 任务生命周期
    "创建": ["create", "init", "new", "alloc"],
    "删除": ["delete", "destroy", "free", "remove"],
    "挂起": ["suspend", "block", "pend", "hold"],
    "唤醒": ["resume", "wake", "wakeup", "ready", "activate"],
    "恢复": ["resume", "recover", "restore"],
    "终止": ["terminate", "abort", "exit", "kill", "stop"],
    "运行": ["run", "exec", "execute", "start", "launch"],
    "切换": ["switch", "context", "schedule", "yield"],
    "调度": ["schedule", "dispatch", "preempt", "sched"],
    # 同步与通信
    "信号量": ["sem", "semaphore", "mutex"],
    "互斥": ["mutex", "lock", "unlock", "critical"],
    "消息队列": ["queue", "msg", "message", "mq"],
    "事件": ["event", "flag", "signal"],
    "邮箱": ["mailbox", "mbox", "mail"],
    "管道": ["pipe", "fifo", "channel"],
    # 内存
    "内存": ["mem", "memory", "malloc", "alloc", "heap", "pool"],
    "分配": ["alloc", "malloc", "new", "acquire"],
    "释放": ["free", "release", "dealloc"],
    "堆": ["heap", "pool"],
    "栈": ["stack", "sp"],
    # 中断
    "中断": ["irq", "isr", "interrupt", "intr", "vector"],
    "屏蔽": ["mask", "disable", "block"],
    "使能": ["enable", "unmask"],
    # 定时器
    "定时器": ["timer", "tick", "timeout", "delay"],
    "超时": ["timeout", "expire", "overdue"],
    "延时": ["delay", "sleep", "wait"],
    # 错误与保护
    "错误": ["error", "err", "ret", "status", "result", "fail"],
    "异常": ["exception", "fault", "error", "trap"],
    "溢出": ["overflow", "overrun"],
    "保护": ["protect", "guard", "check", "validate"],
    "边界": ["bound", "limit", "range", "check"],
    # 优先级
    "优先级": ["priority", "prio", "level"],
    "抢占": ["preempt", "preemption"],
    # 初始化
    "初始化": ["init", "initialize", "setup", "start"],
    "配置": ["config", "cfg", "setup", "param"],
    # 状态
    "状态": ["state", "status", "flag"],
    "阻塞": ["block", "pend", "wait", "suspend"],
    "就绪": ["ready", "runnable"],
    # 嵌套与重入
    "嵌套": ["nested", "reentrant", "recursive", "depth"],
    "重入": ["reentrant", "reentrancy", "recursive"],
    "计数": ["count", "cnt", "counter", "depth"],
}


def _expand_keywords(raw_keywords: list[str]) -> list[str]:
    """
    将包含中文需求术语的关键词列表展开：
    1. 中文词通过领域词典映射为代码标识符
    2. 英文词/数字标识符直接保留
    返回去重后的展开列表（均小写）。
    """
    import re as _re
    expanded: set[str] = set()
    noise = {"的", "与", "和", "或", "在", "中", "对", "为", "及", "其", "时", "到",
             "是", "不", "有", "被", "于", "将", "已", "该", "此", "等", "以",
             "需", "要", "应", "当", "须", "可", "能", "得", "如", "则", "若",
             "处", "进", "行", "进行", "处理", "实现", "支持", "提供", "返回",
             "功能", "需求", "系统", "操作", "用户"}
    for text in raw_keywords:
        # 英文标识符直接加入
        for w in _re.findall(r'[A-Za-z_][A-Za-z0-9_]*', text):
            if len(w) >= 3:
                expanded.add(w.lower())
        # 中文词：直接加入 + 词典扩展
        for w in _re.findall(r'[\u4e00-\u9fff]{2,6}', text):
            if w in noise:
                continue
            expanded.add(w)
            for mapped in _DOMAIN_KW_MAP.get(w, []):
                expanded.add(mapped.lower())
            # 逐字符检查两字前缀/后缀是否命中词典
            for key, mappings in _DOMAIN_KW_MAP.items():
                if key in w or w in key:
                    for m in mappings:
                        expanded.add(m.lower())
    return list(expanded)


def _extract_relevant_functions(content: str, keywords: list[str], max_chars: int = 2000) -> str:
    """
    从 C/C++ 源文件内容中提取与关键词相关的完整函数体。

    策略：
    1. 扫描所有顶层函数定义（以返回类型+函数名+括号开头）
    2. 对每个函数体统计关键词命中数
    3. 按命中数降序返回，总长度不超过 max_chars
    4. 若无匹配函数，回退到文件前 max_chars 字符
    """
    import re as _re

    kw_lower = [k.lower() for k in keywords]

    # 提取函数体（简单大括号平衡法，适用于格式规范的 C 代码）
    func_pattern = _re.compile(
        r'^[\w\s\*]+\s+(\w+)\s*\([^;]*\)\s*\{',
        _re.MULTILINE
    )

    functions: list[tuple[int, str]] = []  # (score, text)
    for m in func_pattern.finditer(content):
        start = m.start()
        brace_pos = content.index('{', m.start())
        depth = 0
        end = brace_pos
        for i in range(brace_pos, min(len(content), brace_pos + 8000)):
            if content[i] == '{':
                depth += 1
            elif content[i] == '}':
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
        func_text = content[start:end]
        func_lower = func_text.lower()
        score = sum(func_lower.count(kw) for kw in kw_lower)
        if score > 0:
            functions.append((score, func_text))

    if not functions:
        # 无匹配函数，回退到文件头
        return content[:max_chars]

    # 按得分降序，累加直到达到 max_chars
    functions.sort(key=lambda x: x[0], reverse=True)
    result_parts: list[str] = []
    used = 0
    for score, text in functions:
        if used >= max_chars:
            break
        chunk = text[:max_chars - used]
        result_parts.append(chunk)
        used += len(chunk)
    return "\n\n".join(result_parts)


def _gather_source_snippet(
    source_dirs: list[str],
    keywords: list[str] | None = None,
    max_files: int = 15,
    max_chars: int = 16000,
) -> str:
    """
    收集源码中与需求关键词最相关的函数级代码片段。

    策略：
    1. 对需求关键词做领域词典扩展（中文→代码标识符）
    2. 对所有源文件按文件名+内容关键词命中数打分，选最相关的文件
    3. 对选中文件做函数级提取：只取命中关键词的完整函数体
    4. 总量控制在 max_chars 以内
    """
    expanded_kws = _expand_keywords(keywords or [])
    all_kws = list(set((keywords or []) + expanded_kws))

    def _file_score(f: Path) -> int:
        name_lower = f.name.lower()
        score = 0
        # 文件名命中：权重最高
        for kw in all_kws:
            kw_l = kw.lower()
            if kw_l in name_lower:
                score += 20
        # 文件内容快速扫描（取前 6000 字）
        try:
            head = f.read_text(encoding="utf-8", errors="replace")[:6000]
            head_lower = head.lower()
            for kw in all_kws:
                score += head_lower.count(kw.lower()) * 2
        except Exception:
            pass
        return score

    # 收集所有源文件并打分
    all_files: list[Path] = []
    for d in source_dirs:
        p = Path(d)
        if not p.is_dir():
            continue
        for f in p.rglob("*"):
            if f.suffix.lower() in SOURCE_EXTS:
                all_files.append(f)

    if not all_files:
        return "未提供源码目录或目录为空"

    scored_files = sorted(all_files, key=_file_score, reverse=True)

    snippets: list[str] = []
    total = 0
    per_file_limit = max(1500, max_chars // max(len(scored_files[:max_files]), 1))

    for f in scored_files[:max_files]:
        if total >= max_chars:
            break
        try:
            content = f.read_text(encoding="utf-8", errors="replace")
            if not content.strip():
                continue
            # 跳过极短且无代码特征的纯头注释文件
            stripped = content.strip()
            has_code = any(tok in content for tok in ("void ", "int ", "return ", "#define ", "typedef "))
            if len(stripped) < 80 and not has_code:
                continue
            # 函数级提取
            excerpt = _extract_relevant_functions(content, all_kws, max_chars=per_file_limit)
            snippet = f"// === {f} ===\n{excerpt}"
            snippets.append(snippet)
            total += len(snippet)
        except Exception:
            continue

    if not snippets:
        return "未找到相关源文件，请确认参数配置中的源码目录是否正确"
    return "\n\n".join(snippets)[:max_chars]


def check_requirement_stream(
    req_id: str,
    req_title: str,
    req_description: str,
    source_dirs: list[str],
) -> Generator[str, None, None]:
    """
    流式校验单条需求对应的源码实现情况。

    事件类型：
      {"type": "progress",  "message": "...",  "pct": 0-100}
      {"type": "token",     "delta": "..."}
      {"type": "result",    "req_id": "...", "status": "已实现|部分实现|未实现", "comment": "...", "suggestion": "..."}
      {"type": "error",     "message": "..."}
      {"type": "done"}
    """
    try:
        if not LLM_SETTINGS.api_key or LLM_SETTINGS.api_key.startswith("MOONSHOT_API_KEY"):
            yield _sse({"type": "error", "message": "请先在 config.py 中配置有效的 LLM_API_KEY"})
            yield _sse({"type": "done"})
            return

        agents_cfg = load_agents_config()
        agent = agents_cfg.get("requirement_check")
        if not agent:
            yield _sse({"type": "error", "message": "未找到 requirement_check Agent 配置"})
            yield _sse({"type": "done"})
            return

        yield _sse({"type": "progress", "message": f"收集源码：{req_id} {req_title}", "pct": 10})
        # 提取关键词用于相关文件优先筛选
        kw_texts = [req_id, req_title, req_description or ""]
        source_snippet = _gather_source_snippet(source_dirs, keywords=kw_texts)

        yield _sse({"type": "progress", "message": "源码收集完成，调用大模型校验...", "pct": 25})

        selected_node_text = json.dumps({"id": req_id, "title": req_title}, ensure_ascii=False)
        requirements_text = json.dumps(
            [{"id": req_id, "title": req_title, "text": req_description or req_title}],
            ensure_ascii=False, indent=2
        )
        materials_text = source_snippet if source_snippet.strip() else "（未找到相关源码，请确认源码目录配置是否正确）"
        user_prompt = (
            agent["user_prompt_template"]
            .replace("{selected_node}", selected_node_text)
            .replace("{requirements}", requirements_text)
            .replace("{implementation_materials}", materials_text)
        )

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
            if delta:
                full_text += delta
                token_buf += delta
                if len(token_buf) >= 15:
                    yield _sse({"type": "token", "delta": token_buf})
                    token_buf = ""
        if token_buf:
            yield _sse({"type": "token", "delta": token_buf})

        yield _sse({"type": "progress", "message": "大模型返回完毕，解析结果...", "pct": 90})

        # 解析新格式：{"selected_node": {...}, "results": [{status, summary, gaps, risk, ...}]}
        status = "未实现"
        comment = full_text.strip()
        suggestion = ""
        json_m = re.search(r"\{[\s\S]*\}", full_text)
        if json_m:
            try:
                parsed = json.loads(json_m.group())
                # 新格式：results 数组
                results_list = parsed.get("results")
                if results_list and isinstance(results_list, list):
                    r = results_list[0]
                    status = r.get("status", status)
                    summary = r.get("summary", "")
                    gaps = r.get("gaps", [])
                    comment = summary
                    if gaps:
                        comment += "\n缺失项：" + "；".join(gaps)
                    suggestion = r.get("risk", "")
                else:
                    # 兼容旧格式
                    status = parsed.get("实现状态") or parsed.get("status") or status
                    comment = parsed.get("具体说明") or parsed.get("comment") or comment
                    suggestion = parsed.get("改进建议") or parsed.get("suggestion") or ""
            except Exception:
                pass
        else:
            low = full_text.lower()
            if "已实现" in full_text and "未实现" not in full_text:
                status = "已实现"
            elif "部分实现" in full_text or "部分符合" in full_text:
                status = "部分实现"
            elif "未实现" in full_text or "不符合" in full_text or "not found" in low:
                status = "未实现"

        # "实现偏离设计" 归入 partial 统计，前端 issues 列表中用原值显示
        yield _sse({"type": "result", "req_id": req_id, "status": status, "comment": comment, "suggestion": suggestion})
        yield _sse({"type": "progress", "message": f"校验完成：{status}", "pct": 100})

    except Exception as exc:
        yield _sse({"type": "error", "message": str(exc)})

    yield _sse({"type": "done"})
