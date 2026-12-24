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

Such a change is a breaking commit (`feat!:`) with a `BREAKING CHANGE:` footer.

A new job does not break a repository that passes a list in `checks`: the job is skipped until the list names it. The check starts to count when that repository adds the task, the map entry and the required name. A caller that leaves `checks` empty runs the new job at once, and the job fails without its task.

## Try a change before a release

The pull request runs the changed workflow on this repository through the local path. For a breaking change, also open a draft pull request in `decisions` that pins the commit of your branch, and close it afterwards. Merge only a commit of a release into another repository.
