"""Review every seeded case with the real model and report what was caught."""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT))

DEMO_REPO = ROOT / "samples" / "python_demo_repo"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--kind", choices=["local", "cross_file", "clean"], help="Run one kind only."
    )
    parser.add_argument("--limit", type=int, help="Run at most this many cases.")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        # Set before the imports below, which read it: keeps the real index clean.
        os.environ["REVIEW_DB_DIR"] = str(Path(temp) / "db")
        return run(Path(temp), args.kind, args.limit)


def run(workspace: Path, kind: str | None, limit: int | None) -> int:
    from src.agents.review_agent import PRReviewAgent
    from src.core.config import load_settings
    from src.core.processors import chunk_diffs
    from src.core.validator import validate_comments
    from src.evaluation.cases import ALL_CASES
    from src.evaluation.metering import MeteredModel
    from src.evaluation.report import render_report
    from src.evaluation.scoring import CaseResult, score_case
    from src.evaluation.workspace import apply_case

    settings = load_settings()
    cases = [case for case in ALL_CASES if kind in (None, case.kind)][:limit]

    agent = PRReviewAgent(repo_id="")
    usage = MeteredModel(agent.llm)
    prepared = []
    for case in cases:
        # Each case gets its own index, holding the changed repository. Coding
        # standards are left out so they cannot give a bug away.
        repo = workspace / case.name
        chunks = chunk_diffs([apply_case(case, DEMO_REPO, repo)])
        agent.code_retriever.index_repository(str(repo), repo_id=case.name)
        prepared.append((case, chunks))

    def evaluate(item) -> CaseResult:
        case, chunks = item
        reviewer = PRReviewAgent(
            repo_id=case.name,
            llm=usage,
            code_retriever=agent.code_retriever,
            standards_retriever=agent.standards_retriever,
        )
        try:
            comments = [c for chunk in chunks for c in reviewer.review_chunk(chunk)]
        except Exception as exc:
            print(f"{case.name} did not run: {exc}", file=sys.stderr)
            return CaseResult(case, matched=[], other=[], error=str(exc))
        valid = validate_comments(comments, chunks, settings.min_comment_confidence)
        return score_case(case, chunks, valid)

    with ThreadPoolExecutor(max_workers=settings.max_workers) as executor:
        results = list(executor.map(evaluate, prepared))

    print(render_report(results, usage, settings.llm_model))
    return 1 if any(result.error for result in results) else 0


if __name__ == "__main__":
    sys.exit(main())
