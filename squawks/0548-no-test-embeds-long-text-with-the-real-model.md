# Squawk 0548: No test embeds long text with the real model

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-23
**Completed**: 2026-12-23

## Report
`model2vec` 0.10 and later break the embedding of any text over 512 characters, and the whole unit suite still passes. The knowledge search would fail for users with no test to warn us. The hold `model2vec<0.10` is the only protection.

## Evidence
- `tests/test_embeddings.py` replaces `StaticModel` with a stub that has its own `tokenize(max_length=)`, the argument 0.10 removed.
- Sortie 34's trial: the unit tier passed on `model2vec` 0.12.1 while a direct call with long text raised `TypeError`.

## Corrective Action
Added `TestRealLoad::test_long_text_embeds_and_counts_as_truncated` to `tests/test_doctor_embedding_model.py` (the module already allowed to load the real model): 8,500 characters, checks the vector shape, unit norm and `truncated == 1`. Only file touched besides this one.

## Verification
Falsified: with `StaticModel.tokenize` temporarily replaced by one that takes no `max_length` (the 0.10 signature), the test fails with `TypeError` at `the_one/embeddings/local.py:178`. With that removed, the module's 11 tests pass on `model2vec` 0.9.0.

## Sign-Off
**Reviewer**: independent Reviewer (Sonnet)
**Verdict**: confirmed
**Commit**: branch `squawk/turnaround-2026-12-23-b`
