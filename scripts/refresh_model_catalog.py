"""Regenerate the bundled model-catalog seed from models.dev.

This script is invoked by ``make refresh-model-catalog``, which runs it
host-native against the repo venv.  It fetches ``https://models.dev/api.json``,
filters to the ``openai`` and ``anthropic`` providers, projects each model's
context window to the flat catalog shape (bare model ids → int), stamps
``generated_at`` and ``source``, and writes
``the_one/llm/data/model_catalog.json`` with stable key ordering for clean
diffs.

Bare-id contract
    models.dev may namespace model ids as ``openai/gpt-4o``.  The ``provider/``
    prefix is stripped before writing so runtime lookups receive bare ids (the
    ids that the SDKs return).

Floor / no-regression rule
    If models.dev returns a ``null`` or absent context field for a model that
    already appears in the seed, or if models.dev would regress a known window
    (returns a smaller value), the existing seed value is preferred.  The seed
    is the floor; the script never shrinks a window.

Seed pairs upstream no longer lists
    Every pair already in the seed that the fetch lacks is kept at its recorded
    window (squawk 0260), so a retired model never loses its window.

When to re-run
    Any time the seed needs refreshing against the upstream dataset.  The output
    is idempotent when models.dev returns the same data — only ``generated_at``
    and data changes produce a diff.

Usage::

    python scripts/refresh_model_catalog.py
    python scripts/refresh_model_catalog.py --out the_one/llm/data/model_catalog.json
    python scripts/refresh_model_catalog.py --output-only   # only the "output" section

The ``output`` section (sortie 30) holds each model's output-token limit
(models.dev ``limit.output``); a fetched value always wins, a seed pair upstream
no longer lists is kept.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import httpx

# Shared projection helpers live in the runtime module so the background loop
# and this script share the same transform without duplication.
from the_one.llm.model_catalog import (
    _FETCH_TIMEOUT,
    _MODELS_DEV_URL,
    _OPENAI_FLOOR,
    apply_floor,
    project_raw,
    project_raw_output,
)

# Paths resolved repo-relative from this file's location.
_REPO_ROOT = Path(__file__).resolve().parents[1]
_DEFAULT_OUT = _REPO_ROOT / "the_one" / "llm" / "data" / "model_catalog.json"


def fetch_and_project(url: str = _MODELS_DEV_URL) -> dict[str, dict[str, int]]:
    """Fetch models.dev synchronously and project to the flat catalog shape.

    Returns a dict keyed by provider name, each containing a dict of
    ``{bare_model_id: context_window}`` for models where a context window is
    available.

    Raises ``httpx.HTTPError`` or ``ValueError`` on fetch/parse failure — the
    caller handles these.
    """
    return project_raw(fetch_raw(url))


def fetch_raw(url: str = _MODELS_DEV_URL) -> object:
    """Fetch the raw models.dev payload synchronously."""
    with httpx.Client(timeout=_FETCH_TIMEOUT, follow_redirects=True) as client:
        resp = client.get(url)
        resp.raise_for_status()
        return resp.json()


def write_catalog(
    providers: dict[str, dict[str, int]],
    out_path: Path,
    source: str = "models.dev",
    output: dict[str, dict[str, int]] | None = None,
) -> None:
    """Write the catalog JSON with stable key ordering."""
    catalog: dict[str, object] = {
        "generated_at": date.today().isoformat(),
        "source": source,
        "providers": {p: dict(sorted(models.items())) for p, models in sorted(providers.items())},
    }
    if output is not None:
        catalog["output"] = {p: dict(sorted(m.items())) for p, m in sorted(output.items())}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(catalog, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_output_only(raw: object, seed_path: Path) -> int:
    """Rewrite only the ``output`` section of the seed at ``seed_path`` (sortie 30 DD7).

    ``providers``, ``generated_at`` and ``source`` are left exactly as they are. A fetched value
    always wins; a seed pair upstream no longer lists is kept. Returns the pair count written.
    """
    seed = json.loads(seed_path.read_text(encoding="utf-8"))
    output = {p: dict(m) for p, m in project_raw_output(raw).items()}
    for provider, models in (seed.get("output") or {}).items():
        section = output.setdefault(provider, {})
        for model, limit in models.items():
            section.setdefault(model, limit)
    seed["output"] = {p: dict(sorted(m.items())) for p, m in sorted(output.items())}
    seed_path.write_text(json.dumps(seed, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return sum(len(m) for m in output.values())


def merge_existing_seed(providers: dict[str, dict[str, int]], seed_path: Path) -> int:
    """Add every pair of the seed at ``seed_path`` that ``providers`` lacks.

    Returns the number of pairs added.  A missing or unreadable seed adds none.
    """
    try:
        existing = json.loads(seed_path.read_text(encoding="utf-8")).get("providers", {})
    except (OSError, ValueError):
        return 0
    added = 0
    for provider, models in existing.items():
        if not isinstance(models, dict):
            continue
        section = providers.setdefault(provider, {})
        for model, window in models.items():
            if model not in section and isinstance(window, int):
                section[model] = window
                added += 1
    return added


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument(
        "--out",
        type=Path,
        default=_DEFAULT_OUT,
        help=f"Output path for the catalog JSON (default: {_DEFAULT_OUT})",
    )
    parser.add_argument(
        "--url",
        default=_MODELS_DEV_URL,
        help=f"models.dev API URL (default: {_MODELS_DEV_URL})",
    )
    parser.add_argument(
        "--output-only",
        action="store_true",
        help="Rewrite only the 'output' section of the catalog at --out",
    )
    args = parser.parse_args(argv)

    print(f"Fetching {args.url} …")
    try:
        raw = fetch_raw(args.url)
        providers = project_raw(raw)
        source = "models.dev"
    except Exception as exc:
        print(f"ERROR: fetch failed — {exc}", file=sys.stderr)
        print(
            "Hint: run with network access, or hand-author the seed per the leg-01 Edge Cases "
            "guidance and record the deviation in the flight log.",
            file=sys.stderr,
        )
        return 1

    if args.output_only:
        count = write_output_only(raw, args.out)
        print(f"Wrote the output section of {args.out} — {count} models")
        return 0

    # Apply no-regression floor for OpenAI.
    providers = apply_floor(providers, _OPENAI_FLOOR, "openai")

    # The existing seed is a floor too (squawk 0260): a pair upstream no longer
    # lists keeps its recorded window, and a fetched value wins where both have one.
    kept = merge_existing_seed(providers, args.out)
    if kept:
        print(f"Kept {kept} existing seed pair(s) upstream no longer lists")

    output = project_raw_output(raw)
    existing: dict = {}
    try:
        existing = json.loads(args.out.read_text(encoding="utf-8")).get("output") or {}
    except (OSError, ValueError):
        pass
    for provider, models in existing.items():
        section = output.setdefault(provider, {})
        for model, limit in models.items():
            section.setdefault(model, limit)
    write_catalog(providers, args.out, source=source, output=output)

    total = sum(len(m) for m in providers.values())
    print(f"Wrote {args.out} — {len(providers)} providers, {total} models")
    for prov, models in sorted(providers.items()):
        print(f"  {prov}: {len(models)} models")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
