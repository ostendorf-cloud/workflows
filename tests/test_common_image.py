# SPDX-License-Identifier: Apache-2.0
"""Contract and failure cases for common-image.yaml."""

import json
import re
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

from workflow_files import ROOT, jobs, rights, values

WORKFLOWS = ROOT / ".github" / "workflows"
COMMON = WORKFLOWS / "common-image.yaml"
TRIAL = WORKFLOWS / "image-trial.yaml"
IMAGE = "ghcr.io/example/server"
SOURCE = {"name": IMAGE, "context": ".", "file": "build/Containerfile"}
AMD, ARM, INDEX = ("sha256:" + digit * 64 for digit in "abc")


def blocks(job: str) -> list[str]:
    return [
        textwrap.dedent(body)
        for body in re.findall(
            r"^        run: \|\n((?:          .*\n)+)", jobs(COMMON)[job] + "\n", re.M
        )
    ]


class ImageContractTest(unittest.TestCase):
    def test_rights_and_gates(self) -> None:
        text = COMMON.read_text(encoding="utf-8")
        self.assertEqual(rights(text, ""), {"contents: read"})
        self.assertNotIn("concurrency:", text)
        self.assertIn("value: ${{ jobs.merge.outputs.digest }}", text)
        self.assertEqual(text.count("default: false"), 2)
        self.assertIn("default: '[]'", text)
        workflow = jobs(COMMON)
        self.assertEqual(set(workflow), {"validate", "build", "publish", "merge"})
        for name, job in workflow.items():
            self.assertEqual(len(values(job, "timeout-minutes")), 1)
            for action in re.findall(r"^ + - uses: (.*)$", job, re.M):
                self.assertRegex(action, r"@[0-9a-f]{40} # v\d+\.\d+\.\d+$")
            for script in blocks(name):
                self.assertNotIn("${{", script)
        gate = workflow["validate"]
        for condition in (
            "inputs.publish &&",
            "github.ref_protected",
            "refs/heads/main",
            "github.event.action == 'published'",
            "refs/tags/v",
        ):
            self.assertIn(condition, gate)
        self.assertNotIn("pull_request", gate)
        for name in ("validate", "build"):
            self.assertNotIn("permissions:", workflow[name])
            self.assertNotIn("login-action", workflow[name])
        write = {"contents: read", "packages: write"}
        self.assertEqual(rights(workflow["publish"], "    "), write)
        self.assertEqual(rights(workflow["merge"], "    "), write | {"id-token: write"})
        self.assertEqual(values(workflow["merge"], "needs"), ["[validate, publish]"])
        self.assertIn("- *absent", workflow["merge"])
        self.assertIn("WORKFLOW_REF: ${{ fromJSON(toJSON(job)).workflow_ref }}", workflow["merge"])
        self.assertIn("if: inputs.latest", workflow["merge"])

    def test_native_builds_and_retry(self) -> None:
        workflow = jobs(COMMON)
        for name, publish in (("build", "false"), ("publish", "true")):
            job = workflow[name]
            self.assertEqual(values(job, "if"), [f"needs.validate.outputs.publish == '{publish}'"])
            for part in (
                "fail-fast: false",
                "arch: [amd64, arm64]",
                "runs-on: ${{ matrix.runner }}",
                "arch: amd64, platform: linux/amd64, runner: ubuntu-latest",
                "arch: arm64, platform: linux/arm64, runner: ubuntu-24.04-arm",
                "persist-credentials: false",
                "sbom: generator=",
                "provenance || 'max'",
                "build-args: ${{ matrix.image.args }}",
                "platforms: ${{ matrix.platform }}",
            ):
                self.assertIn(part, job)
        self.assertIn("push: false", workflow["build"])
        self.assertIn("ref: ${{ github.sha }}", workflow["publish"])
        self.assertIn("push-by-digest=true,name-canonical=true,push=true", workflow["publish"])
        self.assertNotIn("run_attempt", COMMON.read_text(encoding="utf-8"))
        self.assertIn("overwrite: true", workflow["publish"])
        prefix = "name: image-${{ github.run_id }}-${{ matrix.image.id }}-"
        self.assertIn(prefix + "${{ matrix.arch }}", workflow["publish"])
        for arch in ("amd64", "arm64"):
            self.assertIn(prefix + arch, workflow["merge"])

    def test_trial(self) -> None:
        trial = jobs(TRIAL)
        for job in trial.values():
            self.assertEqual(values(job, "uses"), ["./.github/workflows/common-image.yaml"])
            self.assertNotIn("latest:", job)
        self.assertNotIn("write", trial["build"])
        self.assertIn("workflow_dispatch", trial["publish"])
        self.assertIn("refs/heads/main", trial["publish"])
        self.assertIn("0.0.0-trial.${{ github.run_id }}", trial["publish"])
        self.assertTrue((ROOT / "tests/fixtures/image/Containerfile").is_file())


class ImageStepsTest(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.output = self.root / "output"

    def execute(self, script: str, **env: str) -> bool:
        result = subprocess.run(
            ["bash", "-eo", "pipefail", "-c", script],
            cwd=self.root,
            env={
                "IMAGE": IMAGE,
                "GITHUB_OUTPUT": str(self.output),
                "GITHUB_ENV": "env",
                "TAGS": "1.2.3",
                "SINGLE": "true",
                **env,
            },
            text=True,
            capture_output=True,
            check=False,
        )
        self.log = result.stdout + result.stderr
        return result.returncode == 0

    def test_release_source(self) -> None:
        gate = jobs(COMMON)["validate"]
        self.assertIn("TAG_PROTECTED: ${{ github.ref_protected }}", gate)
        script = """
            gh() {
              case "$2" in
                repos/example/server/branches/main) echo "$BRANCH" ;;
                repos/example/server/compare/abc...def) echo "$COMPARISON" ;;
                *) return 1 ;;
              esac
            }
        """ + blocks("validate")[0]
        for tag, main, base, allowed in (
            ("false", True, "abc", False),
            ("true", False, "abc", False),
            ("true", True, "other", False),
            ("true", True, "abc", True),
        ):
            with self.subTest(tag=tag, main=main, base=base):
                self.output.unlink(missing_ok=True)
                result = self.execute(
                    script,
                    GITHUB_EVENT_NAME="release",
                    GITHUB_REPOSITORY="example/server",
                    GITHUB_SHA="abc",
                    TAG_PROTECTED=tag,
                    BRANCH=json.dumps({"protected": main, "commit": {"sha": "def"}}),
                    COMPARISON=json.dumps({"merge_base_commit": {"sha": base}}),
                    OWNER="example",
                    IMAGES=json.dumps([SOURCE]),
                    TAGS='["v1.2.3"]',
                    PUBLISH="true",
                )
                self.assertEqual(result, allowed, self.log)
                self.assertEqual(self.output.exists(), allowed)

    def test_validation(self) -> None:
        def valid(images: list[dict[str, str]], tags: list[str], latest: str = "false") -> bool:
            return self.execute(
                blocks("validate")[0],
                OWNER="example",
                IMAGES=json.dumps(images),
                TAGS=json.dumps(tags),
                PUBLISH="true",
                LATEST=latest,
            )

        self.assertTrue(valid([SOURCE], ["v1.2.3"], "true"), self.log)
        self.assertIn("tags=1.2.3", self.output.read_text(encoding="utf-8"))
        for images in (
            [],
            [SOURCE, SOURCE],
            [SOURCE | {"file": "../Containerfile"}],
            [SOURCE | {"name": "ghcr.io/other/server"}],
            [SOURCE | {"provenance": "off"}],
        ):
            self.assertFalse(valid(images, ["1.2.3"]))
        for tags in ([], ["latest"], ["v1.2.3", "1.2.3"], ["1.2.3-rc.1"]):
            self.assertFalse(valid([SOURCE], tags, "true"))
        self.assertTrue(valid([SOURCE], ["1.2.3-rc.1"]))

    def test_only_confirmed_absence_allows_a_build(self) -> None:
        guard = blocks("publish")[0]
        self.assertFalse(self.execute("docker() { return 0; }\n" + guard))
        self.assertIn("already exists", self.log)
        fake = 'docker() { echo "$ERROR"; return 1; }\n'
        for error in ("unauthorized", "buildx: not found", "ERROR: timeout"):
            self.assertFalse(self.execute(fake + guard, ERROR=error))
        self.assertTrue(self.execute(fake + guard, ERROR=f"ERROR: {IMAGE}:1.2.3: not found"))

    def test_join_after_partial_rerun(self) -> None:
        join = """
docker() {
    case "$3:$4" in
      create:*) echo "$*" >> created ;;
      inspect:*@$AMD) echo "$X86" ;;
      inspect:*@$ARM) echo "$A64" ;;
      inspect:*@$INDEX) echo "$BOTH" ;;
      inspect:*) echo "$INDEX" ;;
    esac
}
cosign() {
    echo "$*" >> calls
    case "$1" in
      sign) return "$STATUS" ;;
      verify) return "$VERIFY" ;;
      *) return 1 ;;
    esac
}
""" + blocks("merge")[0]

        def descriptors(arch: str) -> list[object]:
            return [
                {"digest": arch, "platform": {"os": "linux", "architecture": arch}},
                {
                    "digest": "proof-" + arch,
                    "platform": {"os": "unknown"},
                    "annotations": {
                        "vnd.docker.reference.type": "attestation-manifest",
                        "vnd.docker.reference.digest": arch,
                    },
                },
            ]

        x86, arm = descriptors("amd64"), descriptors("arm64")
        workflow = "ostendorf-cloud/workflows/.github/workflows/common-image.yaml@" + "a" * 40
        env = {
            "WORKFLOW_REF": workflow,
            "GITHUB_REPOSITORY": "example/server",
            "GITHUB_REF": "refs/heads/main",
            "VERIFY": "0",
            "AMD": AMD,
            "ARM": ARM,
            "INDEX": INDEX,
            "X86": json.dumps({"manifests": x86}),
            "A64": json.dumps({"manifests": arm}),
            "BOTH": json.dumps({"manifests": arm[::-1] + x86[::-1]}),
        }
        for arch in ("amd64", "arm64"):
            (self.root / arch).mkdir()
        (self.root / "amd64/digest").write_text(AMD, encoding="utf-8")
        self.assertFalse(self.execute(join, **env))
        for digest in ("bad", AMD, ARM + "\n"):
            (self.root / "arm64/digest").write_text(digest, encoding="utf-8")
            self.assertFalse(self.execute(join, **env))
        (self.root / "arm64/digest").write_text(ARM, encoding="utf-8")
        self.assertFalse(self.execute(join, **(env | {"A64": env["X86"]})))
        self.assertFalse((self.root / "created").exists())
        calls = self.root / "calls"
        signed = self.root / "env"
        for index, field, value in (
            (2, "platform", {"os": "linux", "architecture": "amd64"}),
            (3, "annotations", {}),
        ):
            manifests = json.loads(env["X86"])["manifests"] + json.loads(env["A64"])["manifests"]
            manifests[index][field] = value
            bad = json.dumps({"manifests": manifests})
            with self.subTest(field=field):
                self.assertFalse(self.execute(join, STATUS="0", **(env | {"BOTH": bad})))
                self.assertFalse(calls.exists())
                self.assertFalse(self.output.exists())
                self.assertFalse(signed.exists())
        self.assertFalse(self.execute(join, STATUS="1", **env))
        sign = f"sign --yes {IMAGE}@{INDEX}"
        self.assertEqual(calls.read_text().splitlines(), [sign])
        calls.unlink()
        self.assertFalse(self.execute(join, STATUS="0", **(env | {"VERIFY": "1"})))
        verify = (
            "verify --certificate-oidc-issuer https://token.actions.githubusercontent.com "
            f"--certificate-identity https://github.com/{workflow} "
            "--certificate-github-workflow-repository example/server "
            f"--certificate-github-workflow-ref refs/heads/main {IMAGE}@{INDEX}"
        )
        self.assertEqual(calls.read_text().splitlines(), [sign, verify])
        calls.unlink()
        self.assertFalse(signed.exists())
        self.assertFalse(self.output.exists())
        self.assertTrue(self.execute(join, STATUS="0", **env), self.log)
        self.assertIn(f"{IMAGE}@{AMD} {IMAGE}@{ARM}", (self.root / "created").read_text())
        self.assertEqual(calls.read_text().splitlines(), [sign, verify])
        self.assertEqual(signed.read_text().strip(), f"SIGNED={INDEX}")
        self.assertEqual(self.output.read_text().strip(), f"digest={INDEX}")

    def test_latest_ignores_old_retry(self) -> None:
        script = 'gh() { echo "$CURRENT"; }\ndocker() { echo "$*"; }\n' + blocks("merge")[1]
        self.assertTrue(self.execute(script, CURRENT="v2.0.0"), self.log)
        self.assertEqual(self.log, "")
        self.assertTrue(self.execute(script, CURRENT="v1.2.3", SIGNED=INDEX))
        self.assertIn(f"--tag {IMAGE}:latest {IMAGE}@{INDEX}", self.log)
