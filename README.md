<div align="center">

<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/wordmark-dark.svg">
    <img src=".github/assets/wordmark.svg" alt="workflows" height="48">
  </picture>
</h1>

**Five workflows share CI checks, release creation, Scorecard, CodeQL and native image builds across ostendorf-cloud repositories.**

[![License](https://img.shields.io/badge/license-Apache--2.0-00656e?style=flat-square&labelColor=24292f)](LICENSE)
[![CI](https://img.shields.io/github/actions/workflow/status/ostendorf-cloud/workflows/check.yaml?label=CI&style=flat-square&labelColor=24292f)](https://github.com/ostendorf-cloud/workflows/actions/workflows/check.yaml)
[![Scorecard](https://img.shields.io/ossf-scorecard/github.com/ostendorf-cloud/workflows?label=scorecard&style=flat-square&labelColor=24292f&color=00656e)](https://scorecard.dev/viewer/?uri=github.com/ostendorf-cloud/workflows)

**[🤝 Contributing](CONTRIBUTING.md)** · **[🔒 Security](SECURITY.md)**

</div>

---

## ✨ What it is

`common-checks.yaml` is a reusable workflow with one job per check. A repository of ostendorf-cloud includes it with one job instead of a copy of every check job, so a fix to a job is made once. A composite action would keep the shorter check names, but each repository would still write out every job.

The checks are `actions-lint`, `agents-md`, `commit-signatures`, `commit-signoff`, `commit-subjects`, `gitignore`, `license-headers`, `license-spdx`, `renovate-config`, `scripts-lint`, `scripts-test`, `spelling` and `wording`.

`common-release.yaml` is a reusable workflow with one job, which runs [release-me](https://github.com/ostendorf-cloud/release-me). The job opens and updates the release pull request. After the merge of that pull request, it tags the commit and creates the release.

`common-scorecard.yaml` is a reusable workflow with one job, which runs [OpenSSF Scorecard](https://github.com/ossf/scorecard-action). The job rates the including repository, publishes the result and uploads it to code scanning.

`common-codeql.yaml` is a reusable workflow with one job per language, which runs [CodeQL](https://codeql.github.com) on the including repository and uploads the result to code scanning.

## 🚀 Quick start

Add this job to `.github/workflows/check.yaml`. Replace `<commit>` with the full commit of a release and `vX.Y.Z` with its version.

```yaml
  common:
    needs: affected
    if: ${{ !cancelled() }}
    permissions:
      contents: read
      pull-requests: read
    uses: ostendorf-cloud/workflows/.github/workflows/common-checks.yaml@<commit> # vX.Y.Z
    with:
      checks: ${{ needs.affected.result == 'success' && needs.affected.outputs.checks || '' }}
      runs-on: ubuntu-latest
```

The repository needs:

- a task `check:<name>` for each check it runs
- a `mise.toml` with the tools of those tasks
- the job `affected`, or a fixed list in `checks` and no `needs`

## ⚙️ Inputs, rights and names

| Input     | Value                        | Default                                |
| --------- | ---------------------------- | -------------------------------------- |
| `checks`  | JSON list of checks to run   | empty, which runs every check          |
| `runs-on` | Runner label of every job    | `ubuntu-latest`                        |

The including job grants `contents: read` and `pull-requests: read`. A called workflow cannot raise the rights of its caller, and only `commit-signatures` uses `pull-requests: read`. `common-checks.yaml` reads no variable and no secret.

GitHub names each check `<caller job> / <check>`, for example `common / spelling`. Require these names on the default branch. Keep `if: ${{ !cancelled() }}` on the including job: if GitHub skips it, it reports only `common`, and a required `common / spelling` waits forever.

`commit-signoff` and `commit-subjects` run only on pull requests. If `affected` fails, `checks` is empty and every check runs.

## 🏷️ Release workflow

Write `.github/workflows/release.yaml` like this. Replace `<commit>` with the full commit of a release and `vX.Y.Z` with its version.

```yaml
name: release

on:
  push:
    branches: [main]
  pull_request:
    types: [labeled, unlabeled]

permissions:
  contents: read

# A label event has a group of its own, so it never cancels or displaces a publishing run.
concurrency:
  group: ${{ github.event_name == 'pull_request' && 'release-label' || 'release' }}
  cancel-in-progress: false

jobs:
  release:
    uses: ostendorf-cloud/workflows/.github/workflows/common-release.yaml@<commit> # vX.Y.Z
    secrets:
      GH_APP_RELEASE_PRIVATE_KEY: ${{ secrets.GH_APP_RELEASE_PRIVATE_KEY }}
```

| Name                         | Kind     | Content                                  |
| ---------------------------- | -------- | ---------------------------------------- |
| `GH_APP_RELEASE_CLIENT_ID`   | variable | Client ID of the GitHub App              |
| `GH_APP_RELEASE_PRIVATE_KEY` | secret   | Private key of the GitHub App            |
| `released`                   | output   | `true` when the run created a release    |
| `tag`                        | output   | Tag of the component `main`              |

The GitHub App is installed on the repository with write access to contents, pull requests and issues. Set the variable and the secret on the organization, or on the repository to override the organization. Without the variable GitHub skips the job. GitHub names the check `release / release`.

Add publish jobs below `release`. The [image example](#-image-workflow) uses both outputs.

Add this rule to `packageRules` in your `renovate.json`, so that an update of the release workflow waits for a person:

```json
{
  "description": "Updates of the shared release workflow stay open for a person.",
  "matchPackageNames": ["ostendorf-cloud/workflows"],
  "matchFileNames": [".github/workflows/release.yaml"],
  "groupName": "shared release workflow",
  "automerge": false
}
```

The rule matches the file because Renovate gives every workflow of this repository the same package name.

## 📦 Image workflow

Use this caller in `.github/workflows/release.yaml` for a repository with protected `main`. Replace `<commit>` with the full commit of a release and `vX.Y.Z` with its version. Set up the release app as described above. Give the repository write access to its GHCR package. GitHub supplies the run token for registry access and the identity token for keyless signing.

```yaml
name: release

on:
  push:
    branches: [main]
  pull_request:
    types: [opened, synchronize, reopened, labeled, unlabeled]

permissions:
  contents: read

concurrency:
  group: ${{ github.event_name == 'pull_request' && format('image-pr-{0}', github.event.number) || 'release' }}
  cancel-in-progress: false

jobs:
  build:
    if: github.event_name == 'pull_request'
    uses: ostendorf-cloud/workflows/.github/workflows/common-image.yaml@<commit> # vX.Y.Z
    with:
      images: >-
        [{"name":"ghcr.io/ostendorf-cloud/calbridge-api","context":".",
          "file":"build/api/Containerfile","provenance":"min","args":"REVISION=${{ github.sha }}"}]

  release:
    if: github.event_name == 'push' || github.event.action == 'labeled' || github.event.action == 'unlabeled'
    uses: ostendorf-cloud/workflows/.github/workflows/common-release.yaml@<commit> # vX.Y.Z
    secrets:
      GH_APP_RELEASE_PRIVATE_KEY: ${{ secrets.GH_APP_RELEASE_PRIVATE_KEY }}

  publish:
    needs: release
    if: github.event_name == 'push' && needs.release.outputs.released == 'true'
    permissions:
      contents: read
      packages: write
      id-token: write
    uses: ostendorf-cloud/workflows/.github/workflows/common-image.yaml@<commit> # vX.Y.Z
    with:
      images: >-
        [{"name":"ghcr.io/ostendorf-cloud/calbridge-api","context":".",
          "file":"build/api/Containerfile","provenance":"min",
          "args":"VERSION=${{ needs.release.outputs.tag }}\nREVISION=${{ github.sha }}"}]
      tags: '[${{ toJSON(needs.release.outputs.tag) }}]'
      publish: true
      latest: ${{ !contains(needs.release.outputs.tag, '-') }}
```

The example passes the full release tag to `VERSION`. Before switching Calbridge, strip the leading `v` from that build argument in the caller to keep `1.2.3` in the binary and OCI label for tag `v1.2.3`.

Use one fixed concurrency group for every workflow that writes the same tags. Keep cancellation off. The registry check and the tag write are separate operations.

- `images` takes a nonempty JSON array. Give each image a unique lowercase `ghcr.io/owner/package` name under the caller’s owner. Set `context` and `file` relative to the checkout. Use `.` for the whole repository. Put one build argument per line in `args`, for example `"args":"VERSION=1.2.3\nREVISION=abc123"`. Keep secrets out of arguments. Each runner starts with a fresh checkout. Files prepared in a different job do not carry over.
- Every build requests an SBOM. Calbridge uses `min` provenance. Cashflut, Static Server and the Audio Router sites use the default `max` and version tags only.
- `publish` defaults to false. A push or manual dispatch can publish on protected `main`. For published releases, configure a ruleset that lets only your release app create, update or delete `v*` tags. The workflow checks that the `v` tag is protected and that its commit belongs to the history of protected `main`. Other events run the read-only matrix even if you request publication.
- `tags` defaults to `[]`. Publication requires versions such as `["v1.2.3"]`. The registry tag drops the leading `v`. The workflow checks each version before building and again before merging. An existing version or a registry error stops the job.
- `latest` defaults to false. Calbridge requests it for a single stable version. After verifying the new signature, the workflow moves it only if GitHub still lists that version as the latest release.
- Wait for the calling job with `needs`. Its `digest` output holds the signed index digest only for a single published image. For Static Server, publish the base alone first. Pass `BASE=ghcr.io/ostendorf-cloud/static-server@${{ needs.base.outputs.digest }}` in the site images’ `args`.

### Retry a build

Choose **Re-run failed jobs**. Each platform uploads its own digest. The retry replaces only the retried platform’s file in that run. The merge needs both files. If a version already exists, the workflow stops even if signing failed. Inspect the published digest before deciding how to recover. The workflow never repairs signatures or aliases.

### Change the signing identity

An exact check for the caller’s workflow rejects the shared signature. Before switching, test the pinned workflow on a trial package. Check the actual certificate identity against `https://github.com/ostendorf-cloud/workflows/.github/workflows/common-image.yaml@<called-ref>`. Repeat the test whenever the pin changes.

Publish verification commands for both old and new digests before the first publication. Keep the previous identity for old digests. For new digests use the observed identity and constrain the initiating repository and ref. Update automated verifiers before switching. Keep chart verification separate.

```sh
cosign verify --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  --certificate-identity "$IDENTITY" \
  --certificate-github-workflow-repository "$CALLER" \
  --certificate-github-workflow-ref "$REF" "$IMAGE@$DIGEST"
```

## 📊 Scorecard workflow

Write `.github/workflows/scorecard.yaml` like this. Replace `<commit>` with the full commit of a release and `vX.Y.Z` with its version.

```yaml
name: scorecard

on:
  push:
    branches: [main]
  schedule:
    - cron: "41 5 * * 1"

permissions:
  contents: read

concurrency:
  group: scorecard-${{ github.ref }}
  cancel-in-progress: false

jobs:
  scorecard:
    permissions:
      contents: read
      security-events: write
      id-token: write
    uses: ostendorf-cloud/workflows/.github/workflows/common-scorecard.yaml@<commit> # vX.Y.Z
```

The file in your repository is called `scorecard.yaml`. `common-scorecard.yaml` has no inputs and reads no variable and no secret. Its `runs-on` is fixed to `ubuntu-latest`, because the Scorecard service accepts only a literal GitHub-hosted Ubuntu label. GitHub names the check `scorecard / analysis`.

If the Scorecard service rejects the result, the run fails.

Add this rule to `packageRules` in your `renovate.json` in the pull request that adds the workflow, so that an update of it waits for a person:

```json
{
  "description": "Updates of the shared Scorecard workflow stay open for a person.",
  "matchPackageNames": ["ostendorf-cloud/workflows"],
  "matchFileNames": [".github/workflows/scorecard.yaml"],
  "groupName": "shared scorecard workflow",
  "automerge": false
}
```

## 🔎 CodeQL workflow

Write `.github/workflows/codeql.yaml` like this. Replace `<commit>` with the full commit of a release and `vX.Y.Z` with its version, and list the languages of your repository.

```yaml
name: codeql

on:
  pull_request:
    branches: [main]
  push:
    branches: [main]
  schedule:
    - cron: "17 4 * * 1"

permissions:
  contents: read

# A push has a group of its own, so no commit of the default branch is dropped.
concurrency:
  group: codeql-${{ github.event_name == 'push' && github.sha || github.ref }}
  cancel-in-progress: ${{ github.event_name == 'pull_request' }}

jobs:
  codeql:
    permissions:
      contents: read
      security-events: write
    uses: ostendorf-cloud/workflows/.github/workflows/common-codeql.yaml@<commit> # vX.Y.Z
    with:
      languages: '["go", "actions"]'
```

| Input       | Value                              | Default         |
| ----------- | ---------------------------------- | --------------- |
| `languages` | JSON list of CodeQL language names | required        |
| `runs-on`   | Runner label of every job          | `ubuntu-latest` |

The including job grants `contents: read` and `security-events: write`. `common-codeql.yaml` reads no variable and no secret. GitHub names each check `<caller job> / analyze (<language>)`, for example `codeql / analyze (go)`.

`go` is built with `autobuild`, after the tools of your `mise.toml` are installed. Every other language uses the build mode `none`.

The triggers, the cron and `concurrency` stay in your `codeql.yaml`. An `env` of your workflow does not reach the included jobs.

Add this rule to `packageRules` in your `renovate.json` in the pull request that adds the workflow, so that an update of it waits for a person:

```json
{
  "description": "Updates of the shared CodeQL workflow stay open for a person.",
  "matchPackageNames": ["ostendorf-cloud/workflows"],
  "matchFileNames": [".github/workflows/codeql.yaml"],
  "groupName": "shared codeql workflow",
  "automerge": false
}
```

## 🛠️ Development

Run `task setup` once, then `task check` before every push. CONTRIBUTING.md has the rest.

## 🔒 Security

Report a vulnerability as described in [SECURITY.md](SECURITY.md).

## 📄 License

[Apache-2.0](LICENSE)
