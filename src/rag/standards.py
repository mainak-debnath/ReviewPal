from __future__ import annotations

import re

# Prompt instructions for the reviewer. They are always sent in full, so they are
# not indexed as a retrievable coding standard.
REVIEWER_INSTRUCTIONS_FILE = "instructions.md"

LANGUAGE_ALIASES = {
    "typescript": {"typescript", "ts", "angular"},
    "javascript": {"javascript", "js"},
    "csharp": {"csharp", "cs", "c#"},
    "python": {"python", "py"},
}


def is_standard_file(filename: str) -> bool:
    return (
        filename.endswith(".md")
        and not filename.startswith(".")
        and filename != REVIEWER_INSTRUCTIONS_FILE
    )


def infer_standard_language(filename: str) -> str:
    words = set(re.split(r"[^a-z#]+", filename.lower()))
    for language, aliases in LANGUAGE_ALIASES.items():
        if words & aliases:
            return language
    return "general"


def build_standards_filter(lang: str, repo_id: str) -> dict:
    """Match both the language's own standards and the general ones."""
    return {"$and": [{"lang": {"$in": [lang, "general"]}}, {"repo_id": repo_id}]}
