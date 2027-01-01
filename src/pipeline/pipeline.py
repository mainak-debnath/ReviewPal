from __future__ import annotations

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Any, Protocol

from src.core.config import Settings, load_settings
from src.core.deduplication import drop_already_posted
from src.core.file_filters import should_skip_file
from src.core.limits import apply_limits, unique
from src.core.models import DiffChunk, ReviewComment
from src.core.processors import chunk_diffs
from src.core.validator import validate_comments
from src.infra.github_client import GitHubClient

MAX_LISTED_FILES = 10


class ChunkReviewer(Protocol):
    def review_chunk(self, chunk: DiffChunk) -> list[ReviewComment]: ...


@dataclass(frozen=True)
class ReviewResult:
    comments: list[ReviewComment]
    total_chunks: int
    failed_chunks: int
    # Files left out on purpose, because of a limit. Not a failure.
    not_fully_reviewed: list[str] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        return self.failed_chunks == 0

    @property
    def summary(self) -> str:
        lines = ["AI Code Review"]
        if not self.complete:
            lines = [
                "AI Code Review (incomplete: "
                f"{self.failed_chunks} of {self.total_chunks} diff sections "
                "could not be reviewed)"
            ]
        if self.not_fully_reviewed:
            shown = self.not_fully_reviewed[:MAX_LISTED_FILES]
            lines.append("\nNot fully reviewed because of size limits:")
            lines.extend(f"- `{path}`" for path in shown)
            hidden = len(self.not_fully_reviewed) - len(shown)
            if hidden:
                lines.append(f"- and {hidden} more")
        return "\n".join(lines)


class ReviewPipeline:
    def __init__(
        self, settings: Settings, github: GitHubClient, reviewer: ChunkReviewer
    ):
        self.settings = settings
        self.github = github
        self.reviewer = reviewer

    def run(self, dry_run: bool = False) -> ReviewResult:
        files = [
            file
            for file in self.github.fetch_pr_files()
            if not should_skip_file(file["filename"])
        ]
        chunks, over_limit = apply_limits(
            chunk_diffs(files),
            max_lines=self.settings.max_lines_per_section,
            max_sections=self.settings.max_sections_per_pr,
        )
        print(f"Reviewing {len(chunks)} diff sections...")

        comments, failed = self._review(chunks)
        valid = validate_comments(
            comments, chunks, min_confidence=self.settings.min_comment_confidence
        )
        existing = [item.get("body", "") for item in self.github.fetch_review_comments()]
        result = ReviewResult(
            comments=drop_already_posted(valid, chunks, existing),
            total_chunks=len(chunks),
            failed_chunks=failed,
            not_fully_reviewed=unique(
                [file["filename"] for file in files if _patch_omitted(file)]
                + over_limit
            ),
        )

        if dry_run:
            _print_result(result)
        elif result.comments or result.not_fully_reviewed:
            self.github.post_review(result.summary, result.comments)
            print(f"Posted {len(result.comments)} comments.")
        else:
            print("No new comments to post.")
        return result

    def _review(self, chunks: list[DiffChunk]) -> tuple[list[ReviewComment], int]:
        comments: list[ReviewComment] = []
        failed = 0

        with ThreadPoolExecutor(max_workers=self.settings.max_workers) as executor:
            futures = {
                executor.submit(self.reviewer.review_chunk, chunk): chunk
                for chunk in chunks
            }
            for future in as_completed(futures):
                try:
                    comments.extend(future.result())
                except Exception as exc:
                    # One failed section must not lose the rest of the review.
                    failed += 1
                    chunk = futures[future]
                    print(
                        f"Review failed for {chunk.file_path} {chunk.header}: {exc}",
                        file=sys.stderr,
                    )

        return comments, failed


def _patch_omitted(file: dict[str, Any]) -> bool:
    """GitHub reports changed lines but leaves out the diff when it is too large."""
    return (
        not file.get("patch")
        and file.get("changes", 0) > 0
        and file.get("status") != "removed"
    )


def _print_result(result: ReviewResult) -> None:
    print(f"\n[dry run] {result.summary}: {len(result.comments)} comments")
    for comment in result.comments:
        print(
            f"\n{comment.path}:{comment.line} "
            f"[{comment.severity} {comment.category}]\n{comment.body}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Review a GitHub pull request.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the review instead of posting it to GitHub.",
    )
    args = parser.parse_args()

    # Imported here so the pipeline can be tested without the model and vector store.
    from src.agents.review_agent import PRReviewAgent

    settings = load_settings()
    github = GitHubClient(
        settings.github_token, settings.github_repo, settings.pr_number
    )
    pipeline = ReviewPipeline(
        settings, github, PRReviewAgent(repo_id=settings.github_repo)
    )
    result = pipeline.run(dry_run=args.dry_run)
    return 0 if result.complete else 1


if __name__ == "__main__":
    sys.exit(main())
