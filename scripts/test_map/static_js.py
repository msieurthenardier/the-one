"""Static function ranges for a JS file (tree-sitter), in UTF-16 offsets.

Probe result (M39 F1 L1): V8 precise coverage does not report functions nested inside a
function that never ran, so the builder takes the full function list from a static parse and
marks the ones V8 saw. V8's (start, end) offsets equal tree-sitter's node offsets (converted
to UTF-16 code units) for every function it reports except the whole-script entry (0, N).
"""

from __future__ import annotations

from functools import lru_cache

_FUNCTION_NODES = frozenset(
    {
        "function_declaration",
        "function_expression",
        "arrow_function",
        "method_definition",
        "generator_function_declaration",
        "generator_function",
    }
)


@lru_cache(maxsize=1)
def _parser():
    import tree_sitter_javascript as tsj
    from tree_sitter import Language, Parser

    return Parser(Language(tsj.language()))


def _utf16_by_byte(data: bytes) -> list[int] | None:
    """Cumulative UTF-16 offset for each byte position, or None when the data is ASCII."""
    if data.isascii():
        return None
    table = [0] * (len(data) + 1)
    total = 0
    pos = 0
    text = data.decode("utf-8", errors="replace")
    for ch in text:
        size = len(ch.encode("utf-8"))
        width = 2 if ord(ch) > 0xFFFF else 1
        for k in range(size):
            table[pos + k] = total
        pos += size
        total += width
    table[pos] = total
    return table


def top_level_kinds(text: str) -> list[str] | None:
    """Node types of a snippet's top-level statements, or ``None`` when it does not parse."""
    tree = _parser().parse(text.encode("utf-8"))
    if tree.root_node.has_error:
        return None
    return [n.type for n in tree.root_node.children]


def function_ranges(data: bytes) -> set[tuple[int, int]]:
    """Every function node's ``(start, end)`` in UTF-16 code units (end exclusive)."""
    tree = _parser().parse(data)
    table = _utf16_by_byte(data)
    out: set[tuple[int, int]] = set()
    stack = [tree.root_node]
    while stack:
        node = stack.pop()
        if node.type in _FUNCTION_NODES:
            start, end = node.start_byte, node.end_byte
            if table is not None:
                start, end = table[start], table[end]
            out.add((start, end))
        stack.extend(node.children)
    return out
