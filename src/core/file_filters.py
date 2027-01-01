from __future__ import annotations

from pathlib import PurePosixPath

SKIPPED_SUFFIXES = {".md", ".css", ".scss", ".txt", ".json", ".yml", ".yaml", ".lock"}
SKIPPED_NAMES = {"go.sum"}
VENDORED_DIRECTORIES = {"node_modules", "vendor", "dist", "site-packages"}
GENERATED_ENDINGS = (
    ".min.js",
    ".generated.ts",
    ".generated.cs",
    ".designer.cs",
    ".g.cs",
    "_pb2.py",
    "_pb2_grpc.py",
)
TEST_DIRECTORIES = {"tests", "test", "__tests__"}
TEST_NAME_ENDINGS = ("_test", ".test", ".spec")


def should_skip_file(file_path: str) -> bool:
    """Skip non-code, generated, vendored and test files. Paths use GitHub's forward slashes."""
    path = PurePosixPath(file_path)
    name = path.name.lower()
    if path.suffix.lower() in SKIPPED_SUFFIXES or name in SKIPPED_NAMES:
        return True
    if name.endswith(GENERATED_ENDINGS):
        return True
    if any(
        part.lower() in TEST_DIRECTORIES | VENDORED_DIRECTORIES
        for part in path.parts[:-1]
    ):
        return True

    stem = path.stem
    if stem.lower().startswith("test_") or stem.lower().endswith(TEST_NAME_ENDINGS):
        return True
    # C# convention, e.g. OrderServiceTests.cs
    return path.suffix.lower() == ".cs" and stem.endswith("Tests")
