<div align="center">

<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/wordmark-dark.svg">
    <img src=".github/assets/wordmark.svg" alt="workflows" height="48">
  </picture>
</h1>

**Reusable workflows share CI checks, release creation, Scorecard, CodeQL and native image builds across ostendorf-cloud repositories.**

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

Use this caller in `.github/workflows/release.yaml` on protected `main`. Replace each `<commit>` with the same full 40-character commit of a release that includes all three image entry points and `vX.Y.Z` with its version. Version 0.2.0 lacks the separate build and promotion workflows. Set up the release app as described above. Give the repository write access to both GHCR packages.

For pull requests, call `common-image-build.yaml` with `images` and an optional `ref`. Both native runners use only `contents: read`. GitHub checks nested permissions before evaluating job conditions. A call to `common-image.yaml` needs the publication grants even with `publish: false`.

Restrict creation of `v*` tags to the release app with a tag ruleset. Block updates and deletions in a separate ruleset with no bypass. Check existing tags and releases before enabling retries. Replace `release-app[bot]` below with the release app’s exact bot login.

The caller checks that the app published the GitHub release for the exact tag. It resolves that protected tag to a commit in the history of the event SHA on `main`. Pass the checked SHA to the shared workflow for publication. Each caller must authorize its own source and version.

A push publishes the tag that release-me created. For a manual retry, select `main` and enter the original tag, including the leading `v`. Both paths pass the same version to each Containerfile.

```yaml
name: release

on:
  push:
    branches: [main]
  pull_request:
    types: [opened, synchronize, reopened, labeled, unlabeled]
  workflow_dispatch:
    inputs:
      tag:
        description: Release tag to retry
        type: string
        required: true

permissions:
  contents: read

concurrency:
  group: ${{ github.event_name == 'pull_request' && format('image-pr-{0}', github.event.number) || 'release' }}
  cancel-in-progress: false

jobs:
  build:
    if: github.event_name == 'pull_request'
    uses: ostendorf-cloud/workflows/.github/workflows/common-image-build.yaml@<commit> # vX.Y.Z
    with:
      images: >-
        [{"name":"ghcr.io/ostendorf-cloud/example-api","context":".","file":"build/api/Containerfile"},
         {"name":"ghcr.io/ostendorf-cloud/example-app","context":".","file":"build/app/Containerfile"}]

  release:
    if: github.event_name == 'push' || github.event.action == 'labeled' || github.event.action == 'unlabeled'
    uses: ostendorf-cloud/workflows/.github/workflows/common-release.yaml@<commit> # vX.Y.Z
    secrets:
      GH_APP_RELEASE_PRIVATE_KEY: ${{ secrets.GH_APP_RELEASE_PRIVATE_KEY }}

  source:
    needs: release
    if: >-
      ${{ !cancelled() && github.ref == 'refs/heads/main' && github.ref_protected &&
          (github.event_name == 'workflow_dispatch' ||
           (github.event_name == 'push' && needs.release.outputs.released == 'true')) }}
    runs-on: ubuntu-latest
    timeout-minutes: 5
    outputs:
      sha: ${{ steps.version.outputs.sha }}
      tag: ${{ steps.version.outputs.tag }}
      version: ${{ steps.version.outputs.version }}
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          fetch-depth: 0
          persist-credentials: false
      - id: version
        shell: bash
        env:
          GH_TOKEN: ${{ github.token }}
          TAG: ${{ inputs.tag || needs.release.outputs.tag }}
        run: |
          [[ "$GITHUB_REF" == refs/heads/main ]]
          [[ "$TAG" =~ ^v[0-9]+(\.[0-9]+){2}(-[a-zA-Z0-9.-]+)?$ ]]
          gh api "repos/$GITHUB_REPOSITORY/releases/tags/$TAG" |
            jq -e --arg tag "$TAG" '
              .tag_name == $tag and .draft == false and .author.login == "release-app[bot]"'
          object=$(git show-ref --verify --hash "refs/tags/$TAG")
          sha=$(git rev-parse --verify "$object^{commit}")
          git merge-base --is-ancestor "$sha" "$GITHUB_SHA"
          echo "sha=$sha" >> "$GITHUB_OUTPUT"
          printf 'tag=%s\nversion=%s\n' "$TAG" "${TAG#v}" >> "$GITHUB_OUTPUT"

  publish:
    needs: source
    if: ${{ !cancelled() && needs.source.result == 'success' }}
    permissions:
      contents: read
      packages: write
      id-token: write
    uses: ostendorf-cloud/workflows/.github/workflows/common-image.yaml@<commit> # vX.Y.Z
    with:
      ref: ${{ needs.source.outputs.sha }}
      images: >-
        [{"name":"ghcr.io/ostendorf-cloud/example-api","context":".","file":"build/api/Containerfile",
          "args":"VERSION=${{ needs.source.outputs.version }}"},
         {"name":"ghcr.io/ostendorf-cloud/example-app","context":".","file":"build/app/Containerfile",
          "args":"VERSION=${{ needs.source.outputs.version }}"}]
      tags: '[${{ toJSON(needs.source.outputs.tag) }}]'
      publish: true
      latest: ${{ !contains(needs.source.outputs.tag, '-') }}
```

Use one fixed concurrency group for every workflow that writes the same tags. Keep cancellation off. The registry check and the tag write are separate operations.

- `images` takes a nonempty JSON array. Give each image a unique lowercase `ghcr.io/owner/package` name under the caller’s owner. Set `context` and `file` relative to the checkout. Use `.` for the whole repository. Put one build argument per line in `args`, for example `"args":"VERSION=1.2.3\nREVISION=abc123"`. Keep secrets out of arguments. Each runner starts with a fresh checkout. Files prepared in a different job do not carry over.
- Every build requests an SBOM. Calbridge uses `min` provenance. Cashflut, Static Server and the Audio Router sites use the default `max` and version tags only.
- `ref` defaults to the event commit. Supply a full commit SHA or an exact release tag such as `v1.2.3` in the caller repository. Both runners use the same commit for the context and Containerfile. Select only images present at that commit.
- `publish` defaults to false. Only a push or manual dispatch on protected `main` can publish. Release events and all other events run the read-only build even if you set `publish: true`.
- `tags` defaults to `[]`. Publication requires versions such as `["v1.2.3"]`. The registry tag drops the leading `v`. Stage builds can use a version such as `1.2.3-stage.4` with a full source commit.
- `latest` defaults to false. Calbridge requests it for a single stable version. After verifying the signature, the workflow moves it only if GitHub still lists that version as the latest release.
- Wait for the calling job with `needs`. Its `digest` output holds the signed index digest only for a single published image. For Static Server, publish the base alone first. Pass `BASE=ghcr.io/ostendorf-cloud/static-server@${{ needs.base.outputs.digest }}` in the site images’ `args`.

### Move latest after publishing a draft

If the release starts as a draft, keep the same workflow concurrency group (`release`) across all writers. Use the same full workflows commit for publication and promotion. Have your `draft` job authorize the protected tag and source commit. The example uses its `tag` and `sha` outputs.

Add these jobs alongside your `chart` and `public` jobs. Make `public` wait for both `image` and `chart` and finish only after the GitHub release is public. Run the workflow on a push or manual dispatch on protected `main`.

```yaml
concurrency:
  group: release
  cancel-in-progress: false

jobs:
  image:
    needs: draft
    permissions:
      contents: read
      packages: write
      id-token: write
    uses: ostendorf-cloud/workflows/.github/workflows/common-image.yaml@<commit> # vX.Y.Z
    with:
      ref: ${{ needs.draft.outputs.sha }}
      images: >-
        [{"name":"ghcr.io/ostendorf-cloud/example-api","context":".","file":"build/api/Containerfile"}]
      tags: '[${{ toJSON(needs.draft.outputs.tag) }}]'
      publish: true
      latest: false

  promote:
    needs: [draft, image, chart, public]
    if: ${{ !contains(needs.draft.outputs.tag, '-') }}
    permissions:
      contents: read
      packages: write
    uses: ostendorf-cloud/workflows/.github/workflows/common-image-promote.yaml@<commit> # vX.Y.Z
    with:
      image: ghcr.io/ostendorf-cloud/example-api
      tag: ${{ needs.draft.outputs.tag }}
      digest: ${{ needs.image.outputs.digest }}
```

Pass the exact stable GitHub tag, such as `v1.2.3`. Promotion checks registry version `1.2.3` against the single signed digest and verifies the signature from `common-image.yaml` at the same pin for your repository and `main`. It skips a matching alias or a release that GitHub has superseded. After moving `latest` by digest, it reads the alias back. A missing version, failed lookup or verification error stops promotion.

### Retry a build

Choose **Re-run failed jobs** on the original run while both platform artifacts remain available. GitHub keeps the successful platform uploads under the same run ID. The merge job needs both digest files. It compares all requested versions for one image with the exact index Buildx would publish, including the attestation descriptors. A conflict or registry error stops the job. The job creates only missing versions, verifies an existing signature or adds a missing one, then checks `latest` if requested.

A fresh dispatch rebuilds both platforms. It can publish a missing older version without moving `latest`. After the artifacts expire, an existing version still requires an exact match. Even with identical source and arguments, new provenance timestamps can change the index digest and prevent recovery. Keep the existing version intact.

### Change the signing identity

Before migration, update every verifier to accept the former caller and the pinned shared workflow. Test both identities on trial digests and confirm that an unrelated workflow fails. Check the observed certificate identity on a pinned call each time the pin changes. Keep the exact identities needed for historical digests.

For the example repository, set `PIN` to the full shared release commit, `IMAGE` to the package and `DIGEST` to its index digest. Replace the former workflow path with the exact path that signed your old images. Escape dots in repository and file names in the expression.

```bash
[[ "$PIN" =~ ^[0-9a-f]{40}$ ]] || exit 1
cosign verify --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  --certificate-identity-regexp "^https://github\\.com/ostendorf-cloud/(workflows/\\.github/workflows/common-image\\.yaml@${PIN}|example/\\.github/workflows/release\\.yaml@refs/heads/main)$" \
  --certificate-github-workflow-repository ostendorf-cloud/example \
  --certificate-github-workflow-ref refs/heads/main "$IMAGE@$DIGEST"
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
