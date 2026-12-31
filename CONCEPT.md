# Concept of workflows

## Purpose

A CI job that is copied into many repositories drifts, and each fix has to be made in every copy. workflows holds such a job once.

## Users

The repositories of ostendorf-cloud and the people and agents who change them.

## What it does

`.github/workflows/common-checks.yaml` holds one job for each check that the repositories share. A repository includes the file with one job and pins it to a full commit. Each job of this file runs `task check:<name>` from the including repository. GitHub names the check `<caller job> / <check>`.

`.github/workflows/common-release.yaml` holds the release job, which runs release-me. A repository includes the file, passes the private key of its GitHub App by name and reads the outputs `released` and `tag` in its own publish jobs.

`.github/workflows/common-scorecard.yaml` holds the Scorecard job. A repository includes the file and grants the rights to upload to code scanning and to get an identity token. The job publishes the rating of the including repository.

`.github/workflows/common-codeql.yaml` holds the CodeQL job, one for each language that the including repository names. It analyzes that repository and uploads the result to code scanning. CodeQL has no task.

`common-image-build.yaml` builds pull request images on native amd64 and arm64 runners with only `contents: read`. The pull request trial exercises both runners. `common-image.yaml` uses the same builds and can publish to GHCR with package write access. Only its merge job requests an identity token to sign the combined index with Cosign.

After the caller publishes a stable GitHub release, `common-image-promote.yaml` verifies the signed version and moves `latest` with contents read and packages write. The caller serializes all writers.

## What it does not do

- It holds no check logic. The logic lives in the task and the script of each repository, so `task check:<name>` does the same on a laptop as in CI.
- The image workflow creates no release. The release job owns the tag and the GitHub release. Other artifacts stay with the caller because moving a signing job changes the identity that users verify.
- It holds no job of one product. Those jobs differ between repositories.
- It does not choose which checks a change affects. A repository's own jobs need the same list, so the job `affected` stays in each repository.

## Basics

- One job per check, so each check reports on its own.
- The condition of a check is on the called job. The including job always runs, so every check reports, also a skipped one.
- A job has the least rights it needs. `common-checks.yaml` reads no secret.
- A version is a release, and a user pins its commit.
- This repository uses its own workflows by local path. A change to the checks runs on its own pull request. A change to the CodeQL job runs on its own pull request for the languages of this repository. A change to the release job or the Scorecard job first runs on the push to `main`.
