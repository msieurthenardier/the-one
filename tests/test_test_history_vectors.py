"""The shared description-vector cache (M40 F2 Leg 5, DD1/DD8): only missing texts are embedded,
a model change re-embeds, pruning, rebuild of an unreadable file, no pickles, nothing written
with history off. A fake backend throughout."""

from __future__ import annotations

import gzip
import json
import zlib
from types import SimpleNamespace

import numpy as np
import pytest

from scripts.test_history import common, vectors

DIM = 16


class FakeBackend:
    """Bag-of-words hashing into 16 dimensions, unit norm; counts what it was asked to embed."""

    def __init__(self, tmp_path, model_id="fake-1"):
        self.model_id = model_id
        self.weights_bytes = 123
        self.model_dir = str(tmp_path / "model")
        (tmp_path / "model").mkdir(exist_ok=True)
        (tmp_path / "model" / "config.json").write_text("{}")
        self.seen: list[str] = []

    def embed(self, texts):
        self.seen += list(texts)
        out = np.zeros((len(texts), DIM), dtype=np.float32)
        for i, text in enumerate(texts):
            for word in text.lower().split():
                out[i, zlib.crc32(word.encode()) % DIM] += 1.0
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        return SimpleNamespace(vectors=out / np.where(norms > 0, norms, 1.0), truncated=0)


@pytest.fixture
def backend(tmp_path):
    return FakeBackend(tmp_path)


@pytest.fixture
def hist(tmp_path):
    return tmp_path / "hist"


TEXTS = {"a" * 32: "composer sends a message", "b" * 32: "sidebar lists agents"}


def test_only_missing_texts_are_embedded(backend, hist):
    got = vectors.vectors_for(TEXTS, backend, hist, keep=set(TEXTS))
    assert sorted(backend.seen) == sorted(TEXTS.values())
    backend.seen.clear()
    again = vectors.vectors_for(TEXTS, backend, hist, keep=set(TEXTS))
    assert backend.seen == []
    for sha in TEXTS:
        assert np.array_equal(got[sha], again[sha])  # float16 round trip: first run == cached
    more = {**TEXTS, "c" * 32: "a third description"}
    vectors.vectors_for(more, backend, hist, keep=set(more))
    assert backend.seen == ["a third description"]


def test_vectors_are_unit_float32_and_stored_as_float16(backend, hist):
    got = vectors.vectors_for(TEXTS, backend, hist, keep=set(TEXTS))
    for vec in got.values():
        assert vec.dtype == np.float32 and abs(float(np.linalg.norm(vec)) - 1.0) < 1e-5
    with np.load(vectors.vectors_path(hist), allow_pickle=False) as data:
        assert data["vectors"].dtype == np.float16 and data["vectors"].shape == (2, DIM)
        assert str(data["model"]) == vectors.fingerprint(backend)
        assert set(data["hashes"]) == set(TEXTS)


def test_a_different_model_re_embeds_everything(backend, hist, tmp_path):
    vectors.vectors_for(TEXTS, backend, hist, keep=set(TEXTS))
    other = FakeBackend(tmp_path, "fake-2")
    vectors.vectors_for(TEXTS, other, hist, keep=set(TEXTS))
    assert sorted(other.seen) == sorted(TEXTS.values())


def test_a_changed_config_or_weights_size_changes_the_fingerprint(backend, tmp_path):
    first = vectors.fingerprint(backend)
    (tmp_path / "model" / "config.json").write_text('{"changed": true}')
    second = vectors.fingerprint(backend)
    backend.weights_bytes += 1
    third = vectors.fingerprint(backend)
    assert len({first, second, third}) == 3 and first.startswith("fake-1|123|")


def test_pruning_keeps_other_catalogs_and_the_in_memory_catalog_only(backend, hist):
    other_sha, kept_sha, orphan = "d" * 32, "a" * 32, "e" * 32
    vectors.vectors_for(
        {other_sha: "from another catalog", orphan: "referenced by nobody"},
        backend,
        hist,
        keep={other_sha, orphan},
    )
    folder = hist / common.CATALOG_DIRNAME
    folder.mkdir(parents=True, exist_ok=True)
    other = {"header": {}, "records": {"x": {"description_sha": other_sha}}}
    (folder / "other.json.gz").write_bytes(gzip.compress(json.dumps(other).encode()))
    mine = {kept_sha: "composer sends a message"}
    # the in-memory catalog also holds an uncollected record's hash (``uncollected``)
    vectors.vectors_for(mine, backend, hist, keep={kept_sha, "f" * 32})
    with np.load(vectors.vectors_path(hist), allow_pickle=False) as data:
        assert set(data["hashes"]) == {other_sha, kept_sha}  # the orphan is pruned


def test_the_prune_keeps_the_in_memory_catalogs_hashes_when_no_catalog_file_exists(backend, hist):
    vectors.vectors_for(TEXTS, backend, hist, keep=set(TEXTS))
    with np.load(vectors.vectors_path(hist), allow_pickle=False) as data:
        assert set(data["hashes"]) == set(TEXTS)


def test_an_unreadable_file_is_rebuilt(backend, hist):
    hist.mkdir()
    vectors.vectors_path(hist).write_bytes(b"not an npz at all")
    got = vectors.vectors_for(TEXTS, backend, hist, keep=set(TEXTS))
    assert set(got) == set(TEXTS) and len(backend.seen) == 2
    with np.load(vectors.vectors_path(hist), allow_pickle=False) as data:
        assert len(data["hashes"]) == 2


def test_a_pickled_file_is_never_loaded(backend, hist):
    hist.mkdir()
    np.savez(
        vectors.vectors_path(hist).with_suffix(""),
        model=np.array(vectors.fingerprint(backend), dtype=object),
        hashes=np.array(["a" * 32], dtype=object),
        vectors=np.zeros((1, DIM), dtype=object),
    )
    path = vectors.vectors_path(hist)
    assert path.exists()
    assert vectors.load(path, vectors.fingerprint(backend)) == {}


def test_the_file_is_written_through_a_temp_file_with_no_leftovers(backend, hist):
    vectors.vectors_for(TEXTS, backend, hist, keep=set(TEXTS))
    assert sorted(p.name for p in hist.iterdir()) == ["vectors.npz"]


def test_history_off_means_no_directory_and_nothing_written(backend, tmp_path):
    got = vectors.vectors_for(TEXTS, backend, None, keep=set(TEXTS))
    assert set(got) == set(TEXTS)
    assert not list(tmp_path.glob("**/*.npz"))


def test_no_texts_gives_no_vectors_and_no_embed_call(backend, hist):
    assert vectors.vectors_for({}, backend, hist, keep=set()) == {}
    assert backend.seen == [] and not hist.exists()
