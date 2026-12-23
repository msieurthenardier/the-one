# Squawk 0548: No test embeds long text with the real model

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-23

## Report
`model2vec` 0.10 and later break the embedding of any text over 512 characters, and the whole unit suite still passes. The knowledge search would fail for users with no test to warn us. The hold `model2vec<0.10` is the only protection.

## Evidence
- `tests/test_embeddings.py` replaces `StaticModel` with a stub that has its own `tokenize(max_length=)`, the argument 0.10 removed.
- Sortie 34's trial: the unit tier passed on `model2vec` 0.12.1 while a direct call with long text raised `TypeError`.

## Corrective Action
*(written at completion)*
Suggested: one test that embeds a text of well over 512 characters with the bundled model and checks the vector and the truncation count. About ten lines and one model load.

## Verification
*(written at completion)*
Suggested: the test fails when `tokenize` refuses `max_length`, and passes on the locked version.
