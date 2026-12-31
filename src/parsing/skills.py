import html
import re
from dataclasses import dataclass
from typing import Any

HTML_TAG_PATTERN = re.compile(r"<[^>]+>")
WHITESPACE_PATTERN = re.compile(r"\s+")


@dataclass(frozen=True)
class CompiledSkillRule:
    name: str
    category: str
    patterns: tuple[re.Pattern[str], ...]


def strip_html(raw_text: str | None) -> str:
    """Convert HTML job description snippets into clean plain text."""
    if not raw_text:
        return ""
    unescaped = html.unescape(raw_text)
    no_tags = HTML_TAG_PATTERN.sub(" ", unescaped)
    return WHITESPACE_PATTERN.sub(" ", no_tags).strip()


def _compile_alias(alias: str) -> re.Pattern[str]:
    token = alias.strip()
    # Non-alphanumeric lookarounds allow matching C++, C#, .NET, CI/CD, Node.js cleanly
    # while preventing partial matches inside larger words (e.g. "java" inside "javascript").
    return re.compile(
        rf"(?<![a-z0-9]){re.escape(token)}(?![a-z0-9])",
        flags=re.IGNORECASE,
    )


class SkillExtractor:
    """YAML-driven IT skill extractor with disambiguation for tricky tokens."""

    def __init__(self, skills_config: dict[str, Any]) -> None:
        self.parser_version: str = str(skills_config.get("parser_version", "v1.0.0"))
        self._rules: list[CompiledSkillRule] = []

        for entry in skills_config.get("skills", []):
            name = str(entry["name"]).strip()
            category = str(entry.get("category", "other")).strip()
            compiled: list[re.Pattern[str]] = []

            for alias in entry.get("aliases", []):
                if str(alias).strip():
                    compiled.append(_compile_alias(str(alias)))

            for custom in entry.get("custom_patterns", []):
                if str(custom).strip():
                    compiled.append(re.compile(str(custom)))

            if name and compiled:
                self._rules.append(
                    CompiledSkillRule(name=name, category=category, patterns=tuple(compiled))
                )

    def extract(self, *text_fragments: str | None) -> list[str]:
        """Return sorted unique canonical skill names found across the provided fragments."""
        combined = " \n ".join(strip_html(fragment) for fragment in text_fragments if fragment)
        if not combined.strip():
            return []

        found: set[str] = set()
        for rule in self._rules:
            if any(pat.search(combined) for pat in rule.patterns):
                found.add(rule.name)
        return sorted(found)
