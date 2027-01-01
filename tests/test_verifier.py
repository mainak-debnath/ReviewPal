import contextlib
import io
import json
import unittest
from types import SimpleNamespace

from src.agents.verifier import CommentVerifier
from src.core.models import RetrievalContext, ReviewComment
from src.core.processors import chunk_diffs

CHUNK = chunk_diffs(
    [{"filename": "src/a.py", "patch": "@@ -1,1 +1,2 @@\n+total = sum(prices)\n context\n"}]
)[0]
CONTEXT = RetrievalContext(
    code_context="class PricingService: ...", standards_context="REUSE SERVICES"
)


class FakeModel:
    def __init__(self, reply):
        self.reply = reply
        self.prompts = []

    def invoke(self, prompt):
        self.prompts.append(prompt)
        return SimpleNamespace(content=self.reply)


def decision(should_keep=True, confidence=0.9):
    return json.dumps(
        {"should_keep": should_keep, "confidence": confidence, "reason": "because"}
    )


def verify(model, line=1, confidence=0.8):
    comment = ReviewComment(
        path="src/a.py", line=line, body="Use PricingService", confidence=confidence
    )
    with contextlib.redirect_stdout(io.StringIO()):
        return CommentVerifier(model).verify(CHUNK, CONTEXT, [comment])


class CommentVerifierTests(unittest.TestCase):
    def test_sees_the_same_context_as_the_generator(self):
        model = FakeModel(decision())

        verify(model)

        self.assertIn("class PricingService", model.prompts[0])
        self.assertIn("REUSE SERVICES", model.prompts[0])

    def test_can_lower_confidence(self):
        result = verify(FakeModel(decision(confidence=0.4)))

        self.assertEqual(0.4, result[0].confidence)

    def test_cannot_raise_confidence(self):
        result = verify(FakeModel(decision(confidence=1.0)), confidence=0.7)

        self.assertEqual(0.7, result[0].confidence)

    def test_drops_rejected_and_unreadable_decisions(self):
        self.assertEqual([], verify(FakeModel(decision(should_keep=False))))
        self.assertEqual([], verify(FakeModel("not json")))

    def test_does_not_spend_a_call_on_a_line_that_was_not_added(self):
        model = FakeModel(decision())

        self.assertEqual([], verify(model, line=2))
        self.assertEqual([], model.prompts)


if __name__ == "__main__":
    unittest.main()
