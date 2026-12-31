# Contributing

## Set up

```sh
task setup
```

`task setup` installs the tools that `mise.toml` pins and sets `core.hooksPath` to `hooks/git`. The commit hook needs `python3` on the path. Turn on commit signing with `git config commit.gpgsign true`: the check `commit-signatures` fails for a commit that GitHub does not report as verified.

## Checks

```sh
task check
```

`task --list` names every check. CI runs one job per check, named `common / <check>`, and each job runs the task of that name. The jobs are in `.github/workflows/common-checks.yaml`. A job is skipped when no changed file can affect it: the map is in `.github/affected-checks.json`. The release pull request, from the branch `release-me/main` of this repository, runs every check, and so does every run in which the job `affected` fails.

## Commits and pull requests

The rules are the skills `commit` and `pull-request`: Conventional Commit, signed, signed off, squash merge. The checks `commit-subjects`, `commit-signoff` and `commit-signatures` enforce the first three.

## What breaks users

Other repositories include `common-checks.yaml`, and their required checks name its jobs. These changes break them:

- renaming or removing a job or an input
- a new required input
- a new right

Other repositories include `common-release.yaml` too. These changes break them:

- renaming or removing the job, the secret, the variable or an output
- a new required input or secret
- a new right, also one of the GitHub App

Other repositories include `common-scorecard.yaml` too. These changes break them:

- renaming or removing the job `analysis`
- a new required input
- a new right

Other repositories include `common-codeql.yaml` too. These changes break them:

- renaming or removing an input
- a new required input
- a new right
- renaming the job `analyze`, or the including file `codeql.yaml`: GitHub stores the results under both, so old results stay behind

The optional `ref` input of `common-image.yaml` keeps the event SHA as its default. These changes break them:

- removing or renaming `validate`, `build`, `publish`, `merge`, the required `images` input, or the single-image `digest` output
- changing the image fields or the defaults of `ref`, `tags` (an empty JSON array), `publish` or `latest` (both false), removing an input or requiring another one
- requiring more than `contents: read`, plus `packages: write` for publication and `id-token: write` for the merge job

Keep the 0.2.0 publication contract. The separate entry points let pull requests build and callers promote a signed version without changing the existing jobs, inputs, outputs or rights. These changes also break callers:

- removing `images` or the optional `ref` from `common-image-build.yaml`, changing its event SHA default or requiring more than `contents: read` anywhere in the call chain
- changing the required strings `image`, `tag` and `digest` of `common-image-promote.yaml` or requiring more than `contents: read` and `packages: write`

A change from any of these lists is a breaking commit (`feat!:`) with a `BREAKING CHANGE:` footer.

A new job in `common-checks.yaml` does not break a repository that passes a list in `checks`: the job is skipped until the list names it. The check starts to count when that repository adds the task, the map entry and the required name. A caller that leaves `checks` empty runs the new job at once, and the job fails without its task.

## Try a change before a release

The pull request runs a changed `common-checks.yaml` on this repository through the local path. For a breaking change, also open a draft pull request in `decisions` that pins the commit of your branch, and close it afterwards. Merge only a commit of a release into another repository.

The checks of a pull request do not run the release job. A label that you add to the pull request starts `release.yaml`: GitHub loads both files and skips the job. The first push to `main` after the merge is the first real run. This repository releases itself with `common-release.yaml`, so a change runs here before another repository can pin it. Never try a change from a `release-me/*` branch: a label event on it runs unmerged code with the write token of the GitHub App.

A pull request runs only `actionlint` and the tests for `common-scorecard.yaml`, because Scorecard publishes results only from the default branch. After the merge, look at the `scorecard` run on `main` before you merge the release pull request.

The pull request runs a changed `common-codeql.yaml` on this repository through the local path, but only for `python` and `actions`. For a change to the Go path, open a draft pull request in a repository with Go that pins the commit of your branch, and close it afterwards. After the merge, look at the `codeql` run on `main`.

Link the `image-trial` pull request run for the reviewed commit. Record the successful `common-image-build.yaml` fixture jobs on amd64 (`ubuntu-latest`) and arm64 (`ubuntu-24.04-arm`), the contents read token and skipped dispatch publication. A startup failure or missing architecture fails the trial.

After merge, dispatch `image-trial.yaml` on protected `main`. Use only `ghcr.io/ostendorf-cloud/workflows-image-trial`. Cancel after the version appears and before signing. Confirm the index is unsigned. Choose **Re-run failed jobs** while both original artifacts remain available. Record both links, both platform digests, the unchanged index digest and one verified signature. Inspect both platforms with Buildx for SBOM and provenance.

Dispatch again on `main` with `ref` set to `v0.1.0`. Check the checkout SHA against the tag, the unused trial version against the run ID and confirm that `latest` stays unchanged. Test the README command with a trial caller pinned to the full commit and a recorded former caller signature. Record the observed identities and confirm that an unrelated identity fails. A local call alone cannot prove the pin. Hold the release until you have all the evidence.
