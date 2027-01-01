from __future__ import annotations

from dataclasses import dataclass

from src.core.models import DiffChunk, ReviewComment
from src.evaluation.cases import EvalCase

# Reviewers often point at a neighbouring line of the same statement.
LINE_TOLERANCE = 3


@dataclass(frozen=True)
class CaseResult:
    case: EvalCase
    matched: list[ReviewComment]
    # On a clean case these are false alarms. On a buggy one they may be valid
    # remarks about something else, so they need a human look.
    other: list[ReviewComment]
    error: str = ""

    @property
    def caught(self) -> bool:
        return bool(self.matched)


def bug_line_number(case: EvalCase, chunks: list[DiffChunk]) -> int:
    numbers = [
        line.new_line_number
        for chunk in chunks
        for line in chunk.added_lines
        if case.bug_line in line.content
    ]
    if len(numbers) != 1 or numbers[0] is None:
        raise ValueError(f"{case.name}: bug_line must match exactly one added line")
    return numbers[0]


def score_case(
    case: EvalCase, chunks: list[DiffChunk], comments: list[ReviewComment]
) -> CaseResult:
    if case.kind == "clean":
        return CaseResult(case, matched=[], other=comments)

    bug_line = bug_line_number(case, chunks)
    matched, other = [], []
    for comment in comments:
        near = abs(comment.line - bug_line) <= LINE_TOLERANCE
        body = comment.body.lower()
        relevant = any(keyword in body for keyword in case.keywords)
        (matched if near and relevant else other).append(comment)
    return CaseResult(case, matched, other)


def summarize(results: list[CaseResult]) -> dict[str, tuple[int, int]]:
    """Count (hits, total) per measure. Cases that failed to run are left out."""
    finished = [result for result in results if not result.error]

    def caught(kind: str) -> tuple[int, int]:
        group = [result for result in finished if result.case.kind == kind]
        return sum(result.caught for result in group), len(group)

    clean = [result for result in finished if result.case.kind == "clean"]
    return {
        "Bugs caught, same file": caught("local"),
        "Bugs caught, other file needed": caught("cross_file"),
        "Clean changes left alone": (sum(not r.other for r in clean), len(clean)),
    }
