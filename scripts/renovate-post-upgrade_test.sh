#!/usr/bin/env bash
# Copyright 2026 Simon Ostendorf
# SPDX-License-Identifier: Apache-2.0
#
# Tests for the post upgrade tasks: the "RENOVATE_ALLOWED_COMMANDS"
# value of the "Self-hosted Renovate" step in
# .github/workflows/reusable-renovate.yaml, the opt in preset
# govue-lockfile.json and the shared preset default.json. The values are
# read from the files themselves, so the test cannot drift from them.
#
# Renovate tests each allowed pattern with a regex search on the command,
# not a full match. The test therefore checks that every pattern is
# anchored and holds no other regex metacharacter, so it matches exactly
# one string, and that these strings are the commands of the preset, one
# per frontend directory. That the two sets are equal is also a conftest
# policy, see policy/govue_lockfile.rego.
#
# Environment overrides point a check at a copy, for mutation runs:
#   POST_UPGRADE_WORKFLOW, POST_UPGRADE_PRESET, POST_UPGRADE_DEFAULT_PRESET.
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_dir="${script_dir}/.."
workflow="${POST_UPGRADE_WORKFLOW:-${repo_dir}/.github/workflows/reusable-renovate.yaml}"
preset="${POST_UPGRADE_PRESET:-${repo_dir}/govue-lockfile.json}"
default_preset="${POST_UPGRADE_DEFAULT_PRESET:-${repo_dir}/default.json}"

# The frontend directories the preset covers, one package rule each.
dirs=(web web-landing landing)

failures=0

pass() {
  echo "PASS $1"
}

fail() {
  echo "FAIL $1: $2"
  failures=$((failures + 1))
}

# check <name> <want> <got>
check() {
  if [ "$3" = "$2" ]; then
    pass "$1"
  else
    fail "$1" "got '$3', want '$2'"
  fi
}

# The raw value of RENOVATE_ALLOWED_COMMANDS, a JSON array as text.
allowed_raw="$(yq -r '.jobs.renovate.steps[]
  | select(.name == "Self-hosted Renovate")
  | .env.RENOVATE_ALLOWED_COMMANDS // ""' "${workflow}")"

if ! jq -e 'type == "array"' >/dev/null 2>&1 <<<"${allowed_raw}"; then
  fail "RENOVATE_ALLOWED_COMMANDS is a JSON array" "got '${allowed_raw}'"
  echo "${failures} test(s) failed"
  exit 1
fi
pass "RENOVATE_ALLOWED_COMMANDS is a JSON array"

check "allowedCommands holds exactly one entry per directory" "${#dirs[@]}" \
  "$(jq 'length' <<<"${allowed_raw}")"
check "allowedCommands holds no duplicate" "${#dirs[@]}" "$(jq 'unique | length' <<<"${allowed_raw}")"

# The text between the anchors of every pattern. With no regex
# metacharacter in it, the pattern matches this one string and nothing else.
inners=()
while IFS= read -r pattern; do
  if [[ "${pattern}" == ^* && "${pattern}" == *$ ]]; then
    pass "the allowed pattern is anchored at both ends: ${pattern}"
  else
    fail "the allowed pattern is anchored at both ends" "got '${pattern}'"
  fi
  inner="${pattern#^}"
  inner="${inner%$}"
  if [ -n "${inner}" ] && ! grep -q '[][\\.*+?(){}|^$]' <<<"${inner}"; then
    pass "the allowed pattern holds no other regex metacharacter: ${pattern}"
  else
    fail "the allowed pattern holds no other regex metacharacter" "got '${inner}'"
  fi
  inners+=("${inner}")
done < <(jq -r '.[]' <<<"${allowed_raw}")

# Every post upgrade command the preset sets, at the top level or in any
# package rule.
commands="$(jq -c '[(.postUpgradeTasks.commands // [])[],
  ((.packageRules // [])[] | (.postUpgradeTasks.commands // [])[])]' "${preset}")"
check "the preset sets exactly one command per directory" "${#dirs[@]}" "$(jq 'length' <<<"${commands}")"

# The command set of the preset equals the set the patterns match.
want_commands="$(printf '%s\n' "${inners[@]}" | jq -R . | jq -sc 'sort')"
check "the preset commands equal the one match of each allowed pattern" "${want_commands}" \
  "$(jq -c 'sort' <<<"${commands}")"

# The same through a regex engine, for every pattern: it matches its
# command and neither a longer nor a shorter form of it.
while IFS= read -r pattern; do
  inner="${pattern#^}"
  inner="${inner%$}"
  matches="$(jq -c --arg p "${pattern}" --arg c "${inner}" \
    '[($c | test($p)), (($c + " x") | test($p)), (("x " + $c) | test($p)),
      ($c[0:-1] | test($p))]' <<<'null')"
  check "the pattern matches its command and no longer or shorter form: ${pattern}" \
    '[true,false,false,false]' "${matches}"
done < <(jq -r '.[]' <<<"${allowed_raw}")

# Where the tasks are set: one package rule per directory, not the top level.
check "the preset sets no top level task" false \
  "$(jq 'has("postUpgradeTasks")' "${preset}")"
check "exactly one package rule per directory sets a task" "${#dirs[@]}" \
  "$(jq '[(.packageRules // [])[] | select(has("postUpgradeTasks"))] | length' "${preset}")"

for dir in "${dirs[@]}"; do
  rule="$(jq -c --arg d "${dir}" '[(.packageRules // [])[] | select(has("postUpgradeTasks"))
    | select(.matchFileNames == [$d + "/**"])]' "${preset}")"
  check "one task rule matches the files below ${dir}/" 1 "$(jq 'length' <<<"${rule}")"

  # That rule matches the govue dependency of the regex custom manager
  # below its directory, with no other match option that could widen or
  # move it. A dependency found elsewhere never runs this command, so an
  # absent directory never reaches pnpm.
  scope="$(jq -c '.[0]
    | with_entries(select(.key | startswith("match") or startswith("exclude")))' <<<"${rule}")"
  check "the ${dir}/ task is scoped to the govue custom manager dependency below ${dir}/ only" \
    "{\"matchFileNames\":[\"${dir}/**\"],\"matchManagers\":[\"custom.regex\"],\"matchPackageNames\":[\"ostendorf-cloud/govue\"]}" \
    "$(jq -cS '.' <<<"${scope}")"

  tasks="$(jq -c '.[0].postUpgradeTasks' <<<"${rule}")"
  # Exactly these keys, so a later "workingDirTemplate" or "dataFileTemplate"
  # fails here and gets a review of its own.
  check "the ${dir}/ task sets exactly the expected keys" \
    '["commands","executionMode","fileFilters","installTools"]' \
    "$(jq -c 'keys' <<<"${tasks}")"
  check "the ${dir}/ task runs exactly its one fixed command" \
    "[\"pnpm --dir ${dir} install --lockfile-only --ignore-scripts --ignore-pnpmfile\"]" \
    "$(jq -c '.commands' <<<"${tasks}")"
  command="$(jq -r '.commands[0] // ""' <<<"${tasks}")"
  check "only the ${dir}/ lock file is committed" "[\"${dir}/pnpm-lock.yaml\"]" \
    "$(jq -c '.fileFilters' <<<"${tasks}")"
  check "the ${dir}/ task runs per update" '"update"' "$(jq -c '.executionMode' <<<"${tasks}")"
  check "the ${dir}/ task installs pnpm and no other tool" '["pnpm"]' \
    "$(jq -c '.installTools // {} | keys' <<<"${tasks}")"

  for flag in --lockfile-only --ignore-scripts --ignore-pnpmfile; do
    if [[ " ${command} " == *" ${flag} "* ]]; then
      pass "the ${dir}/ command carries ${flag}"
    else
      fail "the ${dir}/ command carries ${flag}" "got '${command}'"
    fi
  done
done

# The shared preset every repository extends runs no task.
check "default.json sets no post upgrade task" 0 \
  "$(jq '[.. | objects | select(has("postUpgradeTasks"))] | length' "${default_preset}")"

if [ "${failures}" -ne 0 ]; then
  echo "${failures} test(s) failed"
  exit 1
fi

echo "all tests passed"
