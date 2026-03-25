from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


SECTION_NUM_PATTERN = re.compile(r"^(\d+(?:\.\d+)+)\.?\s*")
FUNC_REQ_KEYWORDS = ["功能需求", "CSCI功能需求", "CSCI 功能需求"]


@dataclass
class RequirementItem:
    req_id: str
    title: str = ""
    content: str = ""
    category: str = "其他需求"
    children: list["RequirementItem"] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "req_id": self.req_id,
            "title": self.title,
            "content": self.content,
            "category": self.category,
            "children": [c.to_dict() for c in self.children],
        }


@dataclass
class ParseResult:
    filename: str
    total_count: int
    categories: dict[str, list[dict[str, Any]]]


def convert_doc_to_docx(doc_path: Path) -> Path:
    """Convert .doc to .docx on Windows using Word COM or LibreOffice."""
    docx_path = doc_path.with_suffix(".docx")

    try:
        import win32com.client  # type: ignore

        word = win32com.client.Dispatch("Word.Application")
        word.Visible = False
        doc_obj = word.Documents.Open(str(doc_path.resolve()))
        doc_obj.SaveAs(str(docx_path.resolve()), FileFormat=16)
        doc_obj.Close()
        word.Quit()
        if docx_path.exists():
            return docx_path
    except Exception:
        pass

    ps_script = (
        f"$word = New-Object -ComObject Word.Application; "
        f"$word.Visible = $false; "
        f'$doc = $word.Documents.Open("{doc_path.resolve()}"); '
        f'$doc.SaveAs("{docx_path.resolve()}", 16); '
        f"$doc.Close(); "
        f"$word.Quit()"
    )
    try:
        subprocess.run(
            ["powershell", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if docx_path.exists():
            return docx_path
    except Exception:
        pass

    for soffice in ("soffice", r"C:\Program Files\LibreOffice\program\soffice.exe"):
        try:
            subprocess.run(
                [
                    soffice,
                    "--headless",
                    "--convert-to",
                    "docx",
                    "--outdir",
                    str(doc_path.parent),
                    str(doc_path),
                ],
                capture_output=True,
                text=True,
                timeout=120,
            )
            if docx_path.exists():
                return docx_path
        except Exception:
            continue

    raise RuntimeError(
        ".doc conversion requires Microsoft Word or LibreOffice. "
        "Please convert to .docx and retry."
    )


def get_heading_level(para: Any) -> int | None:
    style_name = para.style.name if para.style else ""

    match_heading = re.match(r"[Hh]eading\s+(\d+)", style_name)
    if match_heading:
        return int(match_heading.group(1))

    match_cn = re.match(r"标题\s*(\d+)", style_name)
    if match_cn:
        return int(match_cn.group(1)[0])

    if style_name.strip().isdigit():
        return int(style_name.strip())

    return None


def build_toc_number_map(doc: Any) -> dict[str, str]:
    toc_map: dict[str, str] = {}
    for para in doc.paragraphs:
        style_name = para.style.name if para.style else ""
        if not style_name.lower().startswith("toc"):
            continue
        text = para.text.strip()
        if not text:
            continue
        match = SECTION_NUM_PATTERN.match(text)
        if match:
            sec_num = match.group(1)
            remainder = text[match.end() :].strip()
            title_part = re.sub(r"\t?\d+\s*$", "", remainder).strip()
            if title_part:
                toc_map[title_part] = sec_num
    return toc_map


def parse_requirement_doc(file_path: Path) -> ParseResult:
    """Parse .docx/.doc requirement documents and return structured requirement tree."""
    if not file_path.exists():
        raise RuntimeError(f"file not found: {file_path}")

    suffix = file_path.suffix.lower()
    if suffix not in (".docx", ".doc"):
        raise RuntimeError(f"unsupported suffix: {suffix}, expected .docx or .doc")

    if suffix == ".doc":
        file_path = convert_doc_to_docx(file_path)

    from docx import Document

    doc = Document(str(file_path))

    result = _parse_by_text_numbering(doc, file_path)
    if result is not None:
        return result

    return _parse_by_heading_style(doc, file_path)


def _parse_by_text_numbering(doc: Any, file_path: Path) -> ParseResult | None:
    anchor_prefix: str | None = None
    anchor_depth = 0

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style_name = para.style.name if para.style else ""
        if style_name.lower().startswith("toc"):
            continue
        match = SECTION_NUM_PATTERN.match(text)
        if match:
            title_text = text[match.end() :]
            if any(keyword in title_text for keyword in FUNC_REQ_KEYWORDS):
                anchor_prefix = match.group(1)
                anchor_depth = anchor_prefix.count(".") + 1
                break

    if anchor_prefix is None:
        return None

    raw_items: dict[str, RequirementItem] = {}
    current_item: RequirementItem | None = None
    collecting = False

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style_name = para.style.name if para.style else ""
        if style_name.lower().startswith("toc"):
            continue

        match = SECTION_NUM_PATTERN.match(text)
        if match:
            sec_num = match.group(1)
            sec_depth = sec_num.count(".") + 1
            title_text = text[match.end() :].strip()

            if sec_num == anchor_prefix:
                collecting = True
                continue

            if collecting:
                if sec_depth <= anchor_depth and not sec_num.startswith(
                    anchor_prefix + "."
                ):
                    collecting = False
                    current_item = None
                    continue

                if sec_num.startswith(anchor_prefix + "."):
                    relative_depth = sec_depth - anchor_depth
                    if relative_depth in (1, 2):
                        current_item = RequirementItem(
                            req_id=sec_num,
                            title=title_text[:200],
                            content=text,
                            category="CSCI功能需求",
                        )
                        raw_items[sec_num] = current_item
                        continue
            continue

        if collecting and current_item is not None:
            current_item.content += "\n" + text

    if not raw_items:
        return None

    return _build_parse_result(raw_items, file_path)


def _parse_by_heading_style(doc: Any, file_path: Path) -> ParseResult:
    toc_map = build_toc_number_map(doc)

    anchor_para_idx: int | None = None
    anchor_level: int | None = None
    paragraphs = doc.paragraphs

    for idx, para in enumerate(paragraphs):
        text = para.text.strip()
        if not text:
            continue
        level = get_heading_level(para)
        if level is None:
            continue
        if any(keyword in text for keyword in FUNC_REQ_KEYWORDS):
            anchor_para_idx = idx
            anchor_level = level
            break

    if anchor_para_idx is None or anchor_level is None:
        raise RuntimeError(
            "CSCI requirement section not found. Ensure heading styles are present."
        )

    child_level = anchor_level + 1
    grandchild_level = anchor_level + 2

    top_items: list[RequirementItem] = []
    all_items: dict[str, RequirementItem] = {}
    current_parent: RequirementItem | None = None
    current_item: RequirementItem | None = None
    child_counter = 0

    for idx in range(anchor_para_idx + 1, len(paragraphs)):
        para = paragraphs[idx]
        text = para.text.strip()
        if not text:
            continue

        level = get_heading_level(para)

        if level is not None:
            if level <= anchor_level:
                break

            if level == child_level:
                req_id = _lookup_toc_number(
                    toc_map,
                    text,
                    fallback_prefix=None,
                    fallback_counter=len(top_items) + 1,
                )
                current_parent = RequirementItem(
                    req_id=req_id,
                    title=text[:200],
                    content=text,
                    category="CSCI功能需求",
                )
                top_items.append(current_parent)
                all_items[req_id] = current_parent
                current_item = current_parent
                child_counter = 0
            elif level == grandchild_level and current_parent is not None:
                child_counter += 1
                req_id = _lookup_toc_number(
                    toc_map,
                    text,
                    fallback_prefix=current_parent.req_id,
                    fallback_counter=child_counter,
                )
                child_item = RequirementItem(
                    req_id=req_id,
                    title=text[:200],
                    content=text,
                    category="CSCI功能需求",
                )
                current_parent.children.append(child_item)
                all_items[req_id] = child_item
                current_item = child_item
            continue

        if current_item is not None:
            current_item.content += "\n" + text

    if not top_items:
        raise RuntimeError("No requirement items found under CSCI requirement section.")

    categories: dict[str, list[dict[str, Any]]] = {}
    for item in top_items:
        categories.setdefault(item.category, []).append(item.to_dict())

    return ParseResult(
        filename=file_path.name,
        total_count=len(all_items),
        categories=categories,
    )


def _lookup_toc_number(
    toc_map: dict[str, str],
    title_text: str,
    fallback_prefix: str | None = None,
    fallback_counter: int = 0,
) -> str:
    if title_text in toc_map:
        return toc_map[title_text]

    title_normalized = re.sub(r"\s+", "", title_text)
    for toc_title, toc_num in toc_map.items():
        toc_normalized = re.sub(r"\s+", "", toc_title)
        if title_normalized == toc_normalized:
            return toc_num
        if title_normalized in toc_normalized or toc_normalized in title_normalized:
            return toc_num

    if fallback_prefix:
        return f"{fallback_prefix}.{fallback_counter}"
    return f"REQ_{fallback_counter}"


def _build_parse_result(
    raw_items: dict[str, RequirementItem], file_path: Path
) -> ParseResult:
    sorted_ids = sorted(raw_items.keys(), key=_sort_key)
    top_level: dict[str, RequirementItem] = {}

    for req_id in sorted_ids:
        item = raw_items[req_id]
        parent_id = _find_parent_id(req_id, raw_items)
        if parent_id and parent_id in raw_items:
            raw_items[parent_id].children.append(item)
        else:
            top_level[req_id] = item

    categories: dict[str, list[dict[str, Any]]] = {}
    for item in top_level.values():
        categories.setdefault(item.category, []).append(item.to_dict())

    return ParseResult(
        filename=file_path.name,
        total_count=len(raw_items),
        categories=categories,
    )


def _sort_key(req_id: str) -> tuple:
    if req_id.startswith("REQ_"):
        try:
            return (999999, int(req_id.split("_")[1]))
        except (ValueError, IndexError):
            return (999999,)

    try:
        return tuple(int(x) for x in req_id.split("."))
    except ValueError:
        return (0,)


def _find_parent_id(req_id: str, all_items: dict[str, RequirementItem]) -> str | None:
    parts = req_id.rsplit(".", 1)
    if len(parts) < 2:
        return None
    parent_id = parts[0]
    return parent_id if parent_id in all_items else None


__all__ = [
    "RequirementItem",
    "ParseResult",
    "parse_requirement_doc",
    "convert_doc_to_docx",
    "get_heading_level",
    "build_toc_number_map",
]
