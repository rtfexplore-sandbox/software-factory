"""The builder's instructions: the parts other files depend on.

These check the wording, not how the agent behaves. What they protect is that
the two files the unattended builder reads agree with each other and with the
reason codes the finish script accepts.
"""

from pathlib import Path

import pytest
from build_result import AGENT_FAILED_REASONS, AGENT_NEEDS_ANSWER_REASONS

ROOT = Path(__file__).parent.parent
UNATTENDED = " ".join((ROOT / "agent" / "unattended.md").read_text().split())
SKILL = " ".join(
    (ROOT / "plugin" / "skills" / "build-pr" / "SKILL.md").read_text().split()
)


@pytest.mark.parametrize("text", [UNATTENDED, SKILL])
def test_no_instruction_to_fill_a_gap_with_a_choice(text):
    assert "sensible choice" not in text


def test_the_skill_defines_a_gap_with_the_test_and_both_kinds_of_example():
    assert "### What counts as a gap" in SKILL
    assert "could two competent builders" in SKILL
    assert "**A gap, so stop:**" in SKILL
    assert "**Not a gap, so decide and carry on:**" in SKILL


def test_the_unattended_builder_uses_the_skills_definition():
    assert '"What counts as a gap"' in UNATTENDED
    assert "end the run with needs_answer" in UNATTENDED


def test_every_reason_code_the_agent_may_pick_is_explained():
    needs_answer, failed = UNATTENDED.split("- failed:")
    for reason in AGENT_NEEDS_ANSWER_REASONS:
        assert f"- {reason}:" in needs_answer
    for reason in AGENT_FAILED_REASONS:
        assert f"- {reason}:" in failed
