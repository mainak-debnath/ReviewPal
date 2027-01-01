from __future__ import annotations

import hashlib
import re

from src.core.models import DiffChunk, ReviewComment

MARKER_RE = re.compile(r"<!-- reviewpal:([0-9a-f]{16}) -->")


def fingerprint(path: str, line_content: str) -> str:
    """
    Identify a commented line by its text rather than its number, which shifts
    between pushes, or the comment body, which the model words differently each run.
    """
    key = f"{path}\n{line_content.strip()}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def drop_already_posted(
    comments: list[ReviewComment],
    chunks: list[DiffChunk],
    existing_bodies: list[str],
) -> list[ReviewComment]:
    """Remove comments on lines already reviewed, and tag the rest for next time."""
    posted = {
        match for body in existing_bodies for match in MARKER_RE.findall(body or "")
    }
    line_contents = {
        (chunk.file_path, line.new_line_number): line.content
        for chunk in chunks
        for line in chunk.added_lines
    }

    fresh: list[ReviewComment] = []
    for comment in comments:
        key = fingerprint(comment.path, line_contents[(comment.path, comment.line)])
        if key in posted:
            continue
        body = f"{comment.body}\n\n<!-- reviewpal:{key} -->"
        fresh.append(comment.model_copy(update={"body": body}))
    return fresh
