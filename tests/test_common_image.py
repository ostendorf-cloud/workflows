# SPDX-License-Identifier: Apache-2.0
"""Contract and failure cases for the image workflows."""

import hashlib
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
PROMOTE = WORKFLOWS / "common-image-promote.yaml"
BUILD = WORKFLOWS / "common-image-build.yaml"
VALIDATE = WORKFLOWS / "image-validate.yaml"
MATRIX = WORKFLOWS / "image-matrix.yaml"
TRIAL = WORKFLOWS / "image-trial.yaml"
IMAGE = "ghcr.io/example/server"
SOURCE = {"name": IMAGE, "context": ".", "file": "build/Containerfile"}


INDEX = "application/vnd.oci.image.index.v1+json"
MANIFEST = "application/vnd.oci.image.manifest.v1+json"
BUNDLE = "application/vnd.dev.sigstore.bundle.v0.3+json"


def referrers(*types: str, media_type: str = INDEX) -> str:
    return json.dumps(
        {
            "schemaVersion": 2,
            "mediaType": media_type,
            "manifests": [
                {
                    "mediaType": MANIFEST,
                    "artifactType": kind,
                    "digest": "sha256:" + hashlib.sha256(kind.encode()).hexdigest(),
                    "size": 512,
                }
                for kind in types
            ],
        }
    )


def blocks(job: str, workflow: Path = COMMON) -> list[str]:
    return [
        textwrap.dedent(body)
        for body in re.findall(
            r"^        run: \|\n((?:          .*\n)+)", jobs(workflow)[job] + "\n", re.M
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
        self.assertIn("default: ''", text)
        for path in (COMMON, BUILD, VALIDATE, MATRIX, PROMOTE):
            for name, job in jobs(path).items():
                if values(job, "uses"):
                    continue
                self.assertEqual(len(values(job, "timeout-minutes")), 1)
                for action in re.findall(r"^ + - uses: (.*)$", job, re.M):
                    self.assertRegex(action, r"@[0-9a-f]{40} # v\d+\.\d+\.\d+$")
                for script in blocks(name, path):
                    self.assertNotIn("${{", script)
        gate = jobs(VALIDATE)["validate"].split("PUBLISH: >-", 1)[1].split("run:", 1)[0]
        self.assertEqual(
            " ".join(gate.split()),
            "${{ inputs.publish && (github.event_name == 'push' || "
            "github.event_name == 'workflow_dispatch') && "
            "github.ref == 'refs/heads/main' && github.ref_protected }}",
        )
        for name in ("validate", "build"):
            self.assertEqual(rights(workflow[name], "    "), {"contents: read"})
            self.assertNotIn("login-action", workflow[name])
        write = {"contents: read", "packages: write"}
        self.assertEqual(rights(workflow["publish"], "    "), write)
        self.assertEqual(rights(workflow["merge"], "    "), write | {"id-token: write"})
        self.assertEqual(values(workflow["merge"], "needs"), ["[validate, publish]"])
        self.assertNotIn("Require unused versions", text)
        self.assertIn("WORKFLOW_REF: ${{ fromJSON(toJSON(job)).workflow_ref }}", workflow["merge"])
        self.assertIn("LATEST: ${{ inputs.latest }}", workflow["merge"])

    def test_native_builds_and_retry(self) -> None:
        workflow = jobs(COMMON)
        for name, publish in (("build", "false"), ("publish", "true")):
            job = workflow[name]
            self.assertEqual(values(job, "if"), [f"needs.validate.outputs.publish == '{publish}'"])
            self.assertIn("sha: ${{ needs.validate.outputs.sha }}", job)
            self.assertEqual(values(job, "uses"), ["./.github/workflows/image-matrix.yaml"])
            self.assertEqual("publish: true" in job, name == "publish")
        self.assertEqual(
            jobs(COMMON)["validate"].split("      tags:")[0].strip(),
            jobs(BUILD)["validate"].strip(),
        )
        self.assertEqual(
            values(workflow["validate"], "uses"), ["./.github/workflows/image-validate.yaml"]
        )
        job = jobs(MATRIX)["platform"]
        for part in (
            "image: ${{ fromJSON(inputs.images) }}",
            "ref: ${{ inputs.sha }}",
            "context: ${{ matrix.image.context }}",
            "file: ${{ matrix.image.file }}",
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
        self.assertIn("push: false", job)
        self.assertIn("DOCKER_BUILD_RECORD_UPLOAD: ${{ inputs.publish }}", job)
        self.assertIn(
            "${{ inputs.publish && format('type=image,name={0},"
            "push-by-digest=true,name-canonical=true,push=true', matrix.image.name) || '' }}",
            " ".join(job.split()),
        )
        for step in (
            "Check publication",
            "docker/login-action",
            "Save digest",
            "actions/upload-artifact",
        ):
            self.assertRegex(job, step + r".*\n        if: inputs.publish\n")
        self.assertLess(job.index("Check publication"), job.index("docker/login-action"))
        self.assertNotIn("run_attempt", job)
        self.assertIn("overwrite: true", job)
        prefix = "name: image-${{ github.run_id }}-${{ matrix.image.id }}-"
        self.assertIn(prefix + "${{ matrix.arch }}", job)
        for arch in ("amd64", "arm64"):
            self.assertIn(prefix + arch, workflow["merge"])

    def test_read_only_chain(self) -> None:
        read = {"contents: read"}
        seen = set()

        def visit(path: Path, inherited: set[str]) -> None:
            self.assertNotIn(path, seen)
            seen.add(path)
            text = path.read_text(encoding="utf-8")
            default = rights(text, "") or inherited
            self.assertEqual(default, read)
            for job in jobs(path).values():
                effective = rights(job, "    ") or default
                self.assertEqual(effective, read)
                for target in values(job, "uses"):
                    self.assertTrue(target.startswith("./.github/workflows/"))
                    self.assertNotIn("publish:", job)
                    visit(ROOT / target, effective)

        visit(BUILD, rights(TRIAL.read_text(encoding="utf-8"), ""))
        self.assertEqual(seen, {BUILD, VALIDATE, MATRIX})
        self.assertNotIn("permissions:", MATRIX.read_text(encoding="utf-8"))
        self.assertIn(
            "publish:\n        type: boolean\n        default: false",
            MATRIX.read_text(encoding="utf-8"),
        )
        self.assertEqual(
            jobs(BUILD)["build"].strip(),
            jobs(COMMON)["build"]
            .replace("    if: needs.validate.outputs.publish == 'false'\n", "")
            .strip(),
        )

    def test_external_pin(self) -> None:
        pin = "1" * 40
        caller_sha = "f" * 40
        catalog = {
            f"example/workflows/.github/workflows/{path.name}@{pin}": path
            for path in (BUILD, COMMON, MATRIX, VALIDATE)
        }
        for entry in (BUILD, COMMON):
            ref = f"example/workflows/.github/workflows/{entry.name}@{pin}"
            for name, job in jobs(catalog[ref]).items():
                if name == "merge":
                    continue
                (target,) = values(job, "uses")
                self.assertTrue(target.startswith("./"))
                resolved = f"{ref.split('/.github/')[0]}/{target[2:]}@{ref.split('@')[1]}"
                if name == "validate":
                    self.assertEqual(catalog[resolved], VALIDATE)
                    self.assertIn("ref: ${{ inputs.ref }}", job)
                else:
                    self.assertEqual(catalog[resolved], MATRIX)
                    self.assertIn("sha: ${{ needs.validate.outputs.sha }}", job)
        checkout = jobs(MATRIX)["platform"].split("actions/checkout@", 1)[1].split("- uses:", 1)[0]
        self.assertNotIn("repository:", checkout)
        self.assertIn(f"ref: {caller_sha}", checkout.replace("${{ inputs.sha }}", caller_sha))

    def test_promotion_contract(self) -> None:
        text = PROMOTE.read_text(encoding="utf-8")
        self.assertEqual(rights(text, ""), {"contents: read"})
        self.assertEqual(jobs(PROMOTE).keys(), {"promote"})
        job = jobs(PROMOTE)["promote"]
        self.assertEqual(rights(job, "    "), {"contents: read", "packages: write"})
        self.assertIn("WORKFLOW_REF: ${{ fromJSON(toJSON(job)).workflow_ref }}", job)
        self.assertLess(job.index("Check release inputs"), job.index("docker/login-action"))
        for part in ("cosign sign", "build-push-action", "id-token", "checkout@"):
            self.assertNotIn(part, text)
        self.assertEqual(text.count("imagetools create"), 1)

    def test_trial(self) -> None:
        trial = jobs(TRIAL)
        for name, path in (("build", BUILD), ("publish", COMMON)):
            job = trial[name]
            self.assertEqual(values(job, "uses"), [f"./.github/workflows/{path.name}"])
            self.assertNotIn("latest:", job)
        self.assertNotIn("write", trial["build"])
        self.assertNotIn("write", trial["check-ref"])
        self.assertIn("github.event_name == 'workflow_dispatch'", trial["check-ref"])
        self.assertIn("github.ref_protected", trial["check-ref"])
        self.assertEqual(values(trial["publish"], "needs"), ["check-ref"])
        self.assertEqual(values(trial["publish"], "if"), [])
        self.assertIn("ref: ${{ needs.check-ref.outputs.sha }}", trial["publish"])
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
                "GITHUB_SHA": "f" * 40,
                "GITHUB_REPOSITORY": "example/server",
                "GITHUB_REF": "refs/heads/main",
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

    def test_publication_sources(self) -> None:
        trial = blocks("check-ref", TRIAL)[-1]
        example = (ROOT / "README.md").read_text(encoding="utf-8").split("## 📦 Image workflow")[1]
        self.assertIn("ref: ${{ needs.source.outputs.sha }}", example)
        release = textwrap.dedent(example.split("run: |", 1)[1].split("  publish:", 1)[0])
        self.assertTrue(
            self.execute(
                """
                git init -q
                git config user.name test
                git config user.email test@example.org
                git commit -qm first --allow-empty
                git tag -a v1.2.3 -m release
                git commit -qm event --allow-empty
                git commit -qm later --allow-empty
                git tag v2.0.0
                git rev-parse HEAD HEAD~1 HEAD~2
                """
            ),
            self.log,
        )
        later, event, first = self.log.splitlines()[:3]
        for source, expected in (
            ("", event),
            ("v1.2.3", first),
            (first, first),
            ("v2.0.0", ""),
            (later, ""),
            ("HEAD~2", ""),
        ):
            with self.subTest(source=source):
                self.output.unlink(missing_ok=True)
                self.assertEqual(
                    self.execute(trial, SOURCE=source, GITHUB_SHA=event), bool(expected), self.log
                )
                if expected:
                    self.assertEqual(self.output.read_text().strip(), f"sha={expected}")
                else:
                    self.assertFalse(self.output.exists())

        for tag, draft, author, allowed in (
            ("v1.2.3", False, "release-app[bot]", True),
            ("v1.2.3", True, "release-app[bot]", False),
            ("v1.2.3", False, "writer", False),
            ("v2.0.0", False, "release-app[bot]", False),
        ):
            with self.subTest(tag=tag, draft=draft, author=author):
                self.output.unlink(missing_ok=True)
                data = {"tag_name": tag, "draft": draft, "author": {"login": author}}
                self.assertEqual(
                    self.execute(
                        'gh() { echo "$DATA"; }\n' + release,
                        TAG=tag,
                        GITHUB_SHA=event,
                        DATA=json.dumps(data),
                    ),
                    allowed,
                    self.log,
                )
                if allowed:
                    self.assertIn(f"sha={first}", self.output.read_text().splitlines())
                else:
                    self.assertFalse(self.output.exists())

    def test_matrix_gate(self) -> None:
        for event, ref, protected, allowed in (
            ("push", "main", "true", True),
            ("workflow_dispatch", "main", "true", True),
            ("pull_request", "main", "true", False),
            ("push", "main", "false", False),
            ("push", "Main", "true", False),
        ):
            self.assertEqual(
                self.execute(
                    blocks("platform", MATRIX)[0],
                    GITHUB_EVENT_NAME=event,
                    GITHUB_REF=f"refs/heads/{ref}",
                    GITHUB_REF_PROTECTED=protected,
                ),
                allowed,
            )

    def test_caller_images(self) -> None:
        images = [SOURCE, SOURCE | {"name": IMAGE + "-app"}]
        self.assertTrue(
            self.execute(
                blocks("validate", VALIDATE)[0],
                OWNER="example",
                IMAGES=json.dumps(images),
                TAGS="[]",
                PUBLISH="false",
            ),
            self.log,
        )
        outputs = dict(line.split("=", 1) for line in self.output.read_text().splitlines())
        self.assertEqual(outputs["sha"], "f" * 40)
        self.assertEqual(outputs["publish"], "false")
        self.assertEqual(
            [item["id"] for item in json.loads(outputs["images"])], ["server", "server-app"]
        )

    def test_protected_branch_case(self) -> None:
        for branch, allowed in (("Main", False), ("main", True)):
            ref = f"refs/heads/{branch}"
            with self.subTest(ref=ref, workflow=COMMON):
                self.output.unlink(missing_ok=True)
                self.assertTrue(
                    self.execute(
                        blocks("validate", VALIDATE)[0],
                        GITHUB_REF=ref,
                        OWNER="example",
                        IMAGES=json.dumps([SOURCE]),
                        TAGS='["1.2.3"]',
                        PUBLISH="true",
                        LATEST="false",
                    ),
                    self.log,
                )
                self.assertIn(
                    f"publish={str(allowed).lower()}",
                    self.output.read_text(encoding="utf-8").splitlines(),
                )
            with self.subTest(ref=ref, workflow=TRIAL):
                self.assertEqual(
                    self.execute(
                        "git() { echo commit; }\n" + blocks("check-ref", TRIAL)[0], GITHUB_REF=ref
                    ),
                    allowed,
                )

    def test_validation(self) -> None:
        def valid(images: list[dict[str, str]], tags: list[str], latest: str = "false") -> bool:
            return self.execute(
                blocks("validate", VALIDATE)[0],
                GITHUB_REF="refs/heads/main",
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

    def test_source(self) -> None:
        script = """
gh() {
    case "$2" in
      repos/example/server/git/ref/tags/v1.2.3) echo "$OBJECT" ;;
      repos/example/server/git/tags/$ANNOTATED)
        jq -n --argjson object "$PEELED" '{object:$object}' ;;
      repos/example/server/git/commits/$COMMIT) echo "$PEELED" ;;
      *) return 1 ;;
    esac
}
""" + blocks("validate", VALIDATE)[0]
        commit = "a" * 40
        annotated = "b" * 40
        for source, kind, expected in (
            ("", "", "f" * 40),
            (commit.upper(), "", commit),
            ("v1.2.3", "commit", commit),
            ("v1.2.3", "tag", commit),
            ("v1.2.3", "tree", ""),
            ("v1.2.3", "ambiguous", ""),
            ("main", "", ""),
            ("v1.2.3^{}", "", ""),
            ("v1.2.3\n", "", ""),
            ("v1.2.4", "", ""),
            (annotated, "", ""),
        ):
            with self.subTest(source=source, kind=kind):
                self.output.unlink(missing_ok=True)
                obj = {"type": kind, "sha": annotated if kind == "tag" else commit}
                result = self.execute(
                    script,
                    SOURCE=source,
                    OWNER="example",
                    IMAGES=json.dumps([SOURCE]),
                    TAGS='["1.2.3-stage.4"]',
                    PUBLISH="true",
                    LATEST="false",
                    COMMIT=commit,
                    ANNOTATED=annotated,
                    OBJECT=json.dumps(
                        [obj] if kind == "ambiguous" else {"ref": "refs/tags/v1.2.3", "object": obj}
                    ),
                    PEELED=json.dumps({"type": "commit", "sha": commit}),
                )
                self.assertEqual(result, bool(expected), self.log)
                if expected:
                    lines = self.output.read_text().splitlines()
                    self.assertIn(f"sha={expected}", lines)
                    self.assertIn("tags=1.2.3-stage.4", lines)

    def platform(self, arch: str, digits: str, link: bool = True) -> str:
        digest, attestation = ("sha256:" + digit * 64 for digit in digits)
        descriptor = {"mediaType": "application/vnd.oci.image.manifest.v1+json", "size": 100}
        index = {
            "schemaVersion": 2,
            "mediaType": "application/vnd.oci.image.index.v1+json",
            "manifests": [
                descriptor | {"digest": digest, "platform": {"os": "linux", "architecture": arch}},
                descriptor
                | {
                    "digest": attestation,
                    "platform": {"os": "unknown", "architecture": "unknown"},
                    "annotations": {
                        "vnd.docker.reference.type": "attestation-manifest",
                        "vnd.docker.reference.digest": digest if link else attestation,
                    },
                },
            ],
        }
        data = json.dumps(index).encode()
        sha = "sha256:" + hashlib.sha256(data).hexdigest()
        (self.root / sha).write_bytes(data)
        return sha

    def prepare(self) -> None:
        for arch, digits in (("amd64", "ab"), ("arm64", "cd")):
            (self.root / arch).mkdir()
            (self.root / arch / "digest").write_text(self.platform(arch, digits))

    commands = """
gh() {
    if [[ "$API_FAIL" == true ]]; then return 1; fi
    if [[ -n "$RELEASE" ]]; then
        [[ "$*" == "api repos/example/server/releases/latest" ]] || return 1
        echo "$RELEASE"
    else
        echo "${CURRENT-v1.2.3}"
    fi
}
curl() {
    case "$*" in
      */token*) echo '{"token":"fixture"}' ;;
      *)
        echo "$HEADERS" > headers
        echo "$REFERRERS" > refs
        echo "${STATUS-404}" ;;
    esac
}
docker() {
    tag=${4##*:}
    case "$3:$4" in
      inspect:*@*) cat "${4#*@}" ;;
      inspect:*)
        if [[ "$tag" == "$FAIL" ]]; then echo "ERROR: timeout" >&2; return 1; fi
        if [[ "$RACE" == "$tag" ]]; then
          if [[ -e checked ]]; then echo conflict; return; fi
          touch checked
        fi
        if [[ -f "$tag" ]]; then cat "$tag"; return; fi
        echo "ERROR: $4: not found" >&2
        return 1 ;;
      create:--dry-run)
        jq -s '.[0].manifests += .[1].manifests | .[0]' "${5#*@}" "${6#*@}" ;;
      create:--tag)
        tag=${5##*:}
        echo "$tag" >> writes
        if [[ "$tag" == latest ]]; then
          cat "${6#*@}" > latest
          if [[ "$BAD_ALIAS" == true ]]; then echo >> latest; fi
        else
          jq -sj '.[0].manifests += .[1].manifests | .[0]' "${6#*@}" "${7#*@}" > "$tag"
          if [[ "$CORRUPT" == true ]]; then echo >> "$tag"; fi
          cp "$tag" "sha256:$(sha256sum "$tag" | cut -d' ' -f1)"
        fi ;;
      *) return 1 ;;
    esac
}
cosign() {
    echo "$*" >> calls
    target=${!#}
    signature=${target#*@}
    signature=${signature/:/-}
    case "$1" in
      sign)
        if [[ "$INTERRUPT" == true ]]; then return 1; fi
        echo "$SIGNED_INDEX" > "$signature"
        echo "$target" >> signed ;;
      verify)
        if [[ -f policy ]]; then [[ "$*" == "$(cat policy)" ]] || return 1; fi
        [[ $(cat signed) == "$target" && "$INVALID" != true ]] ;;
      *) return 1 ;;
    esac
}
"""

    def merge(self, **env: str) -> bool:
        self.output.unlink(missing_ok=True)
        return self.execute(
            self.commands + blocks("merge")[0],
            SIGNED_INDEX=referrers(BUNDLE),
            WORKFLOW_REF="example/workflows/.github/workflows/common-image.yaml@" + "1" * 40,
            **env,
        )

    def prepare_promotion(self) -> None:
        self.prepare()
        self.assertTrue(self.merge(), self.log)
        self.digest = self.output.read_text().strip().removeprefix("digest=")
        verify = (self.root / "calls").read_text().splitlines()[-1]
        (self.root / "policy").write_text(verify)

    def promote(self, **env: str) -> bool:
        defaults = {
            "OWNER": "Example",
            "TAG": "v1.2.3",
            "DIGEST": self.digest,
            "WORKFLOW_REF": "example/workflows/.github/workflows/common-image-promote.yaml@"
            + "1" * 40,
            "GITHUB_EVENT_NAME": "workflow_dispatch",
            "GITHUB_REF_PROTECTED": "true",
            "RELEASE": json.dumps({"tag_name": "v1.2.3", "draft": False, "prerelease": False}),
        }
        return self.execute(
            self.commands + "\n".join(blocks("promote", PROMOTE)), **(defaults | env)
        )

    def test_promotion_retry(self) -> None:
        self.prepare_promotion()
        self.assertTrue(
            self.promote(
                RELEASE=json.dumps({"tag_name": "v2.0.0", "draft": False, "prerelease": False})
            ),
            self.log,
        )
        alias = self.root / "latest"
        self.assertFalse(alias.exists())
        alias.write_text("old")
        self.assertFalse(self.promote(BAD_ALIAS="true"))
        self.assertTrue(self.promote(GITHUB_EVENT_NAME="push"), self.log)
        self.assertTrue(self.promote(), self.log)
        self.assertEqual(alias.read_bytes(), (self.root / "1.2.3").read_bytes())
        self.assertEqual(
            (self.root / "writes").read_text().splitlines(), ["1.2.3", "latest", "latest"]
        )
        self.assertEqual(
            (self.root / "signed").read_text().splitlines(), [f"{IMAGE}@{self.digest}"]
        )

    def test_promotion_requires_evidence(self) -> None:
        self.prepare_promotion()
        for key, value in (
            ("OWNER", "other"),
            ("TAG", "v1.2.3-rc.1"),
            ("TAG", "v9.9.9"),
            ("GITHUB_EVENT_NAME", "pull_request"),
            ("GITHUB_REF_PROTECTED", "false"),
            ("GITHUB_REF", "refs/heads/Main"),
            ("DIGEST", "sha256:" + "A" * 64),
            ("DIGEST", "sha256:" + "0" * 64),
            ("INVALID", "true"),
            (
                "WORKFLOW_REF",
                "example/workflows/.github/workflows/common-image-promote.yaml@" + "2" * 40,
            ),
            ("WORKFLOW_REF", ""),
            ("GITHUB_REPOSITORY", "example/other"),
            ("FAIL", "latest"),
            ("FAIL", "1.2.3"),
            ("API_FAIL", "true"),
            ("RELEASE", "{}"),
            ("RELEASE", json.dumps({"tag_name": "v1.2.3", "draft": False, "prerelease": True})),
        ):
            with self.subTest(key=key, value=value):
                self.assertFalse(self.promote(**{key: value}), self.log)
                self.assertEqual((self.root / "writes").read_text().splitlines(), ["1.2.3"])
                self.assertEqual(
                    (self.root / "signed").read_text().splitlines(), [f"{IMAGE}@{self.digest}"]
                )

    def test_interrupted_sign_and_alias(self) -> None:
        self.prepare()
        self.assertFalse(self.merge(INTERRUPT="true", LATEST="true"))
        self.assertFalse(self.output.exists())
        version = self.root / "1.2.3"
        digest = "sha256:" + hashlib.sha256(version.read_bytes()).hexdigest()
        self.assertTrue(self.merge(LATEST="true", CURRENT="v2.0.0"), self.log)
        alias = self.root / "latest"
        self.assertFalse(alias.exists())
        alias.write_text("stale")
        for _ in range(2):
            self.assertTrue(self.merge(LATEST="true"), self.log)
            self.assertEqual(self.output.read_text().strip(), f"digest={digest}")
            self.assertEqual(alias.read_bytes(), version.read_bytes())
        self.assertEqual((self.root / "writes").read_text().splitlines(), ["1.2.3", "latest"])
        self.assertEqual((self.root / "signed").read_text().splitlines(), [f"{IMAGE}@{digest}"])
        verify = (
            "verify --certificate-oidc-issuer https://token.actions.githubusercontent.com "
            "--certificate-identity https://github.com/example/workflows/.github/workflows/common-image.yaml@"
            + "1"
            * 40
            + " --certificate-github-workflow-repository example/server "
            f"--certificate-github-workflow-ref refs/heads/main {IMAGE}@{digest}"
        )
        self.assertEqual(
            (self.root / "calls").read_text().splitlines(),
            [f"sign --yes {IMAGE}@{digest}"] * 2 + [verify] * 3,
        )

    def test_join_after_partial_rerun(self) -> None:
        self.prepare()
        file = self.root / "arm64/digest"
        good = file.read_text()
        file.unlink()
        self.assertFalse(self.merge())
        for bad in (
            "bad",
            good + "\n",
            (self.root / "amd64/digest").read_text(),
            self.platform("amd64", "ef"),
            self.platform("arm64", "ef", False),
        ):
            file.write_text(bad)
            self.assertFalse(self.merge())
        self.assertFalse((self.root / "writes").exists())
        file.write_text(good)
        self.assertTrue(self.merge(), self.log)
        self.assertTrue(self.merge(TAGS="1.2.3 1.2.4", SINGLE="false"), self.log)
        self.assertFalse(self.output.exists())
        file.write_text(self.platform("arm64", "ef"))
        self.assertFalse(self.merge(TAGS="1.2.5 1.2.3"))
        self.assertEqual((self.root / "writes").read_text().splitlines(), ["1.2.3", "1.2.4"])

    def test_registry_errors(self) -> None:
        self.prepare()
        self.assertFalse(self.merge(TAGS="1.2.3 1.2.4", FAIL="1.2.4"))
        self.assertFalse((self.root / "writes").exists())
        self.assertFalse(self.merge(RACE="1.2.3"))
        self.assertFalse((self.root / "writes").exists())
        self.assertFalse(self.merge(CORRUPT="true"))
        self.assertFalse((self.root / "calls").exists())

    def test_sbom_referrer(self) -> None:
        self.prepare()
        for _ in range(2):
            self.assertTrue(
                self.merge(STATUS="200", REFERRERS=referrers("application/spdx+json")), self.log
            )
        self.assertEqual((self.root / "calls").read_text().count("sign --yes"), 1)

    def test_empty_fallback(self) -> None:
        self.prepare()
        self.assertFalse(self.merge(STATUS="503"))
        digest = "sha256-" + hashlib.sha256((self.root / "1.2.3").read_bytes()).hexdigest()
        (self.root / digest).write_text(referrers())
        for _ in range(2):
            self.assertTrue(self.merge(), self.log)
        self.assertEqual((self.root / "calls").read_text().count("sign --yes"), 1)

    def test_signature_errors(self) -> None:
        self.prepare()
        self.assertFalse(self.merge(STATUS="503"))
        digest = "sha256-" + hashlib.sha256((self.root / "1.2.3").read_bytes()).hexdigest()
        self.assertFalse(self.merge(FAIL=digest))
        self.assertFalse(self.merge(FAIL=digest + ".sig"))
        for body in ("{}", referrers(media_type=MANIFEST), referrers("")):
            self.assertFalse(self.merge(STATUS="200", REFERRERS=body, LATEST="true"))
            self.assertFalse(self.output.exists())
            self.assertFalse((self.root / "latest").exists())
            (self.root / digest).write_text(body)
            self.assertFalse(self.merge(LATEST="true"))
            (self.root / digest).unlink()
        self.assertFalse(self.merge(STATUS="200", REFERRERS=referrers(), HEADERS="Link: <next>"))
        self.assertFalse((self.root / "calls").exists())
        self.assertFalse(
            self.merge(STATUS="200", REFERRERS=referrers("application/spdx+json", BUNDLE))
        )
        legacy = self.root / (digest + ".sig")
        legacy.write_text("invalid")
        self.assertFalse(self.merge(LATEST="true"))
        legacy.unlink()
        self.assertNotIn("sign --yes", (self.root / "calls").read_text())
        self.assertFalse(self.merge(INVALID="true", LATEST="true"))
        self.assertFalse(self.merge(INVALID="true", LATEST="true"))
        self.assertEqual((self.root / "calls").read_text().count("sign --yes"), 1)
        self.assertFalse(self.output.exists())
        self.assertFalse((self.root / "latest").exists())
