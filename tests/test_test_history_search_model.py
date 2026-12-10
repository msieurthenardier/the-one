"""The one test of the test-history search that loads the bundled embedding model (M40 F2 Leg 5).

It is its own module because ``tests/conftest.py`` stubs ``LocalStaticBackend.load`` everywhere
except the modules in ``_EMBEDDING_REAL_LOAD_MODULES``.
"""

from __future__ import annotations

import numpy as np

from scripts.test_history import describe, vectors


def test_the_bundled_model_ranks_an_obviously_matching_description_first():
    from the_one.embeddings.local import LocalStaticBackend

    backend = LocalStaticBackend.load()
    texts = {
        describe.sha_of(t): t
        for t in (
            "composer sends a message. routes chats. test ids chat-input, send-button",
            "settings page lists the model providers. routes settings/providers",
            "knowledge base upload shows the indexing progress bar. routes knowledge",
        )
    }
    by_sha = vectors.vectors_for(texts, backend, None)
    query = np.asarray(backend.embed(["send a chat message from the composer"]).vectors[0])
    query = query / np.linalg.norm(query)
    sims = {sha: float(by_sha[sha] @ query) for sha in texts}
    best = max(sims, key=sims.get)
    assert texts[best].startswith("composer sends a message")
    assert vectors.fingerprint(backend).startswith("potion-retrieval-32M|")
