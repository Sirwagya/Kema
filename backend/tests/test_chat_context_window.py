"""Rolling per-chat context window: bounded turns + char budget, newest kept."""

from app.schemas import ConversationTurn
from app.services.pipeline import (
    _HISTORY_MAX_CHARS,
    _HISTORY_MAX_TURNS,
    _format_history_for_prompt,
    _history_window,
)


def _turn(i: int, content: str) -> ConversationTurn:
    return ConversationTurn(role="user" if i % 2 == 0 else "assistant", content=content, cited_ids=[])


def test_window_caps_turn_count_and_keeps_newest():
    history = [_turn(i, f"turn {i} " + "x" * 50) for i in range(15)]
    window, omitted = _history_window(history)
    assert len(window) == _HISTORY_MAX_TURNS
    assert omitted == 15 - _HISTORY_MAX_TURNS
    assert window[-1].content.startswith("turn 14")


def test_window_respects_char_budget_with_marker():
    history = [_turn(i, "y" * 400) for i in range(8)]
    window, omitted = _history_window(history)
    total = sum(min(len(t.content), 400) for t in window)
    assert total <= _HISTORY_MAX_CHARS
    assert omitted >= 1
    rendered = _format_history_for_prompt(history)
    assert "earlier turn(s) omitted" in rendered
    # newest turn always present
    assert window[-1] == history[-1]


def test_short_history_passes_through():
    history = [_turn(0, "hello"), _turn(1, "hi there")]
    window, omitted = _history_window(history)
    assert window == history and omitted == 0
    assert "omitted" not in _format_history_for_prompt(history)
