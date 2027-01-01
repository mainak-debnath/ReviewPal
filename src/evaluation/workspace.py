from __future__ import annotations

import difflib
import shutil
from pathlib import Path

from src.evaluation.cases import EvalCase


def apply_case(case: EvalCase, source_repo: Path, destination: Path) -> dict[str, str]:
    """Copy the repository, apply the case, and return the change as GitHub would."""
    shutil.copytree(source_repo, destination)
    target = destination / case.path

    if case.before:
        original = target.read_text(encoding="utf-8")
        if original.count(case.before) != 1:
            raise ValueError(f"{case.name}: edit must match exactly once")
        changed = original.replace(case.before, case.after)
    else:
        if target.exists():
            raise ValueError(f"{case.name}: {case.path} already exists")
        original, changed = "", case.after

    target.write_text(changed, encoding="utf-8", newline="\n")
    diff = difflib.unified_diff(
        original.splitlines(), changed.splitlines(), lineterm="", n=3
    )
    # The first two lines name the files. GitHub's patches start at the hunk.
    return {"filename": case.path, "patch": "\n".join(list(diff)[2:])}
