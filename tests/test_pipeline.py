import contextlib
import io
import json
import unittest

import httpx

from src.core.config import Settings
from src.core.models import ReviewComment
from src.infra.github_client import GitHubClient, GitHubError
from src.pipeline.pipeline import ReviewPipeline

PATCH = "@@ -1,1 +1,2 @@\n+risky_call()\n context\n"


class FakeGitHub:
    """Stands in for the GitHub API and remembers posted reviews."""

    def __init__(self, files=("src/a.py",), status=200):
        self.files = [{"filename": name, "patch": PATCH} for name in files]
        self.status = status
        self.reviews = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        if self.status != 200:
            return httpx.Response(self.status)
        if request.url.path.endswith("/files"):
            return httpx.Response(200, json=self.files)
        if request.url.path.endswith("/comments"):
            posted = [c for review in self.reviews for c in review["comments"]]
            return httpx.Response(200, json=posted)
        self.reviews.append(json.loads(request.content))
        return httpx.Response(200, json={})


class FakeReviewer:
    def __init__(self, failing_path=None):
        self.failing_path = failing_path

    def review_chunk(self, chunk):
        if chunk.file_path == self.failing_path:
            raise RuntimeError("429 rate limit")
        return [
            ReviewComment(path=chunk.file_path, line=1, body="Issue", confidence=0.9)
        ]


def run(fake, reviewer=None, dry_run=False, **settings):
    client = GitHubClient("token", "o/r", "1", transport=httpx.MockTransport(fake.handle))
    pipeline = ReviewPipeline(Settings(**settings), client, reviewer or FakeReviewer())
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return pipeline.run(dry_run=dry_run)


class ReviewPipelineTests(unittest.TestCase):
    def test_second_run_does_not_repeat_comments(self):
        fake = FakeGitHub()

        run(fake)
        second = run(fake)

        self.assertEqual(1, len(fake.reviews))
        self.assertEqual([], second.comments)

    def test_partial_failure_posts_the_rest_and_says_so(self):
        fake = FakeGitHub(files=("src/a.py", "src/b.py"))

        result = run(fake, FakeReviewer(failing_path="src/b.py"))

        self.assertFalse(result.complete)
        self.assertIn("incomplete: 1 of 2", fake.reviews[0]["body"])

    def test_files_over_the_limit_are_named_in_the_review(self):
        fake = FakeGitHub(files=("src/a.py", "src/b.py"))

        result = run(fake, max_sections_per_pr=1)

        self.assertTrue(result.complete)
        self.assertEqual(["src/b.py"], result.not_fully_reviewed)
        self.assertIn("`src/b.py`", fake.reviews[0]["body"])

    def test_a_file_too_large_for_github_to_diff_is_reported(self):
        fake = FakeGitHub(files=())
        fake.files = [{"filename": "src/huge.py", "changes": 9000, "status": "added"}]

        run(fake)

        self.assertIn("`src/huge.py`", fake.reviews[0]["body"])

    def test_skipped_files_do_not_use_up_the_limit(self):
        fake = FakeGitHub(files=("poetry.lock", "src/a.py"))

        result = run(fake, max_sections_per_pr=1)

        self.assertEqual(["src/a.py"], [c.path for c in result.comments])
        self.assertEqual([], result.not_fully_reviewed)

    def test_dry_run_posts_nothing(self):
        fake = FakeGitHub()

        result = run(fake, dry_run=True)

        self.assertEqual(1, len(result.comments))
        self.assertEqual([], fake.reviews)

    def test_github_failure_is_raised_not_reported_as_an_empty_pr(self):
        with self.assertRaises(GitHubError):
            run(FakeGitHub(status=500))


if __name__ == "__main__":
    unittest.main()
