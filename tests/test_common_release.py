# SPDX-License-Identifier: Apache-2.0
"""Tests of .github/workflows/common-release.yaml and of the job that includes it."""

import re
import unittest

from workflow_files import ROOT, jobs, rights, values

WORKFLOWS = ROOT / ".github" / "workflows"
COMMON = WORKFLOWS / "common-release.yaml"
RELEASE = WORKFLOWS / "release.yaml"
SECRET = "GH_APP_RELEASE_PRIVATE_KEY"
OUTPUTS = ("released", "tag")


class CommonReleaseTest(unittest.TestCase):
    def setUp(self) -> None:
        self.text = COMMON.read_text(encoding="utf-8")
        self.job = jobs(COMMON)["release"]

    def test_there_is_one_job_with_one_timeout(self) -> None:
        self.assertEqual(list(jobs(COMMON)), ["release"])
        self.assertEqual(len(values(self.job, "timeout-minutes")), 1)

    def test_the_token_of_the_run_only_reads(self) -> None:
        self.assertEqual(rights(self.text, ""), {"contents: read"})
        # An inline value such as write-all would not show up as a block.
        self.assertNotRegex(self.job, re.compile(r"^    permissions:", re.MULTILINE))

    def test_there_is_no_concurrency(self) -> None:
        self.assertNotRegex(self.text, re.compile(r"^ *concurrency:", re.MULTILINE))

    def test_every_action_is_pinned_to_a_full_commit(self) -> None:
        used = re.findall(r"^ +(?:- )?uses: (\S+)", self.text, re.MULTILINE)
        self.assertTrue(used)
        for action in used:
            with self.subTest(action=action):
                self.assertRegex(action, r"@[0-9a-f]{40}$")

    def test_it_declares_the_secret_as_optional(self) -> None:
        declared = (
            rf"\n    secrets:\n      {SECRET}:\n        description: .+\n        required: false\n"
        )
        self.assertRegex(self.text, declared)

    def test_it_hands_on_the_outputs(self) -> None:
        for name in OUTPUTS:
            with self.subTest(output=name):
                self.assertRegex(self.job, rf"\n    outputs:\n(?:      .+\n)*?      {name}: ")
                value = f"value: ${{{{ jobs.release.outputs.{name} }}}}"
                declared = (
                    rf"\n      {name}:\n        description: .+\n        {re.escape(value)}\n"
                )
                self.assertRegex(self.text, declared)

    def test_the_checkout_keeps_no_credential_and_no_merge_ref(self) -> None:
        self.assertIn("persist-credentials: false", self.job)
        self.assertIn(
            "ref: ${{ github.event_name == 'pull_request' && "
            "github.event.pull_request.base.ref || github.sha }}",
            self.job,
        )


class IncludingJobTest(unittest.TestCase):
    def setUp(self) -> None:
        self.job = jobs(RELEASE)["release"]

    def test_it_includes_the_workflow_of_this_repository(self) -> None:
        self.assertEqual(values(self.job, "uses"), ["./.github/workflows/common-release.yaml"])

    def test_it_passes_the_secret_by_name(self) -> None:
        self.assertIn(f"    secrets:\n      {SECRET}: ${{{{ secrets.{SECRET} }}}}", self.job)
        self.assertNotIn("secrets: inherit", "\n".join(jobs(RELEASE).values()))


if __name__ == "__main__":
    unittest.main()
