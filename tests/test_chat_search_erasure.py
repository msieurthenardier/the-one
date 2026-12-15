"""A chat that leaves the database leaves the search index, text erased (M38 F2 L1, DD5).

The operator's requirement (2026-12-06): a chat that is deleted, expires (retention sweep), is
purged or reset must leave the index in the same transaction, with its text erased (FTS5
``secure-delete``). One test per delete path, an unusable-index test per path, the physical
byte test with its control, and the guard test that pins every SQL site that removes or
rewrites ``chat_sessions`` rows or their ``messages``.
"""

from __future__ import annotations

import ast
import re
import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient

from tests._api_app import shared_app
from tests._chat_search_fixtures import (
    assert_erased,
    chat,
    doc_row,
    fresh_index_state,
    fts_rowids,
    leftovers,
    mj,
    msg,
    requires_chat_search,
)
from tests._credential_helpers import auth_headers
from tests._schema_template import connect_template_db
from the_one.agent.config import AgentConfig
from the_one.db import _chat_search
from the_one.db.models import ChatSession
from the_one.db.repositories import ChatSessionRepository, SQLiteAgentStore
from the_one.encryption import Encryptor

VICTIM = "vexillary"  # no trigram shared with BYSTANDER
BYSTANDER = "plumbing"
OLD = "2020-01-01T00:00:00+00:00"


@pytest.fixture
async def conn(tmp_path):
    connection = await connect_template_db(tmp_path / "t.db")
    await fresh_index_state(connection)
    yield connection
    await connection.close()


class World:
    def __init__(self, conn, tmp_path):
        self.conn = conn
        self.repo = ChatSessionRepository(conn)
        key = Fernet.generate_key()
        self.store = SQLiteAgentStore(conn, Encryptor(key, key_path=tmp_path / "k.key"))
        self.victim_doc: int = 0

    async def build(self):
        await self.store.save(AgentConfig(name="ag-v"))
        await self.store.save(AgentConfig(name="ag-b"))
        await self.repo.create(
            ChatSession(
                id="victim",
                agent_name="ag-v",
                messages=chat(f"tell me about {VICTIM}", f"{VICTIM} is a word"),
                updated_at=OLD,
            )
        )
        await self.repo.create(
            ChatSession(id="bystander", agent_name="ag-b", messages=chat(f"{BYSTANDER} here"))
        )
        doc = await doc_row(self.conn, "victim")
        assert doc is not None
        self.victim_doc = doc[0]
        assert [sid for sid, _ in (await _chat_search.search(self.conn, VICTIM)).results] == [
            "victim"
        ]
        # Sortie 29 DD9: each chat holds a stored image row (no message names it).
        for sid in ("victim", "bystander"):
            await self.conn.execute(
                "INSERT INTO chat_images VALUES (?, ?, 'image/png', 1, 1, x'00', ?)",
                (f"img_{sid}", sid, OLD),
            )
        await self.conn.commit()

    async def assert_images(self):
        async with self.conn.execute("SELECT session_id FROM chat_images") as cur:
            assert [r[0] for r in await cur.fetchall()] == ["bystander"]
        async with self.conn.execute(
            "SELECT count(*) FROM chat_images"
            " WHERE session_id NOT IN (SELECT id FROM chat_sessions)"
        ) as cur:
            assert (await cur.fetchone())[0] == 0

    async def assert_victim_erased_bystander_kept(self):
        await self.assert_images()
        assert_erased(await leftovers(self.conn, "victim", self.victim_doc, VICTIM))
        by_doc = await doc_row(self.conn, "bystander")
        assert by_doc is not None and await fts_rowids(self.conn, by_doc[0])
        found = await _chat_search.search(self.conn, BYSTANDER)
        assert [sid for sid, _ in found.results] == ["bystander"]
        assert await self.route_ids(VICTIM) == []
        assert await self.route_ids(BYSTANDER) == ["bystander"]

    async def put(self, body: dict):
        """``PUT /api/chat/sessions/victim`` (a rewrite through ``update``, sortie 29)."""
        with patch("the_one.interfaces.web.api.get_connection", return_value=self.conn):
            async with AsyncClient(
                transport=ASGITransport(app=shared_app()),
                base_url="http://test",
                headers=auth_headers(),
            ) as client:
                r = await client.put("/api/chat/sessions/victim", json=body)
        assert r.status_code == 200, r.text

    async def route_ids(self, word: str) -> list[str]:
        """Chat ids ``GET /api/chat/search`` returns for *word* (M38 F2 L2)."""
        with patch("the_one.interfaces.web.api.get_connection", return_value=self.conn):
            async with AsyncClient(
                transport=ASGITransport(app=shared_app()),
                base_url="http://test",
                headers=auth_headers(),
            ) as client:
                r = await client.get("/api/chat/search", params={"q": word})
        assert r.status_code == 200, r.text
        return [hit["id"] for hit in r.json()["results"]]


async def _delete(w):
    await w.repo.delete("victim")


async def _delete_all(w):
    assert await w.repo.delete_all_for_agent("ag-v") == 1


async def _delete_older(w):
    assert await w.repo.delete_older_than("ag-v", "2021-01-01T00:00:00+00:00") == ["victim"]


async def _purge(w):
    await w.repo.purge_messages("victim")


async def _reset(w):
    await w.repo.update(ChatSession(id="victim", title="t", messages=mj(msg("system", "fresh"))))


async def _put(w):
    await w.put({"messages": mj(msg("system", "fresh"))})


async def _delete_agent(w):
    assert await w.store.delete("ag-v") == ["victim"]


async def _sweep(w):
    from the_one.retention import run_purge_sweep

    assert "victim" in (await run_purge_sweep(w.conn))["ids"]


# name -> (action, the victim chat row survives the path)
PATHS = {
    "delete": (_delete, False),
    "delete_all_for_agent": (_delete_all, False),
    "delete_older_than": (_delete_older, False),
    "purge_messages": (_purge, True),
    "reset_through_update": (_reset, True),
    "put_rewrite": (_put, True),
    "agent_delete": (_delete_agent, False),
    "retention_sweep": (_sweep, False),
}


@requires_chat_search
@pytest.mark.parametrize("path", PATHS)
async def test_every_path_erases_the_chats_index_rows(conn, tmp_path, path):
    action, survives = PATHS[path]
    w = World(conn, tmp_path)
    await w.build()
    await action(w)
    await w.assert_victim_erased_bystander_kept()
    async with conn.execute("SELECT count(*) FROM chat_sessions WHERE id='victim'") as cur:
        assert (await cur.fetchone())[0] == (1 if survives else 0)


@requires_chat_search
@pytest.mark.parametrize("mode", ["turned_off", "table_missing"])
@pytest.mark.parametrize("path", PATHS)
async def test_an_unusable_index_never_blocks_a_delete(conn, tmp_path, path, mode):
    action, survives = PATHS[path]
    w = World(conn, tmp_path)
    await w.build()
    if mode == "turned_off":
        _chat_search._turn_off(conn, "test")
    else:
        await conn.execute("DROP TABLE chat_search_fts")
        await conn.commit()
    await action(w)
    assert await doc_row(conn, "victim") is None
    async with conn.execute("SELECT count(*) FROM chat_sessions WHERE id='victim'") as cur:
        assert (await cur.fetchone())[0] == (1 if survives else 0)
    # The other chat's docs row is not collateral of a delete; only an off-state save clears it.
    assert await doc_row(conn, "bystander") is not None


@requires_chat_search
async def test_a_failure_that_is_not_unusable_fails_the_delete(conn, tmp_path, monkeypatch):
    w = World(conn, tmp_path)
    await w.build()
    real = _chat_search._delete_range

    async def failing(conn_, doc_id):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(_chat_search, "_delete_range", failing)
    with pytest.raises(sqlite3.OperationalError):
        await w.repo.delete("victim")
    monkeypatch.setattr(_chat_search, "_delete_range", real)
    # Nothing was half-done: the chat and its index rows are all still there.
    assert await doc_row(conn, "victim") is not None
    async with conn.execute("SELECT count(*) FROM chat_sessions WHERE id='victim'") as cur:
        assert (await cur.fetchone())[0] == 1
    assert await fts_rowids(conn, w.victim_doc)


@requires_chat_search
async def test_a_failed_reindex_erases_the_chats_old_rows_in_the_same_transaction(
    conn, tmp_path, monkeypatch
):
    """A non-unusable error during a full re-index rolls the savepoint back and drops the docs
    row; the chat's old FTS rows must go in that same transaction, not wait for the sweep."""
    w = World(conn, tmp_path)
    await w.build()

    async def failing(conn_, doc_id, pairs):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(_chat_search, "_insert_rows", failing)
    row = await w.repo.get("victim")
    # A rewrite (not an append): the victim's text is replaced by other text.
    await w.repo.update(row.model_copy(update={"messages": chat("something else entirely")}))
    monkeypatch.undo()
    assert_erased(await leftovers(conn, "victim", w.victim_doc, VICTIM))
    # The bystander's index is untouched.
    by_doc = await doc_row(conn, "bystander")
    assert by_doc is not None and await fts_rowids(conn, by_doc[0])


# --- physical erasure -----------------------------------------------------------------------

_TARGET = "xqzjkw"  # every trigram starts with a letter no other term in the corpus starts with
_FILLER = [
    "the cat and the hat sat on a mat",
    "a man and a cat had a hat and a mat to eat",
    "the dad and the mom ate the ham on the mat",
]


def _physical_db(path: Path, *, secure_delete: bool) -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.execute("PRAGMA secure_delete=ON")
    db.execute("CREATE VIRTUAL TABLE t USING fts5(text, tokenize='trigram remove_diacritics 1')")
    if secure_delete:
        db.execute("INSERT INTO t(t, rank) VALUES('secure-delete', 1)")
    db.execute("INSERT INTO t(rowid, text) VALUES (1, ?)", (f"the cat saw {_TARGET} at a mat",))
    for i, text in enumerate(_FILLER, start=2):
        db.execute("INSERT INTO t(rowid, text) VALUES (?, ?)", (i, text))
    db.commit()
    return db


def _present(db: sqlite3.Connection) -> list[str]:
    blob = b"".join(bytes(r[0]) for r in db.execute("SELECT block FROM t_data"))
    return [g for g in (_TARGET[i : i + 3] for i in range(len(_TARGET) - 2)) if g.encode() in blob]


def _delete_target(db: sqlite3.Connection) -> None:
    db.execute("DELETE FROM t WHERE rowid = 1")
    db.commit()


@requires_chat_search
def test_secure_delete_erases_the_trigrams_from_the_index_bytes(tmp_path):
    grams = [_TARGET[i : i + 3] for i in range(len(_TARGET) - 2)]
    # Control: without secure-delete the deleted row's trigrams stay in the segments. If this
    # control cannot find them the byte check is vacuous, so the test is invalid (it fails).
    control = _physical_db(tmp_path / "control.db", secure_delete=False)
    assert _present(control) == grams, "invalid test: the byte check cannot see the trigrams"
    _delete_target(control)
    assert _present(control) == grams, "invalid control: a plain delete should leave them"
    control.close()
    # The real configuration.
    db = _physical_db(tmp_path / "real.db", secure_delete=True)
    assert _present(db) == grams
    _delete_target(db)
    assert _present(db) == [], "trigrams of the deleted row are still in the index"
    db.close()


@requires_chat_search
async def test_the_real_index_loses_the_trigrams_of_a_deleted_chat(conn, tmp_path):
    """The same byte check on the project's table: the chat's trigrams are in, then out."""
    w = World(conn, tmp_path)
    await w.build()

    async def present():
        async with conn.execute("SELECT block FROM chat_search_fts_data") as cur:
            blob = b"".join(bytes(r[0]) for r in await cur.fetchall())
        return [
            g for g in (VICTIM[i : i + 3] for i in range(len(VICTIM) - 2)) if g.encode() in blob
        ]

    # Compression can hide some trigrams, so require that at least one is visible before.
    assert await present()
    await w.repo.delete("victim")
    assert await present() == []


# --- the guard test -------------------------------------------------------------------------

PACKAGE = Path(__file__).resolve().parent.parent / "the_one"

_REMOVES = (
    re.compile(r"DELETE\s+FROM\s+chat_sessions\b", re.I),
    re.compile(r"(INSERT\s+OR\s+REPLACE\s+INTO|REPLACE\s+INTO)\s+chat_sessions\b", re.I),
    re.compile(r"DROP\s+TABLE\s+(IF\s+EXISTS\s+)?chat_sessions\b", re.I),
    # An agent row's delete cascades to its chats through the foreign key.
    re.compile(r"DELETE\s+FROM\s+agents\b", re.I),
    # Sortie 29: the stored tool images (writes only; CREATE TABLE is the v63 migration).
    re.compile(r"DELETE\s+FROM\s+chat_images\b", re.I),
    re.compile(r"(INSERT\s+(OR\s+\w+\s+)?INTO|REPLACE\s+INTO)\s+chat_images\b", re.I),
    re.compile(r"UPDATE\s+chat_images\b", re.I),
)
_UPDATE_SET = re.compile(r"UPDATE\s+chat_sessions\s+SET\b(?P<set>.*?)(\bWHERE\b|$)", re.I | re.S)
_UPSERT = re.compile(r"ON\s+CONFLICT\b.*?DO\s+UPDATE\s+SET\b.*?\bmessages\s*=", re.I | re.S)
_MESSAGES_ASSIGN = re.compile(r"\bmessages\s*=", re.I)


def _matches(sql: str) -> list[str]:
    kinds = [p.pattern.split("\\s")[0] for p in _REMOVES if p.search(sql)]
    for m in _UPDATE_SET.finditer(sql):
        if _MESSAGES_ASSIGN.search(m.group("set")):
            kinds.append("UPDATE messages")
    if "chat_sessions" in sql and _UPSERT.search(sql):
        kinds.append("UPSERT messages")
    return kinds


def _string_of(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
    return None


def scan_sites(source: str) -> list[tuple[str, str]]:
    """``(enclosing function qualname or '<module>', kind)`` for every matching string."""
    tree = ast.parse(source)
    sites: list[tuple[str, str]] = []

    def walk(node: ast.AST, scope: list[str], in_fn: bool) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                walk(child, [*scope, child.name], in_fn)
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                walk(child, [*scope, child.name], True)
            else:
                text = _string_of(child)
                if text is not None:
                    where = ".".join(scope) if in_fn else "<module>"
                    sites.extend((where, kind) for kind in _matches(text))
                else:  # a matched string's own parts are not scanned again
                    walk(child, scope, in_fn)

    walk(tree, [], False)
    return sites


ALLOWED_RUNTIME = {
    "db/repositories.py": {
        "SQLiteAgentStore.delete",
        "ChatSessionRepository.update",
        "ChatSessionRepository.delete",
        "ChatSessionRepository.purge_messages",
    },
    # The bulk paths (delete_all_for_agent, delete_older_than, and the chats of an agent delete)
    # delete in chunks of whole chats here; every chunk forgets each chat before deleting it.
    "db/_chat_chunks.py": {"_delete_one"},
    # The stored tool images (sortie 29): the save's insert and the batched deletes.
    "db/_chat_images.py": {"insert", "_delete_batches"},
    # Pre-index migrations: the table rebuilds' strings and the v53/v57 deletes.
    "db/schema.py": {"<module>", "ensure_schema"},
}
# schema.py's matching sites, pinned: a new one there fails until it is reviewed.
# two DROP TABLE strings, v53 (two deletes), v57 (one delete) and the `DELETE FROM agents` of
# the default-agent migration (an agent delete cascades to chats; pre-index, so no rows to erase)
SCHEMA_SITE_COUNT = 6


def _all_sites() -> dict[str, list[tuple[str, str]]]:
    found: dict[str, list[tuple[str, str]]] = {}
    for path in sorted(PACKAGE.rglob("*.py")):
        sites = scan_sites(path.read_text(encoding="utf-8"))
        if sites:
            found[path.relative_to(PACKAGE).as_posix()] = sites
    return found


def _violations(found: dict[str, list[tuple[str, str]]]) -> list[str]:
    bad = []
    for rel, sites in found.items():
        for where, kind in sites:
            if where not in ALLOWED_RUNTIME.get(rel, set()):
                bad.append(f"{rel}: {where} ({kind})")
    return bad


def test_every_sql_that_removes_or_rewrites_chats_is_a_known_path():
    found = _all_sites()
    assert _violations(found) == [], (
        "a new SQL path removes or rewrites chat_sessions rows or messages: it must call "
        "_chat_search.forget_chats (or index_chat) in the same transaction, have an erasure "
        "test in test_chat_search_erasure.py, and join ALLOWED_RUNTIME"
    )
    assert len(found["db/schema.py"]) == SCHEMA_SITE_COUNT, found["db/schema.py"]
    # Each allowed runtime entry names a real function that really has a matching site.
    for rel, names in ALLOWED_RUNTIME.items():
        present = {where for where, _ in found.get(rel, [])}
        if (
            rel == "db/schema.py"
        ):  # pre-index migration strings; `<module>` is allowed, unused today
            assert present <= names, (rel, present - names)
        else:
            assert names == present, (rel, names ^ present)


def test_the_guard_scan_can_fail():
    """A synthetic new path in a fixture string is caught (the scan is not vacuous)."""
    synthetic = """
class Evil:
    async def sneaky(self, conn):
        await conn.execute("DELETE FROM chat_sessions WHERE id = ?", ("x",))
        await conn.execute("UPDATE chat_sessions SET title=?, messages = ? WHERE id=?", ())
        await conn.execute("INSERT OR REPLACE INTO chat_sessions (id) VALUES ('x')")
        await conn.execute(
            "INSERT INTO chat_sessions (id, messages) VALUES (?, ?) "
            "ON CONFLICT(id) DO UPDATE SET messages = excluded.messages"
        )
        await conn.execute(f"DELETE FROM chat_sessions WHERE id IN ({1})")
        await conn.execute("DELETE FROM agents WHERE name = ?", ("x",))

LATER = "DROP TABLE chat_sessions"
"""
    sites = scan_sites(synthetic)
    assert {where for where, _ in sites} == {"Evil.sneaky", "<module>"}
    assert len([s for s in sites if s[0] == "Evil.sneaky"]) == 6
    assert _violations({"db/other.py": sites})
    agent_only = scan_sites('def f(c):\n c.execute("DELETE FROM agents WHERE name=?")\n')
    assert agent_only == [("f", "DELETE")]
    assert _violations({"db/other.py": agent_only})
    # And what it must not flag: updates that leave messages alone, other tables.
    quiet = scan_sites(
        'def f(c):\n c.execute("UPDATE chat_sessions SET title=?, read_seq=1 WHERE id=?")\n'
        ' c.execute("DELETE FROM chat_sessions_new")\n'
    )
    assert quiet == []
