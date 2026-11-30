"""The shared reply splitter (squawks 0463, 0464): pure unit tests of ``split_message`` at
Discord's 2,000-character cap and Telegram's 4,096 UTF-16-unit cap."""

from __future__ import annotations

import pytest

from the_one.connectors.text_split import MIN_LIMIT, split_message, utf16_len

MAX_CONTENT = 2000


# ── a cap below MIN_LIMIT is refused, whatever the text (squawk 0466) ───


@pytest.mark.parametrize("limit", [0, 1, 8, MIN_LIMIT - 1])
@pytest.mark.parametrize("text", ["short", "word " * 40, "```\n" + "z" * 40])
def test_limit_below_the_floor_raises(limit, text):
    with pytest.raises(ValueError):
        split_message(text, limit)


@pytest.mark.parametrize("text", ["```\n" + "z" * 40, "```\n\n```"])
def test_tiny_cap_repros_raise_instead_of_hanging(text):
    with pytest.raises(ValueError):
        split_message(text, 8 if len(text) > 8 else 3)


def test_the_floor_itself_works():
    assert MIN_LIMIT == 16
    parts = split_message("```\n" + "z" * 40, MIN_LIMIT)
    assert all(0 < len(p) <= MIN_LIMIT for p in parts)
    assert split_message("```\n\n```", MIN_LIMIT) == ["```\n\n```"]
    assert split_message("a" * 40, MIN_LIMIT, utf16_len)


def _discord(text: str) -> list[str]:
    return split_message(text, MAX_CONTENT)


def _words(n_chars: int) -> str:
    out, i = [], 0
    while sum(len(w) + 1 for w in out) < n_chars:
        out.append(f"w{i:04d}")
        i += 1
    return " ".join(out)


@pytest.mark.parametrize("n", [0, 1, 1999, 2000])
def test_at_or_under_cap_is_one_untouched_part(n):
    text = "a" * n
    assert _discord(text) == [text]


def test_2001_chars_splits_into_parts_within_cap():
    text = "a" * 2001
    parts = _discord(text)
    assert len(parts) == 2
    assert all(len(p) <= MAX_CONTENT for p in parts)
    assert "".join(parts) == text  # unbroken run: hard cut, nothing dropped


def test_prefers_paragraph_break_over_line_and_space():
    # the last blank line within the window is the cut point
    text = "a" * 1500 + "\n\n" + "b" * 400 + "\nline " + "c" * 300 + " tail"
    parts = _discord(text)
    assert parts[0] == "a" * 1500
    assert parts[1].startswith("b" * 400)


def test_prefers_line_break_over_space():
    text = "x" * 1990 + "\nyy zz " + "q" * 100
    # the window (2000) holds both "\n" at 1990 and a space at 1993
    parts = _discord(text)
    assert parts[0] == "x" * 1990
    assert parts[1].startswith("yy zz")


def test_falls_back_to_space():
    text = _words(5000)
    parts = _discord(text)
    assert len(parts) >= 3
    assert all(len(p) <= MAX_CONTENT for p in parts)
    assert "".join(p + " " for p in parts).strip() == text  # cut only at spaces


def test_rejoin_modulo_breaks_for_mixed_text():
    text = "\n\n".join(f"para {i} " + _words(700) for i in range(8))
    parts = _discord(text)
    assert all(0 < len(p) <= MAX_CONTENT for p in parts)
    assert "".join("".join(p.split()) for p in parts) == "".join(text.split())


def test_long_fenced_block_is_closed_and_reopened_with_language():
    body = "\n".join(f"print({i})" for i in range(800))
    text = "intro\n```python\n" + body + "\n```\noutro"
    parts = _discord(text)
    assert len(parts) >= 3
    assert all(len(p) <= MAX_CONTENT for p in parts)
    for p in parts[:-1]:
        assert p.endswith("\n```")
    for p in parts[1:-1]:
        assert p.startswith("```python\n")
    assert parts[-1].startswith("```python\n") and parts[-1].endswith("outro")
    rejoined = "".join(parts).replace("```python", "").replace("```", "")
    assert "".join(rejoined.split()) == "".join(("intro\n" + body + "\n" + "outro").split())


def test_fence_without_language_reopens_plain():
    text = "```\n" + "\n".join("x" * 50 for _ in range(100)) + "\n```"
    parts = _discord(text)
    assert len(parts) >= 2
    assert all(len(p) <= MAX_CONTENT for p in parts)
    assert parts[1].startswith("```\n")


def _assert_valid_fences(parts: list[str], limit: int) -> None:
    """Every part within the cap, fences balanced inside each part."""
    for p in parts:
        assert 0 < len(p) <= limit
        fences = [ln for ln in p.split("\n") if ln.lstrip().startswith("```")]
        assert len(fences) % 2 == 0, p


def test_cut_on_newline_after_an_opener_keeps_the_fence_and_language():
    text = "a" * 10 + "\n```py\n" + "x" * 10 + "\n```\n" + "tail " * 5
    parts = split_message(text, 22)
    _assert_valid_fences(parts, 22)
    body_part = next(p for p in parts if "x" * 10 in p)
    assert body_part.startswith("```py\n")  # the body is inside an opened, tagged fence
    assert not any("```py\n```" in p for p in parts)  # no part is an opener closed at once


def test_cut_on_newline_after_a_bare_opener_is_balanced():
    text = "y" * 10 + "\n```\n" + "z" * 12 + "\n```"
    parts = split_message(text, 20)
    _assert_valid_fences(parts, 20)
    assert next(p for p in parts if "z" * 12 in p).startswith("```\n")
    assert not any("```\n```" in p for p in parts)  # no part is an opener closed at once


@pytest.mark.parametrize("blank", ["\n", " "])
def test_blank_over_cap_text_still_yields_one_part_within_cap(blank):
    parts = split_message(blank * 2001, 2000)
    assert len(parts) >= 1 and all(len(p) <= 2000 for p in parts)


def test_blank_over_cap_text_with_utf16_measure():
    parts = split_message("\n" * 5000, 4096, utf16_len)
    assert len(parts) >= 1 and all(utf16_len(p) <= 4096 for p in parts)


# ── a different cap and a UTF-16 length (Telegram) ──────────────────────


def test_the_cap_is_a_parameter():
    parts = split_message(_words(1000), 300)
    assert len(parts) >= 4 and all(len(p) <= 300 for p in parts)


def test_utf16_len_counts_astral_characters_twice():
    assert utf16_len("a") == 1
    assert utf16_len("\U0001f600") == 2


def test_utf16_measure_splits_text_whose_code_point_length_fits():
    text = "\U0001f600" * 3000  # 3000 code points, 6000 UTF-16 units
    assert len(text) < 4096 < utf16_len(text)
    parts = split_message(text, 4096, utf16_len)
    assert len(parts) == 2
    assert all(utf16_len(p) <= 4096 for p in parts)
    assert "".join(parts) == text


def test_utf16_measure_leaves_text_at_the_cap_whole():
    text = "\U0001f600" * 2048  # exactly 4096 units
    assert split_message(text, 4096, utf16_len) == [text]


def test_utf16_fenced_block_parts_stay_within_cap():
    body = "\n".join("\U0001f600" * 20 for _ in range(300))
    text = "```py\n" + body + "\n```"
    parts = split_message(text, 4096, utf16_len)
    assert len(parts) >= 3
    assert all(utf16_len(p) <= 4096 for p in parts)
    assert parts[1].startswith("```py\n")


# ── a whitespace-only tail is never emitted as a part ───────────────────


@pytest.mark.parametrize(
    ("text", "limit"),
    [
        ("a" * 1999 + "\n  \n", 2000),
        ("abcdefghijklmn\n\n    ", 16),
        ("abcdefghijklmnopqrst  ", 16),
        ("abcdefghijklmnop\n  ", 16),
    ],
    ids=["production-cap", "blank-lines", "trailing-spaces", "tiny-cap"],
)
def test_blank_tail_is_not_a_part(text, limit):
    parts = split_message(text, limit)
    assert parts and all(p.strip() for p in parts)
    assert all(len(p) <= limit for p in parts)


def test_blank_tail_inside_open_fence_leaves_previous_part_balanced():
    parts = split_message("```\nabcdefg\nhij\n  \n```\n  ", 16)
    assert all(p.strip() for p in parts)
    assert all(p.count("```") % 2 == 0 for p in parts)


def _is_fence(line: str) -> bool:
    return line.lstrip().startswith("```")


def _balanced(text: str) -> bool:
    return sum(_is_fence(line) for line in text.split("\n")) % 2 == 0


def test_random_splits_hold_the_invariants():
    import random

    rng = random.Random(464)
    pieces = ["a", "word", " ", "  ", "\n", "\n\n", "xxxxxxx", "yy yy"]
    for _ in range(400):
        chunks: list[str] = []
        for _ in range(rng.randint(1, 4)):
            if rng.random() < 0.5:
                chunks.append("".join(rng.choice(pieces) for _ in range(rng.randint(0, 8))))
            else:
                tag = rng.choice(["", "py"])
                body = "\n".join(
                    rng.choice(["code", "xxxxxx", ""]) for _ in range(rng.randint(0, 3))
                )
                chunks.append(f"\n```{tag}\n{body}\n```\n")
        text = "".join(chunks) + rng.choice(["", " ", "\n  \n", "\n\n    "])
        limit = rng.choice([20, 25, 30, 40])
        parts = split_message(text, limit)
        assert parts, (text, limit)
        assert all(len(p) <= limit for p in parts), (text, limit, parts)
        if text.strip():
            assert all(p.strip() for p in parts), (text, limit, parts)
        if _balanced(text):
            assert all(_balanced(p) for p in parts), (text, limit, parts)
