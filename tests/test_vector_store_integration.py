"""Exercises the real Chroma store with fake embeddings, so no API key is needed."""

import contextlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HAS_CHROMA = all(
    importlib.util.find_spec(name)
    for name in ("langchain_chroma", "langchain_google_genai")
)


@unittest.skipUnless(HAS_CHROMA, "vector store dependencies are not installed")
class VectorStoreIntegrationTests(unittest.TestCase):
    def setUp(self):
        from langchain_core.embeddings import DeterministicFakeEmbedding

        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

        embeddings = DeterministicFakeEmbedding(size=32)
        for module in ("code_retriever", "standards_retriever"):
            for target, value in (
                ("DB_DIR", self.root / "db"),
                ("get_embeddings", lambda: embeddings),
            ):
                patcher = mock.patch(f"src.rag.{module}.{target}", value)
                patcher.start()
                self.addCleanup(patcher.stop)

    def write(self, relative_path: str, content: str) -> None:
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def test_same_file_context_is_found_by_github_style_path(self):
        from src.rag.code_retriever import CodeRetriever

        self.write("repo/src/app.py", "def handler():\n    return 1\n")
        retriever = CodeRetriever()

        with contextlib.redirect_stdout(io.StringIO()):
            retriever.index_repository(str(self.root / "repo"), "o/r")
        context = retriever.get_relevant_context(
            "handler", ".py", "o/r", file_path="src/app.py", changed_lines=[1]
        )

        self.assertIn("src/app.py", context)

    def test_agent_passes_retrieved_context_to_the_verifier(self):
        from src.agents.review_agent import PRReviewAgent
        from src.core.processors import chunk_diffs

        self.write("repo/src/pricing.py", "class PricingService:\n    pass\n")
        comment = '{"comments": [{"path": "src/app.py", "line": 1, "body": "x", "confidence": 0.9}]}'
        keep = '{"should_keep": true, "confidence": 0.9}'
        model = mock.Mock()
        model.invoke.side_effect = [mock.Mock(content=comment), mock.Mock(content=keep)]
        chunk = chunk_diffs(
            [{"filename": "src/app.py", "patch": "@@ -0,0 +1,1 @@\n+total = 1\n"}]
        )[0]

        with mock.patch.dict("os.environ", {"GEMINI_API_KEY": "fake"}):
            with mock.patch.object(PRReviewAgent, "_init_llm", return_value=model):
                agent = PRReviewAgent(repo_id="o/r")
            with contextlib.redirect_stdout(io.StringIO()):
                agent.code_retriever.index_repository(str(self.root / "repo"), "o/r")
            comments = agent.review_chunk(chunk)

        self.assertEqual(1, len(comments))
        self.assertIn("class PricingService", model.invoke.call_args_list[1].args[0])

    def test_quality_eval_runs_end_to_end(self):
        from scripts.run_quality_eval import run
        from src.agents.review_agent import PRReviewAgent

        generated = '{"comments": [{"path": "src/checkout/pricing.py", "line": 12, "body": "Ignores quantity", "confidence": 0.9}]}'
        keep = '{"should_keep": true, "confidence": 0.9}'
        model = mock.Mock()
        model.invoke.side_effect = lambda prompt: mock.Mock(
            content=keep if "Generated comment:" in prompt else generated,
            usage_metadata={"input_tokens": 100, "output_tokens": 10},
        )
        output = io.StringIO()

        environment = {"GEMINI_API_KEY": "fake", "INDEXING_BATCH_SLEEP_MS": "0"}
        with mock.patch.dict("os.environ", environment):
            with mock.patch.object(PRReviewAgent, "_init_llm", return_value=model):
                with contextlib.redirect_stdout(output):
                    exit_code = run(self.root / "eval", kind="local", limit=1)

        self.assertEqual(0, exit_code)
        self.assertIn("| Bugs caught, same file | 1 of 1 |", output.getvalue())
        self.assertIn("| Model calls | 2 |", output.getvalue())

    def test_general_and_language_standards_are_both_retrieved(self):
        from src.rag.standards_retriever import StandardsRetriever

        self.write("standards/python_code_standards.md", "PYTHON RULE")
        self.write("standards/clean_code_standards.md", "GENERAL RULE")
        self.write("standards/instructions.md", "PROMPT ONLY")
        retriever = StandardsRetriever()

        with contextlib.redirect_stdout(io.StringIO()):
            retriever.index_standards(str(self.root / "standards"), "o/r")
        rules = retriever.get_relevant_rules("rule", ".py", "o/r")

        self.assertIn("PYTHON RULE", rules)
        self.assertIn("GENERAL RULE", rules)
        self.assertNotIn("PROMPT ONLY", rules)


if __name__ == "__main__":
    unittest.main()
