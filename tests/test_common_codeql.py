# SPDX-License-Identifier: Apache-2.0
"""Tests of .github/workflows/common-codeql.yaml and of the job that includes it."""

import json
import re
import unittest

from workflow_files import ROOT, jobs, rights, values

WORKFLOWS = ROOT / ".github" / "workflows"
COMMON = WORKFLOWS / "common-codeql.yaml"
CODEQL = WORKFLOWS / "codeql.yaml"
RIGHTS = {"contents: read", "security-events: write"}


class CommonCodeqlTest(unittest.TestCase):
    def setUp(self) -> None:
        self.text = COMMON.read_text(encoding="utf-8")
        self.job = jobs(COMMON)["analyze"]
        # The steps of the job, one string each, by the action without its commit.
        steps = re.split(r"^      - ", self.job.partition("\n    steps:\n")[2], flags=re.M)[1:]
        self.steps = {step.removeprefix("uses: ").partition("@")[0]: step for step in steps}

    def test_it_only_runs_when_included(self) -> None:
        block = re.search(r"^on:\n((?:  .*\n|\n)*)", self.text, re.MULTILINE)
        self.assertIsNotNone(block)
        self.assertEqual(re.findall(r"^  (\S+):", block[1], re.MULTILINE), ["workflow_call"])

    def test_the_languages_are_a_required_input(self) -> None:
        declared = re.search(r"^      languages:\n((?:        .*\n)+)", self.text, re.MULTILINE)
        self.assertIsNotNone(declared)
        self.assertIn("        required: true\n", declared[1])

    def test_there_is_no_concurrency(self) -> None:
        self.assertNotRegex(self.text, re.compile(r"^ *concurrency:", re.MULTILINE))

    def test_there_is_one_job_per_language_with_a_timeout_and_the_runner_of_the_input(self) -> None:
        self.assertEqual(list(jobs(COMMON)), ["analyze"])
        self.assertEqual(values(self.job, "name"), ["analyze (${{ matrix.language }})"])
        self.assertEqual(values(self.job, "runs-on"), ["${{ inputs.runs-on }}"])
        self.assertEqual(len(values(self.job, "timeout-minutes")), 1)
        self.assertIn("\n        language: ${{ fromJSON(inputs.languages) }}\n", self.job)

    def test_the_rights_are_those_that_the_upload_needs(self) -> None:
        self.assertEqual(rights(self.text, ""), {"contents: read"})
        # An inline value such as write-all would not show up as a block.
        self.assertEqual(values(self.job, "permissions"), [])
        self.assertEqual(rights(self.job, "    "), RIGHTS)

    def test_only_go_is_built(self) -> None:
        self.assertIn(
            "build-mode: ${{ matrix.language == 'go' && 'autobuild' || 'none' }}\n",
            self.steps["github/codeql-action/init"],
        )

    def test_only_go_installs_the_tools(self) -> None:
        self.assertIn("\n        if: matrix.language == 'go'", self.steps["jdx/mise-action"])

    def test_the_results_are_stored_under_their_language(self) -> None:
        self.assertIn(
            "category: /language:${{ matrix.language }}",
            self.steps["github/codeql-action/analyze"],
        )

    def test_every_action_is_pinned_to_a_full_commit(self) -> None:
        used = re.findall(r"^ +(?:- )?uses: (\S+)", self.text, re.MULTILINE)
        self.assertEqual(len(used), len(self.steps))
        for action in used:
            with self.subTest(action=action):
                self.assertRegex(action, r"@[0-9a-f]{40}$")


class IncludingJobTest(unittest.TestCase):
    def setUp(self) -> None:
        self.job = jobs(CODEQL)["codeql"]

    def test_it_includes_the_workflow_of_this_repository(self) -> None:
        self.assertEqual(list(jobs(CODEQL)), ["codeql"])
        self.assertEqual(values(self.job, "uses"), ["./.github/workflows/common-codeql.yaml"])

    def test_it_grants_the_rights_of_the_called_job(self) -> None:
        self.assertEqual(rights(self.job, "    "), rights(jobs(COMMON)["analyze"], "    "))

    def test_it_passes_the_languages_of_this_repository(self) -> None:
        passed = re.search(r"^      languages: '(.*)'$", self.job, re.MULTILINE)
        self.assertIsNotNone(passed)
        self.assertEqual(json.loads(passed[1]), ["python", "actions"])


if __name__ == "__main__":
    unittest.main()
