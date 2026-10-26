"""Prompt loader: sections, versions, placeholder rendering."""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.modules.agents.prompts import (
    PromptError,
    available_versions,
    load_prompt,
    parse_prompt,
)


def test_coach_v1_loads_with_both_sections_and_version() -> None:
    prompt = load_prompt("coach", "v1")
    assert (prompt.agent, prompt.version) == ("coach", "v1")
    assert load_prompt("coach", 1) == prompt
    assert "blunt" in prompt.system.lower()
    assert "{task}" in prompt.user_template and "{facts}" in prompt.user_template
    assert "## " not in prompt.system and "## " not in prompt.user_template


def test_render_user_fills_placeholders_and_keeps_literal_braces() -> None:
    prompt = load_prompt("coach")  # highest version on disk
    user = prompt.render_user(task="observation", facts='{"a": 1}')
    assert "Task: observation" in user and '{"a": 1}' in user
    assert '{"text": "..."}' in user  # `{{` / `}}` escapes survive rendering
    messages = prompt.messages(task="next_action", facts="{}")
    assert [m.role for m in messages] == ["system", "user"]
    assert messages[0].content == prompt.system and "Task: next_action" in messages[1].content


def test_missing_placeholder_value_is_a_prompt_error() -> None:
    with pytest.raises(PromptError, match="placeholder"):
        load_prompt("coach", 1).render_user(task="x")


def test_parse_requires_both_sections_and_keeps_subheadings_inside() -> None:
    with pytest.raises(PromptError, match="User"):
        parse_prompt("# title\n\n## System\nhi\n", agent="x", version="v1")
    with pytest.raises(PromptError, match="System"):
        parse_prompt("## User\n{task}\n", agent="x", version="v1")
    with pytest.raises(PromptError, match="System"):
        parse_prompt("## System\n\n## User\n{task}\n", agent="x", version="v1")  # empty
    text = "intro ignored\n## System\nA\n### note\nB\n\n## User\nC {task}\n"
    prompt = parse_prompt(text, agent="x", version="v2")
    assert prompt.system == "A\n### note\nB"
    assert prompt.user_template == "C {task}" and prompt.version == "v2"


def test_highest_version_is_picked_from_directory(tmp_path: Path) -> None:
    (tmp_path / "coach.v1.md").write_text("## System\nold\n## User\nold {x}")
    (tmp_path / "coach.v2.md").write_text("## System\nnew\n## User\nnew {x}")
    (tmp_path / "other.v9.md").write_text("## System\nz\n## User\nz")
    assert available_versions("coach", tmp_path) == [1, 2]
    assert load_prompt("coach", directory=tmp_path).version == "v2"
    assert load_prompt("coach", 1, directory=tmp_path).system == "old"
    with pytest.raises(PromptError, match="not found"):
        load_prompt("coach", 3, directory=tmp_path)
    with pytest.raises(PromptError, match="no prompt file"):
        load_prompt("planner", directory=tmp_path)
