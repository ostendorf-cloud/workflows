# SPDX-License-Identifier: Apache-2.0
"""Tests of .github/workflows/common-checks.yaml and of the job that includes it.

The standard library has no YAML parser, so the files are read as text.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"
COMMON = WORKFLOWS / "common-checks.yaml"
CHECK = WORKFLOWS / "check.yaml"

JOB = re.compile(r"^  ([A-Za-z0-9_-]+):[ \t]*$", re.MULTILINE)
CONDITION = (
    "${{{{ !cancelled() && {event}"
    "(inputs.checks == '' || contains(fromJSON(inputs.checks), '{name}')) }}}}"
)
# The checks that read the commits of a pull request and have nothing to read on a push.
PULL_REQUEST_ONLY = ("commit-signoff", "commit-subjects")
ALLOWED_RIGHTS = {"contents: read", "pull-requests: read"}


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


class CommonChecksTest(unittest.TestCase):
    def setUp(self) -> None:
        self.text = COMMON.read_text(encoding="utf-8")
        self.jobs = jobs(COMMON)
        self.assertTrue(self.jobs, "no job found")

    def test_every_job_is_skipped_by_its_own_name(self) -> None:
        for name, job in self.jobs.items():
            with self.subTest(job=name):
                event = (
                    "github.event_name == 'pull_request' && " if name in PULL_REQUEST_ONLY else ""
                )
                self.assertEqual(values(job, "if"), [CONDITION.format(event=event, name=name)])
                self.assertEqual(values(job, "needs"), [])

    def test_every_job_runs_the_task_of_its_name(self) -> None:
        taskfile = (ROOT / "Taskfile.yaml").read_text(encoding="utf-8")
        for name, job in self.jobs.items():
            with self.subTest(job=name):
                commands = re.findall(r"^ +(?:- )?run: (.*)$", job, re.MULTILINE)
                self.assertEqual(commands, [f"task check:{name}"])
                self.assertIn(f"\n  check:{name}:\n", taskfile)

    def test_every_job_has_a_timeout_and_the_runner_of_the_input(self) -> None:
        for name, job in self.jobs.items():
            with self.subTest(job=name):
                self.assertEqual(len(values(job, "timeout-minutes")), 1)
                self.assertEqual(values(job, "runs-on"), ["${{ inputs.runs-on }}"])

    def test_no_job_asks_for_more_than_read_rights(self) -> None:
        self.assertEqual(rights(self.text, ""), {"contents: read"})
        for name, job in self.jobs.items():
            with self.subTest(job=name):
                # An inline value such as write-all would not show up as a block.
                self.assertEqual(values(job, "permissions"), [])
                self.assertLessEqual(rights(job, "    "), ALLOWED_RIGHTS)

    def test_there_is_no_concurrency(self) -> None:
        self.assertNotRegex(self.text, re.compile(r"^ *concurrency:", re.MULTILINE))

    def test_every_external_action_is_pinned_to_a_full_commit(self) -> None:
        used = re.findall(r"^ +(?:- )?uses: (\S+)", self.text, re.MULTILINE)
        self.assertTrue(used)
        for action in used:
            if not action.startswith("./"):
                with self.subTest(action=action):
                    self.assertRegex(action, r"@[0-9a-f]{40}$")


class IncludingJobTest(unittest.TestCase):
    def setUp(self) -> None:
        self.job = jobs(CHECK)["common"]

    def test_it_includes_the_workflow_of_this_repository(self) -> None:
        self.assertEqual(values(self.job, "uses"), ["./.github/workflows/common-checks.yaml"])

    def test_it_is_never_skipped(self) -> None:
        self.assertEqual(values(self.job, "if"), ["${{ !cancelled() }}"])

    def test_it_grants_the_rights_of_the_called_jobs(self) -> None:
        asked = rights(COMMON.read_text(encoding="utf-8"), "")
        for job in jobs(COMMON).values():
            asked |= rights(job, "    ")
        self.assertEqual(rights(self.job, "    "), asked)


if __name__ == "__main__":
    unittest.main()
