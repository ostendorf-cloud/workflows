<div align="center">

<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/wordmark-dark.svg">
    <img src=".github/assets/wordmark.svg" alt="workflows" height="48">
  </picture>
</h1>

**The CI checks, the release job, the Scorecard job and the CodeQL job that the repositories of ostendorf-cloud share, in four workflows**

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

Publish jobs stay in your `release.yaml`. Add them below the job `release`:

```yaml
  publish:
    needs: release
    if: needs.release.outputs.released == 'true'
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - run: echo "Publish $TAG"
        env:
          TAG: ${{ needs.release.outputs.tag }}
```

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
