from __future__ import annotations

import os

from langchain_google_genai import ChatGoogleGenerativeAI

from src.agents.verifier import CommentVerifier, LanguageModel
from src.core.config import STANDARDS_DIR, load_settings
from src.core.models import (
    DiffChunk,
    RetrievalContext,
    ReviewComment,
)
from src.core.processors import format_chunk
from src.core.response_parser import parse_comments
from src.rag.code_retriever import CodeRetriever
from src.rag.standards import REVIEWER_INSTRUCTIONS_FILE
from src.rag.standards_retriever import StandardsRetriever


class PRReviewAgent:
    def __init__(
        self,
        repo_id: str,
        llm: LanguageModel | None = None,
        code_retriever: CodeRetriever | None = None,
        standards_retriever: StandardsRetriever | None = None,
    ):
        self.settings = load_settings()
        self.settings.require("gemini_api_key")
        self.llm = llm or self._init_llm()
        self.verifier = CommentVerifier(self.llm)
        self.repo_id = repo_id
        self.instructions = self._load_standards_file(REVIEWER_INSTRUCTIONS_FILE)
        self.code_retriever = code_retriever or CodeRetriever()
        self.standards_retriever = standards_retriever or StandardsRetriever()

    def _init_llm(self):
        return ChatGoogleGenerativeAI(
            model=self.settings.llm_model,
            temperature=0,
            google_api_key=self.settings.gemini_api_key,
        )

    def _load_standards_file(self, filename: str) -> str:
        path = STANDARDS_DIR / filename
        if not path.exists():
            return ""
        return path.read_text(encoding="utf-8")

    def review_chunk(self, chunk: DiffChunk) -> list[ReviewComment]:
        file_ext = os.path.splitext(chunk.file_path)[1]
        if not chunk.added_lines:
            return []

        retrieval_context = self._build_retrieval_context(chunk, file_ext)
        candidates = self._generate_comments(chunk, retrieval_context)
        # Each candidate costs a verification call, so only the strongest go on.
        candidates.sort(key=lambda comment: comment.rank_score, reverse=True)
        candidates = candidates[: self.settings.max_comments_per_section]
        return self.verifier.verify(chunk, retrieval_context, candidates)

    def _build_retrieval_context(
        self, chunk: DiffChunk, file_ext: str
    ) -> RetrievalContext:
        query = self._build_query(chunk)
        return RetrievalContext(
            code_context=self.code_retriever.get_relevant_context(
                query,
                file_ext,
                self.repo_id,
                k=self.settings.generation_context_limit,
                file_path=chunk.file_path,
                changed_lines=[
                    line.new_line_number
                    for line in chunk.added_lines
                    if line.new_line_number is not None
                ],
            ),
            standards_context=self.standards_retriever.get_relevant_rules(
                query,
                file_ext,
                self.repo_id,
                k=self.settings.generation_context_limit,
            ),
        )

    def _build_query(self, chunk: DiffChunk) -> str:
        added_lines = "\n".join(line.content for line in chunk.added_lines[:40])
        context_lines = "\n".join(line.content for line in chunk.context_lines[-20:])
        return (
            f"File: {chunk.file_path}\n\nAdded Code:\n{added_lines}\n\n"
            f"Nearby Context:\n{context_lines}"
        )

    def _generate_comments(
        self, chunk: DiffChunk, retrieval_context: RetrievalContext
    ) -> list[ReviewComment]:
        prompt = f"""
You are reviewing a pull request diff for high-signal issues only.

Return JSON only with this shape:
{{
  "comments": [
    {{
      "path": "{chunk.file_path}",
      "line": 123,
      "body": "Explain the issue and suggest a fix.",
      "severity": "low|medium|high",
      "category": "bug|security|performance|maintainability",
      "confidence": 0.0
    }}
  ]
}}

Rules:
- Only comment on newly added lines.
- Skip style nitpicks and low-confidence concerns.
- Comments must be actionable and directly tied to the line.
- Return an empty comments list if there are no worthwhile issues.

Review Instructions:
{self.instructions}

Relevant Code Context:
{retrieval_context.code_context}

Relevant Standards:
{retrieval_context.standards_context}

PR Diff:
{format_chunk(chunk)}
"""
        response = self.llm.invoke(prompt)
        return parse_comments(response.content)
