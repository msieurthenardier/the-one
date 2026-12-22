"""The standard gate's browser-test selection (sortie 32): floor, then edited, then ranked.

``python -m scripts.gate select`` picks at most 100 browser test items for ``make gate`` with no
test map and no per-test store; ``python -m scripts.gate floor`` is the fallback. Modules here
import nothing at package level, so ``python -m scripts.gate floor`` loads no history code.
"""
