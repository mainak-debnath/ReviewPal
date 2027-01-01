from __future__ import annotations

import json
import logging
from typing import Any

from pydantic import ValidationError

from src.core.models import ReviewComment

logger = logging.getLogger(__name__)


class ResponseParseError(ValueError):
    """The model's response could not be read at all."""


def extract_json(content: str) -> Any:
    cleaned = content.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.removeprefix("```json").removeprefix("```")
        cleaned = cleaned.rsplit("```", 1)[0].strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ResponseParseError(f"Model returned invalid JSON: {exc}") from exc


def parse_comments(content: str) -> list[ReviewComment]:
    """Validate comments one at a time so a bad entry does not discard the rest."""
    payload = extract_json(content)
    items = payload.get("comments") if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        raise ResponseParseError("Model response has no list of comments")

    comments: list[ReviewComment] = []
    for item in items:
        try:
            comments.append(ReviewComment.model_validate(item))
        except ValidationError as exc:
            logger.warning("Dropping malformed comment: %s", exc)
    return comments
