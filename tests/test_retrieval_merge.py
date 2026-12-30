import unittest
from pathlib import Path

from langchain_core.documents import Document

from src.rag.chunking import merge_context, normalize_source_path
from src.rag.standards import (
    build_standards_filter,
    infer_standard_language,
    is_standard_file,
)


def doc(source: str) -> Document:
    return Document(page_content=source, metadata={"source": source})


class MergeContextTests(unittest.TestCase):
    def test_every_strategy_gets_a_slot(self):
        merged = merge_context(
            [
                [doc("same1"), doc("same2")],
                [doc("semantic1"), doc("semantic2")],
                [doc("lexical1"), doc("lexical2"), doc("lexical3")],
            ],
            limit=4,
        )

        self.assertEqual(
            ["same1", "semantic1", "lexical1", "same2"],
            [item.page_content for item in merged],
        )

    def test_duplicates_do_not_use_up_the_budget(self):
        merged = merge_context([[doc("a")], [doc("a"), doc("b")]], limit=2)

        self.assertEqual(["a", "b"], [item.page_content for item in merged])

    def test_empty_input(self):
        self.assertEqual([], merge_context([[], []], limit=4))


class SourcePathTests(unittest.TestCase):
    def test_paths_use_forward_slashes_like_github(self):
        root = Path("repo")

        result = normalize_source_path(str(root), str(root / "src" / "app.py"))

        self.assertEqual("src/app.py", result)


class StandardsTests(unittest.TestCase):
    def test_filter_includes_general_standards(self):
        where = build_standards_filter("python", "owner/repo")

        self.assertEqual({"$in": ["python", "general"]}, where["$and"][0]["lang"])

    def test_language_is_inferred_from_whole_words(self):
        self.assertEqual("python", infer_standard_language("python_code_standards.md"))
        self.assertEqual("general", infer_standard_language("clean_code_standards.md"))
        self.assertEqual("general", infer_standard_language("api_contracts.md"))

    def test_reviewer_instructions_are_not_a_standard(self):
        self.assertFalse(is_standard_file("instructions.md"))
        self.assertTrue(is_standard_file("python_code_standards.md"))


if __name__ == "__main__":
    unittest.main()
