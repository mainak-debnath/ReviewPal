from __future__ import annotations

from typing import Iterable

from src.core.models import DiffChunk


def split_chunk(chunk: DiffChunk, max_lines: int) -> list[DiffChunk]:
    """Split an oversized hunk, preferring blank lines. Each line keeps its number."""
    parts: list[DiffChunk] = []
    start = 0
    while start < len(chunk.lines):
        end = min(start + max_lines, len(chunk.lines))
        if end < len(chunk.lines):
            # Look for a natural break in the second half of the window.
            for index in range(end, start + max_lines // 2, -1):
                if not chunk.lines[index - 1].content.strip():
                    end = index
                    break
        part = DiffChunk(chunk.file_path, chunk.header, chunk.lines[start:end])
        if part.added_lines:
            parts.append(part)
        start = end
    return parts


def apply_limits(
    chunks: list[DiffChunk], *, max_lines: int, max_sections: int
) -> tuple[list[DiffChunk], list[str]]:
    """Return the sections to review and the files that were cut off by the limit."""
    sections = [part for chunk in chunks for part in split_chunk(chunk, max_lines)]
    dropped = sections[max_sections:]
    return sections[:max_sections], unique(part.file_path for part in dropped)


def unique(items: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(items))
