<div align="center">

<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/wordmark-dark.svg">
    <img src=".github/assets/wordmark.svg" alt="workflows" height="48">
  </picture>
</h1>

**The CI checks that the repositories of ostendorf-cloud share, in one workflow**

[![License](https://img.shields.io/badge/license-Apache--2.0-00656e?style=flat-square&labelColor=24292f)](LICENSE)
[![CI](https://img.shields.io/github/actions/workflow/status/ostendorf-cloud/workflows/check.yaml?label=CI&style=flat-square&labelColor=24292f)](https://github.com/ostendorf-cloud/workflows/actions/workflows/check.yaml)
[![Scorecard](https://img.shields.io/ossf-scorecard/github.com/ostendorf-cloud/workflows?label=scorecard&style=flat-square&labelColor=24292f&color=00656e)](https://scorecard.dev/viewer/?uri=github.com/ostendorf-cloud/workflows)

**[🤝 Contributing](CONTRIBUTING.md)** · **[🔒 Security](SECURITY.md)**

</div>

---

## ✨ What it is

`common-checks.yaml` is a reusable workflow with one job per check. A repository of ostendorf-cloud includes it with one job instead of a copy of every check job, so a fix to a job is made once. A composite action would keep the shorter check names, but each repository would still write out every job.

The checks are `actions-lint`, `agents-md`, `commit-signatures`, `commit-signoff`, `commit-subjects`, `gitignore`, `license-headers`, `license-spdx`, `renovate-config`, `scripts-lint`, `scripts-test`, `spelling` and `wording`.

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

The including job grants `contents: read` and `pull-requests: read`. A called workflow cannot raise the rights of its caller, and only `commit-signatures` uses `pull-requests: read`. The workflow reads no variable and no secret.

GitHub names each check `<caller job> / <check>`, for example `common / spelling`. Require these names on the default branch. Keep `if: ${{ !cancelled() }}` on the including job: if GitHub skips it, it reports only `common`, and a required `common / spelling` waits forever.

`commit-signoff` and `commit-subjects` run only on pull requests. If `affected` fails, `checks` is empty and every check runs.

## 🛠️ Development

Run `task setup` once, then `task check` before every push. CONTRIBUTING.md has the rest.

## 🔒 Security

Report a vulnerability as described in [SECURITY.md](SECURITY.md).

## 📄 License

[Apache-2.0](LICENSE)
