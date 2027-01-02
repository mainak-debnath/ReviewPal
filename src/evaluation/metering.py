from __future__ import annotations

from threading import Lock
from typing import Any


class MeteredModel:
    """Counts calls and tokens made through a LangChain chat model."""

    def __init__(self, model: Any):
        self._model = model
        self._lock = Lock()
        self.calls = 0
        self.input_tokens = 0
        self.output_tokens = 0

    def invoke(self, prompt: str) -> Any:
        response = self._model.invoke(prompt)
        usage = getattr(response, "usage_metadata", None) or {}
        with self._lock:
            self.calls += 1
            self.input_tokens += usage.get("input_tokens", 0)
            self.output_tokens += usage.get("output_tokens", 0)
        return response
