"""The chat search index (Mission 38 Flight 2, Leg 1).

One FTS5 row per user or assistant message, so the Chats list can search message text.
The index lives in the same database file and is written inside the caller's transaction:

* ``chat_search_docs`` (always created by migration v61): one row per chat whose index rows are
  current. ``doc_id`` is its own ``AUTOINCREMENT`` key, so a freed id is never reused.
* ``chat_search_fts`` (created by :func:`ensure_index` on a capable SQLite only): an FTS5
  trigram table with folded accents and FTS5 ``secure-delete``, so a deleted row's trigrams
  are erased from the index segments at the delete, not just unlinked. A message's rowid is
  ``(doc_id << 20) | position`` (position = index in the chat's ``messages`` array), so a
  chat's rows are one rowid range.

Rules this module keeps:

* It never opens ``write_transaction`` and never commits or rolls back the connection (the
  write lock is not re-entrant, and ``tests/test_db_write_lock.py`` allows those calls only in
  ``_write_lock.py`` and ``schema.py``). It uses ``SAVEPOINT`` statements only, and only after
  the caller's own DML has opened the transaction.
* Indexing never fails a save (DD4); a chat that leaves the database leaves the index in the
  same transaction (DD5, the operator's requirement): :func:`forget_chats` is called by every
  delete and clear path before its chat statement, and a guard test pins the list of paths.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import sqlite3
import unicodedata
import weakref
from dataclasses import dataclass, field
from typing import Any

import aiosqlite

_logger = logging.getLogger(__name__)

POSITION_BITS = 20
MAX_POSITIONS = 1 << POSITION_BITS
MIN_QUERY_CHARS = 3
MAX_QUERY_CHARS = 200
MAX_RESULTS = 5000
SNIPPET_MAX = 120
_SNIPPET_CHUNK = 500
_ELLIPSIS = "…"
_WHITESPACE = re.compile(r"\s+")
_SAVEPOINT = "chat_search"

# Error text of the classes that mean "this index cannot be used on this connection".
_UNUSABLE_MARKERS = (
    "no such tokenizer",
    "invalid fts5 file format",
    "no such table",
    "database disk image is malformed",
    "malformed",
)

_FTS_DDL = (
    "CREATE VIRTUAL TABLE chat_search_fts USING fts5(text, tokenize='trigram remove_diacritics 1')"
)
_SECURE_DELETE_SQL = "INSERT INTO chat_search_fts(chat_search_fts, rank) VALUES('secure-delete', 1)"

# Background merge (Leg 5): FTS5 incremental ``merge`` steps of MERGE_PAGES pages, so that each
# erasure touches fewer, larger segments and costs less. MERGE_PAGES is sized so one step holds
# the write lock about 250 ms or less on a 10,000-chat index; USERMERGE (an FTS5 persistent
# config) is how many segments a level keeps before merging.
MERGE_PAGES = 1024
USERMERGE = 2
MERGE_STEP_CAP = 200
_MERGE_SQL = "INSERT INTO chat_search_fts(chat_search_fts, rank) VALUES('merge', ?)"
_USERMERGE_SQL = "INSERT INTO chat_search_fts(chat_search_fts, rank) VALUES('usermerge', ?)"


# --- capability -----------------------------------------------------------------------------


def probe_chat_search() -> tuple[bool, str]:
    """Probe this SQLite in memory: trigram, ``remove_diacritics 1`` and ``secure-delete``.

    Returns ``(capable, detail)``; the detail names the SQLite version and, on failure, what
    failed. Never raises.
    """
    version = sqlite3.sqlite_version
    if sqlite3.sqlite_version_info < (3, 45, 0):
        return False, f"SQLite {version} is older than 3.45"
    try:
        conn = sqlite3.connect(":memory:")
        try:
            conn.execute(
                "CREATE VIRTUAL TABLE t USING fts5(text, tokenize='trigram remove_diacritics 1')"
            )
            conn.execute("INSERT INTO t(t, rank) VALUES('secure-delete', 1)")
            conn.execute("INSERT INTO t(rowid, text) VALUES (1, ?)", ("café zorblax",))
            row = conn.execute("SELECT rowid FROM t WHERE t MATCH '\"CAFE\"'").fetchone()
            conn.execute("DELETE FROM t WHERE rowid = 1")
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001 - report, never crash
        return False, f"SQLite {version}: {exc.__class__.__name__}: {exc}"
    if row is None or row[0] != 1:
        return False, f"SQLite {version}: accent-folded trigram match returned {row!r}"
    return True, f"SQLite {version}: trigram, remove_diacritics and secure-delete work"


def chat_search_capable() -> bool:
    """Whether this SQLite can host the search index (the one capability rule, DD3a)."""
    return probe_chat_search()[0]


# --- per-connection state ---------------------------------------------------------------------


@dataclass
class _State:
    off: bool = False
    logged: set[str] = field(default_factory=set)


_states: weakref.WeakKeyDictionary[Any, _State] = weakref.WeakKeyDictionary()


def _state(conn: aiosqlite.Connection) -> _State:
    st = _states.get(conn)
    if st is None:
        st = _states[conn] = _State()
    return st


def index_available(conn: aiosqlite.Connection) -> bool:
    """False once the index is turned off for this connection."""
    return not _state(conn).off


def reset_state(conn: aiosqlite.Connection | None = None) -> None:
    """Forget the per-connection off state (tests; a fresh connection starts on)."""
    if conn is None:
        _states.clear()
    else:
        _states.pop(conn, None)


def _turn_off(conn: aiosqlite.Connection, reason: str) -> None:
    st = _state(conn)
    st.off = True
    if reason not in st.logged:
        st.logged.add(reason)
        _logger.warning("chat search index turned off for this connection: %s", reason)


def is_unusable_error(exc: BaseException) -> bool:
    """The unusable class: corrupt, no tokenizer, invalid fts5 format, no such table."""
    text = str(exc).lower()
    return any(marker in text for marker in _UNUSABLE_MARKERS)


# --- schema ---------------------------------------------------------------------------------


async def migrate_v61(conn: aiosqlite.Connection) -> None:
    """Create ``chat_search_docs`` (empty; the FTS table comes from :func:`ensure_index`)."""
    await conn.execute(
        "CREATE TABLE IF NOT EXISTS chat_search_docs ("
        " doc_id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " session_id TEXT NOT NULL UNIQUE,"
        " indexed_count INTEGER NOT NULL,"
        " digest TEXT NOT NULL)"
    )


async def ensure_index(conn: aiosqlite.Connection) -> bool:
    """Create ``chat_search_fts`` when it is missing and this SQLite is capable.

    Idempotent, and it never commits (the caller in ``schema.py`` does). Returns whether the
    index is usable on this connection; otherwise the connection's index is turned off.
    """
    async with conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'chat_search_fts'"
    ) as cur:
        exists = await cur.fetchone() is not None
    if not chat_search_capable():
        _turn_off(conn, "this SQLite is not capable (needs 3.45)")
        return False
    _state(conn).off = False
    if not exists:
        try:
            await conn.execute(_FTS_DDL)
            await conn.execute(_SECURE_DELETE_SQL)
        except Exception as exc:  # noqa: BLE001
            _turn_off(conn, f"could not create the index: {exc}")
            return False
    return True


# --- extraction (DD2) -------------------------------------------------------------------------


@dataclass(frozen=True)
class Extracted:
    """The indexed texts of one chat, computed before the write lock is taken."""

    texts: list[tuple[int, str]]
    count: int  # messages in the array (an append is judged by this, not by len(texts))


def _clean(text: Any) -> str:
    return _WHITESPACE.sub(" ", text).strip() if isinstance(text, str) else ""


def extract(messages_json: str | None) -> Extracted:
    """The ``(position, text)`` of every message the transcript shows as user or assistant text.

    Pinned to ``codec.messages_to_ui_events``: every ``user`` message (string content, or its
    ``text`` blocks; image blocks skipped) and every ``assistant`` message with non-empty string
    content, marker messages included; the one exception is a ``user`` message carrying
    ``subagent_wake`` (M41: the transcript draws a notice, never its text), which is skipped
    (its position stays taken). System and tool messages, tool calls and results and
    thinking are not indexed. Whitespace runs collapse to one space; empty text is skipped.
    Positions at or past 2**20 are not indexed. Never raises.
    """
    try:
        data = json.loads(messages_json) if messages_json else []
    except (ValueError, TypeError, RecursionError):
        return Extracted([], 0)
    if not isinstance(data, list):
        return Extracted([], 0)
    texts: list[tuple[int, str]] = []
    for position, msg in enumerate(data):
        if position >= MAX_POSITIONS:
            break
        if not isinstance(msg, dict):
            continue
        role = msg.get("role")
        content = msg.get("content")
        if role == "user":
            if msg.get("subagent_wake") is not None:
                continue  # M41 F3: model-facing text the transcript does not show
            if isinstance(content, str):
                text = _clean(content)
            elif isinstance(content, list):
                parts = [
                    b["text"]
                    for b in content
                    if isinstance(b, dict)
                    and b.get("type") == "text"
                    and isinstance(b.get("text"), str)
                ]
                text = _clean(" ".join(parts))
            else:
                continue
        elif role == "assistant":
            text = _clean(content)
        else:
            continue
        if text:
            texts.append((position, text))
    return Extracted(texts, len(data))


def extract_texts(messages_json: str | None) -> list[tuple[int, str]]:
    """``extract(...).texts`` (see :func:`extract`)."""
    return extract(messages_json).texts


def _digest(pairs: list[tuple[int, str]], below: int | None = None) -> str:
    h = hashlib.blake2b(digest_size=16)
    for position, text in pairs:
        if below is not None and position >= below:
            break
        h.update(f"{position}:{len(text)}:".encode())
        h.update(text.encode("utf-8", "surrogatepass"))
    return h.hexdigest()


# --- writing --------------------------------------------------------------------------------


def _range(doc_id: int) -> tuple[int, int]:
    return doc_id << POSITION_BITS, (doc_id + 1) << POSITION_BITS


async def _delete_range(conn: aiosqlite.Connection, doc_id: int) -> None:
    low, high = _range(doc_id)
    await conn.execute("DELETE FROM chat_search_fts WHERE rowid >= ? AND rowid < ?", (low, high))


async def _insert_rows(
    conn: aiosqlite.Connection, doc_id: int, pairs: list[tuple[int, str]]
) -> None:
    base = doc_id << POSITION_BITS
    await conn.executemany(
        "INSERT INTO chat_search_fts(rowid, text) VALUES (?, ?)",
        [(base | position, text) for position, text in pairs],
    )


async def _write_index(conn: aiosqlite.Connection, session_id: str, ex: Extracted) -> None:
    async with conn.execute(
        "SELECT doc_id, indexed_count, digest FROM chat_search_docs WHERE session_id = ?",
        (session_id,),
    ) as cur:
        row = await cur.fetchone()
    doc_id, old_count, old_digest = (row[0], row[1], row[2]) if row is not None else (None, 0, "")
    if not ex.texts:
        # Nothing indexable (/reset's [system], an all-tool chat): forget semantics.
        if doc_id is not None:
            await _delete_range(conn, doc_id)
            await conn.execute("DELETE FROM chat_search_docs WHERE doc_id = ?", (doc_id,))
        return
    digest = _digest(ex.texts)
    if doc_id is not None and ex.count >= old_count and _digest(ex.texts, old_count) == old_digest:
        # Append: only the messages past the indexed prefix are new.
        await _insert_rows(conn, doc_id, [p for p in ex.texts if p[0] >= old_count])
        await conn.execute(
            "UPDATE chat_search_docs SET indexed_count = ?, digest = ? WHERE doc_id = ?",
            (ex.count, digest, doc_id),
        )
        return
    # Full index. With FTS5 ``secure-delete`` on, inserting into a rowid range deleted earlier in
    # the same transaction is very slow on a large index (seconds for a big chat, all inside the
    # global write lock). Inserting into a NEW range and only then deleting the old one is fast,
    # so a re-index takes a new doc_id (AUTOINCREMENT never reuses one): new docs row, insert the
    # rows, then delete the old range. The erasure contract is unchanged (old rows are deleted
    # with secure-delete in the same transaction).
    old_doc_id = doc_id
    if old_doc_id is not None:
        await conn.execute("DELETE FROM chat_search_docs WHERE doc_id = ?", (old_doc_id,))
    cur = await conn.execute(
        "INSERT INTO chat_search_docs (session_id, indexed_count, digest) VALUES (?, ?, ?)",
        (session_id, ex.count, digest),
    )
    doc_id = cur.lastrowid
    await _insert_rows(conn, doc_id, ex.texts)
    if old_doc_id is not None:
        await _delete_range(conn, old_doc_id)


async def index_chat(conn: aiosqlite.Connection, session_id: str, ex: Extracted) -> None:
    """Index one chat inside the caller's transaction, after its chat statement. Never fails a save.

    An error with the outer transaction still open rolls back this savepoint, deletes the chat's
    docs row and returns; an error that ended the outer transaction is re-raised.
    """
    if _state(conn).off:
        await conn.execute("DELETE FROM chat_search_docs WHERE session_id = ?", (session_id,))
        return
    try:
        await conn.execute(f"SAVEPOINT {_SAVEPOINT}")
        await _write_index(conn, session_id, ex)
        await conn.execute(f"RELEASE {_SAVEPOINT}")
    except Exception as exc:
        if not conn.in_transaction:
            raise
        try:
            await conn.execute(f"ROLLBACK TO {_SAVEPOINT}")
            await conn.execute(f"RELEASE {_SAVEPOINT}")
        except Exception:  # noqa: BLE001
            raise exc from None
        if not is_unusable_error(exc):
            # The chat's text must leave the index in this transaction: erase its old range
            # (the savepoint rollback restored the old rows) before dropping the docs row. A
            # failure of the erasure itself keeps the old behaviour (the start-up sweep reaps
            # the orphans) and never masks the original error.
            try:
                async with conn.execute(
                    "SELECT doc_id FROM chat_search_docs WHERE session_id = ?", (session_id,)
                ) as cur:
                    old_ids = [row[0] for row in await cur.fetchall()]
                for old_id in old_ids:
                    await _delete_range(conn, old_id)
            except Exception as erase_exc:  # noqa: BLE001
                _logger.warning("chat search: could not erase chat %s: %s", session_id, erase_exc)
        await conn.execute("DELETE FROM chat_search_docs WHERE session_id = ?", (session_id,))
        if is_unusable_error(exc):
            _turn_off(conn, str(exc))
        else:
            _logger.warning("chat search: could not index chat %s: %s", session_id, exc)


async def forget_chats(conn: aiosqlite.Connection, where_sql: str, params: tuple = ()) -> None:
    """Erase the index rows of every chat ``chat_sessions WHERE <where_sql>`` selects.

    Called inside the caller's transaction, BEFORE its chat statement (while the condition
    still matches). ``where_sql`` is only ever a module-constant literal at the call sites,
    never user text; values go in ``params``. The FTS rows go first (FTS5 ``secure-delete``
    erases the trigrams), then the docs rows. A per-chat failure fails the delete; an
    unusable-class error with the transaction still open turns the index off, deletes the docs
    rows and lets the delete proceed.
    """
    select = (
        "SELECT doc_id FROM chat_search_docs WHERE session_id IN "
        f"(SELECT id FROM chat_sessions WHERE {where_sql})"
    )
    if not _state(conn).off:
        try:
            async with conn.execute(select, params) as cur:
                doc_ids = [row[0] for row in await cur.fetchall()]
            for doc_id in doc_ids:
                await _delete_range(conn, doc_id)
        except Exception as exc:
            if not conn.in_transaction or not is_unusable_error(exc):
                raise
            _turn_off(conn, str(exc))
    await conn.execute(
        "DELETE FROM chat_search_docs WHERE session_id IN "
        f"(SELECT id FROM chat_sessions WHERE {where_sql})",
        params,
    )


async def merge_step(
    conn: aiosqlite.Connection, pages: int | None = None, *, configure: bool = False
) -> bool:
    """One incremental FTS5 ``merge`` step inside the caller's transaction.

    ``configure`` first (re)writes the persistent ``usermerge`` setting. Returns whether the step
    did any work: a step with nothing left to merge moves the connection's ``total_changes`` by 1
    (the command's own bookkeeping), a working step by 2 or more. An unusable-class error turns
    the index off and returns False. Does nothing (False) when the index is off.
    """
    if _state(conn).off:
        return False
    try:
        if configure:
            await conn.execute(_USERMERGE_SQL, (USERMERGE,))
        before = conn.total_changes
        await conn.execute(_MERGE_SQL, (MERGE_PAGES if pages is None else pages,))
    except Exception as exc:
        if not conn.in_transaction or not is_unusable_error(exc):
            raise
        _turn_off(conn, str(exc))
        return False
    return conn.total_changes - before >= 2


# --- query (DD7) ----------------------------------------------------------------------------


@dataclass(frozen=True)
class SearchResult:
    available: bool
    results: list[tuple[str, str]]  # (session id, snippet), newest chat first


def normalize_query(query: str) -> str:
    """Trim and collapse inner whitespace; over 200 characters raises ``ValueError``."""
    q = _WHITESPACE.sub(" ", query or "").strip()
    if len(q) > MAX_QUERY_CHARS:
        raise ValueError(f"query is longer than {MAX_QUERY_CHARS} characters")
    return q


def _fold(text: str) -> tuple[str, list[int]]:
    """Fold accents and case; the list maps each folded char back to its source index."""
    out: list[str] = []
    back: list[int] = []
    for i, ch in enumerate(text):
        folded = "".join(
            c for c in unicodedata.normalize("NFD", ch) if not unicodedata.combining(c)
        )
        for c in folded.lower():
            out.append(c)
            back.append(i)
    return "".join(out), back


def make_snippet(text: str, query: str) -> str:
    """One line, at most 120 characters, containing the match, '…' where cut, no markup."""
    folded, back = _fold(text)
    needle, _ = _fold(query)
    at = folded.find(needle) if needle else -1
    if at < 0:
        start_match, end_match = 0, min(len(text), len(query))
    else:
        start_match = back[at]
        end_match = back[at + len(needle) - 1] + 1
    if len(text) <= SNIPPET_MAX:
        return text
    room = SNIPPET_MAX - 2
    mlen = end_match - start_match
    if mlen >= room:
        start = start_match
    else:
        start = max(0, start_match - (room - mlen) // 2)
    end = start + room
    if end > len(text):
        end = len(text)
        start = max(0, end - room)
    body = text[start:end]
    return (_ELLIPSIS if start > 0 else "") + body + (_ELLIPSIS if end < len(text) else "")


_SEARCH_SQL = (
    "SELECT d.session_id, MAX(f.rowid) AS rid FROM chat_search_fts f"
    " JOIN chat_search_docs d ON d.doc_id = (f.rowid >> 20)"
    " JOIN chat_sessions s ON s.id = d.session_id"
    " WHERE f.rowid IN (SELECT rowid FROM chat_search_fts WHERE chat_search_fts MATCH ?)"
    " GROUP BY d.session_id ORDER BY s.updated_at DESC, d.session_id LIMIT ?"
)


async def search(conn: aiosqlite.Connection, query: str) -> SearchResult:
    """Chats whose message text contains *query* (a literal phrase), newest chat first.

    ``ValueError`` for a query over 200 characters. Under 3 characters, or an unusable index,
    returns no results (``available`` says which).
    """
    q = normalize_query(query)
    if _state(conn).off:
        return SearchResult(False, [])
    if len(q) < MIN_QUERY_CHARS:
        return SearchResult(True, [])
    phrase = '"' + q.replace('"', '""') + '"'
    try:
        async with conn.execute(_SEARCH_SQL, (phrase, MAX_RESULTS)) as cur:
            hits = [(row[0], row[1]) for row in await cur.fetchall()]
        texts: dict[int, str] = {}
        for i in range(0, len(hits), _SNIPPET_CHUNK):
            rowids = [rid for _, rid in hits[i : i + _SNIPPET_CHUNK]]
            marks = ",".join("?" * len(rowids))
            async with conn.execute(
                f"SELECT rowid, text FROM chat_search_fts WHERE rowid IN ({marks})", rowids
            ) as cur:
                for row in await cur.fetchall():
                    texts[row[0]] = row[1]
        out = [(sid, make_snippet(texts.get(rid, ""), q)) for sid, rid in hits]
    except Exception as exc:
        if is_unusable_error(exc):
            _turn_off(conn, str(exc))
            return SearchResult(False, [])
        raise
    return SearchResult(True, out)


# --- orphan sweep (DD5) ---------------------------------------------------------------------


async def sweep_orphans(conn: aiosqlite.Connection) -> int:
    """Erase index rows whose chat is gone, inside the caller's transaction.

    Orphan docs rows (``session_id`` not in ``chat_sessions``) lose their FTS range first
    (``secure-delete`` erases the text), then the docs row. With the index on, FTS rows whose
    ``rowid >> 20`` has no docs row are deleted too (a full FTS scan: run it in the background).
    With the index off only docs rows are touched. Returns the number of orphan docs rows.
    """
    async with conn.execute(
        "SELECT doc_id FROM chat_search_docs WHERE session_id NOT IN (SELECT id FROM chat_sessions)"
    ) as cur:
        doc_ids = [row[0] for row in await cur.fetchall()]
    on = not _state(conn).off
    if on:
        for doc_id in doc_ids:
            await _delete_range(conn, doc_id)
    for doc_id in doc_ids:
        await conn.execute("DELETE FROM chat_search_docs WHERE doc_id = ?", (doc_id,))
    if on:
        try:
            await conn.execute(
                "DELETE FROM chat_search_fts WHERE rowid IN (SELECT rowid FROM chat_search_fts"
                " WHERE (rowid >> 20) NOT IN (SELECT doc_id FROM chat_search_docs))"
            )
        except Exception as exc:
            if not is_unusable_error(exc):
                raise
            _turn_off(conn, str(exc))
    return len(doc_ids)
