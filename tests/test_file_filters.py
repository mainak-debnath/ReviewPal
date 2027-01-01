import unittest

from src.core.file_filters import should_skip_file


class ShouldSkipFileTests(unittest.TestCase):
    def test_skips_tests_at_any_depth_and_non_code_files(self):
        for path in [
            "tests/test_validator.py",
            "src/tests/helpers.py",
            "pkg/test_api.py",
            "web/app.spec.ts",
            "Shop/OrderServiceTests.cs",
            "README.md",
            ".github/workflows/ci.yml",
            "poetry.lock",
            "web/app.min.js",
            "api/orders_pb2.py",
            "vendor/lib/client.py",
        ]:
            with self.subTest(path=path):
                self.assertTrue(should_skip_file(path))

    def test_reviews_source_files_that_merely_mention_test(self):
        for path in ["src/contest.py", "src/latest.py", "src/testing_utils.py"]:
            with self.subTest(path=path):
                self.assertFalse(should_skip_file(path))


if __name__ == "__main__":
    unittest.main()
