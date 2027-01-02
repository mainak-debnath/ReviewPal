import unittest

from src.core.response_parser import ResponseParseError, parse_comments


class ParseCommentsTests(unittest.TestCase):
    def test_keeps_valid_comments_when_one_is_malformed(self):
        content = """```json
{"comments": [
  {"path": "a.py", "line": 1, "body": "Real issue", "severity": "High", "category": "Bug"},
  {"path": "a.py", "line": "unknown", "body": "Broken entry"}
]}
```"""

        with self.assertLogs("src.core.response_parser", level="WARNING"):
            comments = parse_comments(content)

        self.assertEqual(["Real issue"], [comment.body for comment in comments])
        self.assertEqual(("high", "bug"), (comments[0].severity, comments[0].category))

    def test_reads_a_response_split_into_parts(self):
        parts = [
            {"type": "text", "text": '{"comments": [{"path": "a.py", '},
            '"line": 1, "body": "Issue"}]}',
        ]

        self.assertEqual(["Issue"], [comment.body for comment in parse_comments(parts)])

    def test_unreadable_response_is_an_error_not_an_empty_review(self):
        for content in ["not json", '{"unexpected": true}']:
            with self.subTest(content=content):
                with self.assertRaises(ResponseParseError):
                    parse_comments(content)


if __name__ == "__main__":
    unittest.main()
