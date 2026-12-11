# the-one — local dev convenience targets.
#
# Why this file exists: the-one runs host-native via `the-one serve`
# (console script → `uvicorn.run(app, settings.host, settings.port)`).
# `make up` launches it in the background against the repo venv; `make
# restart` is how source edits take effect (the `serve` entry has no
# `--reload`). Tests spawn their own uvicorn subprocess via the conftest
# fixtures; that path is independent of the `make up` server.

.DEFAULT_GOAL := help

# ── Host interpreter ──────────────────────────────────────────────────
# Prefer the repo venv when present; fall back to bare python3.
# Override on the command line: make test PY=python3.12
PY := $(shell [ -x .venv/bin/python ] && echo .venv/bin/python || echo python3)

# ── Port + pidfile scheme (M17 F2 L3) ─────────────────────────────────
# Every make-managed instance is keyed by THE_ONE_PORT (exported so the
# app subprocess binds it). The pidfile/logfile default to port-suffixed
# names so two make-managed instances (e.g. a mission dev instance on
# 8485 next to the default 8484) can never kill or verify each other:
# `make restart THE_ONE_PORT=8485` only ever touches the pid recorded in
# `.the-one.8485.pid`.
#
# MIGRATION: instances started before this change wrote `.the-one.pid`
# (no port suffix). Stop them once with
# `THE_ONE_PIDFILE=.the-one.pid make down` (or kill the recorded pid)
# before managing the same port under the new scheme.
#
# Note: THE_ONE_PORT is exported to recipe subprocesses, so it overrides
# a `THE_ONE_PORT` line in `.env` for make-managed runs (env beats .env
# in pydantic-settings). This makes `make up`/`verify-serving` agree on
# the port by construction.
THE_ONE_PORT ?= 8484
export THE_ONE_PORT

# Static JS root verify-serving derives its admin sub-module list from
# (squawk 0193/0198: a literal list went stale when files moved).
ADMIN_JS_ROOT := the_one/interfaces/web/static/js/areas

THE_ONE_PIDFILE ?= .the-one.$(THE_ONE_PORT).pid
THE_ONE_LOGFILE ?= .the-one.$(THE_ONE_PORT).log

# ── App lifecycle (host-native) ───────────────────────────────────────

.PHONY: up
up: ## Start the-one host-native in the background (PID + log file)
	@if [ -f $(THE_ONE_PIDFILE) ] && kill -0 $$(cat $(THE_ONE_PIDFILE)) 2>/dev/null; then \
		echo "already running (pid $$(cat $(THE_ONE_PIDFILE)))"; exit 0; \
	fi
	@nohup $(PY) -m the_one.main serve >$(THE_ONE_LOGFILE) 2>&1 & echo $$! >$(THE_ONE_PIDFILE)
	@echo "started the-one (pid $$(cat $(THE_ONE_PIDFILE))) — log: $(THE_ONE_LOGFILE)"
	@$(MAKE) --no-print-directory verify-serving

.PHONY: down
down: ## Stop the-one (by PID; waits for exit so restart can't race the dying server)
	@# Wait for actual exit (M17 F2 L3): a graceful uvicorn shutdown keeps the
	@# port bound while draining open connections. Without the wait, `make
	@# restart`'s `up` races the dying server — verify-serving then gets its
	@# first 200s from the OLD process and fails mid-drain.
	@if [ -f $(THE_ONE_PIDFILE) ] && kill -0 $$(cat $(THE_ONE_PIDFILE)) 2>/dev/null; then \
		pid=$$(cat $(THE_ONE_PIDFILE)); \
		kill $$pid; \
		for i in $$(seq 1 15); do \
			kill -0 $$pid 2>/dev/null || break; \
			sleep 1; \
		done; \
		if kill -0 $$pid 2>/dev/null; then \
			echo "✗ pid $$pid still alive 15s after SIGTERM — leaving $(THE_ONE_PIDFILE) in place"; exit 1; \
		fi; \
		echo "stopped the-one (pid $$pid)"; \
	else \
		echo "not running (no live pid in $(THE_ONE_PIDFILE))"; \
	fi
	@rm -f $(THE_ONE_PIDFILE)

.PHONY: restart
restart: ## Restart host-native (picks up source edits — `serve` has no --reload)
	@$(MAKE) --no-print-directory down
	@$(MAKE) --no-print-directory up

.PHONY: logs
logs: ## Follow the host log file
	@tail -f $(THE_ONE_LOGFILE)

# Internal target: install Playwright Chromium and WebKit into the host Playwright
# cache (idempotent — ``playwright install`` is a no-op when already present).
# Run ``make _ensure-playwright`` before browser/pixel targets. WebKit backs the
# engine-parametrized ``App.ui`` contract tests only (M25 F1).
# Note: ``playwright install-deps chromium webkit`` requires sudo on some hosts — if
# browser tests fail with missing shared-library errors, run that command once
# manually as a host-setup prerequisite. Without sudo, WebKit's missing libraries
# can be unpacked into userland with ``bash scripts/setup-webkit-userland.sh``;
# otherwise the WebKit params skip (unless THE_ONE_REQUIRE_WEBKIT=1).
.PHONY: _ensure-playwright
_ensure-playwright:
	$(PY) -m playwright install chromium webkit

.PHONY: reset-db
reset-db: ## Wipe the host data dir + restart (DESTRUCTIVE — requires CONFIRM=1)
	@if [ "$(CONFIRM)" != "1" ]; then \
		echo "✗ Refusing to wipe the data dir without CONFIRM=1"; \
		echo ""; \
		echo "  This will DELETE everything in the host data dir (settings.data_dir):"; \
		echo "    • SQLite DB (providers, agents, chat sessions, KBs, MCP sources)"; \
		echo "    • Encryption key (any backed-up encrypted API keys become unreadable)"; \
		echo "    • Knowledge base files"; \
		echo ""; \
		echo "  Re-run with: make reset-db CONFIRM=1"; \
		exit 1; \
	fi
	@$(MAKE) --no-print-directory down
	@dd=$$($(PY) -c "from the_one.config import settings; print(settings.data_dir)"); \
		echo "wiping $$dd"; rm -rf "$$dd"
	@$(MAKE) --no-print-directory up

# ── Verification ───────────────────────────────────────────────────────

.PHONY: verify-serving
verify-serving: ## Sanity-check that the host-native app serves the current source AND owns its port
	@# Credential setup (Mission 20 Flight 1 Leg 5, DD6/DD11): the gate now
	@# requires an Authorization header on /api/info AND on every one of the
	@# static-asset paths below. The credential MUST NOT be passed as a
	@# curl `-H "Authorization: Bearer ..."` ARGUMENT: on Linux, /proc/<pid>/
	@# cmdline is world-readable, so a bare `-H` would publish the credential
	@# to every local account for the lifetime of each curl
	@# processes this target spawns — defeating, inside the verification
	@# target itself, the exact protection this mission adds. Instead we
	@# write a curl `--config` file (one `header = "..."` line) with an
	@# explicit 0600 mode: curl reads the header from that file's fd, so the
	@# credential never appears in argv/cmdline at all. (The alternative the
	@# leg spec allows — an exported shell variable referenced inside a `-H`
	@# string — is only owner-readable via /proc/<pid>/environ, not
	@# world-readable like cmdline; --config is strictly safer still since it
	@# never touches process environ or argv, so we use it.) Read-only lookup
	@# (not get_credential()'s create-on-first-use) so a missing credential
	@# fails fast with a clear message instead of an opaque 401 loop.
	@echo "Resolving local API credential ..."
	@if ! cred=$$($(PY) -c "import sys; from the_one.api_credential import lookup_credential; c = lookup_credential(); sys.exit(1) if c is None else print(c.encode())" 2>/dev/null); then \
		echo "  ✗ no local API credential found — run '$(PY) -m the_one.main rotate-api-credential' (or 'the-one rotate-api-credential') first, then retry"; \
		exit 1; \
	fi; \
	cfgfile=$$(mktemp); \
	trap 'rm -f "$$cfgfile"' EXIT; \
	chmod 600 "$$cfgfile"; \
	printf 'header = "Authorization: Bearer %s"\n' "$$cred" > "$$cfgfile"; \
	echo "Waiting for http://localhost:$(THE_ONE_PORT)/api/info to come up (max 30s) ..."; \
	for i in $$(seq 1 30); do \
		if curl -fsS --config "$$cfgfile" http://localhost:$(THE_ONE_PORT)/api/info >/dev/null 2>&1; then \
			echo "  ✓ /api/info OK (after $${i}s)"; break; \
		fi; \
		if [ "$$i" = "30" ]; then \
			echo "  ✗ /api/info did not respond within 30s — check 'make logs'"; exit 1; \
		fi; \
		sleep 1; \
	done; \
	echo "Verifying admin sub-modules served ..."; \
	for f in admin.js $$(cd $(ADMIN_JS_ROOT) && find admin -name '*.js' | LC_ALL=C sort); do \
		code=$$(curl -s --config "$$cfgfile" -o /dev/null -w "%{http_code}" http://localhost:$(THE_ONE_PORT)/static/js/areas/$$f); \
		if [ "$$code" = "200" ]; then echo "  ✓ $$f served (200)"; \
		else echo "  ✗ $$f returned $$code — not serving; check 'make logs' / 'make restart'" && exit 1; fi; \
	done
	@# Ownership check (M17 F2 L3): 200s alone are NOT proof the make-managed
	@# instance answered — a foreign server squatting the port serves its own
	@# (possibly stale) build while ours died with "address already in use"
	@# (the M17 F2 L1 anomaly). Assert the pid LISTENING on the port equals
	@# the pid this Makefile recorded. Unresolvable pids fail loudly too: a
	@# Windows-side process forwarded onto a WSL2 localhost port is invisible
	@# to ss/lsof here — exactly the foreign-server case.
	@echo "Verifying port $(THE_ONE_PORT) ownership ..."
	@pidfile_pid=$$(cat $(THE_ONE_PIDFILE) 2>/dev/null); \
	if [ -z "$$pidfile_pid" ]; then \
		echo "  ✗ no pid recorded in $(THE_ONE_PIDFILE) — cannot attribute the 200s above to a make-managed instance"; exit 1; \
	fi; \
	listen_pid=""; \
	if command -v ss >/dev/null 2>&1; then \
		listen_pid=$$(ss -tlnpH "sport = :$(THE_ONE_PORT)" 2>/dev/null | grep -oE 'pid=[0-9]+' | head -1 | cut -d= -f2); \
	fi; \
	if [ -z "$$listen_pid" ] && command -v lsof >/dev/null 2>&1; then \
		listen_pid=$$(lsof -t -iTCP:$(THE_ONE_PORT) -sTCP:LISTEN 2>/dev/null | head -1); \
	fi; \
	if [ -z "$$listen_pid" ]; then \
		echo "  ✗ could not resolve the pid listening on port $(THE_ONE_PORT) (ss/lsof found no owner —"; \
		echo "    the listener may be a foreign/Windows-side process). Refusing to pass."; exit 1; \
	fi; \
	if [ "$$listen_pid" != "$$pidfile_pid" ]; then \
		echo "  ✗ port $(THE_ONE_PORT) is owned by pid $$listen_pid, but $(THE_ONE_PIDFILE) records pid $$pidfile_pid —"; \
		echo "    a FOREIGN server answered the checks above. Stop pid $$listen_pid or change THE_ONE_PORT."; exit 1; \
	fi; \
	echo "  ✓ port $(THE_ONE_PORT) owned by pid $$pidfile_pid (matches $(THE_ONE_PIDFILE))"

# ── Brand assets ──────────────────────────────────────────────────────

.PHONY: brand-assets
brand-assets: ## Derive favicon + topbar icon PNGs from source mascot via Pillow
	$(PY) scripts/derive_brand_assets.py

.PHONY: refresh-model-catalog
refresh-model-catalog: ## Regenerate the bundled model-catalog seed from models.dev
	$(PY) scripts/refresh_model_catalog.py

# Downloads ~130 MB from the Hugging Face hub and rewrites a ~62 MiB TRACKED
# binary. Only run this when the upstream model or the target dtype changes —
# a needless re-run writes another copy of the weights into git history.
.PHONY: refresh-embedding-model
refresh-embedding-model: ## Regenerate the bundled float16 potion-retrieval-32M weights
	$(PY) scripts/refresh_embedding_model.py

# Small smoke size (AC-1) — the full DD-4 cell comparison at 1M/3M is a
# manual, foreground, long-running invocation; see the flight log's "Store
# Benchmark" section for those commands.
.PHONY: bench-vector-store
bench-vector-store: ## Benchmark the two DD-9 usearch vector-store cells (smoke size)
	$(PY) scripts/bench_vector_store.py --corpus synthetic --n 20000 --queries 50

# ── Tests ──────────────────────────────────────────────────────────────
# All test targets run host-native via the repo .venv (see PY variable above).

.PHONY: test
test: ## Run the default tests host-native (the unit tier under pyproject addopts; browser, live and pixel are deselected)
	PYTHON=$(PY) bash scripts/run-tests.sh tests/ -v --tb=short

.PHONY: test-unit
UNIT_WORKERS ?= 4
# Per-test timeout in seconds (pytest-timeout): a hung test fails with its stack instead of
# running to the whole-tier watchdog (squawk 0435). Override: make test-unit UNIT_TEST_TIMEOUT=300
UNIT_TEST_TIMEOUT ?= 120

# Browser engines (M39 F4 DD1; see CLAUDE.md "Testing"). A plain Make variable, NOT exported:
# only the browser recipes below hand it to their runner, so `make test-unit` never sees it
# (tests/test_run_tests_lanes.py strips it anyway). The local gates run Chromium only; `make
# gate-release` (and, for now, `make gate-full`, DD10) overrides it on the command line with both. A caller's own `THE_ONE_TEST_ENGINES`
# in the shell beats this default (and `make gate` still runs both engines when the selector asks).
THE_ONE_TEST_ENGINES ?= chromium
# A pool-on, Chromium-only --parallel junit directory for `make test-map` to take per-file
# durations from (M39 F4 DD7); empty records the map's own timings.
TEST_MAP_DURATIONS ?=

test-unit: ## Run unit tests only host-native, in parallel (UNIT_WORKERS=0 for serial; excludes browser, live, pixel, requires_bwrap)
	# Keep this -m in sync with pyproject.toml addopts' default-deselect set.
	# pytest-xdist: -n $(UNIT_WORKERS) workers, each with its own THE_ONE_DATA_DIR (tests/conftest.py).
	PYTHON=$(PY) bash scripts/run-tests.sh tests/ -m 'not browser and not live and not pixel and not requires_bwrap' -n $(UNIT_WORKERS) --dist load --timeout $(UNIT_TEST_TIMEOUT) -v --tb=short

.PHONY: eval
eval: ## Prompt evals (local only, never in CI): make eval ARGS="run --help"
	$(PY) -m evals $(ARGS)

.PHONY: test-browser
test-browser: ## Run all browser lanes 3 at a time, Chromium only unless THE_ONE_TEST_ENGINES says otherwise (run-tests.sh --parallel 3)
	@$(MAKE) --no-print-directory _ensure-playwright
	PYTHON=$(PY) THE_ONE_TEST_ENGINES=$(THE_ONE_TEST_ENGINES) bash scripts/run-tests.sh --parallel 3 --tb=short

.PHONY: test-map
test-map: ## Record which code each browser test file runs into the local test map, Chromium only (refuses a changed the_one/; about an hour; TEST_MAP_DURATIONS=<junit dir> for per-file durations)
	@$(MAKE) --no-print-directory _ensure-playwright
	PYTHON=$(PY) THE_ONE_TEST_ENGINES=$(THE_ONE_TEST_ENGINES) $(PY) -m scripts.test_map record $(if $(TEST_MAP_DURATIONS),--durations-from $(TEST_MAP_DURATIONS))

.PHONY: test-map-per-test
test-map-per-test: ## Record per-test usage of every test that can spawn a server into per-test.json.gz, Chromium only (refuses a changed the_one/; about an hour; the map itself is untouched)
	@$(MAKE) --no-print-directory _ensure-playwright
	PYTHON=$(PY) THE_ONE_TEST_ENGINES=$(THE_ONE_TEST_ENGINES) $(PY) -m scripts.test_map record --per-test

.PHONY: gate
GATE_SELECT_ARGS ?=
# QUERY='...' reaches the gate byte for byte: make expands a command-line QUERY in its own
# export, so the raw text is copied to GATE_QUERY and the recipe sets QUERY from it inline.
GATE_QUERY := $(value QUERY)
export GATE_QUERY
gate: ## Standard gate, Chromium only unless the selector asks for both: unit tests in full, then at most 100 browser tests (floors, the change's edited tests, the code it touches, 30 slots reserved for the query); QUERY='...' describes the change; a FULL change says to run gate-full before merge
	$(MAKE) test-unit
	@$(MAKE) --no-print-directory _ensure-playwright
	PYTHON=$(PY) THE_ONE_TEST_ENGINES=$(THE_ONE_TEST_ENGINES) GATE_SELECT_ARGS="$(GATE_SELECT_ARGS)" QUERY="$$GATE_QUERY" bash scripts/standard_gate.sh

.PHONY: gate-full
gate-full: ## Full gate, both engines for now: unit tests, then every browser lane in Chromium and WebKit, 3 at a time (Chromium only once CI's browser job runs again; a release, a mission's last flight and budget readings use gate-release)
	$(MAKE) test-unit
# DD10, Mission 39 Flight 4: until Concourse runs the browser job again; then drop this override so gate-full is Chromium-only.
	$(MAKE) test-browser THE_ONE_TEST_ENGINES=chromium,webkit

.PHONY: gate-release
gate-release: ## Release gate, both engines: unit tests, then every browser lane in Chromium and WebKit, 3 at a time (a release, a mission's last flight, lane budget readings)
	$(MAKE) test-unit
	$(MAKE) test-browser THE_ONE_TEST_ENGINES=chromium,webkit

.PHONY: test-pixel
test-pixel: ## Run visual snapshot tests host-native (baselines gitignored — local regen only)
	@$(MAKE) --no-print-directory _ensure-playwright
	PYTHON=$(PY) bash scripts/run-tests.sh -m pixel tests/browser/ -v --tb=short

.PHONY: test-bwrap
test-bwrap: ## Run @requires_bwrap sandbox tests host-native (default-deselected; needs bwrap)
	$(PY) -m pytest -m requires_bwrap tests/ -v --tb=short

.PHONY: test-live
test-live: ## Run live-LLM tests host-native (AIAT — requires a running the-one server)
	$(PY) -m pytest -m live tests/test_aiat.py -v --tb=short

# ── Smoke (F9 L2 D2 generic-runtime) ──────────────────────────────────

.PHONY: smoke-runtimes
smoke-runtimes: ## Verify uvx / pipx / npx + their host caches populate and are reused (F9 L2 D2)
	bash scripts/smoke_runtime_caches.sh

# ── Code quality ───────────────────────────────────────────────────────

.PHONY: lint
lint: ## Ruff check host-native (read-only)
	$(PY) -m ruff check the_one/ tests/ scripts/ evals/

.PHONY: format
format: ## Ruff format host-native (writes changes)
	$(PY) -m ruff format the_one/ tests/ scripts/ evals/

.PHONY: format-check
format-check: ## Ruff format check host-native (read-only)
	$(PY) -m ruff format --check the_one/ tests/ scripts/ evals/

# ── Drift detection (host-side) ────────────────────────────────────────

.PHONY: doctor
doctor:  ## Verify all declared dev extras are importable on the host venv
	@.venv/bin/python3 -c "import asgi_lifespan, pytest_asyncio, pytest_timeout, pytest_playwright, pixelmatch, pip_audit; from PIL import Image; import importlib.util; assert importlib.util.find_spec('playwright'), 'missing playwright'; import ruff; print('doctor: ok')"

.PHONY: audit
audit:  ## Run pip-audit against host venv (non-blocking; surfaces advisories)
	@.venv/bin/pip-audit --skip-editable || true

# Note: `git grep` scans the git INDEX, not the working tree — files newly added
# but unstaged won't be scanned. Run AFTER `git add` (or as part of pre-commit).
# The `:(glob)` pathspec magic is required for `**` to recurse (default fnmatch
# treats `**` literally); without it the pathspec matches nothing.
.PHONY: audit-bytes
audit-bytes:  ## Detect raw U+2028/U+2029 (LSEP/PSEP) chars in tracked .py source — must be empty (run after `git add`)
	@! git grep -lP "[\x{2028}\x{2029}]" -- ':(glob)the_one/**/*.py' ':(glob)tests/**/*.py'

# ── Help ────────────────────────────────────────────────────────────────

.PHONY: help
help: ## Show this help
	@echo "the-one — local dev targets (host-native)"
	@echo ""
	@echo "Common workflow after editing JS/CSS/Python:"
	@echo "  make restart   # restart the host-native app (no --reload) + verify"
	@echo "  make logs      # tail the host log file"
	@echo "  make test      # run the test suite"
	@echo ""
	@echo "All targets:"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'
