from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from langchain_openai import ChatOpenAI


CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "config.yaml"


@dataclass
class LLMSettings:
    api_key: str
    model: str
    base_url: str
    temperature: float
    system_prompt: str


def _parse_scalar(value: str) -> str:
    value = value.strip()
    if (value.startswith('"') and value.endswith('"')) or (
        value.startswith("'") and value.endswith("'")
    ):
        value = value[1:-1]
    return value


def load_config(config_path: Path | None = None) -> dict[str, Any]:
    if config_path is None:
        config_path = CONFIG_PATH

    if not config_path.is_file():
        raise FileNotFoundError(f"config file not found: {config_path}")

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
        raise ValueError("config.yaml is missing req_doc_path")
    if not source_dirs:
        raise ValueError("config.yaml is missing source_dirs")

    return {
        "req_doc_path": req_doc_path,
        "source_dirs": source_dirs,
        "llm_settings": llm,
    }


def load_runtime_paths(config_path: Path | None = None) -> tuple[Path, list[str]]:
    config = load_config(config_path)
    return Path(config["req_doc_path"]), config["source_dirs"]


def load_llm_settings(config_path: Path | None = None) -> LLMSettings:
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

    from config import LLM_SETTINGS  # type: ignore

    return LLMSettings(
        api_key=LLM_SETTINGS.api_key,
        model=LLM_SETTINGS.model,
        base_url=LLM_SETTINGS.base_url,
        temperature=float(LLM_SETTINGS.temperature),
        system_prompt=LLM_SETTINGS.system_prompt,
    )


def build_chat_model(llm_settings: LLMSettings) -> ChatOpenAI:
    if not llm_settings.api_key or llm_settings.api_key == "MOONSHOT_API_KEY":
        raise RuntimeError("Please set a valid llm_settings.api_key before running agentic search.")

    return ChatOpenAI(
        model=llm_settings.model,
        api_key=llm_settings.api_key,
        base_url=llm_settings.base_url,
        temperature=llm_settings.temperature,
        timeout=120,
        max_retries=2,
        stream_usage=True,
    )


__all__ = [
    "CONFIG_PATH",
    "LLMSettings",
    "build_chat_model",
    "load_config",
    "load_llm_settings",
    "load_runtime_paths",
]
