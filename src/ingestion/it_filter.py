import re
from typing import Any


def _compile_keyword_pattern(keywords: list[str]) -> re.Pattern[str]:
    escaped = []
    for kw in keywords:
        token = kw.strip().lower()
        if not token:
            continue
        # Use non-alphanumeric boundaries so tokens like C++, C#, .NET, UI/UX match reliably.
        escaped.append(rf"(?<![a-z0-9]){re.escape(token)}(?![a-z0-9])")
    if not escaped:
        return re.compile(r"$^")
    return re.compile("|".join(escaped), flags=re.IGNORECASE)


class ITJobFilter:
    """Transparent config-driven filter to separate IT roles from non-IT roles."""

    def __init__(self, config: dict[str, Any]) -> None:
        self._include_functions: frozenset[str] = frozenset(
            item.strip().lower() for item in config.get("include_functions", []) if item.strip()
        )
        self._strong_tech_pattern = _compile_keyword_pattern(
            config.get("strong_tech_keywords", [])
        )
        self._include_title_pattern = _compile_keyword_pattern(
            config.get("include_title_keywords", [])
        )
        self._exclude_title_pattern = _compile_keyword_pattern(
            config.get("exclude_title_keywords", [])
        )

    def is_it_job(self, title: str, function_label: str | None = None) -> bool:
        normalized_title = (title or "").strip()
        if not normalized_title:
            return False

        has_strong_tech = bool(self._strong_tech_pattern.search(normalized_title))
        if self._exclude_title_pattern.search(normalized_title) and not has_strong_tech:
            return False

        if has_strong_tech:
            return True

        normalized_function = (function_label or "").strip().lower()
        if normalized_function and normalized_function in self._include_functions:
            return True

        return bool(self._include_title_pattern.search(normalized_title))
