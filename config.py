# Copyright (c) 2026-2036 BJSASC.

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class LLMSettings:
    api_key: str = os.getenv("LLM_API_KEY", "sk-0f60f6ea796f4b9489064cbcec419069")
    model: str = os.getenv("LLM_MODEL", "deepseek-reasoner")
    base_url: str = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
    temperature: float = float(os.getenv("LLM_TEMPERATURE", "1"))
    system_prompt: str = (
        "你是一名面向安全关键软件的代码审查分析助手。"
        "请基于静态分析结果，给出谨慎、结构化、可执行的中文研判。"
    )


LLM_SETTINGS = LLMSettings()


@dataclass(frozen=True)
class MySQLSettings:
    host: str = os.getenv("MYSQL_HOST", "127.0.0.1")
    port: int = int(os.getenv("MYSQL_PORT", "3366"))
    user: str = os.getenv("MYSQL_USER", "root123")
    password: str = os.getenv("MYSQL_PASSWORD", "Aa123456")
    database: str = os.getenv("MYSQL_DATABASE", "smartinsight")
    charset: str = "utf8mb4"


MYSQL_SETTINGS = MySQLSettings()
