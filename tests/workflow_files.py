# SPDX-License-Identifier: Apache-2.0
"""Reads workflow files as text for the tests. The standard library has no YAML parser."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JOB = re.compile(r"^  ([A-Za-z0-9_-]+):[ \t]*$", re.MULTILINE)


def jobs(path: Path) -> dict[str, str]:
    """Returns the text of each job by name, without comment lines."""
    text = path.read_text(encoding="utf-8").partition("\njobs:\n")[2]
    lines = [line for line in text.splitlines() if not line.lstrip().startswith("#")]
    parts = JOB.split("\n".join(lines))
    return dict(zip(parts[1::2], parts[2::2], strict=True))


def values(job: str, key: str) -> list[str]:
    """Returns the values of a key of the job itself, not of its steps."""
    return re.findall(rf"^    {key}: (.*)$", job, re.MULTILINE)


def rights(text: str, indent: str) -> set[str]:
    """Returns the entries of the permissions block at this indent."""
    block = re.search(rf"^{indent}permissions:\n((?:{indent}  .*\n?)*)", text, re.MULTILINE)
    return {line.strip() for line in block[1].splitlines()} if block else set()
