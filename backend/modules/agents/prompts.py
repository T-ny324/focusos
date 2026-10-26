"""Prompt loader. Prompts are versioned Markdown files, `prompts/<agent>.v<N>.md`, with a
`## System` section and a `## User` section; the user section is a template whose `{placeholders}`
are rendered with `str.format_map` (write `{{` / `}}` for literal braces). No prompt text lives
in Python; the version string is logged on every run.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from backend.modules.agents import schemas

PROMPTS_DIR = Path(__file__).parent / "prompts"
_FILE_RE = re.compile(r"^(?P<agent>[a-z_]+)\.v(?P<version>\d+)\.md$")
_SECTION_RE = re.compile(r"^##\s+(?P<name>[^#\n][^\n]*?)\s*$", re.MULTILINE)
REQUIRED_SECTIONS = ("system", "user")


class PromptError(Exception):
    """Missing prompt file, missing section, or a placeholder without a value."""


@dataclass(frozen=True)
class Prompt:
    agent: str
    version: str  # "v1"
    system: str
    user_template: str

    def render_user(self, **values: object) -> str:
        try:
            return self.user_template.format_map(values)
        except (KeyError, IndexError) as exc:
            msg = f"{self.agent} {self.version}: no value for placeholder {exc}"
            raise PromptError(msg) from exc

    def messages(self, **values: object) -> list[schemas.LLMMessage]:
        return [
            schemas.LLMMessage(role="system", content=self.system),
            schemas.LLMMessage(role="user", content=self.render_user(**values)),
        ]


def parse_prompt(text: str, *, agent: str, version: str) -> Prompt:
    """Split a prompt file into its `## ...` sections. Text before the first heading is ignored."""
    matches = list(_SECTION_RE.finditer(text))
    sections: dict[str, str] = {}
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        sections[match.group("name").strip().lower()] = text[match.end() : end].strip()
    for name in REQUIRED_SECTIONS:
        if not sections.get(name):
            raise PromptError(f"{agent} {version}: missing or empty '## {name.title()}' section")
    return Prompt(
        agent=agent, version=version, system=sections["system"], user_template=sections["user"]
    )


def available_versions(agent: str, directory: Path = PROMPTS_DIR) -> list[int]:
    versions: list[int] = []
    for path in directory.glob(f"{agent}.v*.md"):
        match = _FILE_RE.match(path.name)
        if match and match.group("agent") == agent:
            versions.append(int(match.group("version")))
    return sorted(versions)


def load_prompt(
    agent: str, version: str | int | None = None, *, directory: Path = PROMPTS_DIR
) -> Prompt:
    """`version` is `3`, `"v3"` or None for the highest version on disk."""
    if version is None:
        versions = available_versions(agent, directory)
        if not versions:
            raise PromptError(f"no prompt file for agent {agent!r} in {directory}")
        number = versions[-1]
    else:
        number = int(str(version).removeprefix("v"))
    path = directory / f"{agent}.v{number}.md"
    if not path.is_file():
        raise PromptError(f"prompt file not found: {path}")
    return parse_prompt(path.read_text(encoding="utf-8"), agent=agent, version=f"v{number}")
