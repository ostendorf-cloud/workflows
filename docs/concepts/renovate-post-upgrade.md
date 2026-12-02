# Renovate post upgrade task for the govue lock file

Status: proposed, for issue #91. Extended to three frontend directories in issue #115.

## Problem

- ostendorf.tech moves the Go and the npm half of `govue` in one Renovate group named `govue`.
- The npm half is found by a regex custom manager, because the npm manager skips the
  `&path:/web` specifier.
- Renovate regenerates no lock file for a custom manager, so `web/pnpm-lock.yaml` stays old.
- Every govue pull request needs `pnpm install --lockfile-only` in `web/` by hand.
- The self hosted workflow `reusable-renovate.yaml` sets no `allowedCommands`.
- Renovate therefore runs no `postUpgradeTasks` command at all today.
- Other repositories pin govue in another frontend directory: `web-landing/` in calbridge and
  `landing/` in solobill. Their lock files stay old the same way.

## Goals

- A govue pull request carries the regenerated lock file of the frontend directory that pins
  govue in the update commit: `web/`, `web-landing/` or `landing/`.
- `allowedCommands` holds exactly three anchored patterns, one per directory, each for one
  fixed command string.
- The preset runs a task for the govue npm dependency of the custom manager and no other, and
  only for the directory the dependency is found in.
- A directory that a repository does not have never runs a command and never fails a run.
- The task runs no project script and no project pnpmfile.
- A repository opts in to the preset with one `extends` entry and opts out by removing it.
- A test proves the task scope, the command strings and the anchored patterns.
- A conftest policy fails when the preset commands and the allowed patterns differ.

## Non goals

- Other package managers, other dependencies and other lock files.
- Changing how the custom manager extracts the govue version.
- A shell for post upgrade commands (`allowShellExecutorForPostUpgradeCommands` stays off).
- Running the task for every repository through `default.json`.

## Approach

- Global side: the Renovate step of `reusable-renovate.yaml` gets the environment variable
  `RENOVATE_ALLOWED_COMMANDS`, next to `RENOVATE_PACKAGE_RULES` that it already sets.
- Value, a fixed list of three complete commands, one per frontend directory:
  - `^pnpm --dir web install --lockfile-only --ignore-scripts --ignore-pnpmfile$`
  - `^pnpm --dir web-landing install --lockfile-only --ignore-scripts --ignore-pnpmfile$`
  - `^pnpm --dir landing install --lockfile-only --ignore-scripts --ignore-pnpmfile$`
- Renovate tests each pattern with a regex `test`, not a full match. `^` and `$` make the
  pattern match the whole command and nothing longer or shorter.
- `--dir <name>` sits in the command, so each allowed pattern fixes the directory below the
  working directory. `workingDirTemplate` in the preset would move it out of the pattern.
- No pattern has a regex metacharacter besides the anchors. Each matches one string only.
- There is no alternation and no free argument. A path from a repository never reaches the
  command: the directory is a literal in the pattern and in the preset.
- The gate is global, the task is not. `allowedCommands` is a global option of the run.
  `postUpgradeTasks` is repository configuration.
- So any repository on this workflow can attach the same commands to any dependency or
  manager in its own config. It can also set `workingDirTemplate`, which stays in the checkout.
- The gate allows exactly these three commands. The preset only chooses when each runs.
- The impact is low: the commands never change, whoever attaches them.
- A conftest policy, `policy/govue_lockfile.rego`, fails when the commands of the preset and the
  patterns of `allowedCommands` are not the same set. It runs as `task lint:policy` and as the
  CI job `conftest`.
- Repository side: a second published preset `govue-lockfile.json`, extended as
  `github>ostendorf-cloud/workflows:govue-lockfile#v0`.
- The preset holds one package rule per directory: `matchManagers: ["custom.regex"]`,
  `matchPackageNames: ["ostendorf-cloud/govue"]` and `matchFileNames: ["<dir>/**"]`.
- Each rule sets `postUpgradeTasks` with the one command of its directory,
  `fileFilters: ["<dir>/pnpm-lock.yaml"]`, `executionMode: "update"` and
  `installTools: { "pnpm": {} }`.
- Absent directories: a rule fires only for a dependency whose package file lies below its
  directory. `matchFileNames` matches the package file path of the upgrade, so a repository
  without `landing/` never gets the `landing` command. This was read in the Renovate 44.263.5
  source: `lib/util/package-rules/files.ts` and
  `lib/workers/repository/update/branch/execute-post-upgrade-commands.ts`.
- A command that fails is not harmless. Renovate catches the error per command and records an
  artifact error. The run goes on, but for an upgrade younger than two hours Renovate raises a
  lock file error instead of creating the branch, and an existing pull request gets an artifact
  error comment. So an absent directory must never reach a command, which `matchFileNames`
  ensures.
- One rule with three commands and three `fileFilters` would run all three commands for every
  govue upgrade. The commands of a task all run, with no per command condition. It would fail
  for a directory that is missing, so the preset uses one rule per directory.
- `executionMode: "update"` runs the task for the upgrade that carries it. `"branch"` reads
  the task from the first upgrade of the branch, which may be the Go half and carry none.
- The task runs after Renovate wrote every file of the branch, so pnpm sees the new specifier.
- pnpm: `installTools` makes Renovate run `install-tool pnpm <constraints.pnpm>` before the
  command when `binarySource` is `install` and Renovate runs in a containerbase image.
- `binarySource` defaults to `install` in `config/options/index.js` of renovate 44.238.0.
  The workflow does not override it. Expected to work, not run.
- The pnpm version comes from `constraints.pnpm` of the upgrade. Without it Renovate installs
  the newest stable pnpm. The repository sets it in its govue rule to the pnpm it pins.

## Token and what the run can write

- The task runs inside the Renovate job, with the token that job already mints.
- That token is the dependencies app token, scoped to the calling repository only.
- Renovate hands it to the child process as git URL rewrite configuration
  (`GIT_CONFIG_KEY_n` and `GIT_CONFIG_VALUE_n`). Other variables of the job are not passed.
- `create-github-app-token` gets no `permission-*` input. The token therefore carries every
  permission the GitHub App has on that repository.
- That set is defined in the infrastructure repository and was not checked here.
- The command can use all of it, in that one repository.
- No new secret and no new permission is added.
- Renovate commits only files that match `fileFilters`, so only the lock file of the one
  directory the rule names: `web/pnpm-lock.yaml`, `web-landing/pnpm-lock.yaml` or
  `landing/pnpm-lock.yaml`.
- `--ignore-scripts` and `--ignore-pnpmfile` close the path for project code to run.
- pnpm still reads the repository's own pnpm settings, such as `pnpm-workspace.yaml`.
  Those come from the default branch, like the rest of the repository's configuration.
- A dependency the new lock file names still installs from its registry in later jobs.
  The release age floors and the frozen lock file checks of the repository still apply.

## Residual risks, not verified

- pnpm may switch to another pnpm version named in `packageManager` or `devEngines`, and
  fetch it.
- `--ignore-pnpmfile` may not cover config dependencies or plugins in `pnpm-workspace.yaml`.
- A `web/.npmrc` can point the registry elsewhere. The token does not reach that registry,
  because Renovate filters the child environment.
- Each of these needs write access to the default branch, which Renovate already trusts.

## Alternatives

- A per repository rule in each `renovate.json`: every repository restates the command, and
  the test in this repository cannot see it.
- The task in `default.json`: every repository would run pnpm on every update, also without
  a `web/` directory.
- No automation: the manual step stays on every govue pull request and is easy to forget.
- A wider pattern such as `^pnpm install.*$`: it lets any repository run any pnpm flags.
- One alternation pattern such as `^pnpm --dir (web|web-landing|landing) install ...$`: it
  matches the same three commands, but it is harder to compare with the preset and easy to
  widen by one edit. Three complete patterns stay a fixed list.
- One rule with three commands: all three run on every govue upgrade, so a repository without
  one of the directories gets an artifact error.
- `workingDirTemplate: "web"`: works, but the allowed pattern then says nothing about the
  directory.
- `executionMode: "branch"`: depends on which upgrade of the group sorts first.

## Open questions

- Does pnpm skip a `prepare` script of a git hosted dependency under `--ignore-scripts`?
  Check the first real run log. govue is first party.
- pnpm 12 refuses a package younger than its release age floor. Does a fresh govue tag
  trip it? Check the first real run.
- Each repository's regex custom manager must find govue in a file below the frontend
  directory, such as `web-landing/package.json`. Otherwise `matchFileNames` never matches and
  no command runs. Check the first real run in calbridge and solobill.
- The `constraints.pnpm` value duplicates the pnpm pin of `mise.toml` in the repository.
  Owner decides whether a check keeps both equal.
