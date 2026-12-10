"""The shared description-vector cache (M40 F2 DD1, DD8).

``<history dir>/vectors.npz`` holds ``model`` (the model fingerprint), ``hashes`` (embed-text
shas) and ``vectors`` (float16, one row per hash). It is shared by every worktree's catalog and is
a cache: deleting it loses nothing. Only texts whose sha is missing are embedded; a different
fingerprint re-embeds everything; an unreadable file is rebuilt.

Vectors are rounded through float16 before scoring (a first run and a cached run score the same)
and returned as unit-norm float32.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np

from scripts.test_history import common

FILE_NAME = "vectors.npz"
DEFAULT_DIM = 512


def vectors_path(directory: Path) -> Path:
    return directory / FILE_NAME


def fingerprint(backend: Any) -> str:
    """``model_id``, the weights' size and a short hash of the model directory's ``config.json``."""
    config = ""
    try:
        data = (Path(str(backend.model_dir)) / "config.json").read_bytes()
        config = hashlib.blake2b(data, digest_size=6).hexdigest()
    except (OSError, AttributeError):
        pass
    return f"{backend.model_id}|{backend.weights_bytes}|{config}"


def load(path: Path, model: str) -> dict[str, np.ndarray]:
    """``{sha: float16 vector}`` from *path*; empty when absent, unreadable or of another model."""
    try:
        with np.load(path, allow_pickle=False) as data:
            if str(data["model"]) != model:
                return {}
            hashes, vectors = data["hashes"], data["vectors"]
            if vectors.ndim != 2 or len(hashes) != len(vectors):
                return {}
            return {str(h): vectors[i] for i, h in enumerate(hashes)}
    except Exception:  # a corrupt archive can raise anything (BadZipFile, ...): rebuild
        return {}


def save(path: Path, model: str, cache: Mapping[str, np.ndarray]) -> None:
    """Write atomically: an open file object into a temp file in the same folder (a bare path
    would gain ``.npz``), then ``os.replace``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    keys = sorted(cache)
    dim = len(cache[keys[0]]) if keys else DEFAULT_DIM
    matrix = np.zeros((len(keys), dim), dtype=np.float16)
    for i, key in enumerate(keys):
        matrix[i] = cache[key]
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with open(tmp, "wb") as handle:
            np.savez(
                handle,
                model=np.array(model),
                hashes=np.array(keys, dtype=str),
                vectors=matrix,
            )
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def other_hashes(directory: Path, own: Path | None = None) -> set[str]:
    """The ``description_sha`` of every record in every catalog file but *own*."""
    out: set[str] = set()
    for file in (directory / common.CATALOG_DIRNAME).glob("*.json.gz"):
        if own is not None and file == own:
            continue
        try:
            records = json.loads(gzip.decompress(file.read_bytes()))["records"]
        except (OSError, ValueError, KeyError, EOFError, TypeError):
            continue
        out.update(r["description_sha"] for r in records.values() if r.get("description_sha"))
    return out


def _unit(vectors: np.ndarray) -> np.ndarray:
    out = vectors.astype(np.float32)
    norms = np.linalg.norm(out, axis=1, keepdims=True)
    return out / np.where(norms > 0, norms, 1.0)


def vectors_for(
    texts: Mapping[str, str],
    backend: Any,
    directory: Path | None,
    *,
    keep: set[str] = frozenset(),  # type: ignore[assignment]
    own_catalog: Path | None = None,
) -> dict[str, np.ndarray]:
    """``{sha: unit float32 vector}`` for each ``{sha: embed text}`` in *texts*.

    Only shas missing from the cache are embedded. When that rewrites the file it is pruned to
    the hashes of every other catalog plus *keep* (every hash of the in-memory catalog, so vectors
    just embedded survive even if this catalog could not be written). *directory* ``None`` keeps
    everything in memory."""
    model = fingerprint(backend)
    path = vectors_path(directory) if directory is not None else None
    cached = load(path, model) if path is not None else {}
    missing = [sha for sha in texts if sha not in cached]
    if missing:
        result = backend.embed([texts[sha] for sha in missing])
        rounded = np.asarray(result.vectors, dtype=np.float32).astype(np.float16)
        for sha, vec in zip(missing, rounded):
            cached[sha] = vec
        if path is not None and directory is not None:
            wanted = other_hashes(directory, own_catalog) | set(keep)
            try:
                save(path, model, {k: v for k, v in cached.items() if k in wanted})
            except OSError:
                pass
    shas = list(texts)
    if not shas:
        return {}
    matrix = _unit(np.stack([cached[s] for s in shas]))
    return dict(zip(shas, matrix))
