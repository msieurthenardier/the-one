"""Shared helpers for the chat search index tests (Mission 38 Flight 2).

``requires_chat_search`` skips an index test below SQLite 3.45 (CI's image has 3.40.1; the
host and the packaged builds have 3.45 or later). Importable from unit and browser tests.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from the_one.db import _chat_search
from the_one.db._chat_search import chat_search_capable

SKIP_REASON = "the chat search index needs SQLite 3.45 (trigram remove_diacritics, secure-delete)"


def chat_search_skip_reason() -> str | None:
    """The skip reason, or ``None`` when this SQLite can host the index (re-evaluated per call)."""
    return None if chat_search_capable() else SKIP_REASON


requires_chat_search = pytest.mark.skipif(not chat_search_capable(), reason=SKIP_REASON)


def msg(role: str, content: Any, **extra: Any) -> dict[str, Any]:
    return {"role": role, "content": content, **extra}


def mj(*messages: dict[str, Any]) -> str:
    """A ``messages`` column value."""
    return json.dumps(list(messages))


def chat(user: str, assistant: str | None = None) -> str:
    """A two-message chat (``assistant=None`` gives a one-message chat)."""
    items = [msg("user", user)]
    if assistant is not None:
        items.append(msg("assistant", assistant))
    return mj(*items)


async def fresh_index_state(conn: Any) -> None:
    """A template database already has the FTS table; make sure the connection starts on."""
    _chat_search.reset_state(conn)
    assert await _chat_search.ensure_index(conn)


async def doc_row(conn: Any, session_id: str) -> tuple[int, int, str] | None:
    async with conn.execute(
        "SELECT doc_id, indexed_count, digest FROM chat_search_docs WHERE session_id = ?",
        (session_id,),
    ) as cur:
        row = await cur.fetchone()
    return None if row is None else (row[0], row[1], row[2])


async def fts_rowids(conn: Any, doc_id: int) -> list[int]:
    low, high = _chat_search._range(doc_id)
    async with conn.execute(
        "SELECT rowid FROM chat_search_fts WHERE rowid >= ? AND rowid < ? ORDER BY rowid",
        (low, high),
    ) as cur:
        return [row[0] for row in await cur.fetchall()]


async def fts_row_count(conn: Any) -> int:
    async with conn.execute("SELECT count(*) FROM chat_search_fts_docsize") as cur:
        return (await cur.fetchone())[0]


def trigrams(word: str) -> list[str]:
    word = word.lower()
    return [word[i : i + 3] for i in range(len(word) - 2)]


async def leftovers(conn: Any, session_id: str, doc_id: int, word: str) -> dict[str, Any]:
    """Everything the erasure checks look at, for one chat and a word found nowhere else."""
    out: dict[str, Any] = {}
    out["docs_row"] = await doc_row(conn, session_id)
    out["fts_rows"] = await fts_rowids(conn, doc_id)
    await conn.execute("DROP TABLE IF EXISTS temp.chat_search_vocab")
    await conn.execute(
        "CREATE VIRTUAL TABLE temp.chat_search_vocab"
        " USING fts5vocab(main, chat_search_fts, instance)"
    )
    marks = ", ".join("?" for _ in trigrams(word))
    async with conn.execute(
        f"SELECT count(*) FROM chat_search_vocab WHERE term IN ({marks})", trigrams(word)
    ) as cur:
        out["vocab_instances"] = (await cur.fetchone())[0]
    await conn.execute("DROP TABLE temp.chat_search_vocab")
    async with conn.execute(
        "SELECT count(*) FROM chat_search_fts_content WHERE c0 LIKE ?", (f"%{word}%",)
    ) as cur:
        out["content_rows"] = (await cur.fetchone())[0]
    out["search"] = (await _chat_search.search(conn, word)).results
    async with conn.execute(
        "SELECT v FROM chat_search_fts_config WHERE k = 'secure-delete'"
    ) as cur:
        row = await cur.fetchone()
    out["secure_delete"] = None if row is None else row[0]
    return out


CLEAN = {"docs_row": None, "fts_rows": [], "vocab_instances": 0, "content_rows": 0, "search": []}


def assert_erased(report: dict[str, Any]) -> None:
    assert report["secure_delete"] == 1
    for key, expected in CLEAN.items():
        assert report[key] == expected, (key, report)
