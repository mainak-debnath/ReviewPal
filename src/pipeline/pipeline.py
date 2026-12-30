from __future__ import annotations

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Protocol

from src.core.config import Settings, load_settings
from src.core.deduplication import drop_already_posted
from src.core.models import DiffChunk, ReviewComment
from src.core.processors import chunk_diffs
from src.core.validator import validate_comments
from src.infra.github_client import GitHubClient


class ChunkReviewer(Protocol):
    def review_chunk(self, chunk: DiffChunk) -> list[ReviewComment]: ...


@dataclass(frozen=True)
class ReviewResult:
    comments: list[ReviewComment]
    total_chunks: int
    failed_chunks: int

    @property
    def complete(self) -> bool:
        return self.failed_chunks == 0

    @property
    def summary(self) -> str:
        if self.complete:
            return "AI Code Review"
        return (
            "AI Code Review (incomplete: "
            f"{self.failed_chunks} of {self.total_chunks} diff sections "
            "could not be reviewed)"
        )


class ReviewPipeline:
    def __init__(
        self, settings: Settings, github: GitHubClient, reviewer: ChunkReviewer
    ):
        self.settings = settings
        self.github = github
        self.reviewer = reviewer

    def run(self, dry_run: bool = False) -> ReviewResult:
        chunks = chunk_diffs(self.github.fetch_pr_files())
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
        )

        if dry_run:
            _print_result(result)
        elif result.comments:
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
