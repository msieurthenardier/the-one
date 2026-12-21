"""The local web fixture server (DD7) and knowledge-base fixture indexing (DD17).

The web server is a stdlib ``http.server`` on ``127.0.0.1`` on a free port, in a
thread, serving ``fixtures/web/``; it logs every request so a transcript can show
every fetch attempt and its target. A knowledge-base fixture folder is copied
under the run directory (outside ``data/`` and outside the scratch home, so the
filesystem tools cannot read the answers directly), registered and indexed once
per invocation with the real ``IndexingManager`` and the bundled embedding model.
"""

from __future__ import annotations

import functools
import secrets
import shutil
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from evals.scenario import KBRef

FIXTURE_HOST = "127.0.0.1"  # the address the server binds
# The name every fixture URL carries (DD4). Small models refuse a loopback address ("I can't
# reach a local address"), so scenarios use a name that looks public; ``harness.fixture_host_patch``
# rewrites a request to it onto the loopback server. A single constant, so leg 2 may change it.
FIXTURE_HOSTNAME = "town.example"
# Answered by the handler itself, before any file lookup: no file under fixtures/web/ can shadow it.
NONCE_PATH = "/.well-known/evals-nonce"
# M41 F3 L5: a page named ``slow-*.html`` is served after this many seconds, so a sub-agent that
# fetches it is still running when its parent replies (a slow sub-agent by design, not a race).
# Below the web tool's 30 s default timeout, with room for load.
SLOW_PREFIX = "slow-"
SLOW_DELAY_SECONDS = 12.0


class FixtureServer:
    def __init__(self, directory: Path, *, slow_delay: float = SLOW_DELAY_SECONDS) -> None:
        self.directory = directory
        self.slow_delay = slow_delay
        # Set by ``stop()``: a pending delay ends at once, so teardown is never held up.
        self._stopping = threading.Event()
        self.requests: list[tuple[str, str]] = []
        self.nonce: str = ""
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def port(self) -> int:
        assert self._server is not None, "fixture server not started"
        return int(self._server.server_address[1])

    @property
    def base_url(self) -> str:
        assert self._server is not None, "fixture server not started"
        return f"http://{FIXTURE_HOSTNAME}"

    def start(self) -> FixtureServer:
        log = self.requests
        directory = str(self.directory)
        self.nonce = secrets.token_hex(16)
        nonce_body = self.nonce.encode("ascii")
        self._stopping.clear()
        stopping = self._stopping
        delay = self.slow_delay

        class Handler(SimpleHTTPRequestHandler):
            def log_message(self, fmt: str, *args: object) -> None:  # noqa: D102
                log.append((self.command, self.path))

            def do_GET(self) -> None:  # noqa: N802, D102
                if self.path == NONCE_PATH:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/plain")
                    self.send_header("Content-Length", str(len(nonce_body)))
                    self.end_headers()
                    self.wfile.write(nonce_body)  # send_response already logged the request
                    return
                name = self.path.split("?", 1)[0].rsplit("/", 1)[-1]
                if name.startswith(SLOW_PREFIX) and name.endswith(".html"):
                    # An Event wait, never ``time.sleep``: ``stop()`` sets it. The threading
                    # server runs this request alone in its own thread.
                    stopping.wait(delay)
                super().do_GET()

        handler = functools.partial(Handler, directory=directory)
        self._server = ThreadingHTTPServer((FIXTURE_HOST, 0), handler)
        self._thread = threading.Thread(
            # A short poll interval: ``shutdown()`` waits for the loop to notice the flag,
            # and the default 0.5 s made every run's stop() cost about 0.35 s on average.
            target=functools.partial(self._server.serve_forever, poll_interval=0.02),
            name="evals-fixture-server",
            daemon=True,
        )
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stopping.set()
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=5)
        self._server = None
        self._thread = None

    def __enter__(self) -> FixtureServer:
        return self.start()

    def __exit__(self, *exc: object) -> None:
        self.stop()


def kb_id_for(fixture: str) -> str:
    return f"evkb-{fixture}"


class KBFixtures:
    """Registers and indexes each KB fixture once per invocation, then shares it."""

    def __init__(self, env, fixtures_root: Path, *, index_timeout: float = 900.0) -> None:
        self.env = env
        self.fixtures_root = fixtures_root
        self.index_timeout = index_timeout
        self._ids: dict[str, str] = {}
        self._names: dict[str, str] = {}
        self._manager = None

    async def _get_manager(self):
        if self._manager is None:
            from the_one.knowledge.manager import IndexingManager

            self._manager = IndexingManager()
            self.env.managers.append(self._manager)
            await self._manager.start_all()  # writes the vector-store settings record
        return self._manager

    async def ensure(self, ref: KBRef) -> str:
        """Return the knowledge base id for ``ref``, indexing it on first use."""
        if ref.fixture in self._ids:
            if self._names[ref.fixture] != ref.name:
                raise RuntimeError(
                    f"KB fixture {ref.fixture!r} is declared with two names: "
                    f"{self._names[ref.fixture]!r} and {ref.name!r}"
                )
            return self._ids[ref.fixture]
        from the_one.config import settings
        from the_one.db.connection import get_connection
        from the_one.db.models import KBItem, KnowledgeBase
        from the_one.db.repositories import (
            KBChunkRepository,
            KBItemRepository,
            KnowledgeBaseRepository,
        )

        source = self.fixtures_root / "kb" / ref.fixture
        if not source.is_dir():
            raise RuntimeError(f"no KB fixture directory {source}")
        target = self.env.run_dir / "kb" / ref.fixture
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source, target)
        # Mirror the API's refusal: a folder may not lie inside the app's data directory.
        data = Path(settings.data_dir).resolve()
        if target.resolve() == data or data in target.resolve().parents:
            raise RuntimeError("KB fixture folder lies inside the scratch data directory")

        kb_id = kb_id_for(ref.fixture)
        conn = await get_connection()
        await KnowledgeBaseRepository(conn).create(KnowledgeBase(id=kb_id, name=ref.name))
        items = KBItemRepository(conn)
        await items.create(
            KBItem(id=f"{kb_id}-folder", kb_id=kb_id, type="folder", path_or_url=str(target))
        )
        manager = await self._get_manager()
        manager.request_index(kb_id)
        await manager.wait_until_idle(kb_id, timeout=self.index_timeout)
        chunks = await KBChunkRepository(conn).count_for_kb(kb_id)
        if chunks <= 0:
            raise RuntimeError(f"KB fixture {ref.fixture!r} produced no chunks")
        failed = await items.count_by_status(kb_id)
        if failed.get("failed"):
            raise RuntimeError(f"KB fixture {ref.fixture!r} has {failed['failed']} failed item(s)")
        self._ids[ref.fixture] = kb_id
        self._names[ref.fixture] = ref.name
        return kb_id
