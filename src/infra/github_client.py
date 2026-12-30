from __future__ import annotations

from typing import Any

import httpx

from src.core.models import ReviewComment

PAGE_SIZE = 100


class GitHubError(RuntimeError):
    """A GitHub API call failed."""


class GitHubClient:
    """The parts of the GitHub pull request API that a review needs."""

    def __init__(
        self,
        token: str,
        repo: str,
        pr_number: str,
        transport: httpx.BaseTransport | None = None,
    ):
        if not token:
            raise ValueError("TOKEN_GITHUB is not set.")
        if not repo:
            raise ValueError("GITHUB_REPO is not set.")
        if not pr_number:
            raise ValueError("PR_NUMBER is not set.")

        self._client = httpx.Client(
            base_url=f"https://api.github.com/repos/{repo}/pulls/{pr_number}",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
            },
            timeout=httpx.Timeout(30.0, connect=10.0),
            transport=transport,
        )

    def fetch_pr_files(self) -> list[dict[str, Any]]:
        """Files changed by the PR. Binary and oversized files have no patch."""
        return [item for item in self._get_all("/files") if item.get("patch")]

    def fetch_review_comments(self) -> list[dict[str, Any]]:
        return self._get_all("/comments")

    def post_review(self, body: str, comments: list[ReviewComment]) -> None:
        payload = {
            "body": body,
            "event": "COMMENT",
            "comments": [
                {
                    "path": comment.path,
                    "line": comment.line,
                    "side": "RIGHT",
                    "body": comment.body,
                }
                for comment in comments
            ],
        }
        self._request("POST", "/reviews", json=payload)

    def _get_all(self, path: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        page = 1
        while True:
            batch = self._request(
                "GET", path, params={"page": page, "per_page": PAGE_SIZE}
            ).json()
            items.extend(batch)
            if len(batch) < PAGE_SIZE:
                return items
            page += 1

    def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            response = self._client.request(method, path, **kwargs)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise GitHubError(f"GitHub {method} {path} failed: {exc}") from exc
        return response
