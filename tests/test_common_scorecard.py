# SPDX-License-Identifier: Apache-2.0
"""Tests of .github/workflows/common-scorecard.yaml and of the job that includes it."""

import re
import unittest

from workflow_files import ROOT, jobs, rights, values

WORKFLOWS = ROOT / ".github" / "workflows"
COMMON = WORKFLOWS / "common-scorecard.yaml"
SCORECARD = WORKFLOWS / "scorecard.yaml"
RIGHTS = {"contents: read", "security-events: write", "id-token: write"}
# The actions that the Scorecard service allows in the job that publishes.
ALLOWED_ACTIONS = {
    "actions/checkout",
    "actions/create-github-app-token",
    "actions/upload-artifact",
    "github/codeql-action/upload-sarif",
    "ossf/scorecard-action",
    "step-security/harden-runner",
}


class CommonScorecardTest(unittest.TestCase):
    def setUp(self) -> None:
        self.text = COMMON.read_text(encoding="utf-8")
        self.job = jobs(COMMON)["analysis"]
        # The steps of the job, one string each.
        self.steps = re.split(r"^      - ", self.job.partition("\n    steps:\n")[2], flags=re.M)[1:]

    def test_it_only_runs_when_included(self) -> None:
        block = re.search(r"^on:\n((?:  .*\n|\n)*)", self.text, re.MULTILINE)
        self.assertIsNotNone(block)
        self.assertEqual(block[1].strip(), "workflow_call:")

    def test_there_is_one_job_with_one_timeout_on_ubuntu(self) -> None:
        self.assertEqual(list(jobs(COMMON)), ["analysis"])
        self.assertEqual(len(values(self.job, "timeout-minutes")), 1)
        self.assertEqual(values(self.job, "runs-on"), ["ubuntu-latest"])

    def test_the_rights_are_those_that_publishing_needs(self) -> None:
        self.assertEqual(rights(self.text, ""), {"contents: read"})
        # An inline value such as write-all would not show up as a block.
        self.assertEqual(values(self.job, "permissions"), [])
        self.assertEqual(rights(self.job, "    "), RIGHTS)

    def test_it_has_no_key_that_the_service_rejects(self) -> None:
        for key in ("env", "defaults", "container", "services", "concurrency", "run"):
            with self.subTest(key=key):
                self.assertNotRegex(self.text, re.compile(rf"^ *(?:- )?{key}:", re.MULTILINE))

    def test_every_step_uses_an_allowed_action_pinned_to_a_full_commit(self) -> None:
        self.assertTrue(self.steps)
        for step in self.steps:
            with self.subTest(step=step):
                used = re.findall(r"^(?:        )?uses: (\S+)", step, re.MULTILINE)
                self.assertEqual(len(used), 1)
                action, _, commit = used[0].partition("@")
                self.assertIn(action, ALLOWED_ACTIONS)
                self.assertRegex(commit, r"^[0-9a-f]{40}$")

    def test_it_publishes_and_fails_when_the_service_rejects(self) -> None:
        for name in ("publish_results", "fail_on_publish_error"):
            with self.subTest(input=name):
                self.assertRegex(self.job, re.compile(rf"^          {name}: true$", re.MULTILINE))


class IncludingJobTest(unittest.TestCase):
    def setUp(self) -> None:
        self.text = SCORECARD.read_text(encoding="utf-8")
        self.job = jobs(SCORECARD)["scorecard"]

    def test_it_includes_the_workflow_of_this_repository(self) -> None:
        self.assertEqual(values(self.job, "uses"), ["./.github/workflows/common-scorecard.yaml"])

    def test_it_grants_the_rights_of_the_called_job(self) -> None:
        self.assertEqual(rights(self.job, "    "), rights(jobs(COMMON)["analysis"], "    "))

    def test_a_newer_run_does_not_cancel_a_publishing_one(self) -> None:
        self.assertIn("\n  cancel-in-progress: false\n", self.text)


if __name__ == "__main__":
    unittest.main()
