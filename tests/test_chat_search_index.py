"""The chat search index: schema, extraction, indexing on save, failure isolation, query.

Mission 38 Flight 2 Leg 1 (DD2, DD3, DD3a, DD4, DD7). Erasure lives in
``test_chat_search_erasure.py``.
"""

from __future__ import annotations

import json
import sqlite3

import pytest

from tests._chat_search_fixtures import (
    chat,
    chat_search_skip_reason,
    doc_row,
    fresh_index_state,
    fts_row_count,
    fts_rowids,
    mj,
    msg,
    requires_chat_search,
)
from tests._schema_template import connect_template_db
from the_one.db import _chat_search
from the_one.db.codec import decode_messages, messages_to_ui_events
from the_one.db.models import ChatSession
from the_one.db.repositories import ChatSessionRepository
from the_one.llm.base import Role

pytestmark = requires_chat_search


@pytest.fixture
async def conn(tmp_path):
    connection = await connect_template_db(tmp_path / "t.db")
    await fresh_index_state(connection)
    yield connection
    await connection.close()


@pytest.fixture
def repo(conn):
    return ChatSessionRepository(conn)


async def _make(repo, sid, messages, *, updated_at=None, agent="a1", title="t"):
    kwargs = {"updated_at": updated_at} if updated_at else {}
    await repo.create(
        ChatSession(id=sid, agent_name=agent, title=title, messages=messages, **kwargs)
    )


async def _resave(repo, sid, messages):
    await repo.update(ChatSession(id=sid, title="saved", messages=messages))


async def _search_ids(conn, query):
    return [sid for sid, _ in (await _chat_search.search(conn, query)).results]


# --- schema ---------------------------------------------------------------------------------


def test_current_version_is_61():
    from the_one.db.schema import CURRENT_VERSION

    assert CURRENT_VERSION == 64


async def _tables(conn):
    async with conn.execute("SELECT name FROM sqlite_master WHERE type='table'") as cur:
        return {row[0] for row in await cur.fetchall()}


async def test_ensure_index_is_idempotent_and_sets_secure_delete(conn):
    tables = await _tables(conn)
    assert {"chat_search_docs", "chat_search_fts"} <= tables
    async with conn.execute("SELECT v FROM chat_search_fts_config WHERE k='secure-delete'") as cur:
        assert (await cur.fetchone())[0] == 1
    from the_one.db.schema import ensure_schema

    async with conn.execute("SELECT count(*) FROM sqlite_master") as cur:
        before = (await cur.fetchone())[0]
    await ensure_schema(conn)
    await ensure_schema(conn)
    async with conn.execute("SELECT count(*) FROM sqlite_master") as cur:
        assert (await cur.fetchone())[0] == before


async def test_v60_database_gains_docs_table_and_fts_and_keeps_its_chats(tmp_path, monkeypatch):
    from the_one.db.schema import ensure_schema

    conn = await connect_template_db(tmp_path / "v60.db")
    try:
        await conn.execute(
            "INSERT INTO chat_sessions (id, agent_name, title, messages, created_at, updated_at)"
            " VALUES ('c1', 'a', 'T', ?, 'x', 'y')",
            (chat("hello there"),),
        )
        await conn.execute("DROP TABLE chat_search_fts")
        await conn.execute("DROP TABLE chat_search_docs")
        await conn.execute("DELETE FROM schema_version WHERE version >= 61")
        await conn.commit()
        async with conn.execute("SELECT * FROM chat_sessions") as cur:
            before = [tuple(r) for r in await cur.fetchall()]
        _chat_search.reset_state(conn)
        await ensure_schema(conn)
        async with conn.execute("SELECT * FROM chat_sessions") as cur:
            assert [tuple(r) for r in await cur.fetchall()] == before
        async with conn.execute("SELECT count(*) FROM chat_search_docs") as cur:
            assert (await cur.fetchone())[0] == 0
        async with conn.execute("SELECT MAX(version) FROM schema_version") as cur:
            assert (await cur.fetchone())[0] == 64
        async with conn.execute(
            "SELECT v FROM chat_search_fts_config WHERE k='secure-delete'"
        ) as cur:
            assert (await cur.fetchone())[0] == 1
        await ensure_schema(conn)
        async with conn.execute("SELECT * FROM chat_sessions") as cur:
            assert [tuple(r) for r in await cur.fetchall()] == before
    finally:
        await conn.close()


async def test_not_capable_creates_no_fts_and_a_later_capable_run_creates_it(tmp_path, monkeypatch):
    from the_one.db.schema import ensure_schema

    conn = await connect_template_db(tmp_path / "nocap.db")
    try:
        await conn.execute("DROP TABLE chat_search_fts")
        await conn.commit()
        monkeypatch.setattr(_chat_search, "chat_search_capable", lambda: False)
        _chat_search.reset_state(conn)
        await ensure_schema(conn)
        assert "chat_search_fts" not in await _tables(conn)
        assert "chat_search_docs" in await _tables(conn)
        assert not _chat_search.index_available(conn)
        monkeypatch.undo()
        await ensure_schema(conn)
        assert "chat_search_fts" in await _tables(conn)
        assert _chat_search.index_available(conn)
        # A v61 database whose FTS table was dropped gets it back on the next start too.
        await conn.execute("DROP TABLE chat_search_fts")
        await conn.commit()
        await ensure_schema(conn)
        assert "chat_search_fts" in await _tables(conn)
    finally:
        await conn.close()


# --- capability marker ----------------------------------------------------------------------


def test_marker_skip_reason_names_sqlite_3_45_when_not_capable(monkeypatch):
    from tests import _chat_search_fixtures as fx

    assert chat_search_skip_reason() is None
    monkeypatch.setattr(fx, "chat_search_capable", lambda: False)
    reason = fx.chat_search_skip_reason()
    assert reason is not None and "3.45" in reason
    assert fx.requires_chat_search.name == "skipif"
    assert "3.45" in fx.requires_chat_search.kwargs["reason"]


# --- extraction (DD2) -----------------------------------------------------------------------


def _fixture_messages():
    return [
        msg("system", "You are a helpful system prompt"),
        msg("user", "first  question\n\nwith   gaps"),
        msg(
            "assistant",
            "",
            tool_calls=[{"id": "t1", "name": "read", "arguments": {"q": "toolargword"}}],
        ),
        msg(
            "tool",
            "",
            tool_result={"tool_call_id": "t1", "content": "toolresultword", "is_error": False},
        ),
        msg(
            "assistant", "the answer is here", thinking=[{"type": "thinking", "text": "thinkword"}]
        ),
        msg(
            "user",
            [
                {"type": "text", "text": "look at"},
                {"type": "image", "media_type": "image/png", "url": "http://x/y.png"},
                {"type": "text", "text": "this please"},
            ],
        ),
        msg("user", [{"type": "image", "media_type": "image/png", "url": "http://x/z.png"}]),
        msg(
            "user",
            "routine prompt text",
            routine_id="r1",
            routine_name="Daily",
            visibility="operator",
        ),
        msg("user", "approved", proposal_event="approved", proposal_id="p1"),
        msg("assistant", "   "),
        msg("user", ""),
        # M41 F3 DD9: a wake message is model-facing text the transcript does not show.
        msg(
            "user",
            "wakeonlyword returned",
            subagent_wake={"kind": "returned", "handles": ["s1"], "names": ["Scout"]},
        ),
    ]


def test_extract_texts_rules():
    texts = dict(_chat_search.extract_texts(json.dumps(_fixture_messages())))
    assert texts[1] == "first question with gaps"
    assert texts[4] == "the answer is here"
    assert texts[5] == "look at this please"
    assert texts[7] == "routine prompt text"
    assert texts[8] == "approved"
    # Position 11 (the wake message) is skipped, and its position stays taken.
    assert set(texts) == {1, 4, 5, 7, 8}
    blob = " ".join(texts.values())
    for hidden in (
        "toolargword",
        "toolresultword",
        "thinkword",
        "system prompt",
        "image/png",
        "wakeonlyword",
    ):
        assert hidden not in blob


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "not json",
        "{}",
        "null",
        '[1, 2, "x", null]',
        '[{"role": "user"}]',
        '[{"role":"user","content":5}]',
        '[{"role":"assistant","content":null}]',
    ],
)
def test_extract_never_raises_on_bad_shapes(raw):
    assert _chat_search.extract_texts(raw) == []


def test_extract_positions_match_the_transcript():
    """Positions indexed == positions of messages the transcript shows as user/assistant text."""
    payload = json.dumps(_fixture_messages())
    indexed = {p for p, _ in _chat_search.extract_texts(payload)}
    messages = decode_messages(payload)
    shown: set[int] = set()
    for position, message in enumerate(messages):
        events = messages_to_ui_events([message])
        for event in events:
            if event["type"] not in ("user", "assistant"):
                continue
            if "subagent_wake" in event:
                continue  # the one user event the index leaves out (M41 F3 DD9)
            text = event["content"]
            if message.role == Role.USER:
                # content_to_text renders each image as "[image]"; compare any non-image text.
                text = text.replace("[image]", "")
            if text.strip():
                shown.add(position)
    assert indexed == shown


def test_extract_counts_the_array_not_the_texts():
    ex = _chat_search.extract(mj(msg("user", "hello there"), msg("tool", "x")))
    assert ex.count == 2 and ex.texts == [(0, "hello there")]


# --- indexing on save (DD4) -----------------------------------------------------------------


async def test_create_indexes_in_the_same_transaction(conn, repo):
    await _make(repo, "c1", chat("quimbleton ferry schedule", "the ferry leaves at noon"))
    assert await _search_ids(conn, "quimbleton") == ["c1"]
    doc = await doc_row(conn, "c1")
    assert doc is not None and doc[1] == 2
    assert await fts_rowids(conn, doc[0]) == [doc[0] << 20, (doc[0] << 20) | 1]


async def test_update_indexes_and_search_finds_new_text(conn, repo):
    await _make(repo, "c1", chat("alpha beta"))
    await _resave(repo, "c1", chat("alpha beta", "gammadelta epsilon"))
    assert await _search_ids(conn, "gammadelta") == ["c1"]


def _count_inserts(monkeypatch):
    inserted: list[int] = []
    real = _chat_search._insert_rows

    async def counting(conn, doc_id, pairs):
        inserted.append(len(pairs))
        await real(conn, doc_id, pairs)

    monkeypatch.setattr(_chat_search, "_insert_rows", counting)
    return inserted


async def test_append_inserts_only_the_new_messages(conn, repo, monkeypatch):
    await _make(repo, "c1", chat("first message here", "second message here"))
    inserted = _count_inserts(monkeypatch)
    older = json.loads(chat("first message here", "second message here"))
    await _resave(
        repo, "c1", json.dumps(older + [msg("tool", "x"), msg("user", "third message here")])
    )
    assert inserted == [1]
    doc = await doc_row(conn, "c1")
    assert doc[1] == 4
    assert await fts_rowids(conn, doc[0]) == [(doc[0] << 20) | p for p in (0, 1, 3)]
    assert await _search_ids(conn, "third message") == ["c1"]


async def test_trailing_tool_message_is_covered_by_indexed_count(conn, repo, monkeypatch):
    base = json.loads(chat("first message here")) + [msg("tool", "result")]
    await _make(repo, "c1", json.dumps(base))
    inserted = _count_inserts(monkeypatch)
    await _resave(repo, "c1", json.dumps(base + [msg("assistant", "new reply text")]))
    assert inserted == [1]


async def test_edit_shorter_and_no_docs_row_each_do_a_full_index(conn, repo, monkeypatch):
    await _make(repo, "c1", chat("original first", "original second"))
    inserted = _count_inserts(monkeypatch)
    await _resave(repo, "c1", chat("edited first", "original second"))  # an edit
    assert inserted == [2]
    await _resave(repo, "c1", chat("edited first"))  # shorter
    assert inserted == [2, 1]
    await conn.execute("DELETE FROM chat_search_docs")  # no docs row
    await conn.commit()
    await _resave(repo, "c1", chat("edited first", "fresh second"))
    assert inserted == [2, 1, 2]
    # A full index cleared the old range: the replaced text is gone.
    assert await _search_ids(conn, "original") == []
    assert await _search_ids(conn, "fresh second") == ["c1"]


async def test_full_reindex_inserts_into_a_new_range_before_deleting_the_old(
    conn, repo, monkeypatch
):
    # Under FTS5 secure-delete, inserting into a range deleted earlier in the transaction is
    # very slow on a large index; the order (insert new range, then delete old) is the fix.
    await _make(repo, "c1", chat("original first", "original second"))
    old = (await doc_row(conn, "c1"))[0]
    calls: list[tuple[str, int]] = []
    real_insert, real_delete = _chat_search._insert_rows, _chat_search._delete_range

    async def insert(conn_, doc_id, pairs):
        calls.append(("insert", doc_id))
        await real_insert(conn_, doc_id, pairs)

    async def delete(conn_, doc_id):
        calls.append(("delete", doc_id))
        await real_delete(conn_, doc_id)

    monkeypatch.setattr(_chat_search, "_insert_rows", insert)
    monkeypatch.setattr(_chat_search, "_delete_range", delete)
    await _resave(repo, "c1", chat("edited first", "original second"))
    new = (await doc_row(conn, "c1"))[0]
    assert new != old
    assert calls == [("insert", new), ("delete", old)]
    assert await fts_rowids(conn, old) == []
    assert len(await fts_rowids(conn, new)) == 2


async def test_save_with_nothing_indexable_forgets_the_chat(conn, repo, monkeypatch):
    await _make(repo, "c1", chat("zorblax plans", "zorblax replies"))
    doc = await doc_row(conn, "c1")
    await _resave(repo, "c1", mj(msg("system", "reset")))
    assert await doc_row(conn, "c1") is None
    assert await fts_rowids(conn, doc[0]) == []
    inserted = _count_inserts(monkeypatch)
    await _resave(repo, "c1", chat("brand new text"))  # no docs row: the full-index path
    assert inserted == [1]
    assert (await doc_row(conn, "c1"))[0] != doc[0]  # AUTOINCREMENT never reuses an id


async def test_an_all_tool_chat_has_no_docs_row(conn, repo):
    await _make(repo, "c1", mj(msg("tool", "output only")))
    assert await doc_row(conn, "c1") is None


async def test_update_that_changed_no_row_writes_no_index_rows(conn, repo, monkeypatch):
    await _make(repo, "c1", chat("exists here"))
    before = (await doc_row(conn, "c1"), await fts_row_count(conn))
    real_execute = conn.execute

    # The chat vanishes between update()'s existence check and its UPDATE.
    def vanishing(sql, *args, **kwargs):
        if sql.lstrip().startswith("UPDATE chat_sessions SET title"):
            return real_execute("UPDATE chat_sessions SET title = title WHERE id = 'nope'")
        return real_execute(sql, *args, **kwargs)

    monkeypatch.setattr(conn, "execute", vanishing)
    await repo.update(ChatSession(id="c1", title="x", messages=chat("ghost text here")))
    monkeypatch.undo()
    assert (await doc_row(conn, "c1"), await fts_row_count(conn)) == before
    assert await _search_ids(conn, "ghost text") == []


async def test_extraction_runs_before_the_write_lock(conn, repo, monkeypatch):
    from the_one.db import _write_lock

    seen: list[bool] = []
    real = _chat_search.extract

    def watching(raw):
        seen.append(_write_lock._lock.locked())
        return real(raw)

    monkeypatch.setattr(_chat_search, "extract", watching)
    await _make(repo, "c1", chat("some text here"))
    await _resave(repo, "c1", chat("other text here"))
    assert seen == [False, False]


async def test_duplicate_create_indexes_nothing(conn, repo):
    await _make(repo, "c1", chat("first text"))
    with pytest.raises(sqlite3.IntegrityError):
        await _make(repo, "c1", chat("second different text"))
    assert await _search_ids(conn, "different") == []


# --- failure isolation (DD4) ----------------------------------------------------------------


async def test_an_index_error_keeps_the_save_and_drops_the_docs_row(conn, repo, monkeypatch):
    await _make(repo, "c1", chat("kept text", "kept reply"))

    async def boom(conn_, doc_id, pairs):
        raise sqlite3.OperationalError("disk I/O quirk")

    monkeypatch.setattr(_chat_search, "_insert_rows", boom)
    await repo.update(ChatSession(id="c1", title="new title", messages=chat("changed text now")))
    monkeypatch.undo()
    async with conn.execute("SELECT title, messages FROM chat_sessions WHERE id='c1'") as cur:
        row = await cur.fetchone()
    assert row["title"] == "new title" and "changed text now" in row["messages"]
    assert await doc_row(conn, "c1") is None
    assert _chat_search.index_available(conn)  # a per-chat error does not turn the index off
    assert await _search_ids(conn, "kept text") == []  # stale rows can never surface


async def test_an_error_that_ended_the_outer_transaction_is_re_raised(conn, repo, monkeypatch):
    await _make(repo, "c1", chat("kept text"))

    async def ends_transaction(conn_, session_id, ex):
        await conn_.rollback()
        raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr(_chat_search, "_write_index", ends_transaction)
    with pytest.raises(sqlite3.OperationalError, match="full"):
        await repo.update(ChatSession(id="c1", title="lost", messages=chat("never saved")))
    monkeypatch.undo()
    async with conn.execute("SELECT title FROM chat_sessions WHERE id='c1'") as cur:
        assert (await cur.fetchone())["title"] == "t"


@pytest.mark.parametrize(
    "error",
    [
        "no such tokenizer: trigram",
        "invalid fts5 file format (found 5, expected 4 or 5)",
        "no such table: chat_search_fts",
        "database disk image is malformed",
    ],
)
async def test_an_unusable_error_turns_the_index_off_for_the_connection(
    tmp_path, conn, repo, monkeypatch, error
):
    await _make(repo, "c1", chat("first text"))

    async def unusable(conn_, doc_id, pairs):
        raise sqlite3.DatabaseError(error)

    monkeypatch.setattr(_chat_search, "_insert_rows", unusable)
    await _resave(repo, "c1", chat("second text"))
    monkeypatch.undo()
    assert not _chat_search.index_available(conn)
    assert await doc_row(conn, "c1") is None
    # Later saves skip the index and keep deleting the docs row.
    await _make(repo, "c2", chat("third text"))
    assert await doc_row(conn, "c2") is None
    result = await _chat_search.search(conn, "third")
    assert result.available is False and result.results == []
    # Another connection starts on: the off state is per connection.
    other = await connect_template_db(tmp_path / "other.db")
    try:
        assert _chat_search.index_available(other)
    finally:
        await other.close()


async def test_a_non_unusable_error_is_not_classified_unusable():
    assert _chat_search.is_unusable_error(sqlite3.DatabaseError("database disk image is malformed"))
    assert not _chat_search.is_unusable_error(sqlite3.OperationalError("database is locked"))


# --- the query (DD7) ------------------------------------------------------------------------


async def test_literal_phrase_quoting(conn, repo):
    await _make(repo, "c1", chat('he said "hi" NEAR (x) a*b -c col:on end'))
    for q in ('"hi" NEAR', "(x) a*b", "a*b -c", "col:on", '"hi"', "NEAR (x)"):
        assert await _search_ids(conn, q) == ["c1"], q
    assert await _search_ids(conn, "zzz NOT hi") == []


async def test_case_and_accent_folding_substring_and_whitespace(conn, repo):
    await _make(repo, "c1", chat("a café near the zorblax\ndock", "quimbleton\nferry\n\nruns"))
    assert await _search_ids(conn, "CAFE") == ["c1"]
    assert await _search_ids(conn, "cafÉ") == ["c1"]
    assert await _search_ids(conn, "orbla") == ["c1"]
    assert await _search_ids(conn, "quimbleton ferry") == ["c1"]
    assert await _search_ids(conn, "  zorblax   dock ") == ["c1"]


async def test_length_limits(conn, repo):
    await _make(repo, "c1", chat("abcdef"))
    assert (await _chat_search.search(conn, "ab")).results == []
    assert (await _chat_search.search(conn, "ab")).available is True
    assert (await _chat_search.search(conn, "  ab  ")).results == []
    assert await _search_ids(conn, "abc") == ["c1"]
    assert (await _chat_search.search(conn, "x" * 200)).results == []
    with pytest.raises(ValueError, match="200"):
        await _chat_search.search(conn, "x" * 201)


async def test_one_result_per_chat_from_its_highest_matching_position(conn, repo):
    await _make(
        repo,
        "c1",
        mj(
            msg("user", "shared needle early"),
            msg("assistant", "reply without it"),
            msg("user", "shared needle late"),
        ),
    )
    result = await _chat_search.search(conn, "shared needle")
    assert [sid for sid, _ in result.results] == ["c1"]
    assert result.results[0][1] == "shared needle late"


async def test_snippet_rules(conn, repo):
    long_text = ("lorem ipsum " * 40) + "UNIQUEMATCH" + (" dolor sit " * 40)
    await _make(repo, "c1", chat(long_text))
    await _make(repo, "c2", chat("tiny uniquematch text"))
    snippets = dict((await _chat_search.search(conn, "uniquematch")).results)
    for snippet in snippets.values():
        assert "\n" not in snippet and "<" not in snippet and len(snippet) <= 120
    assert "UNIQUEMATCH" in snippets["c1"]
    assert snippets["c1"].startswith("…") and snippets["c1"].endswith("…")
    assert snippets["c2"] == "tiny uniquematch text"
    # Matching text at the start is cut only on the right.
    await _make(repo, "c3", chat("uniquematch " + "tail " * 60))
    s3 = dict((await _chat_search.search(conn, "uniquematch")).results)["c3"]
    assert s3.startswith("uniquematch") and s3.endswith("…") and len(s3) <= 120


async def test_snippet_of_an_accented_match_contains_the_text_as_stored():
    text = "x" * 150 + " café " + "y" * 150
    snippet = _chat_search.make_snippet(text, "CAFE")
    assert "café" in snippet and len(snippet) <= 120


async def test_ordered_by_updated_at_and_capped(conn, repo, monkeypatch):
    await _make(repo, "old", chat("common phrase one"), updated_at="2026-01-01T00:00:00+00:00")
    await _make(repo, "new", chat("common phrase two"), updated_at="2026-03-01T00:00:00+00:00")
    await _make(repo, "mid", chat("common phrase three"), updated_at="2026-02-01T00:00:00+00:00")
    assert await _search_ids(conn, "common phrase") == ["new", "mid", "old"]
    monkeypatch.setattr(_chat_search, "MAX_RESULTS", 2)
    assert await _search_ids(conn, "common phrase") == ["new", "mid"]


async def test_orphan_rows_never_surface(conn, repo):
    await _make(repo, "c1", chat("ghostly text"))
    doc = await doc_row(conn, "c1")
    # A chat row removed behind the repository's back (no forget): the join hides it.
    await conn.execute("DELETE FROM chat_sessions WHERE id='c1'")
    await conn.commit()
    assert await _search_ids(conn, "ghostly") == []
    # A docs row gone but FTS rows left behind: also hidden.
    await _make(repo, "c2", chat("phantom text"))
    await conn.execute("DELETE FROM chat_search_docs WHERE session_id='c2'")
    await conn.commit()
    assert await _search_ids(conn, "phantom") == []
    assert doc is not None


async def test_search_on_a_database_without_the_fts_table_is_unavailable(conn, repo):
    await conn.execute("DROP TABLE chat_search_fts")
    await conn.commit()
    result = await _chat_search.search(conn, "anything")
    assert result.available is False and result.results == []
    assert not _chat_search.index_available(conn)
