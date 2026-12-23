# Concept of workflows

## Purpose

A CI job that is copied into many repositories drifts, and each fix has to be made in every copy. workflows holds such a job once.

## Users

The repositories of ostendorf-cloud and the people and agents who change them.

## What it does

`.github/workflows/common-checks.yaml` holds one job for each check that the repositories share. A repository includes the file with one job and pins it to a full commit. Each called job runs `task check:<name>` from the including repository. GitHub names the check `<caller job> / <check>`.

## What it does not do

- It holds no check logic. The logic lives in the task and the script of each repository, so `task check:<name>` does the same on a laptop as in CI.
- It holds no job that signs or publishes. A signature names the workflow file, so moving such a job changes the identity that users verify.
- It holds no job of one product. Those jobs differ between repositories.
- It does not choose which checks a change affects. A repository's own jobs need the same list, so the job `affected` stays in each repository.

## Basics

- One job per check, so each check reports on its own.
- The condition is on the called job. The including job always runs, so every check reports, also a skipped one.
- A job has the least rights it needs, and the workflow reads no secret.
- A version is a release, and a user pins its commit.
- This repository uses its own workflow by local path, so a change runs on its own pull request.
