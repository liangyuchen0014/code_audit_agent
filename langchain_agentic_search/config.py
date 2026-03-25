from __future__ import annotations

from langchain_openai import ChatOpenAI

from requirement_consistency_checker import LLMSettings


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
