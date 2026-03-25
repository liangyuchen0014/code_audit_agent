# Copyright (c) 2026-2036 BJSASC.
from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping, cast

import pymysql
import pymysql.cursors

from config import MYSQL_SETTINGS


@dataclass
class ExperienceEntry:
    id: str
    title: str
    category: str
    domain: str
    severity: str
    description: str
    check_pattern: str
    suggestion: str
    created_at: str = ""
    updated_at: str = ""


# 表名直接用已有的 si_experiences
_TABLE = "si_experiences"

_CREATE_TABLE_SQL = f"""
CREATE TABLE IF NOT EXISTS {_TABLE} (
    record_id VARCHAR(64) NOT NULL,
    payload LONGTEXT NOT NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (record_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
"""


def _connect() -> pymysql.Connection:
    return pymysql.connect(
        host=MYSQL_SETTINGS.host,
        port=MYSQL_SETTINGS.port,
        user=MYSQL_SETTINGS.user,
        password=MYSQL_SETTINGS.password,
        database=MYSQL_SETTINGS.database,
        charset=MYSQL_SETTINGS.charset,
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=True,
    )


def _ensure_table(conn: pymysql.Connection) -> None:
    with conn.cursor() as cur:
        cur.execute(_CREATE_TABLE_SQL)


def _row_to_entry(row: Mapping[str, Any]) -> ExperienceEntry:
    try:
        data = json.loads(row.get("payload") or "{}")
    except Exception:
        data = {}
    return ExperienceEntry(
        id=str(row.get("record_id", "")),
        title=str(data.get("title", "")),
        category=str(data.get("category", "")),
        domain=str(data.get("domain", "")),
        severity=str(data.get("severity", "medium")),
        description=str(data.get("description", "")),
        check_pattern=str(data.get("check_pattern", "")),
        suggestion=str(data.get("suggestion", "")),
        created_at=str(data.get("created_at", "")),
        updated_at=str(row.get("updated_at", data.get("updated_at", ""))),
    )


def init_db(json_seed_path: Path | None = None) -> None:
    """确保表存在，并在空表时导入种子数据。"""
    with _connect() as conn:
        _ensure_table(conn)
        with conn.cursor() as cur:
            cur.execute(f"SELECT COUNT(*) AS cnt FROM {_TABLE}")
            row = cur.fetchone()
            count = int(cast(dict[str, Any], row)["cnt"]) if row else 0
        if count == 0 and json_seed_path and json_seed_path.is_file():
            _seed_from_json(conn, json_seed_path)


def _seed_from_json(conn: pymysql.Connection, path: Path) -> None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            return
        with conn.cursor() as cur:
            for item in data:
                if not isinstance(item, dict):
                    continue
                record_id = str(item.get("id") or uuid.uuid4())
                payload = json.dumps(
                    {
                        "title": str(item.get("title", "")),
                        "category": str(item.get("category", "")),
                        "domain": str(item.get("domain", "")),
                        "severity": str(item.get("severity", "medium")),
                        "description": str(item.get("description", "")),
                        "check_pattern": str(item.get("check_pattern", "")),
                        "suggestion": str(item.get("suggestion", "")),
                        "created_at": str(item.get("created_at", "")),
                    },
                    ensure_ascii=False,
                )
                cur.execute(
                    f"INSERT IGNORE INTO {_TABLE} (record_id, payload) VALUES (%s, %s)",
                    (record_id, payload),
                )
    except Exception:
        pass  # seed failure is non-fatal


def list_entries() -> list[ExperienceEntry]:
    with _connect() as conn:
        _ensure_table(conn)
        with conn.cursor() as cur:
            cur.execute(
                f"SELECT record_id, payload, updated_at FROM {_TABLE} ORDER BY updated_at"
            )
            rows = cur.fetchall()
    return [_row_to_entry(cast(dict[str, Any], r)) for r in rows]


def add_entry(data: dict) -> ExperienceEntry:
    now = datetime.now().isoformat()
    record_id = str(uuid.uuid4())
    payload_dict = {
        "title": str(data.get("title", "")).strip(),
        "category": str(data.get("category", "")).strip(),
        "domain": str(data.get("domain", "")).strip(),
        "severity": str(data.get("severity", "medium")).strip(),
        "description": str(data.get("description", "")).strip(),
        "check_pattern": str(data.get("check_pattern", "")).strip(),
        "suggestion": str(data.get("suggestion", "")).strip(),
        "created_at": now,
    }
    with _connect() as conn:
        _ensure_table(conn)
        with conn.cursor() as cur:
            cur.execute(
                f"INSERT INTO {_TABLE} (record_id, payload) VALUES (%s, %s)",
                (record_id, json.dumps(payload_dict, ensure_ascii=False)),
            )
    return ExperienceEntry(
        id=record_id, **{k: payload_dict[k] for k in payload_dict}, updated_at=now
    )


def update_entry(entry_id: str, data: dict) -> ExperienceEntry | None:
    with _connect() as conn:
        _ensure_table(conn)
        with conn.cursor() as cur:
            cur.execute(
                f"SELECT record_id, payload, updated_at FROM {_TABLE} WHERE record_id = %s",
                (entry_id,),
            )
            row = cur.fetchone()
        if not row:
            return None
        e = _row_to_entry(cast(dict[str, Any], row))
        payload_dict = {
            "title": str(data.get("title", e.title)).strip(),
            "category": str(data.get("category", e.category)).strip(),
            "domain": str(data.get("domain", e.domain)).strip(),
            "severity": str(data.get("severity", e.severity)).strip(),
            "description": str(data.get("description", e.description)).strip(),
            "check_pattern": str(data.get("check_pattern", e.check_pattern)).strip(),
            "suggestion": str(data.get("suggestion", e.suggestion)).strip(),
            "created_at": e.created_at,
        }
        with conn.cursor() as cur:
            cur.execute(
                f"UPDATE {_TABLE} SET payload = %s WHERE record_id = %s",
                (json.dumps(payload_dict, ensure_ascii=False), entry_id),
            )
    entry = ExperienceEntry(
        id=entry_id,
        **{k: payload_dict[k] for k in payload_dict},
        updated_at=datetime.now().isoformat(),
    )
    return entry


def delete_entry(entry_id: str) -> bool:
    with _connect() as conn:
        _ensure_table(conn)
        with conn.cursor() as cur:
            cur.execute(f"DELETE FROM {_TABLE} WHERE record_id = %s", (entry_id,))
            return cur.rowcount > 0
