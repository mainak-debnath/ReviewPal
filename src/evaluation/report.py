from __future__ import annotations

from src.evaluation.metering import MeteredModel
from src.evaluation.scoring import CaseResult, summarize


def render_report(results: list[CaseResult], usage: MeteredModel, model: str) -> str:
    """Markdown, so it reads well in a terminal and in a GitHub job summary."""
    lines = [f"## Review quality: {model}", "", "| Measure | Result |", "|---|---|"]
    for name, (hits, total) in summarize(results).items():
        if total:
            lines.append(f"| {name} | {hits} of {total} |")
    errors = [result for result in results if result.error]
    if errors:
        lines.append(f"| **Did not run** | {len(errors)} of {len(results)} |")
    lines += [
        f"| Model calls | {usage.calls} |",
        f"| Tokens in / out | {usage.input_tokens:,} / {usage.output_tokens:,} |",
        "",
        "| Case | Kind | Outcome | Other comments |",
        "|---|---|---|---|",
    ]
    for result in results:
        lines.append(
            f"| {result.case.name} | {result.case.kind} | {_outcome(result)} "
            f"| {len(result.other)} |"
        )

    remarks = [(r.case.name, c) for r in results for c in r.other]
    if remarks:
        lines += ["", "### Comments to check by hand", ""]
        lines += [
            f"- **{name}**, line {comment.line}: {' '.join(comment.body.split())}"
            for name, comment in remarks
        ]
    return "\n".join(lines)


def _outcome(result: CaseResult) -> str:
    if result.error:
        return "error"
    if result.case.kind == "clean":
        return "false alarm" if result.other else "ok"
    return "caught" if result.caught else "missed"
