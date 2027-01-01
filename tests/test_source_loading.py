import tempfile
import unittest
from pathlib import Path

from src.rag.chunking import load_supported_source_files


class LoadSourceFilesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        # The checkout sits under a folder whose name is excluded inside a repo.
        self.repo = Path(temp.name) / "build" / "repo"

    def write(self, relative_path: str, content: bytes = b"x = 1\n") -> None:
        path = self.repo / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    def loaded(self) -> list[str]:
        return [
            Path(doc.metadata["source"]).relative_to(self.repo).as_posix()
            for doc in load_supported_source_files(str(self.repo))
        ]

    def test_skips_dependencies_and_hidden_folders_inside_the_repo(self):
        for path in [
            "src/app.py",
            ".venv/lib.py",
            "web/node_modules/lib.js",
            "build/out.py",
            "notes.txt",
        ]:
            self.write(path)

        self.assertEqual(["src/app.py"], self.loaded())

    def test_a_file_that_is_not_utf8_does_not_stop_indexing(self):
        self.write("legacy.py", b"name = '\xe9'\n")
        self.write("ok.py")

        self.assertEqual(["legacy.py", "ok.py"], self.loaded())


if __name__ == "__main__":
    unittest.main()
