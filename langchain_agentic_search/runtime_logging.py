from __future__ import annotations

import json
from typing import Callable
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import BaseMessage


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
                if isinstance(text, str):
                    parts.append(text)
                else:
                    parts.append(json.dumps(item, ensure_ascii=False))
            else:
                parts.append(str(item))
        return "\n".join(part for part in parts if part)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def preview_text(value: Any, max_chars: int = 180) -> str:
    text = _coerce_text(value).replace("\r", "").replace("\n", "\\n").strip()
    if len(text) <= max_chars:
        return text or "(empty)"
    return text[:max_chars] + "..."


def message_preview(message: BaseMessage, max_chars: int = 180) -> str:
    return preview_text(getattr(message, "content", ""), max_chars=max_chars)


class AgentRunLogger(BaseCallbackHandler):
    def __init__(self, log_callback: Callable[[str], None] | None = None) -> None:
        super().__init__()
        self._tool_names: dict[str, str] = {}
        self._log_callback = log_callback

    def _emit(self, message: str) -> None:
        print(message)
        if self._log_callback:
            try:
                self._log_callback(message)
            except Exception:
                pass

    def on_chat_model_start(
        self,
        serialized: dict[str, Any],
        messages: list[list[BaseMessage]],
        **kwargs: Any,
    ) -> Any:
        flat_messages = messages[-1] if messages else []
        preview = message_preview(flat_messages[-1]) if flat_messages else "(no messages)"
        model_name = serialized.get("name") or serialized.get("id") or "chat_model"
        self._emit(f"[LLM start] model={model_name} messages={len(flat_messages)} preview={preview}")

    def on_llm_end(self, response: Any, **kwargs: Any) -> Any:
        generation = None
        try:
            generation = response.generations[0][0]
        except (AttributeError, IndexError, TypeError):
            generation = None

        message = getattr(generation, "message", None)
        preview = message_preview(message) if message is not None else "(no response message)"
        usage = getattr(message, "usage_metadata", None) or {}
        tool_calls = getattr(message, "tool_calls", None) or []
        usage_text = ""
        if usage:
            usage_text = (
                f" input_tokens={usage.get('input_tokens', 0)}"
                f" output_tokens={usage.get('output_tokens', 0)}"
                f" total_tokens={usage.get('total_tokens', 0)}"
            )
        self._emit(f"[LLM end] preview={preview}{usage_text} tool_calls={len(tool_calls)}")

    def on_tool_start(
        self,
        serialized: dict[str, Any],
        input_str: str,
        *,
        run_id: Any,
        inputs: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        tool_name = serialized.get("name") or "tool"
        self._tool_names[str(run_id)] = tool_name
        preview = preview_text(inputs if inputs is not None else input_str)
        self._emit(f"[Tool start] name={tool_name} input={preview}")

    def on_tool_end(self, output: Any, *, run_id: Any, **kwargs: Any) -> Any:
        tool_name = self._tool_names.pop(str(run_id), "tool")
        self._emit(f"[Tool end] name={tool_name} output={preview_text(output)}")

    def on_tool_error(self, error: BaseException, *, run_id: Any, **kwargs: Any) -> Any:
        tool_name = self._tool_names.pop(str(run_id), "tool")
        self._emit(f"[Tool error] name={tool_name} error={error}")
