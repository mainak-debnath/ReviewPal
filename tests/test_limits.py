import unittest

from src.core.limits import apply_limits, split_chunk
from src.core.processors import chunk_diffs


def added_file(name: str, lines: list[str]):
    patch = f"@@ -0,0 +1,{len(lines)} @@\n" + "\n".join(f"+{line}" for line in lines)
    return chunk_diffs([{"filename": name, "patch": patch}])[0]


class LimitTests(unittest.TestCase):
    def test_split_keeps_every_line_and_its_number(self):
        chunk = added_file("a.py", [f"x{n} = {n}" for n in range(1, 51)])

        parts = split_chunk(chunk, max_lines=20)

        numbers = [line.new_line_number for part in parts for line in part.added_lines]
        self.assertEqual(list(range(1, 51)), numbers)
        self.assertTrue(all(len(part.lines) <= 20 for part in parts))

    def test_split_prefers_a_blank_line(self):
        lines = [f"x{n} = {n}" for n in range(1, 31)]
        lines[14] = ""

        parts = split_chunk(added_file("a.py", lines), max_lines=20)

        self.assertEqual([15, 15], [len(part.lines) for part in parts])

    def test_sections_past_the_limit_are_reported_once_per_file(self):
        chunks = [
            added_file("a.py", ["x = 1"]),
            added_file("b.py", [f"y{n} = {n}" for n in range(60)]),
        ]

        selected, dropped = apply_limits(chunks, max_lines=20, max_sections=2)

        self.assertEqual(["a.py", "b.py"], [part.file_path for part in selected])
        self.assertEqual(["b.py"], dropped)


if __name__ == "__main__":
    unittest.main()
