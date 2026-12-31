# workflows

The skills apply and are not repeated here.

Ask the user by the skill `ask-user`: through the question tool, not as text at the end of a message. A run without a person returns the question and does not guess.

The check, release, Scorecard, CodeQL and image workflows that the repositories of ostendorf-cloud include. `CONCEPT.md` says what they do and what they leave out.

## Commands

- `task setup`: install the pinned tools and switch on the git hooks.
- `task check`: every check, in parallel. `task --list` names them, one `check:<name>` each.
- `task fmt`: format the Python code.
- `task gitignore:sync`: render the managed region of the `.gitignore` again.

## Constraints

- The repository was made from the variant `collection` of the template `scaffold`.
- Every script is Python, standard library only, with a test in `tests/`.
- Job names and inputs of `common-checks.yaml` are a public interface, and so are the job, secret, variable and outputs of `common-release.yaml`, the job and rights of `common-scorecard.yaml`, and the job, inputs and rights of `common-codeql.yaml`. Read "What breaks users" in `CONTRIBUTING.md` before changing them.
- The public contract of `common-image.yaml` includes the jobs `validate`, `build`, `publish` and `merge`, their rights, `images`, optional `ref` (empty for the event SHA), `tags` (empty list), `publish` and `latest` (both false), and the output `digest`.
- `common-image-build.yaml` takes `images` and optional `ref` with contents read throughout. Require both native trial jobs and skipped publication. `common-image-promote.yaml` takes `image`, `tag` and `digest` with contents read and packages write.
- A new check is a task, a job in `.github/workflows/common-checks.yaml` and an entry in `.github/affected-checks.json`.
- `check.yaml` includes `common-checks.yaml` by local path, so a pull request runs its own version.
- No `CHANGELOG.md`: release-me writes it.

## Deviations from the skills

- `github-actions` asks for check jobs written out in the workflow and named like the check. Here `check.yaml` includes them, so a fix is made once. The checks are named `common / <check>`.
- `common-checks.yaml` and `common-codeql.yaml` have no `concurrency`: the group would use the context of the caller and could cancel its run.
- The caller serializes image releases across all writers. Digest-only rebuilds provide comparison evidence. Resume an existing version only when both platform artifacts prove the exact index digest. Never replace a version or sign a verified digest again.
