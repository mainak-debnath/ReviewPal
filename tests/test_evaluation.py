import tempfile
import unittest
from pathlib import Path

from src.core.models import ReviewComment
from src.core.processors import chunk_diffs
from src.evaluation.cases import ALL_CASES, EvalCase
from src.evaluation.metering import MeteredModel
from src.evaluation.report import render_report
from src.evaluation.scoring import (
    CaseResult,
    bug_line_number,
    score_case,
    summarize,
)
from src.evaluation.workspace import apply_case

DEMO_REPO = Path(__file__).resolve().parents[1] / "samples" / "python_demo_repo"


def comment(line: int, body: str) -> ReviewComment:
    return ReviewComment(path="a.py", line=line, body=body)


class EvalCaseTests(unittest.TestCase):
    def test_every_case_applies_compiles_and_locates_its_bug(self):
        with tempfile.TemporaryDirectory() as temp:
            for case in ALL_CASES:
                with self.subTest(case=case.name):
                    repo = Path(temp) / case.name
                    chunks = chunk_diffs([apply_case(case, DEMO_REPO, repo)])

                    compile((repo / case.path).read_text("utf-8"), case.path, "exec")
                    self.assertTrue(chunks)
                    if case.kind == "clean":
                        self.assertEqual(("", ()), (case.bug_line, case.keywords))
                    else:
                        self.assertTrue(case.keywords)
                        bug_line_number(case, chunks)

    def test_names_are_unique(self):
        names = [case.name for case in ALL_CASES]
        self.assertEqual(len(names), len(set(names)))


class ScoringTests(unittest.TestCase):
    CASE = EvalCase(
        name="x", kind="local", path="a.py", after="", bug_line="bad", keywords=("zero",)
    )
    CHUNKS = chunk_diffs(
        [{"filename": "a.py", "patch": "@@ -0,0 +1,2 @@\n+ok\n+bad\n"}]
    )

    def test_a_match_needs_both_the_place_and_the_topic(self):
        result = score_case(
            self.CASE,
            self.CHUNKS,
            [comment(1, "Zero is allowed"), comment(2, "Rename"), comment(9, "Zero")],
        )

        self.assertEqual(["Zero is allowed"], [c.body for c in result.matched])
        self.assertEqual(2, len(result.other))

    def test_failed_cases_do_not_count_as_misses(self):
        summary = summarize(
            [
                score_case(self.CASE, self.CHUNKS, [comment(2, "zero")]),
                CaseResult(self.CASE, [], [], error="429"),
            ]
        )

        self.assertEqual((1, 1), summary["Bugs caught, same file"])

    def test_report_shows_matched_and_other_comments(self):
        result = score_case(
            self.CASE, self.CHUNKS, [comment(2, "Zero slips by"), comment(2, "Rename")]
        )

        report = render_report([result], MeteredModel(None), "model")

        catches, others = report.split("### Other comments")
        self.assertIn("Zero slips by", catches)
        self.assertIn("Rename", others)


if __name__ == "__main__":
    unittest.main()
